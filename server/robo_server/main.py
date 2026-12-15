"""FastAPI aplikácia: OTA/konfiguračný endpoint + WebSocket pre zariadenie XiaoZhi."""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, status

from . import __version__
from .config import Settings, get_settings
from .metrics import MetricsSink
from .pipeline.asr import build_asr
from .pipeline.llm import build_llm
from .pipeline.tts import build_tts
from .session import Session

log = logging.getLogger("robo_server")

WS_PATH = "/xiaozhi/v1/"
OTA_PATH = "/xiaozhi/ota/"


def create_app(settings: Settings | None = None, asr=None, llm=None, tts=None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Robo server", version=__version__)
    # poskytovatelia sa vytvárajú raz (lokálne modely sa načítavajú dlho)
    app.state.settings = settings
    app.state.asr = asr or build_asr(settings)
    app.state.llm = llm or build_llm(settings)
    app.state.tts = tts or build_tts(settings)
    app.state.metrics = MetricsSink(settings.metrics_path)

    @app.get("/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "asr": settings.asr_provider,
            "llm": settings.llm_provider,
            "tts": settings.tts_provider,
        }

    @app.post(OTA_PATH)
    async def ota(request: Request) -> dict:
        """Konfiguračný endpoint, ktorý firmvér XiaoZhi volá po štarte.

        Vrátime adresu WebSocketu a token. Sekciu ``firmware`` vraciame
        s aktuálnou verziou zariadenia, takže sa nespustí aktualizácia
        (vlastné OTA je TODO, NFR-08). Sekciu ``activation`` nevraciame –
        zariadenie tak nečaká na väzbu cez aktivačný kód.
        """
        try:
            body = await request.json()
        except Exception:
            body = {}
        current = (body.get("application") or {}).get("version", "0.0.0")
        ws_url = settings.public_ws_url or _ws_url_from_request(request)
        log.info("OTA dotaz od %s (%s), firmvér %s",
                 request.headers.get("device-id"), request.headers.get("user-agent"), current)
        return {
            "websocket": {"url": ws_url, "token": settings.device_token},
            "server_time": {"timestamp": int(time.time() * 1000), "timezone_offset": 60},
            "firmware": {"version": current, "url": ""},
        }

    @app.post(OTA_PATH + "activate")
    async def activate() -> dict:
        return {"status": "ok"}

    @app.websocket(WS_PATH)
    async def device_ws(ws: WebSocket) -> None:
        if settings.device_token:
            auth = ws.headers.get("authorization", "")
            if auth.removeprefix("Bearer ").strip() != settings.device_token:
                await ws.close(code=status.WS_1008_POLICY_VIOLATION)
                return
        await ws.accept()
        session = Session(
            settings,
            app.state.asr,
            app.state.llm,
            app.state.tts,
            send_json=ws.send_json,
            send_bytes=ws.send_bytes,
            device_id=ws.headers.get("device-id", ""),
            metrics=app.state.metrics,
        )
        log.info("zariadenie pripojené: %s", session.device_id)
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    await session.on_binary(msg["bytes"])
                elif msg.get("text") is not None:
                    await session.on_text(msg["text"])
        except WebSocketDisconnect:
            pass
        finally:
            await session.close()
            log.info("zariadenie odpojené: %s", session.device_id)

    return app


def _ws_url_from_request(request: Request) -> str:
    scheme = "wss" if request.url.scheme == "https" else "ws"
    return f"{scheme}://{request.url.netloc}{WS_PATH}"


def run() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    s = get_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port)


if __name__ == "__main__":
    run()
