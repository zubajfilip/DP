import math

import numpy as np
import pytest

from robo_server.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(
        asr_provider="fake",
        llm_provider="fake",
        tts_provider="fake",
        metrics_path=str(tmp_path / "turns.jsonl"),
        db_path=str(tmp_path / "robo.db"),
        _env_file=None,
    )


def tone(ms: int, rate: int = 16000, amp: int = 8000, freq: float = 300.0) -> bytes:
    n = rate * ms // 1000
    t = np.arange(n) / rate
    return (amp * np.sin(2 * math.pi * freq * t)).astype("<i2").tobytes()


def silence(ms: int, rate: int = 16000) -> bytes:
    return b"\x00\x00" * (rate * ms // 1000)
