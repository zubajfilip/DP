"""FastAPI aplikácia: OTA/konfiguračný endpoint + WebSocket pre zariadenie XiaoZhi."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from importlib.resources import files

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from . import __version__
from .assets_push import AssetsPushLog
from .config import Settings, get_settings
from .metrics import MetricsSink
from .memory import MemoryStore
from .pipeline.asr import build_asr
from .pipeline.guard import build_guard
from .pipeline.llm import build_llm
from .pipeline.tts import build_tts
from .session import Session
from .storage import ChildProfile, Storage

log = logging.getLogger("robo_server")

WS_PATH = "/xiaozhi/v1/"
OTA_PATH = "/xiaozhi/ota/"


class ProfileIn(BaseModel):
    name: str = Field("", max_length=40)
    age: int = Field(6, ge=3, le=12)
    interests: str = Field("", max_length=200)


def _tz_offset_min(tz: str = "Europe/Bratislava") -> int:
    """Posun v minútach východne od UTC (firmvér ho pripočíta k času); 60 v zime, 120 v lete."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    try:
        off = datetime.now(ZoneInfo(tz)).utcoffset()
    except Exception:  # bez systémovej databázy časových pásiem (napr. slim Docker obraz)
        return 60
    return int(off.total_seconds() // 60) if off else 0


def _uses_gemini(settings: Settings) -> bool:
    return (settings.asr_provider == "gemini" or settings.tts_provider == "gemini"
            or "generativelanguage.googleapis.com" in settings.llm_base_url
            or "generativelanguage.googleapis.com" in settings.asr_base_url)


def _warn_about_terms(settings: Settings) -> None:
    if _uses_gemini(settings):
        log.warning(
            "POZOR: podmienky Gemini API (ai.google.dev/gemini-api/terms) zakazujú použitie v službe "
            "určenej pre osoby mladšie ako 18 rokov alebo nimi pravdepodobne používanej. "
            "Gemini používaj iba na vývoj, keď so zariadením hovorí dospelý (docs/decisions.md D17).")


def create_app(settings: Settings | None = None, asr=None, llm=None, tts=None,
               storage: Storage | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Robo server", version=__version__)
    # poskytovatelia sa vytvárajú raz (lokálne modely sa načítavajú dlho)
    app.state.settings = settings
    app.state.asr = asr or build_asr(settings)
    app.state.llm = llm or build_llm(settings)
    app.state.tts = tts or build_tts(settings)
    app.state.guard = build_guard(settings, app.state.llm)
    app.state.memory = MemoryStore(settings.memory_ttl_s)
    _warn_about_terms(settings)
    app.state.metrics = MetricsSink(settings.metrics_path)
    app.state.storage = storage or Storage(settings.db_path)
    app.state.assets_push_log = AssetsPushLog(settings.assets_push_log)

    def require_admin(x_admin_token: str = Header(default="")) -> None:
        if not settings.admin_token or x_admin_token != settings.admin_token:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "rodičovské API je vypnuté alebo zlý token")

    @app.get("/rodic", response_class=HTMLResponse)
    async def parent_page() -> str:
        """Jednoduchá stránka pre rodiča nad rodičovským API (FR-07, FR-08)."""
        return files("robo_server").joinpath("static/rodic.html").read_text(encoding="utf-8")

    # ---------------------------------------------------------------- rodičovské API (FR-07, FR-08)
    @app.get("/api/devices/{device_id}/profile", dependencies=[Depends(require_admin)])
    async def get_profile(device_id: str) -> dict:
        p = app.state.storage.get_profile(device_id)
        if not p:
            raise HTTPException(404, "profil neexistuje")
        return p.to_dict()

    @app.put("/api/devices/{device_id}/profile", dependencies=[Depends(require_admin)])
    async def put_profile(device_id: str, body: ProfileIn) -> dict:
        p = ChildProfile(device_id=device_id, name=body.name, age=body.age, interests=body.interests)
        return app.state.storage.upsert_profile(p).to_dict()

    @app.get("/api/devices/{device_id}/topics", dependencies=[Depends(require_admin)])
    async def get_topics(device_id: str, days: int = 7) -> dict:
        since = time.time() - days * 86400
        return {"device_id": device_id, "days": days,
                "topics": app.state.storage.topic_summary(device_id, since)}

    @app.delete("/api/devices/{device_id}", dependencies=[Depends(require_admin)])
    async def delete_device(device_id: str) -> dict:
        app.state.storage.delete_device_data(device_id)
        app.state.memory.forget(device_id)
        return {"deleted": device_id}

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
            "server_time": {"timestamp": int(time.time() * 1000), "timezone_offset": _tz_offset_min()},
            "firmware": {"version": current, "url": ""},
        }

    @app.post(OTA_PATH + "activate")
    async def activate() -> dict:
        return {"status": "ok"}

    @app.get("/assets/{name}")
    async def assets_file(name: str) -> FileResponse:
        """Balík dát pre zariadenie (firmvér vyžaduje Content-Length, FileResponse ho posiela)."""
        base = Path(settings.assets_dir).resolve()
        path = (base / name).resolve()
        if path.parent != base or path.suffix != ".bin" or not path.is_file():
            raise HTTPException(404, "balík neexistuje")
        return FileResponse(path, media_type="application/octet-stream")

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
            storage=app.state.storage,
            guard=app.state.guard,
            memory_store=app.state.memory,
            assets_base_url=_http_base_from_ws(ws) + "/assets/",
            assets_push_log=app.state.assets_push_log,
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


def _http_base_from_ws(ws: WebSocket) -> str:
    """Adresa servera tak, ako ju zariadenie použilo (hlavička Host) – na nej nás určite nájde."""
    scheme = "https" if ws.url.scheme == "wss" else "http"
    return f"{scheme}://{ws.headers.get('host') or ws.url.netloc}"


def _ws_url_from_request(request: Request) -> str:
    scheme = "wss" if request.url.scheme == "https" else "ws"
    return f"{scheme}://{request.url.netloc}{WS_PATH}"


def lan_ip() -> str:
    """IP adresa notebooku v LAN (UDP „connect“ nič neodosiela, iba vyberie rozhranie)."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.168.255.255", 1))
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def ota_hint(s: Settings) -> str:
    host = s.host if s.host not in ("0.0.0.0", "::", "") else lan_ip()
    return (f"Do poľa OTA vo Wi-Fi portáli zariadenia zadaj: http://{host}:{s.port}{OTA_PATH}"
            + ("" if s.public_ws_url else f"  (zariadenie dostane ws://{host}:{s.port}{WS_PATH})"))


def run() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    s = get_settings()
    log.info(ota_hint(s))
    uvicorn.run(create_app(s), host=s.host, port=s.port)


if __name__ == "__main__":
    run()
