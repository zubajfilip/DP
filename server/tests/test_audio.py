from robo_server.audio.codec import (OpusDecoder, OpusEncoder, pcm_to_wav, resample, rms,
                                     wav_to_pcm)
from robo_server.audio.vad import EnergyEndpointer

from .conftest import silence, tone


def test_opus_roundtrip_length():
    enc = OpusEncoder(16000, 1, 60)
    dec = OpusDecoder(16000, 1, 60)
    pcm = tone(600)
    frames = enc.feed(pcm) + enc.flush()
    assert len(frames) == 10
    out = b"".join(dec.decode(f) for f in frames)
    assert len(out) == len(pcm)
    assert rms(out) > 1000  # tón prežil kódovanie


def test_encoder_flush_pads_partial_frame():
    enc = OpusEncoder(24000, 1, 60)
    assert enc.feed(b"\x00\x00" * 100) == []
    assert len(enc.flush()) == 1


def test_wav_roundtrip():
    pcm = tone(100)
    data, rate = wav_to_pcm(pcm_to_wav(pcm, 16000))
    assert data == pcm and rate == 16000


def test_resample_length():
    pcm = tone(1000, rate=22050)
    out = resample(pcm, 22050, 24000)
    assert abs(len(out) // 2 - 24000) <= 1


def test_vad_detects_end_after_silence():
    vad = EnergyEndpointer(silence_ms=600, min_speech_ms=200)
    for _ in range(10):  # 600 ms reči
        assert not vad.feed(tone(60)).utterance_ended
    ended = False
    for _ in range(12):
        ended = vad.feed(silence(60)).utterance_ended or ended
    assert ended


def test_vad_silence_only_hits_max_length():
    vad = EnergyEndpointer(max_utterance_s=1.0)
    results = [vad.feed(silence(60)).utterance_ended for _ in range(20)]
    assert not vad.started
    assert any(results)


def test_asr_prompt_substitutes_name(settings):
    from robo_server.pipeline.asr import asr_prompt

    s = settings.model_copy(update={"assistant_name": "Mimi"})
    assert "Mimi" in asr_prompt(s)
    assert asr_prompt(s.model_copy(update={"asr_prompt": ""})) is None
