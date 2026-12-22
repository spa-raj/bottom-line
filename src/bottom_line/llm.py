"""A small LLM interface, so the provider can be swapped without touching the call logic.

Messages, tools and content blocks use the Anthropic Messages format throughout.
An adapter's ``stream`` yields text deltas as ``str``, then one final ``Turn``.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class Turn:
    """One complete assistant turn: text blocks and tool calls, in order."""

    content: list[dict[str, Any]]

    @property
    def text(self) -> str:
        return "".join(b["text"] for b in self.content if b["type"] == "text")

    @property
    def tool_calls(self) -> list[ToolCall]:
        return [ToolCall(b["id"], b["name"], b["input"]) for b in self.content if b["type"] == "tool_use"]


class LLM(Protocol):
    def stream(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> AsyncIterator[str | Turn]: ...


class AnthropicLLM:
    def __init__(self, api_key: str, model: str, max_tokens: int = 300):
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    async def stream(self, *, system, messages, tools):
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system,
            messages=messages,
            tools=tools,
        ) as stream:
            async for delta in stream.text_stream:
                yield delta
            final = await stream.get_final_message()
        content: list[dict[str, Any]] = []
        for block in final.content:
            if block.type == "text" and block.text:
                content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                content.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
        yield Turn(content)


class ScriptedLLM:
    """Replays prepared turns. Used by the tests, and handy for dry runs without an API key."""

    def __init__(self, turns: list[Turn]):
        self._turns = list(turns)
        self.calls: list[dict[str, Any]] = []

    async def stream(self, *, system, messages, tools):
        self.calls.append(
            {"system": system, "messages": copy.deepcopy(messages), "tools": [t["name"] for t in tools]}
        )
        turn = self._turns.pop(0)
        for chunk in re.findall(r"\S+\s*", turn.text):
            yield chunk
        yield turn


def say(text: str, *calls: dict[str, Any]) -> Turn:
    """Build a scripted turn: ``say("Hello", call("start_round", target=24))``."""
    content: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
    return Turn(content + list(calls))


_ids = iter(range(1, 10**9))


def call(name: str, **tool_input: Any) -> dict[str, Any]:
    return {"type": "tool_use", "id": f"toolu_{next(_ids)}", "name": name, "input": tool_input}
