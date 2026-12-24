import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pytest

from robo_server.audio.codec import pcm_to_wav

TOOL = Path(__file__).resolve().parents[2] / "tools" / "wer_eval.py"
spec = importlib.util.spec_from_file_location("wer_eval_noise", TOOL)
wer_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wer_eval)

RATE = 16000


def _pcm(x):
    return np.round(x).astype("<i2").tobytes()


def _speech(amplitude=3000, silence_s=0.0):
    tone = amplitude * np.sin(2 * np.pi * 300 * np.arange(RATE) / RATE)
    pad = np.zeros(int(silence_s * RATE))
    return np.concatenate([pad, tone, pad])


def _noise(seconds=10):
    return np.random.default_rng(1).normal(0, 500, seconds * RATE)


@pytest.mark.parametrize("snr", [20, 10, 5])
@pytest.mark.parametrize("silence_s", [0.0, 1.0])
def test_mix_has_requested_snr(snr, silence_s):
    speech = _speech(silence_s=silence_s)
    out = np.frombuffer(wer_eval.mix_noise(_pcm(speech), _pcm(_noise()), RATE, snr, "0:a.wav"), "<i2")
    added = out - np.round(speech)
    ratio = (3000**2 / 2) / (added**2).mean()
    assert 10 * math.log10(ratio) == pytest.approx(snr, abs=0.1)


def test_mix_is_repeatable_and_depends_on_seed():
    args = (_pcm(_speech()), _pcm(_noise()), RATE, 10)
    assert wer_eval.mix_noise(*args, "0:a.wav") == wer_eval.mix_noise(*args, "0:a.wav")
    assert wer_eval.mix_noise(*args, "0:a.wav") != wer_eval.mix_noise(*args, "1:a.wav")


def test_loud_mix_is_scaled_not_clipped():
    speech = _speech(amplitude=32000)
    out = np.frombuffer(wer_eval.mix_noise(_pcm(speech), _pcm(_noise()), RATE, 0, "0:a.wav"), "<i2")
    peak = np.abs(out.astype(int)).max()
    assert peak <= 32767
    assert (np.abs(out.astype(int)) == peak).sum() < 5


def test_mix_rejects_short_or_silent_noise():
    with pytest.raises(ValueError):
        wer_eval.mix_noise(_pcm(_speech()), _pcm(_noise()[:100]), RATE, 10, "x")
    with pytest.raises(ValueError):
        wer_eval.mix_noise(_pcm(_speech()), _pcm(np.zeros(2 * RATE)), RATE, 10, "x")


async def test_cli_with_noise(tmp_path, monkeypatch, capsys):
    (tmp_path / "q.wav").write_bytes(pcm_to_wav(_pcm(_speech()), RATE))
    (tmp_path / "q.txt").write_text("ahoj", encoding="utf-8")
    noise = tmp_path / "hluk" / "n.wav"
    noise.parent.mkdir()
    # iná vzorkovacia frekvencia ako reč
    noise.write_bytes(pcm_to_wav(_pcm(_noise()), 8000))
    heard = []

    class FakeASR:
        async def transcribe(self, pcm, rate):
            heard.append(pcm)
            return "ahoj"

    monkeypatch.setattr(wer_eval, "build_asr", lambda s: FakeASR())
    monkeypatch.setattr(sys, "argv", ["wer_eval", str(tmp_path), "--noise", str(noise), "--snr", "10"])
    await wer_eval.main()
    assert len(heard[0]) == 2 * RATE and heard[0] != _pcm(_speech())
    assert "SNR=10 dB" in capsys.readouterr().out
