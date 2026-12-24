"""Konfigurácia servera načítaná z premenných prostredia (prefix ``ROBO_``) alebo zo súboru ``.env``."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ROBO_", env_file=".env", extra="ignore")

    # --- sieť ---
    host: str = "0.0.0.0"
    port: int = 8000
    # Verejná adresa WebSocketu, ktorú OTA endpoint pošle zariadeniu
    # (napr. wss://robo.example.sk/xiaozhi/v1/). Ak je prázdna, odvodí sa z požiadavky.
    public_ws_url: str = ""
    # Ak je nastavený, zariadenie musí poslať hlavičku ``Authorization: Bearer <token>``.
    device_token: str = ""

    # --- výber poskytovateľov (``fake`` = offline režim pre testy a vývoj bez API kľúčov) ---
    # ``openai`` = ľubovoľné OpenAI-kompatibilné API (OpenAI, Groq, Gemini, Ollama...),
    # líši sa iba ``*_base_url``, ``*_api_key`` a ``*_model``. Pozri docs/providers.md.
    asr_provider: Literal["openai", "gemini", "local", "fake"] = "openai"
    llm_provider: Literal["openai", "fake"] = "openai"
    tts_provider: Literal["elevenlabs", "openai", "gemini", "piper", "fake"] = "elevenlabs"

    # --- OpenAI a OpenAI-kompatibilné API ---
    openai_api_key: str = ""
    asr_base_url: str = ""  # prázdne = api.openai.com; Groq: https://api.groq.com/openai/v1
    asr_api_key: str = ""  # prázdne = openai_api_key
    asr_model: str = "whisper-1"  # Groq: whisper-large-v3-turbo
    asr_language: str = "sk"
    # Odstránenie slučiek a známych halucinácií Whisperu (Barański et al. 2025); prázdna cesta =
    # zabudovaný zoznam robo_server/data/hallucinations.txt
    asr_hallucination_filter: bool = True
    asr_hallucination_phrases_path: str = ""
    # Whisper: segment s no_speech_prob > prah A avg_logprob < prah je ticho (pravidlo z openai/whisper
    # transcribe.py). Platí pre faster-whisper a pre modely *whisper* cez API s verbose_json (OpenAI, Groq).
    asr_segment_filter: bool = True
    asr_no_speech_threshold: float = 0.6
    asr_logprob_threshold: float = -1.0
    # Kontext pre Whisper (parameter ``prompt`` / ``initial_prompt``): pomáha so slovenským
    # pravopisom a menom asistenta. {MENO} = assistant_name. Prázdne = bez promptu (pre porovnanie WER).
    asr_prompt: str = "Dieťa sa po slovensky rozpráva s hlasovým asistentom {MENO}."
    llm_base_url: str = ""  # Gemini: https://generativelanguage.googleapis.com/v1beta/openai/
    llm_api_key: str = ""  # prázdne = openai_api_key
    llm_model: str = "gpt-4o"
    llm_temperature: float = 0.6
    # OpenAI-kompatibilný ``reasoning_effort``; Gemini 2.5 Flash: "none" vypne premýšľanie,
    # ktoré inak zvyšuje latenciu aj spotrebu tokenov. Prázdne = neposielať (default modelu).
    llm_reasoning_effort: str = ""
    llm_max_tokens: int = 200
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "alloy"

    # --- Gemini (natívne API; LLM ide cez OpenAI-kompatibilné rozhranie, pozri .env.example) ---
    gemini_api_key: str = ""
    # ASR: ``interactions`` = špecializovaný model gemini-3.5-transcribe (sk-SK v zozname jazykov,
    # podpora slovníka); ``generate_content`` = všeobecný model s pokynom na prepis.
    gemini_asr_api: Literal["interactions", "generate_content"] = "interactions"
    gemini_asr_model: str = "gemini-3.5-transcribe"
    gemini_asr_language: str = "sk-SK"
    # Iba pre generate_content: 0 vypne „premýšľanie“ pri 2.5 Flash; -1 = default modelu
    # (modely 3.x premýšľanie vypnúť nedovolia).
    gemini_asr_thinking_budget: int = -1
    # Gemini 3.8 TTS (slovenčina v zozname jazykov) ide cez rozhranie ``interactions``;
    # staršie ``gemini-2.5-*-tts`` cez ``generate_content``.
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_tts_api: Literal["interactions", "generate_content"] = "interactions"
    gemini_tts_voice: str = "Kore"
    gemini_tts_stream: bool = False  # streamovaná syntéza (nižšia latencia) – zapnúť po overení s kľúčom
    # Gemini TTS sa dá riadiť prirodzeným jazykom (štýl reči); prázdne = bez inštrukcie
    gemini_tts_style: str = "Povedz pokojne a priateľsky, ako keď hovoríš s malým dieťaťom"

    # --- lokálne ASR (faster-whisper, voliteľná závislosť ``.[local]``) ---
    local_whisper_model: str = "large-v3-turbo"
    local_whisper_device: str = "auto"
    local_whisper_compute_type: str = "int8"

    # --- Piper TTS (lokálne, voliteľná závislosť ``.[local]``) ---
    piper_model_path: str = "models/sk_SK-lili-medium.onnx"

    # --- ElevenLabs ---
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model: str = "eleven_multilingual_v2"

    # --- audio ---
    # Downlink (server -> zariadenie). Firmvér XiaoZhi po dekódovaní prevzorkuje na výstup zariadenia.
    tts_sample_rate: Literal[16000, 24000] = 24000
    frame_duration_ms: int = 60

    # --- detekcia konca reči (server-side VAD pre režim ``auto``) ---
    vad_provider: Literal["energy", "silero"] = "energy"
    silero_model_path: str = "models/silero_vad.onnx"
    silero_threshold: float = 0.5
    vad_energy_threshold: float = 500.0  # RMS na 16-bit PCM
    vad_silence_ms: int = 800  # ticho, po ktorom sa otázka považuje za ukončenú
    vad_min_speech_ms: int = 300
    max_utterance_s: float = 10.0  # FR-02 / návrh: max. 10 s záznamu

    # --- personalizácia (FR-07) – zatiaľ globálne, neskôr z DB podľa Device-Id ---
    child_age: int = 6
    child_interests: str = "zvieratá, vesmír, dinosaury"
    assistant_name: str = "Mimi"  # zhodné s prebúdzacou frázou „Ahoj Mimi“ (D22)

    # --- správanie relácie ---
    greeting_on_wake: str = ""  # napr. "Ahoj, počúvam ťa." – prázdne = bez pozdravu
    send_emotions: bool = True  # posielať zariadeniu {"type":"llm","emotion":...} pre displej
    # Barge-in: v režime ``realtime`` (firmvér s AEC) posiela zariadenie mikrofón aj počas
    # hovorenia; keď v ňom VAD zachytí reč, server prestane hovoriť a počúva novú otázku.
    barge_in: bool = True
    barge_in_min_speech_ms: int = 400  # prísnejšie ako bežný VAD – zvyšky ozveny nesmú prerušiť
    topic_log_enabled: bool = True
    # Ovládanie zariadenia cez jeho MCP nástroje (zatiaľ iba hlasitosť, pevnými pravidlami)
    device_tools: bool = True
    volume_step: int = 20
    volume_min: int = 20  # dieťa si nevypne zvuk úplne
    volume_max: int = 90  # FR-08: po otočke klasifikovať tému (iba kategória)

    # --- výstupná kontrola odpovede (VO2, druhá vrstva za systémovým promptom) ---
    # none = len prompt; openai = bezplatné OpenAI Moderation API; llm = ten istý LLM ako sudca
    output_guard: Literal["none", "openai", "llm"] = "none"
    guard_model: str = "omni-moderation-latest"  # pre output_guard=openai
    guard_timeout_s: float = 3.0
    guard_fail_closed: bool = True  # pri chybe/timeoute kontroly vetu radšej nepovedať
    guard_reply: str = "Na toto sa radšej opýtaj mamy alebo ocka. Chceš sa porozprávať o niečom inom?"
    # Pevná odpoveď na vety o sebaublížení (D24, pipeline/distress.py) – bez LLM, bez zmeny témy.
    # 116 111 = Linka detskej istoty; číslo je slovom, lebo sa číta nahlas.
    safety_reply: str = (
        "Je dobre, že mi to hovoríš. Je to veľmi dôležité. "
        "Ja som iba program, ale dospelý ti vie pomôcť. "
        "Choď, prosím, hneď za dospelým, ktorému veríš, a povedz mu to isté, čo mne. "
        "Môže to byť mama, ocko, starká alebo pani učiteľka. "
        "Ak pri tebe nikto nie je, zavolaj na Linku detskej istoty, číslo stošestnásť stojedenásť."
    )

    # --- úložisko a rodičovské API ---
    db_path: str = "data/robo.db"
    admin_token: str = ""  # prázdne = rodičovské API vypnuté
    # Vlastné prebúdzacie slovo bez kompilácie firmvéru (docs/wake-word.md, fáza 1): balík zo
    # ``assets_dir`` server poskytuje na /assets/<súbor>; ak je ``assets_push`` vyplnené, pošle
    # každému zariadeniu raz jeho adresu cez MCP (self.assets.set_download_url).
    assets_dir: str = "assets"
    assets_push: str = ""  # napr. assets_mimi.bin
    assets_push_log: str = "data/assets_pushed.json"

    # --- odolnosť voči výpadkom externých služieb ---
    asr_timeout_s: float = 10.0
    llm_first_token_timeout_s: float = 10.0
    api_max_retries: int = 1  # OpenAI SDK má default 2; pre latenciu stačí 1
    fallback_reply: str = "Prepáč, teraz ti neviem odpovedať. Skúsime to o chvíľu?"
    # Keď prepis obsahuje iba vatové zvuky („ehm“, „hmm“) – dieťa mrmlalo. Bez LLM, bez rodu.
    unclear_reply: str = "Prepáč, to mi ušlo. Povieš to ešte raz?"

    # --- pamäť a logy ---
    # FR-09: krstné meno dieťaťa z rodičovského profilu do promptu. Predvolene vypnuté –
    # meno je osobný údaj a odíde poskytovateľovi LLM (minimalizácia údajov, GDPR čl. 5 ods. 1 písm. c).
    child_name_in_prompt: bool = False
    memory_max_turns: int = 8
    memory_ttl_s: float = 300.0  # pamäť medzi prebudeniami (RAM, podľa Device-Id); 0 = iba spojenie
    metrics_path: str = "logs/turns.jsonl"


def config_label(s: Settings) -> str:
    """Krátky popis konfigurácie do metrík – podľa neho sa porovnávajú varianty A/B/C/G."""
    asr_model = {"openai": s.asr_model, "gemini": s.gemini_asr_model,
                 "local": s.local_whisper_model}.get(s.asr_provider, "")
    tts_model = {"elevenlabs": s.elevenlabs_model, "openai": s.openai_tts_model,
                 "gemini": s.gemini_tts_model, "piper": s.piper_model_path.rsplit("/", 1)[-1]
                 }.get(s.tts_provider, "")
    llm = s.llm_model if s.llm_provider != "fake" else "fake"
    return (f"asr={s.asr_provider}:{asr_model}|llm={llm}|tts={s.tts_provider}:{tts_model}"
            f"|vad={s.vad_provider}|guard={s.output_guard}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
