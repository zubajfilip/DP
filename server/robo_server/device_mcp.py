"""Minimálny MCP klient pre nástroje, ktoré firmvér XiaoZhi vystavuje (zariadenie = MCP server).

Používame legacy tok ``2024-11-05`` (initialize -> tools/list -> tools/call), ktorý firmvér
podporuje naďalej popri novšej verzii (docs/mcp-protocol.md vo firmvéri, sekcia 9).
Správy idú ako ``{"type":"mcp","payload":<JSON-RPC>}`` po tom istom WebSockete.

Nástroje voláme iba deterministicky z pevných pravidiel (napr. hlasitosť), nie voľne
z jazykového modelu – dieťa tak nemôže rečou spustiť nič iné, než čo povolíme.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger(__name__)

PROTOCOL_VERSION = "2024-11-05"


class McpError(RuntimeError):
    pass


class DeviceMCP:
    def __init__(self, send_json: Callable[[dict[str, Any]], Awaitable[None]], session_id: str,
                 timeout_s: float = 3.0):
        self._send = send_json
        self._session_id = session_id
        self._timeout = timeout_s
        self._next_id = 1
        self._pending: dict[int, asyncio.Future] = {}
        self.tools: dict[str, dict] = {}
        self.ready = False

    async def request(self, method: str, params: dict | None = None) -> Any:
        rid = self._next_id
        self._next_id += 1
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            payload["params"] = params
        await self._send({"session_id": self._session_id, "type": "mcp", "payload": payload})
        try:
            return await asyncio.wait_for(fut, timeout=self._timeout)
        finally:
            self._pending.pop(rid, None)

    def handle(self, payload: Any) -> None:
        """Spracuje odpoveď zariadenia (``payload`` zo správy ``type: mcp``)."""
        if not isinstance(payload, dict):
            return
        rid = payload.get("id")
        fut = self._pending.get(rid) if isinstance(rid, int) else None
        if fut is None or fut.done():
            return  # notifikácia alebo odpoveď, na ktorú už nečakáme
        if "error" in payload:
            fut.set_exception(McpError(str(payload["error"])))
        else:
            fut.set_result(payload.get("result"))

    async def warmup(self) -> None:
        """initialize + všetky stránky tools/list; chyba nesmie zablokovať hlasovú konverzáciu."""
        try:
            await self.request("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "robo-server", "version": "0.1"},
            })
            cursor = None
            while True:
                res = await self.request("tools/list", {"cursor": cursor} if cursor else {})
                for t in (res or {}).get("tools", []):
                    self.tools[t["name"]] = t
                cursor = (res or {}).get("nextCursor")
                if not cursor:
                    break
            self.ready = True
            log.info("MCP nástroje zariadenia: %s", ", ".join(sorted(self.tools)))
        except Exception as e:
            log.warning("MCP warmup zlyhal (%s): %s", type(e).__name__, e)

    def has(self, name: str) -> bool:
        return name in self.tools

    async def call(self, name: str, arguments: dict | None = None) -> str:
        res = await self.request("tools/call", {"name": name, "arguments": arguments or {}})
        res = res or {}
        text = "".join(c.get("text", "") for c in res.get("content", []) if isinstance(c, dict))
        if res.get("isError"):
            raise McpError(text or "tool error")
        return text

    async def get_volume(self) -> int | None:
        if not self.has("self.get_device_status"):
            return None
        status = json.loads(await self.call("self.get_device_status"))
        vol = (status.get("audio_speaker") or {}).get("volume")
        return int(vol) if vol is not None else None

    async def set_volume(self, volume: int) -> None:
        await self.call("self.audio_speaker.set_volume", {"volume": int(volume)})
