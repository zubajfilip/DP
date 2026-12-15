from robo_server.pipeline.sentences import sentences


async def _gen(text, step=3):
    for i in range(0, len(text), step):
        yield text[i:i + step]


async def collect(text, **kw):
    return [s async for s in sentences(_gen(text), **kw)]


async def test_splits_on_sentence_end():
    out = await collect("Ahoj, ja som Robo. Čo by si chcel vedieť? Spýtaj sa ma!")
    assert out == ["Ahoj, ja som Robo.", "Čo by si chcel vedieť?", "Spýtaj sa ma!"]


async def test_does_not_split_on_abbreviation():
    out = await collect("Máme veľa zvierat, napr. psa a mačku. To je fajn.")
    assert out[0] == "Máme veľa zvierat, napr. psa a mačku."


async def test_does_not_split_ordinal_number():
    out = await collect("Dnes je 15. decembra a sneží. Super!")
    assert out[0] == "Dnes je 15. decembra a sneží."


async def test_short_fragments_are_merged():
    out = await collect("Áno. Presne tak, to je pravda.")
    assert out == ["Áno. Presne tak, to je pravda."]
