from types import SimpleNamespace

from robo_server.config import Settings
from robo_server.pipeline.asr import is_silent_segment, join_segments


def seg(text, nsp, lp, as_obj=False):
    d = {"text": text, "no_speech_prob": nsp, "avg_logprob": lp}
    return SimpleNamespace(**d) if as_obj else d


def test_silent_needs_both_conditions():
    assert is_silent_segment(seg("x", 0.9, -1.5), 0.6, -1.0)
    # vysoké no_speech, ale istý text -> ponechať (pravidlo openai/whisper)
    assert not is_silent_segment(seg("x", 0.9, -0.3), 0.6, -1.0)
    # neistý text, ale reč tam je (napr. mrmlajúce dieťa) -> ponechať
    assert not is_silent_segment(seg("x", 0.1, -2.0), 0.6, -1.0)


def test_join_drops_silent_segments_dict_and_object():
    s = Settings(_env_file=None)
    segs = [seg(" Prečo prší?", 0.05, -0.4), seg(" Ďakujem za pozornosť.", 0.95, -1.4, as_obj=True)]
    assert join_segments(segs, s) == ("Prečo prší?", 1)


def test_join_filter_off_keeps_all():
    s = Settings(_env_file=None, asr_segment_filter=False)
    segs = [seg("a", 0.95, -1.4), seg("b", 0.0, 0.0)]
    assert join_segments(segs, s) == ("a b", 0)


def test_missing_fields_are_kept():
    s = Settings(_env_file=None)
    assert join_segments([{"text": "ahoj"}], s) == ("ahoj", 0)
