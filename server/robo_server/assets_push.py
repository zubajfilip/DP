"""Jednorazové poslanie nového balíka dát (assets) do zariadenia cez MCP.

Firmvér XiaoZhi má MCP nástroj ``self.assets.set_download_url`` (user-only, t. j. skrytý pred
LLM, ale volateľný serverom). Uloží adresu do NVS a pri **ďalšom štarte** stiahne balík do
oddielu ``assets`` (``main/application.cc``, ``main/assets.cc`` v 78/xiaozhi-esp32). Ak balík
obsahuje model MultiNet, firmvér ho použije na vlastné prebúdzacie slovo bez prekompilovania
(``main/audio/engines/afe_audio_engine.cc``).

Server pošle adresu každému zariadeniu raz – zápis v ``assets_push_log`` bráni opakovaniu
(inak by sa zariadenie po každom spojení sťahovalo znova). Zariadenie potom treba reštartovať.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

log = logging.getLogger(__name__)

TOOL = "self.assets.set_download_url"


class AssetsPushLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict[str, str]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def already(self, device_id: str, name: str) -> bool:
        return self._load().get(device_id) == name

    def record(self, device_id: str, name: str) -> None:
        with self._lock:
            data = self._load()
            data[device_id] = name
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=1), encoding="utf-8")


async def push_assets(mcp, push_log: AssetsPushLog, device_id: str, name: str, url: str) -> bool:
    """Pošle URL balíka, ak ešte nebol poslaný. Vráti True, ak sa poslal teraz."""
    if not name or not device_id or push_log.already(device_id, name):
        return False
    try:
        await mcp.call(TOOL, {"url": url})
    except Exception as e:  # noqa: BLE001 – starší firmvér nástroj nemá; rozhovor nesmie spadnúť
        log.warning("assets: %s zlyhalo (%s): %s", TOOL, type(e).__name__, e)
        return False
    push_log.record(device_id, name)
    log.warning("assets: zariadenie %s stiahne %s pri ďalšom štarte – REŠTARTUJ ho "
                "(vypni a zapni). Na displeji uvidíš priebeh sťahovania.", device_id, url)
    return True
