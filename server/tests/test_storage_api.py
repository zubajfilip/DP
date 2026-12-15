import json
import time

from fastapi.testclient import TestClient

from robo_server.main import create_app
from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.language import looks_czech
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.topics import classify_topic
from robo_server.pipeline.tts import FakeTTS
from robo_server.storage import ChildProfile, Storage

from .test_session import HELLO, _frames, _receive_until_tts_stop
from .conftest import tone

DEV = "02:00:00:00:00:01"


def test_storage_profile_and_topics():
    st = Storage(":memory:")
    assert st.get_profile(DEV) is None
    st.upsert_profile(ChildProfile(DEV, "Janka", 7, "kone"))
    assert st.get_profile(DEV).age == 7
    st.log_topic(DEV, "vesmír a veda")
    st.log_topic(DEV, "nezmysel")  # neznáma kategória -> "iné"
    st.log_topic(DEV, "vesmír a veda", ts=time.time() - 30 * 86400)
    assert st.topic_summary(DEV, since_ts=time.time() - 86400) == {"vesmír a veda": 1, "iné": 1}
    st.delete_device_data(DEV)
    assert st.get_profile(DEV) is None and st.topic_summary(DEV) == {}


async def test_classify_topic_maps_to_category():
    assert await classify_topic(FakeLLM("Vesmír a veda."), "Prečo svieti slnko?") == "vesmír a veda"
    assert await classify_topic(FakeLLM("neviem"), "hm") == "iné"


def test_looks_czech():
    assert looks_czech("Ahoj, já jsem robot a můžeš se mě zeptat.")
    assert not looks_czech("Ahoj, ja som robot a môžeš sa ma opýtať.")


def test_admin_api_disabled_without_token(settings):
    client = TestClient(create_app(settings, asr=FakeASR(), llm=FakeLLM(), tts=FakeTTS()))
    assert client.get(f"/api/devices/{DEV}/profile").status_code == 403


def test_profile_personalizes_prompt_and_topics_logged(settings):
    settings.admin_token = "t"
    llm = FakeLLM("Vesmír a veda.")
    st = Storage(":memory:")
    app = create_app(settings, asr=FakeASR("Prečo svieti slnko?"), llm=llm,
                     tts=FakeTTS(24000, ms_per_char=5), storage=st)
    client = TestClient(app)
    h = {"X-Admin-Token": "t"}
    r = client.put(f"/api/devices/{DEV}/profile", json={"name": "Janka", "age": 8,
                                                         "interests": "kone"}, headers=h)
    assert r.status_code == 200
    assert client.put(f"/api/devices/{DEV}/profile", json={"age": 40}, headers=h).status_code == 422

    with client.websocket_connect("/xiaozhi/v1/", headers={"Device-Id": DEV}) as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                 "mode": "manual"}))
        for f in _frames(tone(600)):
            ws.send_bytes(f)
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
        _receive_until_tts_stop(ws)
        time.sleep(0.2)  # klasifikácia témy beží na pozadí
    assert "Vek dieťaťa: 8" in llm.calls[0][0]["content"]
    assert "kone" in llm.calls[0][0]["content"]
    topics = client.get(f"/api/devices/{DEV}/topics", headers=h).json()["topics"]
    assert topics == {"vesmír a veda": 1}


def test_greeting_then_listen(settings):
    settings.greeting_on_wake = "Ahoj, počúvam."
    app = create_app(settings, asr=FakeASR("Ahoj"), llm=FakeLLM("Ahoj, ako sa máš?"),
                     tts=FakeTTS(24000, ms_per_char=5))
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "detect",
                                 "text": "Hi ESP"}))
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                 "mode": "manual"}))
        msgs, audio = _receive_until_tts_stop(ws)
        assert any(m.get("text") == "Ahoj, počúvam." for m in msgs) and audio > 0
        # po pozdrave server počúva
        for f in _frames(tone(600)):
            ws.send_bytes(f)
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
        msgs, _ = _receive_until_tts_stop(ws)
        assert any(m["type"] == "stt" for m in msgs)


def test_parent_page_served(settings):
    client = TestClient(create_app(settings, asr=FakeASR(), llm=FakeLLM(), tts=FakeTTS()))
    r = client.get("/rodic")
    assert r.status_code == 200 and "Robo – rodičovské nastavenia" in r.text
