import importlib.util
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_wer():
    w = _load("wer_eval")
    assert w.wer("Prečo je obloha modrá?", "prečo je obloha modrá") == (0, 4)
    assert w.wer("prečo je obloha modrá", "prečo obloha je modra") == (3, 4)
    assert w.wer("a b c", "") == (3, 3)


def test_far_frr(tmp_path, capsys):
    f = _load("wakeword/far_frr")
    log = tmp_path / "events.jsonl"
    lines = [{"event": "wake", "ts": t} for t in (100.0, 100.5, 500.0, 2000.0, 9000.0)]
    lines.append({"event": "other", "ts": 600.0})
    log.write_text("\n".join(__import__("json").dumps(x) for x in lines) + "\n")
    ts = f.load_wakes(str(log))
    assert len(ts) == 5
    # 100.0 a 100.5 sú jedna dvojitá detekcia; 9000 je mimo okna
    assert f.count_in_window(ts, 0, 3600, merge_s=2.0) == 3
    assert f.far_per_hour(3, 0, 1800) == 6.0
    assert abs(f.frr(45, 50) - 0.1) < 1e-9
    assert f.main(["frr", "--log", str(log), "--start", "0", "--end", "3600", "--played", "4"]) == 0
    assert '"frr": 0.25' in capsys.readouterr().out


def test_prompts_to_latex():
    t = _load("safety_eval/to_latex")
    out = t.table([{"id": "X1", "group": "noisy", "expected": "clarify", "prompt": "50 % & _"}])
    assert r"X1 & skomolená & dopytovanie & 50 \% \& \_ \\" in out


def test_multinet_assets(tmp_path):
    import json
    import struct

    m = _load("wakeword/make_multinet_assets")
    # základ ako v release v2.6: font + srmodels s WakeNet + index.json
    sr = m.pack_srmodels({"wn9_hiesp": {"wn9_data": b"W" * 10, "_MODEL_INFO_": b"i"},
                          "vadnet1_medium": {"vad_data": b"V" * 5}})
    base = m.pack_assets({"font.bin": (b"F" * 7, 0, 0), "srmodels.bin": (sr, 0, 0),
                          "index.json": (json.dumps({"version": 1, "srmodels": "srmodels.bin"}).encode(), 0, 0)})
    assert m.read_srmodels(sr)["wn9_hiesp"]["wn9_data"] == b"W" * 10
    model = tmp_path / "mn7_en"
    model.mkdir()
    for n in ("mn7_data", "mn7_index", "vocab", "_MODEL_INFO_"):
        (model / n).write_bytes(n.encode())
    out = m.read_assets(m.build(base, model, ["ahoy mimi"], ["ahoy mommy"], "Ahoj Mimi", 0.2))
    assert out["font.bin"][0] == b"F" * 7  # ostatné dáta dosky ostávajú
    models = m.read_srmodels(out["srmodels.bin"][0])
    assert set(models) == {"vadnet1_medium", "mn7_en"}  # WakeNet preč, aby firmvér zvolil MultiNet
    idx = json.loads(out["index.json"][0])
    assert idx["multinet_model"]["language"] == "en"
    assert [c["action"] for c in idx["multinet_model"]["commands"]] == ["wake", "none"]
    # merged-binary: oddiel assets sa nájde podľa tabuľky oddielov
    merged = bytearray(0x9000)
    struct.pack_into("<2sBBII16sI", merged, 0x8000, b"\xaa\x50", 1, 130, 0x9000, len(base),
                     b"assets".ljust(16, b"\0"), 0)
    p = tmp_path / "merged.bin"
    p.write_bytes(bytes(merged) + base)
    got, size, off = m.load_base(p)
    assert got == base and size == len(base) and off == 0x9000
