#!/usr/bin/env python3
"""Simulátor zariadenia XiaoZhi: pošle WAV ako Opus stream a zmeria latenciu.

Použitie (server beží lokálne):

    python tools/fake_device.py otazka.wav                       # režim auto (VAD na serveri)
    python tools/fake_device.py --mode manual --runs 10 *.wav    # opakované meranie
    python tools/fake_device.py --save-reply odpoved.wav otazka.wav

WAV musí byť 16 kHz, mono, 16-bit (napr. ``ffmpeg -i in.m4a -ar 16000 -ac 1 out.wav``).

Meraná latencia = čas od posledného rámca otázky (manual: ``listen stop``,
auto: koniec reči + ticho potrebné pre VAD) po prvý prijatý audio rámec odpovede.
V režime auto je v nej zahrnuté aj čakanie VAD na ticho (``ROBO_VAD_SILENCE_MS``),
preto ho vypisujeme zvlášť.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
import wave
from pathlib import Path

import opuslib
import websockets

RATE = 16000
FRAME_MS = 60
FRAME = RATE * FRAME_MS // 1000


def read_wav(path: Path) -> bytes:
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
            sys.exit(f"{path}: očakávam 16 kHz mono 16-bit WAV")
        return w.readframes(w.getnframes())


def encode(pcm: bytes) -> list[bytes]:
    enc = opuslib.Encoder(RATE, 1, opuslib.APPLICATION_VOIP)
    nbytes = FRAME * 2
    if len(pcm) % nbytes:
        pcm += b"\x00" * (nbytes - len(pcm) % nbytes)
    return [enc.encode(pcm[i:i + nbytes], FRAME) for i in range(0, len(pcm), nbytes)]


async def one_turn(url: str, wav: Path, mode: str, silence_ms: int, token: str,
                   save_reply: Path | None) -> dict:
    headers = {"Device-Id": "02:00:00:00:00:01", "Client-Id": str(uuid.uuid4()),
               "Protocol-Version": "1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    frames = encode(read_wav(wav))
    tail = encode(b"\x00\x00" * (RATE * silence_ms // 1000)) if mode == "auto" else []

    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        await ws.send(json.dumps({"type": "hello", "version": 1, "transport": "websocket",
                                  "audio_params": {"format": "opus", "sample_rate": RATE,
                                                   "channels": 1, "frame_duration": FRAME_MS}}))
        hello = json.loads(await ws.recv())
        sid = hello["session_id"]
        out_rate = hello.get("audio_params", {}).get("sample_rate", 24000)
        await ws.send(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                  "mode": mode}))
        t0 = time.perf_counter()
        for f in frames:  # posielame v reálnom čase ako mikrofón
            await ws.send(f)
            await asyncio.sleep(FRAME_MS / 1000)
        t_speech_end = time.perf_counter()
        if mode == "manual":
            await ws.send(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
        else:
            for f in tail:
                await ws.send(f)
                await asyncio.sleep(FRAME_MS / 1000)

        stt, sentences, t_first_audio, n_audio = None, [], None, 0
        dec = opuslib.Decoder(out_rate, 1)
        reply_pcm = bytearray()
        while True:
            msg = await asyncio.wait_for(ws.recv(), timeout=60)
            if isinstance(msg, bytes):
                n_audio += 1
                if t_first_audio is None:
                    t_first_audio = time.perf_counter()
                if save_reply:
                    reply_pcm += dec.decode(msg, out_rate * 120 // 1000)
                continue
            m = json.loads(msg)
            if m["type"] == "stt":
                stt = m["text"]
            elif m["type"] == "tts" and m.get("state") == "sentence_start":
                sentences.append(m["text"])
            elif m["type"] == "tts" and m.get("state") == "stop":
                break
            elif m["type"] == "alert":
                print("ALERT:", m, file=sys.stderr)
    if save_reply:
        with wave.open(str(save_reply), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(out_rate)
            w.writeframes(bytes(reply_pcm))
    latency = (t_first_audio - t_speech_end) * 1000 if t_first_audio else None
    return {
        "file": wav.name,
        "mode": mode,
        "speech_ms": round((t_speech_end - t0) * 1000),
        "latency_ms": round(latency) if latency is not None else None,
        "latency_minus_vad_ms": (round(latency - silence_ms) if latency is not None and mode == "auto"
                                 else None),
        "stt": stt,
        "reply": " ".join(sentences),
        "audio_frames": n_audio,
    }


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav", nargs="+", type=Path)
    ap.add_argument("--url", default="ws://localhost:8000/xiaozhi/v1/")
    ap.add_argument("--mode", choices=["auto", "manual"], default="manual")
    ap.add_argument("--silence-ms", type=int, default=1200, help="ticho za otázkou v režime auto")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--token", default="")
    ap.add_argument("--save-reply", type=Path)
    ap.add_argument("--jsonl", type=Path, help="kam zapísať výsledky")
    a = ap.parse_args()

    results = []
    for r in range(a.runs):
        for wav in a.wav:
            res = await one_turn(a.url, wav, a.mode, a.silence_ms, a.token, a.save_reply)
            res["run"] = r
            results.append(res)
            print(json.dumps(res, ensure_ascii=False))
            if a.jsonl:
                with a.jsonl.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(res, ensure_ascii=False) + "\n")
    lat = [x["latency_ms"] for x in results if x["latency_ms"] is not None]
    if len(lat) >= 2:
        lat.sort()
        p90 = lat[min(len(lat) - 1, int(round(0.9 * (len(lat) - 1))))]
        print(f"\nn={len(lat)}  medián={statistics.median(lat):.0f} ms  p90={p90} ms  "
              f"podiel <2000 ms: {sum(x < 2000 for x in lat) / len(lat):.0%}")


if __name__ == "__main__":
    asyncio.run(main())
