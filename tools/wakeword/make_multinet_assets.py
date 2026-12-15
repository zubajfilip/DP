#!/usr/bin/env python3
"""Balík dát (assets) s prebúdzacím slovom „Ahoj Mimi“ pre MultiNet – bez tréningu a bez kompilácie.

Firmvér XiaoZhi (78/xiaozhi-esp32, v2.6) pri štarte načíta modely reči z oddielu ``assets``.
Ak v nich nájde model MultiNet, použije ho namiesto WakeNet ako detektor prebúdzacieho slova
a frázy vezme z ``index.json`` → ``multinet_model.commands`` (``main/audio/engines/afe_audio_engine.cc``,
``main/audio/wake_words/custom_wake_word.cc``). Anglický MultiNet7 prijíma frázy písmenami
a výslovnosť si odvodí sám (ESP-SR, docs/en/speech_command_recognition) – slovenské „Ahoj Mimi“
preto zapisujeme anglickým pravopisom podľa výslovnosti.

Návnady (``--decoy``) sú frázy s akciou ``none``: MultiNet vyberá najpodobnejší príkaz, takže
„Ahoj mami“ by mal vyhrať príkaz „ahoy mommy“ a zariadenie sa nezobudí (cieľ: nižšia FAR, H3).
Či to pomáha, treba zmerať (``tools/wakeword/far_frr.py``).

Použitie::

    # modely ESP-SR (iba anglický MultiNet7, ~3 MB)
    git clone --depth 1 --filter=blob:none --sparse https://github.com/espressif/esp-sr
    git -C esp-sr sparse-checkout set model/multinet_model/mn7_en
    # základ = balík tej istej dosky a verzie firmvéru (zip z GitHub Releases 78/xiaozhi-esp32,
    # typ dosky a verziu vypíše náš server pri OTA dotaze: User-Agent <doska>/<verzia>)
    python tools/wakeword/make_multinet_assets.py --base v2.6.0_bread-compact-wifi.zip \\
        --esp-sr esp-sr --out server/assets/assets_mimi.bin

Do zariadenia sa balík dostane cez server (``ROBO_ASSETS_PUSH=assets_mimi.bin``, potom reštart
dosky) alebo nahratím oddielu cez esptool (``docs/wake-word.md``).

Formát balíka a modelov je prevzatý zo ``scripts/build_default_assets.py`` firmvéru (licencia MIT).
"""

from __future__ import annotations

import argparse
import io
import json
import struct
import sys
import zipfile
from pathlib import Path

NAME_LEN = 32
DEFAULT_PARTITION = 0x800000

WAKE = ["ahoy mimi", "ahoy meemee"]
DECOY = ["ahoy mommy", "ahoy mama"]


# ----------------------------------------------------------------- formát oddielu assets
def _checksum(data: bytes) -> int:
    return sum(data) & 0xFFFF


def read_assets(data: bytes) -> dict[str, tuple[bytes, int, int]]:
    count, checksum, length = struct.unpack_from("<III", data)
    entry = struct.Struct(f"<{NAME_LEN}sIIHH")
    table = count * entry.size
    payload = data[12:12 + length]
    if length > len(data) - 12 or table > length or _checksum(payload) != checksum:
        raise ValueError("neplatný balík assets (hlavička alebo kontrolný súčet)")
    files = {}
    for off in range(0, table, entry.size):
        name, size, start, w, h = entry.unpack_from(payload, off)
        name = name.split(b"\0", 1)[0].decode()
        start += table
        if payload[start:start + 2] != b"ZZ":
            raise ValueError(f"poškodená položka {name}")
        files[name] = (payload[start + 2:start + 2 + size], w, h)
    return files


def pack_assets(files: dict[str, tuple[bytes, int, int]]) -> bytes:
    entry = struct.Struct(f"<{NAME_LEN}sIIHH")
    table, payload = bytearray(), bytearray()
    for name, (data, w, h) in files.items():
        enc = name.encode()
        if len(enc) > NAME_LEN:
            raise ValueError(f"príliš dlhý názov {name}")
        table += entry.pack(enc, len(data), len(payload), w, h)
        payload += b"ZZ" + data
    body = bytes(table + payload)
    return struct.pack("<III", len(files), _checksum(body), len(body)) + body


# ----------------------------------------------------------------- formát srmodels.bin (ESP-SR)
def read_srmodels(data: bytes) -> dict[str, dict[str, bytes]]:
    (n,) = struct.unpack_from("<I", data)
    pos, models = 4, {}
    for _ in range(n):
        name = data[pos:pos + 32].split(b"\0", 1)[0].decode()
        (nf,) = struct.unpack_from("<I", data, pos + 32)
        pos += 36
        files = {}
        for _ in range(nf):
            fname = data[pos:pos + 32].split(b"\0", 1)[0].decode()
            start, ln = struct.unpack_from("<II", data, pos + 32)
            files[fname] = data[start:start + ln]
            pos += 40
        models[name] = files
    return models


def pack_srmodels(models: dict[str, dict[str, bytes]]) -> bytes:
    nfiles = sum(len(f) for f in models.values())
    header_len = 4 + len(models) * 36 + nfiles * 40
    head, data = bytearray(struct.pack("<I", len(models))), bytearray()
    for name, files in models.items():
        head += name.encode().ljust(32, b"\0") + struct.pack("<I", len(files))
        for fname, content in files.items():
            head += fname.encode().ljust(32, b"\0") + struct.pack("<II", header_len + len(data), len(content))
            data += content
    assert len(head) == header_len
    return bytes(head + data)


# ----------------------------------------------------------------- vstup
def _partition(merged: bytes, label: str = "assets") -> tuple[int, int] | None:
    for i in range(0x8000, 0x8000 + 0xC00, 32):
        e = merged[i:i + 32]
        if e[:2] != b"\xaa\x50":
            break
        _t, _st, off, size = struct.unpack("<BBII", e[2:12])
        if e[12:28].rstrip(b"\0").decode(errors="replace") == label:
            return off, size
    return None


def load_base(path: Path) -> tuple[bytes, int, int | None]:
    """(obsah oddielu assets, veľkosť oddielu, adresa oddielu) zo zipu, merged-binary.bin alebo assets.bin."""
    raw = path.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = [n for n in z.namelist() if n.endswith(".bin")]
            if not names:
                raise ValueError("zip neobsahuje .bin")
            raw = z.read("merged-binary.bin" if "merged-binary.bin" in names else names[0])
    part = _partition(raw) if len(raw) > 0x9000 else None
    if part:
        off, size = part
        return raw[off:off + size], size, off
    return raw, DEFAULT_PARTITION, None


def build(base: bytes, model_dir: Path, wake: list[str], decoys: list[str], display: str,
          threshold: float, duration_ms: int = 3000) -> bytes:
    files = read_assets(base)
    index = json.loads(files["index.json"][0])
    models: dict[str, dict[str, bytes]] = {}
    old = index.get("srmodels")
    if old and old in files:
        # ponecháme iné modely (napr. VAD), WakeNet a staré MultiNet vyhodíme
        models = {k: v for k, v in read_srmodels(files.pop(old)[0]).items()
                  if not k.startswith(("wn", "mn"))}
    if not (model_dir / "mn7_data").is_file():
        raise ValueError(f"{model_dir} nie je priečinok modelu MultiNet (chýba mn7_data)")
    models[model_dir.name] = {p.name: p.read_bytes() for p in sorted(model_dir.iterdir()) if p.is_file()}
    files["srmodels.bin"] = (pack_srmodels(models), 0, 0)
    index["srmodels"] = "srmodels.bin"
    lang = "en" if model_dir.name.endswith("_en") else "cn"
    index["multinet_model"] = {
        "language": lang,
        "duration": duration_ms,
        "threshold": threshold,
        "commands": ([{"command": c, "text": display, "action": "wake"} for c in wake]
                     + [{"command": c, "text": c, "action": "none"} for c in decoys]),
    }
    files["index.json"] = (json.dumps(index, ensure_ascii=False).encode(), 0, 0)
    return pack_assets(files)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, required=True, help="zip z Releases, merged-binary.bin alebo assets.bin")
    ap.add_argument("--esp-sr", type=Path, required=True, help="klon espressif/esp-sr")
    ap.add_argument("--model", default="mn7_en")
    ap.add_argument("--wake", action="append", help=f"fráza na prebudenie (predvolené {WAKE})")
    ap.add_argument("--decoy", action="append", help=f"návnada bez prebudenia (predvolené {DECOY})")
    ap.add_argument("--no-decoys", action="store_true")
    ap.add_argument("--display", default="Ahoj Mimi", help="text, ktorý firmvér pošle serveru")
    ap.add_argument("--threshold", type=float, default=0.2, help="0–1, nižšie = citlivejšie (firmvér: 0.2)")
    ap.add_argument("--original", action="store_true",
                    help="iba vyber pôvodný balík (na návrat k pôvodnému prebúdzaciemu slovu)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    base, part_size, part_off = load_base(a.base)
    where = f" – esptool: write_flash 0x{part_off:x} {a.out.name}" if part_off is not None else ""
    if a.original:
        files = read_assets(base)  # overí kontrolný súčet
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_bytes(pack_assets(files))
        print(f"{a.out}: pôvodný balík{where}")
        return 0
    out = build(base, a.esp_sr / "model" / "multinet_model" / a.model, a.wake or WAKE,
                [] if a.no_decoys else (a.decoy or DECOY), a.display, a.threshold)
    if len(out) > part_size:
        print(f"CHYBA: balík má {len(out)} B, oddiel assets iba {part_size} B", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(out)
    idx = json.loads(read_assets(out)["index.json"][0])
    print(f"{a.out}: {len(out) / 1e6:.2f} MB (oddiel {part_size / 1e6:.2f} MB){where}")
    print(json.dumps(idx["multinet_model"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
