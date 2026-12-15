"""Poslanie balíka dát s vlastným prebúdzacím slovom (docs/wake-word.md, fáza 1)."""

from fastapi.testclient import TestClient

from robo_server.assets_push import TOOL, AssetsPushLog, push_assets
from robo_server.device_mcp import McpError
from robo_server.main import create_app
from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.tts import FakeTTS


class FakeMCP:
    def __init__(self, fail: bool = False):
        self.calls, self.fail = [], fail

    async def call(self, name, arguments=None):
        self.calls.append((name, arguments))
        if self.fail:
            raise McpError("Unknown tool")
        return "true"


async def test_push_once_per_device(tmp_path):
    log = AssetsPushLog(tmp_path / "pushed.json")
    mcp = FakeMCP()
    url = "http://192.168.1.5:8000/assets/mimi.bin"
    assert await push_assets(mcp, log, "aa:bb", "mimi.bin", url)
    assert mcp.calls == [(TOOL, {"url": url})]
    # druhé spojenie toho istého zariadenia už nič neposiela (inak by sa sťahovalo stále dokola)
    assert not await push_assets(mcp, log, "aa:bb", "mimi.bin", url)
    assert len(mcp.calls) == 1
    # nový balík alebo iné zariadenie áno
    assert await push_assets(mcp, log, "aa:bb", "mimi2.bin", url)
    assert await push_assets(mcp, log, "cc:dd", "mimi.bin", url)


async def test_push_failure_is_not_recorded(tmp_path):
    log = AssetsPushLog(tmp_path / "pushed.json")
    assert not await push_assets(FakeMCP(fail=True), log, "aa:bb", "mimi.bin", "http://x/assets/mimi.bin")
    assert not log.already("aa:bb", "mimi.bin")


def test_assets_endpoint(settings, tmp_path):
    d = tmp_path / "assets"
    d.mkdir()
    (d / "mimi.bin").write_bytes(b"\x01" * 100)
    (tmp_path / "secret.bin").write_bytes(b"x")
    settings.assets_dir = str(d)
    settings.assets_push_log = str(tmp_path / "pushed.json")
    client = TestClient(create_app(settings, asr=FakeASR(), llm=FakeLLM(), tts=FakeTTS()))
    r = client.get("/assets/mimi.bin")
    assert r.status_code == 200 and r.headers["content-length"] == "100"
    assert client.get("/assets/nie.bin").status_code == 404
    assert client.get("/assets/..%2Fsecret.bin").status_code == 404


async def test_session_pushes_after_mcp_warmup(settings, tmp_path):
    import asyncio
    import json

    from robo_server.session import Session

    from .test_device_mcp import HELLO, FakeDevice

    class Dev(FakeDevice):
        def __init__(self):
            super().__init__()
            self.urls = []

        async def send_json(self, m):
            p = m.get("payload") or {}
            if m.get("type") == "mcp" and p.get("method") == "tools/call" \
                    and p["params"]["name"] == TOOL:
                self.urls.append(p["params"]["arguments"]["url"])
                reply = {"session_id": m["session_id"], "type": "mcp", "payload": {
                    "jsonrpc": "2.0", "id": p["id"],
                    "result": {"content": [{"type": "text", "text": "true"}], "isError": False}}}
                asyncio.get_running_loop().call_soon(
                    lambda: asyncio.ensure_future(self.session.on_text(json.dumps(reply))))
                return
            await super().send_json(m)

    settings.assets_push = "assets_mimi.bin"
    dev = Dev()
    s = Session(settings, FakeASR("x"), FakeLLM("y"), FakeTTS(), dev.send_json, dev.send_bytes,
                device_id="aa:bb", pace_audio=False, assets_base_url="http://10.0.0.2:8000/assets/",
                assets_push_log=AssetsPushLog(tmp_path / "pushed.json"))
    dev.session = s
    await s.on_text(json.dumps(HELLO))
    for _ in range(200):
        if dev.urls:
            break
        await asyncio.sleep(0.01)
    assert dev.urls == ["http://10.0.0.2:8000/assets/assets_mimi.bin"]
    await s.close()
