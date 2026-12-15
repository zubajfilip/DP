"""Jazykový model (LLM) so streamovaním tokenov."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from ..config import Settings

Message = dict[str, str]


class LLM(Protocol):
    def stream(self, messages: list[Message]) -> AsyncIterator[str]: ...


class OpenAIChatLLM:
    def __init__(self, settings: Settings):
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(
            api_key=settings.llm_api_key or settings.openai_api_key or None,
            base_url=settings.llm_base_url or None,
            max_retries=settings.api_max_retries,
        )
        self._model = settings.llm_model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens
        self._extra = {"reasoning_effort": settings.llm_reasoning_effort} if settings.llm_reasoning_effort else {}

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        resp = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            stream=True,
            **self._extra,
        )
        async for chunk in resp:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


class FakeLLM:
    def __init__(self, reply: str = "To je super otázka! Čo si myslíš ty? Možno to súvisí so slnkom."):
        self.reply = reply
        self.last_messages: list[Message] = []
        self.calls: list[list[Message]] = []

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        self.last_messages = messages
        self.calls.append(messages)
        for word in self.reply.split(" "):
            yield word + " "


def build_llm(settings: Settings) -> LLM:
    if settings.llm_provider == "fake":
        return FakeLLM()
    return OpenAIChatLLM(settings)
