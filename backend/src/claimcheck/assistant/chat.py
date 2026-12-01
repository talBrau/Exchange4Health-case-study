"""Question → model → lookups → model → ... → answer. Nothing is stored, nothing is changed."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from claimcheck.assistant.prompt import system_prompt
from claimcheck.assistant.tools import Lookups, Reads, Ref, definitions, links
from claimcheck.authoring import ModelError

MAX_ROUNDS = 6
MAX_CALLS = 8
"""Lookups in one round."""
MAX_SECONDS = 120


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: Annotated[list[Turn], Field(min_length=1, max_length=20)]
    claim_id: Annotated[str, StringConstraints(max_length=32)] | None = None

    @model_validator(mode="after")
    def _in_turn(self) -> "Ask":
        expected = ["user", "assistant"] * len(self.messages)
        if [m.role for m in self.messages] != expected[: len(self.messages)] or len(self.messages) % 2 == 0:
            raise ValueError("messages must go from user to user, in turn")
        return self


class Answer(BaseModel):
    text: str
    sources: list[Ref]
    links: list[Ref]


@dataclass(frozen=True)
class Request:
    """Everything the model gets."""

    system: str
    tools: list[dict[str, Any]]
    messages: list[dict[str, Any]]
    may_look_up: bool
    seconds: float
    """Until the answer is too late."""


@dataclass(frozen=True)
class Reply:
    content: list[dict[str, Any]]
    """Blocks as they came, so they can be sent back unchanged."""
    stop_reason: str | None
    usage: dict[str, int] = field(default_factory=dict)


Model = Callable[[Request], Reply]
"""Sends a request. Raises `ModelError`."""


async def answer(ask: Ask, reads: Reads, model: Model) -> Answer:
    """Only the model call waits, in a thread. Lookups run between calls on the loop, where every change is made too,
    so each round reads one whole state."""
    deadline = time.monotonic() + MAX_SECONDS
    lookups = Lookups(reads)
    messages: list[dict[str, Any]] = [{"role": m.role, "content": m.text} for m in ask.messages]
    if ask.claim_id and any(r.id == ask.claim_id for r in reads.claims()):
        screen = f"(From the app: claim {ask.claim_id} is open on the screen. “This claim” means that one.)"
        texts = [screen, ask.messages[-1].text]
        messages[-1] = {"role": "user", "content": [{"type": "text", "text": t} for t in texts]}
    system, tools = system_prompt(), definitions()
    for number in range(1, MAX_ROUNDS + 1):
        left = deadline - time.monotonic()
        if left <= 0:
            raise ModelError("too slow", "timeout")
        request = Request(system, tools, list(messages), may_look_up=number < MAX_ROUNDS, seconds=left)
        reply = await asyncio.to_thread(model, request)
        calls = [b for b in reply.content if b["type"] == "tool_use"]
        if reply.stop_reason != "tool_use" or not calls:
            return _final(reply, lookups, reads)
        results = [_result(call, lookups, skip=n >= MAX_CALLS) for n, call in enumerate(calls)]
        messages += [{"role": "assistant", "content": reply.content}, {"role": "user", "content": results}]
    raise ModelError("too many lookups", "cut_off")


def _result(call: dict[str, Any], lookups: Lookups, *, skip: bool) -> dict[str, Any]:
    text, ok = ("Too many lookups at once.", False) if skip else lookups.run(call["name"], call["input"])
    return {"type": "tool_result", "tool_use_id": call["id"], "content": text, "is_error": not ok}


def _final(reply: Reply, lookups: Lookups, reads: Reads) -> Answer:
    text = "".join(b["text"] for b in reply.content if b["type"] == "text").strip()
    if reply.stop_reason != "end_turn" or not text:
        code = "refused" if reply.stop_reason == "refusal" else "cut_off"
        raise ModelError(f"the model stopped early: {reply.stop_reason}", code)
    return Answer(text=text, sources=lookups.sources(text), links=links(text, reads))
