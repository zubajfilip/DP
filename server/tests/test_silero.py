import os

import numpy as np
import pytest

from robo_server.audio.vad import SileroEndpointer

from .conftest import silence

MODEL = os.environ.get("SILERO_MODEL", os.path.join(os.path.dirname(__file__), "..", "models",
                                                    "silero_vad.onnx"))
pytestmark = pytest.mark.skipif(not os.path.exists(MODEL), reason="silero_vad.onnx nie je stiahnutý")


def test_silence_is_not_speech():
    vad = SileroEndpointer(MODEL, max_utterance_s=2.0)
    for _ in range(40):
        r = vad.feed(silence(60))
    assert not vad.started
    assert vad.last_prob < 0.5
    assert r.utterance_ended  # max. dĺžka


def test_white_noise_is_not_speech():
    rng = np.random.default_rng(0)
    vad = SileroEndpointer(MODEL)
    pcm = (rng.normal(0, 2000, 16000)).astype("<i2").tobytes()
    vad.feed(pcm)
    assert not vad.started
