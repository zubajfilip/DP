"""Konverzačná pamäť. Zatiaľ v pamäti procesu; návrh v DP počíta s Redis (pozri TODO.md)."""

from __future__ import annotations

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

    def __len__(self) -> int:
        return len(self._turns)
