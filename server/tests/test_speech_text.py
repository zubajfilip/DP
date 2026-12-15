from robo_server.pipeline.speech_text import speakable


def test_stage_directions_and_emoji_are_not_read():
    assert speakable("*usmeje sa* To je super otázka! 😊") == "To je super otázka!"
    assert speakable("[smiech] Áno, slon je veľký 🐘🐘.") == "Áno, slon je veľký."
    assert speakable("👍🏽") == ""
    assert speakable("Rodina 👨‍👩‍👧 ide na výlet.") == "Rodina ide na výlet."


def test_emphasis_keeps_words():
    assert speakable("Slnko je **hviezda**, nie planéta.") == "Slnko je hviezda, nie planéta."
    assert speakable("Vonku je 20 °C.") == "Vonku je 20 °C."


def test_markdown_line_markers():
    assert speakable("## Prečo prší\n- Lebo oblaky") == "Prečo prší Lebo oblaky"
    assert speakable("1. Najprv sa umy.") == "Najprv sa umy."


def test_plain_text_unchanged():
    t = "Prečo je obloha modrá? Čo si myslíš ty, 5-ročný bádateľ?"
    assert speakable(t) == t
