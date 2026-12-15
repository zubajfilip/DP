#!/usr/bin/env python3
"""Notebook ako „zariadenie“: mikrofón -> server -> reproduktor, rovnakým protokolom ako XiaoZhi.

Umožní vyskúšať celý reťazec so skutočným hlasom ešte pred prvým spustením dosky.

    pip install sounddevice            # macOS: PortAudio je v balíku
    python tools/mic_client.py                     # push-to-talk: Enter = začni / skonči otázku
    python tools/mic_client.py --mode auto         # hovor, koniec otázky určí VAD na serveri
    python tools/mic_client.py --url ws://192.168.1.10:8000/xiaozhi/v1/

Počas odpovede v režime manual stlač Enter – pošle sa ``abort`` (ako tlačidlo na doske).
Ctrl+C ukončí.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import queue
import sys
import uuid

import opuslib
import websockets

RATE_IN = 16000
FRAME_MS = 60
FRAME_IN = RATE_IN * FRAME_MS // 1000


async def stdin_lines(q: asyncio.Queue) -> None:
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            return
        await q.put(line)


async def run(url: str, mode: str, device_id: str) -> None:
    import sounddevice as sd  # lenivý import – bez PortAudio zlyhá až tu

    headers = {"Device-Id": device_id, "Client-Id": str(uuid.uuid4()), "Protocol-Version": "1"}
    enc = opuslib.Encoder(RATE_IN, 1, opuslib.APPLICATION_VOIP)
    mic_q: queue.Queue[bytes] = queue.Queue()
    play_q: queue.Queue[bytes] = queue.Queue()
    recording = asyncio.Event()

    def on_mic(indata, frames, time_info, status):
        if recording.is_set():
            mic_q.put(bytes(indata))

    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        await ws.send(json.dumps({"type": "hello", "version": 1, "transport": "websocket",
                                  "features": {"mcp": False},
                                  "audio_params": {"format": "opus", "sample_rate": RATE_IN,
                                                   "channels": 1, "frame_duration": FRAME_MS}}))
        hello = json.loads(await ws.recv())
        sid = hello["session_id"]
        rate_out = hello.get("audio_params", {}).get("sample_rate", 24000)
        dec = opuslib.Decoder(rate_out, 1)
        pending = bytearray()

        def on_play(outdata, frames, time_info, status):
            need = frames * 2
            while len(pending) < need and not play_q.empty():
                pending.extend(play_q.get_nowait())
            chunk = bytes(pending[:need])
            del pending[:need]
            outdata[:] = chunk + b"\x00" * (need - len(chunk))

        speaking = False

        async def receiver():
            nonlocal speaking
            async for msg in ws:
                if isinstance(msg, bytes):
                    play_q.put(dec.decode(msg, rate_out * 120 // 1000))
                    continue
                m = json.loads(msg)
                if m["type"] == "stt":
                    print(f"\n🧒 {m['text']}")
                elif m["type"] == "tts" and m.get("state") == "start":
                    speaking = True
                elif m["type"] == "tts" and m.get("state") == "sentence_start":
                    print(f"🤖 {m['text']}")
                elif m["type"] == "tts" and m.get("state") == "stop":
                    speaking = False
                    print("   (koniec odpovede)" + ("" if mode == "auto" else " – Enter = nová otázka"))
                    if mode == "auto":
                        recording.set()  # firmvér v režime auto po tts stop znova počúva
                elif m["type"] == "llm":
                    print(f"   [emócia: {m.get('emotion')}]")
                elif m["type"] == "alert":
                    print(f"⚠️  {m}")

        async def sender():
            while True:
                pcm = await asyncio.get_running_loop().run_in_executor(None, mic_q.get)
                if speaking and mode == "auto":
                    continue  # bez AEC by sme posielali vlastnú odpoveď z reproduktora
                await ws.send(enc.encode(pcm, FRAME_IN))

        lines: asyncio.Queue = asyncio.Queue()
        with sd.RawInputStream(samplerate=RATE_IN, channels=1, dtype="int16", blocksize=FRAME_IN,
                               callback=on_mic), \
             sd.RawOutputStream(samplerate=rate_out, channels=1, dtype="int16", callback=on_play):
            tasks = [asyncio.create_task(receiver()), asyncio.create_task(sender()),
                     asyncio.create_task(stdin_lines(lines))]
            if mode == "auto":
                await ws.send(json.dumps({"session_id": sid, "type": "listen", "state": "start", "mode": "auto"}))
                recording.set()
                print("Počúvam – hovor (Ctrl+C koniec).")
            else:
                print("Enter = začni hovoriť, Enter = koniec otázky (Ctrl+C koniec).")
            while True:
                await lines.get()
                if mode == "auto":
                    continue
                if speaking:
                    await ws.send(json.dumps({"session_id": sid, "type": "abort"}))
                    with play_q.mutex:
                        play_q.queue.clear()
                    print("   (prerušené)")
                    continue
                if not recording.is_set():
                    await ws.send(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                              "mode": "manual"}))
                    recording.set()
                    print("🎙️  nahrávam… (Enter = koniec)")
                else:
                    recording.clear()
                    await asyncio.sleep(FRAME_MS / 1000 * 2)  # dopošli posledné rámce
                    await ws.send(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
            for t in tasks:
                t.cancel()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="ws://localhost:8000/xiaozhi/v1/")
    ap.add_argument("--mode", choices=["manual", "auto"], default="manual")
    ap.add_argument("--device-id", default="02:00:00:00:00:02", help="rovnaké ID = zdieľaná pamäť a profil")
    a = ap.parse_args()
    try:
        asyncio.run(run(a.url, a.mode, a.device_id))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
