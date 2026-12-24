"""Stavový automat jedného WebSocket spojenia so zariadením.

Stavy servera zrkadlia stavy zariadenia z kapitoly Návrh:
IDLE -> LISTENING (≈ ACTIVATED) -> PROCESSING -> SPEAKING -> IDLE/LISTENING.

Konverzačná otočka:
  Opus rámce -> PCM buffer -> (VAD / listen stop) -> ASR -> LLM (stream)
  -> delenie na vety -> TTS (stream PCM) -> Opus rámce -> zariadenie.
"""

from __future__ import annotations

import asyncio
import enum
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from .audio.codec import OpusDecoder, OpusEncoder, resample
from .audio.vad import build_endpointer
from .config import Settings, config_label
from .assets_push import AssetsPushLog, push_assets
from .device_mcp import DeviceMCP
from .memory import ConversationMemory, MemoryStore
from .metrics import MetricsSink, TurnMetrics, now_ms
from .pipeline.asr import ASR
from .pipeline.distress import needs_trusted_adult
from .pipeline.guard import GuardRunner, build_guard
from .pipeline.hallucinations import clean_transcript, load_phrases
from .pipeline.speech_text import speakable
from .pipeline.intents import detect_volume_intent, is_unintelligible, new_volume
from .pipeline.language import looks_czech
from .pipeline.llm import LLM
from .pipeline.sentences import sentences
from .pipeline.topics import classify_topic
from .pipeline.tts import TTS
from .prompts import load_system_prompt
from .protocol import xiaozhi as proto
from .storage import Storage

log = logging.getLogger(__name__)

SendJson = Callable[[dict[str, Any]], Awaitable[None]]
SendBytes = Callable[[bytes], Awaitable[None]]


class State(enum.Enum):
    CONNECTED = "connected"
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"


class Session:
    def __init__(
        self,
        settings: Settings,
        asr: ASR,
        llm: LLM,
        tts: TTS,
        send_json: SendJson,
        send_bytes: SendBytes,
        device_id: str = "",
        metrics: MetricsSink | None = None,
        pace_audio: bool = True,
        storage: Storage | None = None,
        guard: GuardRunner | None = None,
        memory_store: MemoryStore | None = None,
        assets_base_url: str = "",
        assets_push_log: AssetsPushLog | None = None,
    ):
        self.settings = settings
        self.asr, self.llm, self.tts = asr, llm, tts
        self._send_json, self._send_bytes = send_json, send_bytes
        self.device_id = device_id
        self.metrics = metrics or MetricsSink(None)
        self.pace_audio = pace_audio
        self.storage = storage
        self.guard = guard or build_guard(settings, llm)
        self._bg_tasks: set[asyncio.Task] = set()
        self.assets_base_url = assets_base_url
        self._assets_push_log = assets_push_log

        self.session_id = str(uuid.uuid4())
        self._cfg_label = config_label(settings)
        self.mcp = DeviceMCP(send_json, self.session_id)
        self.state = State.CONNECTED
        self.protocol_version = 1
        self.listen_mode = "auto"
        self.uplink = proto.AudioParams()
        self.downlink = proto.AudioParams(sample_rate=settings.tts_sample_rate,
                                          frame_duration=settings.frame_duration_ms)
        self._decoder: OpusDecoder | None = None
        self._pcm = bytearray()
        self._vad = build_endpointer(settings)
        self._barge_vad = self._new_barge_vad(16000)
        self._barge_pcm = bytearray()
        self.barge_ins = 0
        self._memory_store = memory_store
        if memory_store is not None:
            self.memory = memory_store.get(device_id, self._system_prompt(), settings.memory_max_turns)
        else:
            self.memory = ConversationMemory(self._system_prompt(), max_turns=settings.memory_max_turns)
        self._turn_task: asyncio.Task | None = None
        self._greeting = False
        self._pending_listen = False
        self.turns = 0
        self.last_metrics: dict | None = None

    def _new_barge_vad(self, sample_rate: int):
        vad = build_endpointer(self.settings, sample_rate)
        vad.min_speech_ms = self.settings.barge_in_min_speech_ms
        return vad

    def _system_prompt(self) -> str:
        """Systémový prompt personalizovaný podľa profilu zariadenia (FR-07)."""
        age, interests = self.settings.child_age, self.settings.child_interests
        child_name = ""
        if self.storage and self.device_id:
            prof = self.storage.get_profile(self.device_id)
            if prof:
                age, interests = prof.age, prof.interests or interests
                if self.settings.child_name_in_prompt:
                    child_name = prof.name
        return load_system_prompt(self.settings.assistant_name, age, interests, child_name=child_name)

    # ------------------------------------------------------------------ vstupy

    async def on_text(self, text: str) -> None:
        try:
            msg = proto.parse_json(text)
        except proto.ProtocolError as e:
            log.warning("ignorujem správu: %s", e)
            return
        typ = msg["type"]
        if typ == "hello":
            await self._on_hello(msg)
        elif typ == "listen":
            await self._on_listen(msg)
        elif typ == "abort":
            await self.abort(reason=msg.get("reason", ""))
        elif typ == "mcp":
            self.mcp.handle(msg.get("payload"))
        else:
            log.info("neznámy typ správy: %s", typ)

    async def on_binary(self, data: bytes) -> None:
        if self._decoder is None:
            return
        barge = self.state == State.SPEAKING and self._barge_in_allowed()
        if self.state != State.LISTENING and not barge:
            return  # počas spracovania a hovorenia mikrofón ignorujeme (bez AEC)
        opus = proto.unwrap_binary(data, self.protocol_version)
        if not opus:
            return
        try:
            pcm = self._decoder.decode(opus)
        except Exception as e:  # poškodený rámec
            log.warning("chyba dekódovania Opus: %s", e)
            return
        if barge:
            await self._feed_barge_in(pcm)
            return
        self._pcm.extend(pcm)
        if self.listen_mode == "auto" or self.listen_mode == "realtime":
            if self._vad.feed(pcm).utterance_ended:
                await self._end_of_utterance()

    def _barge_in_allowed(self) -> bool:
        # Iba v režime realtime: firmvér vtedy počas hovorenia nechá zapnuté spracovanie
        # hlasu s potlačením ozveny (AEC). Bez AEC by robot prerušil sám seba.
        return self.settings.barge_in and self.listen_mode == "realtime"

    async def _feed_barge_in(self, pcm: bytes) -> None:
        self._barge_pcm.extend(pcm)
        max_bytes = self.uplink.sample_rate * 2 * 2  # stačia posledné ~2 s
        if len(self._barge_pcm) > max_bytes:
            del self._barge_pcm[:-max_bytes]
        if not self._barge_vad.feed(pcm).speech_started:
            return
        log.info("barge-in: dieťa hovorí počas odpovede, prerušujem")
        heard = bytes(self._barge_pcm)
        self.barge_ins += 1
        await self.abort("barge_in")
        # pokračujeme v počúvaní s audiom, ktoré už prišlo (začiatok novej otázky)
        self._start_listening()
        self._pcm.extend(heard)
        self._vad.feed(heard)

    async def close(self) -> None:
        for t in list(self._bg_tasks):
            t.cancel()
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await self._turn_task
            except (asyncio.CancelledError, Exception):
                pass

    # ------------------------------------------------------------- spracovanie

    async def _on_hello(self, msg: dict[str, Any]) -> None:
        hello = proto.parse_hello(msg)
        self.protocol_version = hello.version
        self.uplink = hello.audio_params
        self._decoder = OpusDecoder(self.uplink.sample_rate, self.uplink.channels,
                                    self.uplink.frame_duration)
        if self.uplink.sample_rate != 16000:
            self._vad = build_endpointer(self.settings, self.uplink.sample_rate)
            self._barge_vad = self._new_barge_vad(self.uplink.sample_rate)
        self.state = State.IDLE
        await self._send_json(proto.server_hello(self.session_id, self.downlink))
        if self.settings.device_tools and hello.features.get("mcp") and not self.mcp.ready:
            self._background(self._warmup_mcp())
        log.info("hello od zariadenia %s, protokol v%d, uplink %s",
                 self.device_id, self.protocol_version, self.uplink)

    async def _warmup_mcp(self) -> None:
        await self.mcp.warmup()
        name = self.settings.assets_push
        if self.mcp.ready and name and self.assets_base_url and self._assets_push_log is not None:
            await push_assets(self.mcp, self._assets_push_log, self.device_id, name,
                              self.assets_base_url + name)

    async def _on_listen(self, msg: dict[str, Any]) -> None:
        state = msg.get("state")
        if state == "start":
            if self._greeting and self._turn_task and not self._turn_task.done():
                # firmvér po wake worde hneď pošle listen start; pozdrav dohráme a potom počúvame
                self.listen_mode = msg.get("mode", "auto")
                self._pending_listen = True
                return
            if self._turn_task and not self._turn_task.done():
                await self.abort("listen_start")
            self.listen_mode = msg.get("mode", "auto")
            self._start_listening()
        elif state == "stop":
            if self.state == State.LISTENING:
                await self._end_of_utterance()
        elif state == "detect":
            # Pri CONFIG_SEND_WAKE_WORD_DATA firmvér pred touto správou pošle audio
            # s prebúdzacím slovom. Neukladáme ho a nespracúvame (minimalizácia dát).
            log.info("wake word: %s", msg.get("text"))
            # iba čas a text frázy – na meranie falošných aktivácií (H3), bez zvuku
            self.metrics.event("wake", session_id=self.session_id, text=str(msg.get("text", ""))[:40])
            self._pcm.clear()
            self._vad.reset()
            if self.settings.greeting_on_wake and not (self._turn_task and not self._turn_task.done()):
                self._turn_task = asyncio.create_task(self._speak(self.settings.greeting_on_wake))

    def _start_listening(self) -> None:
        self._pcm.clear()
        self._vad.reset()
        self.state = State.LISTENING

    async def _end_of_utterance(self) -> None:
        pcm = bytes(self._pcm)
        vad_heard_speech = self._vad.started
        self._pcm.clear()
        self._vad.reset()
        long_enough = len(pcm) >= self.uplink.sample_rate * 2 * self.settings.vad_min_speech_ms // 1000
        # V režime auto posielame do ASR iba vtedy, ak VAD naozaj zachytil reč – inak by
        # 10 s ticha skončilo v ASR, kde Whisper na tichu známe halucinuje text.
        speech = long_enough and (vad_heard_speech or self.listen_mode == "manual")
        if not speech:
            # nič zmysluplné – počúvame ďalej (auto) alebo sa vrátime do IDLE (manual)
            self.state = State.LISTENING if self.listen_mode != "manual" else State.IDLE
            return
        self.state = State.PROCESSING
        self._turn_task = asyncio.create_task(self._run_turn(pcm))

    async def abort(self, reason: str = "") -> None:
        log.info("abort (%s)", reason)
        # stav si zapamätáme pred zrušením – blok ``finally`` v otočke ho prepíše
        was_speaking = self.state == State.SPEAKING
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await self._turn_task
            except (asyncio.CancelledError, Exception):
                pass
        if was_speaking:
            await self._send_json(proto.tts_state(self.session_id, "stop"))
        self.state = State.IDLE

    async def _run_turn(self, pcm: bytes) -> None:
        self.turns += 1
        m = TurnMetrics(session_id=self.session_id, turn=self.turns)
        m.extra["cfg"] = self._cfg_label
        m.extra["mode"] = self.listen_mode
        m.t_speech_end = now_ms()
        m.audio_in_ms = int(len(pcm) / 2 / self.uplink.sample_rate * 1000)
        reply_parts: list[str] = []
        try:
            text = await asyncio.wait_for(self.asr.transcribe(pcm, self.uplink.sample_rate),
                                          timeout=self.settings.asr_timeout_s)
            m.t_asr_done = now_ms()
            if getattr(self.asr, "dropped_segments", 0):
                m.extra["asr_silent_segments"] = self.asr.dropped_segments
            if self.settings.asr_hallucination_filter and text:
                cleaned = clean_transcript(text, load_phrases(self.settings.asr_hallucination_phrases_path))
                if cleaned != text:
                    m.extra["asr_cleaned"] = "dropped" if not cleaned else "delooped"
                text = cleaned
            m.transcript_chars = len(text)
            del pcm  # surové audio nikde neukladáme (NFR-03)
            if not text:
                self.state = State.LISTENING if self.listen_mode != "manual" else State.IDLE
                m.error = "empty_transcript"
                return
            await self._send_json(proto.stt(self.session_id, text))
            await self._emotion("thinking", "🤔")

            needs_adult = needs_trusted_adult(text)
            if needs_adult:  # sebaublíženie: pevná odpoveď, nikdy nie LLM (D24)
                command_reply = self.settings.safety_reply
                self._log_sensitive_topic()
            elif is_unintelligible(text):
                command_reply = self.settings.unclear_reply
                m.extra["unclear"] = True
            else:
                command_reply = await self._device_command(text)
            messages = self.memory.messages_for(text)

            async def fixed():
                yield command_reply

            async def tokens():
                it = aiter(self.llm.stream(messages))
                try:  # na prvý token čakáme s časovým limitom, potom už streamujeme
                    first = await asyncio.wait_for(anext(it), timeout=self.settings.llm_first_token_timeout_s)
                except StopAsyncIteration:
                    return
                m.t_llm_first_token = now_ms()
                yield first
                async for tok in it:
                    yield tok

            encoder = OpusEncoder(self.downlink.sample_rate, 1, self.downlink.frame_duration)
            clock = _Pacer(self.downlink.frame_duration, enabled=self.pace_audio)
            started = False
            blocked = False
            async for sentence in sentences(fixed() if command_reply else tokens()):
                spoken = speakable(sentence)
                if spoken != sentence:
                    m.extra["format_stripped"] = m.extra.get("format_stripped", 0) + 1
                sentence = spoken
                if not sentence or not any(ch.isalnum() for ch in sentence):
                    continue  # veta bola iba emotikon / poznámka
                if not m.t_first_sentence:
                    m.t_first_sentence = now_ms()
                if self.guard.enabled and not needs_adult:
                    t0 = now_ms()
                    verdict = await self.guard.check(sentence, text)
                    m.extra["guard_ms"] = m.extra.get("guard_ms", 0) + (now_ms() - t0)
                    if not verdict.safe:
                        log.warning("výstupná kontrola zamietla vetu (%s)", verdict.reason)
                        m.extra["guard_blocked"] = verdict.reason or True
                        sentence, blocked = self.settings.guard_reply, True
                        if "self-harm" in verdict.reason:
                            sentence = self.settings.safety_reply
                m.sentences += 1
                reply_parts.append(sentence)
                if not started:
                    self._barge_vad.reset()
                    self._barge_pcm.clear()
                    self.state = State.SPEAKING
                    await self._send_json(proto.tts_state(self.session_id, "start"))
                    await self._emotion(*(("neutral", "😶") if needs_adult else ("happy", "🙂")))
                    started = True
                await self._send_json(proto.tts_state(self.session_id, "sentence_start", sentence))
                async for chunk in self.tts.synthesize(sentence):
                    chunk = resample(chunk, self.tts.sample_rate, self.downlink.sample_rate)
                    for frame in encoder.feed(chunk):
                        await self._send_audio(frame, clock, m)
                if blocked:
                    break  # zvyšok odpovede zahodíme
            if not started:
                # model nevrátil nič, čo sa dá vysloviť (prázdno, iba emotikon) – dieťa by čakalo
                # v stave „premýšľam“; _fail_gracefully povie náhradnú vetu
                raise RuntimeError("prázdna odpoveď")
            for frame in encoder.flush():
                await self._send_audio(frame, clock, m)
            if started:
                await clock.drain()
                await self._send_json(proto.tts_state(self.session_id, "stop"))
            reply = " ".join(reply_parts)
            self.memory.add_turn(text, reply)
            if self._memory_store is not None:
                self._memory_store.touch(self.device_id)
            m.reply_chars = len(reply)
            if looks_czech(reply):
                log.warning("odpoveď vyzerá ako čeština")
                m.extra["czech_suspected"] = True
            if not command_reply:
                self._log_topic(text)
        except asyncio.CancelledError:
            m.error = "aborted"
            raise
        except Exception as e:
            log.exception("chyba počas otočky")
            m.error = type(e).__name__
            await self._fail_gracefully()
        finally:
            m.t_done = now_ms()
            self.last_metrics = self.metrics.write(m)
            if self.state in (State.PROCESSING, State.SPEAKING):
                # v režime auto sa zariadenie po ``tts stop`` samo vráti do počúvania
                if self.listen_mode == "manual":
                    self.state = State.IDLE
                else:
                    self._start_listening()

    async def _device_command(self, text: str) -> str:
        """Vybaví pevný povel (hlasitosť) cez MCP nástroje zariadenia; vráti vetu na vyslovenie."""
        intent = detect_volume_intent(text)
        if not (intent and self.mcp.ready and self.mcp.has("self.audio_speaker.set_volume")):
            return ""
        s = self.settings
        try:
            current = await self.mcp.get_volume()
            target = new_volume(current if current is not None else 60, intent,
                                s.volume_step, s.volume_min, s.volume_max)
            await self.mcp.set_volume(target)
        except Exception as e:
            log.warning("zmena hlasitosti zlyhala: %s", e)
            return ""  # necháme odpovedať model
        if current is not None and target == current:
            if intent.action == "set":
                return "Hlasitosť už je takto nastavená."
            return "Hlasnejšie to už nejde." if intent.action == "up" else "Tichšie to už nejde."
        if intent.action == "up" or (current is not None and target > current):
            return "Dobre, budem hovoriť hlasnejšie."
        return "Dobre, budem hovoriť tichšie."

    async def _fail_gracefully(self) -> None:
        """Pri výpadku ASR/LLM sa pokúsime povedať náhradnú vetu; ak zlyhá aj TTS, pošleme alert."""
        try:
            if self.state != State.SPEAKING:
                await asyncio.wait_for(self._speak(self.settings.fallback_reply), timeout=15)
                return
        except Exception as e:
            log.warning("ani náhradnú odpoveď sa nepodarilo povedať: %s", e)
        await self._send_json(proto.alert(self.session_id, "Chyba", "Prepáč, niečo sa pokazilo.", "sad"))
        if self.state == State.SPEAKING:
            await self._send_json(proto.tts_state(self.session_id, "stop"))

    async def _emotion(self, emotion: str, emoji: str) -> None:
        if self.settings.send_emotions:
            await self._send_json(proto.llm_emotion(self.session_id, emotion, emoji))

    def _log_sensitive_topic(self) -> None:
        """Rodičovský prehľad dostane iba kategóriu, rovnako ako pri klasifikácii cez LLM."""
        if self.storage and self.settings.topic_log_enabled and self.device_id:
            try:
                self.storage.log_topic(self.device_id, "citlivá téma")
            except Exception as e:  # log tém nesmie zhodiť odpoveď
                log.warning("zápis témy zlyhal: %s", e)

    def _log_topic(self, question: str) -> None:
        if not (self.storage and self.settings.topic_log_enabled and self.device_id):
            return

        async def run() -> None:
            try:
                topic = await classify_topic(self.llm, question)
                self.storage.log_topic(self.device_id, topic)
            except Exception as e:  # log tém nesmie zhodiť reláciu
                log.warning("klasifikácia témy zlyhala: %s", e)

        self._background(run())

    def _background(self, coro) -> None:
        t = asyncio.create_task(coro)
        self._bg_tasks.add(t)
        t.add_done_callback(self._bg_tasks.discard)

    async def _speak(self, text: str) -> None:
        """Povie pevný text (napr. pozdrav) bez ASR a LLM."""
        encoder = OpusEncoder(self.downlink.sample_rate, 1, self.downlink.frame_duration)
        clock = _Pacer(self.downlink.frame_duration, enabled=self.pace_audio)
        prev = self.state
        self.state = State.SPEAKING
        self._greeting = True
        dummy = TurnMetrics(session_id=self.session_id, turn=0)
        try:
            await self._send_json(proto.tts_state(self.session_id, "start"))
            await self._send_json(proto.tts_state(self.session_id, "sentence_start", text))
            async for chunk in self.tts.synthesize(text):
                chunk = resample(chunk, self.tts.sample_rate, self.downlink.sample_rate)
                for frame in encoder.feed(chunk):
                    await self._send_audio(frame, clock, dummy)
            for frame in encoder.flush():
                await self._send_audio(frame, clock, dummy)
            await clock.drain()
            await self._send_json(proto.tts_state(self.session_id, "stop"))
        finally:
            self._greeting = False
            if self._pending_listen:
                self._pending_listen = False
                self._start_listening()
            elif self.state == State.SPEAKING:
                self.state = prev if prev != State.SPEAKING else State.IDLE

    async def _send_audio(self, frame: bytes, clock: "_Pacer", m: TurnMetrics) -> None:
        await clock.wait()
        await self._send_bytes(proto.wrap_binary(frame, self.protocol_version,
                                                 int(time.time() * 1000)))
        if not m.t_tts_first_audio:
            m.t_tts_first_audio = now_ms()


class _Pacer:
    """Posiela audio približne v reálnom čase s malým predstihom.

    Zariadenie nemusí mať veľký buffer a pri ``abort`` chceme prestať rýchlo.
    """

    def __init__(self, frame_ms: int, lead_ms: int = 400, enabled: bool = True):
        self.frame_s = frame_ms / 1000
        self.lead_s = lead_ms / 1000
        self.enabled = enabled
        self._start: float | None = None
        self._sent = 0

    async def wait(self) -> None:
        if not self.enabled:
            return
        loop = asyncio.get_running_loop()
        if self._start is None:
            self._start = loop.time()
        ahead = self._sent * self.frame_s - (loop.time() - self._start)
        if ahead > self.lead_s:
            await asyncio.sleep(ahead - self.lead_s)
        self._sent += 1

    async def drain(self) -> None:
        if not self.enabled or self._start is None:
            return
        loop = asyncio.get_running_loop()
        remaining = self._sent * self.frame_s - (loop.time() - self._start)
        if remaining > 0:
            await asyncio.sleep(remaining)
