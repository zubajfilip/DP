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
