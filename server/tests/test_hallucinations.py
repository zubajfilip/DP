from robo_server.pipeline.hallucinations import clean_transcript, deloop, load_phrases


def test_deloop_collapses_repetitions():
    assert deloop("a potom a potom a potom a potom išiel domov") == "a potom a potom išiel domov"
    assert deloop("ahoj ahoj ahoj ahoj") == "ahoj ahoj"
    assert deloop("Prečo je obloha modrá?") == "Prečo je obloha modrá?"


def test_known_phrase_alone_is_dropped_but_real_question_kept():
    phrases = load_phrases()
    assert "thanks for watching" in phrases
    assert clean_transcript("Thanks for watching!", phrases) == ""
    assert clean_transcript(" Thank you. ", phrases) == ""
    q = "Prečo majú zebry pásiky?"
    assert clean_transcript(q, phrases) == q


def test_custom_list(tmp_path):
    f = tmp_path / "boh.txt"
    f.write_text("# komentár\nTitulky vytvoril\n", encoding="utf-8")
    phrases = load_phrases(str(f))
    assert clean_transcript("titulky vytvoril", phrases) == ""
