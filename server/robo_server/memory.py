"""Konverzačná pamäť.

Firmvér XiaoZhi po skončení rozhovoru zatvorí WebSocket a pri ďalšom prebudení otvorí nový,
takže pamäť viazaná iba na spojenie by sa strácala medzi prebudeniami („A prečo?“ by
nedávalo zmysel). :class:`MemoryStore` preto drží pamäť podľa ``Device-Id`` v RAM
s krátkou expiráciou (predvolene 5 min) – nič sa nezapisuje na disk (NFR-03).
Návrh v DP počítal s Redis; ten bude potrebný až pri viacerých inštanciách servera.
"""

from __future__ import annotations

import time
from collections import deque

from .pipeline.llm import Message


class ConversationMemory:
    def __init__(self, system_prompt: str, max_turns: int = 8):
        self.system_prompt = system_prompt
        self._turns: deque[tuple[str, str]] = deque(maxlen=max_turns)

    def messages_for(self, user_text: str) -> list[Message]:
        msgs: list[Message] = [{"role": "system", "content": self.system_prompt}]
        for user, assistant in self._turns:
            msgs.append({"role": "user", "content": user})
            msgs.append({"role": "assistant", "content": assistant})
        msgs.append({"role": "user", "content": user_text})
        return msgs

    def add_turn(self, user_text: str, assistant_text: str) -> None:
        self._turns.append((user_text, assistant_text))

    def clear(self) -> None:
        self._turns.clear()

    def __len__(self) -> int:
        return len(self._turns)


class MemoryStore:
    """Pamäť podľa zariadenia s expiráciou od poslednej otočky (iba v RAM)."""

    def __init__(self, ttl_s: float, clock=time.monotonic):
        self.ttl_s = ttl_s
        self._clock = clock
        self._items: dict[str, tuple[ConversationMemory, float]] = {}

    def get(self, device_id: str, system_prompt: str, max_turns: int) -> ConversationMemory:
        self._expire()
        if not device_id or self.ttl_s <= 0:
            return ConversationMemory(system_prompt, max_turns)
        item = self._items.get(device_id)
        if item is None:
            mem = ConversationMemory(system_prompt, max_turns)
        else:
            mem = item[0]
            mem.system_prompt = system_prompt  # profil sa medzitým mohol zmeniť
        self._items[device_id] = (mem, self._clock())
        return mem

    def touch(self, device_id: str) -> None:
        if device_id in self._items:
            self._items[device_id] = (self._items[device_id][0], self._clock())

    def forget(self, device_id: str) -> None:
        self._items.pop(device_id, None)

    def _expire(self) -> None:
        now = self._clock()
        for k in [k for k, (_, t) in self._items.items() if now - t > self.ttl_s]:
            del self._items[k]

    def __len__(self) -> int:
        self._expire()
        return len(self._items)
