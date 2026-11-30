"""Fakes shared by the tests: a scripted chat model and policy tools that need no workspace."""

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.tools import tool

from agent.models import ModelEntry

ENTRY = ModelEntry(id="fake", label="Fake model", route="unified", model="fake-model")


class ScriptedModel(BaseChatModel):
    """A chat model that replies with the given messages, in order, and accepts tools.

    Text replies stream word by word; tool-call replies stream as one chunk.
    """

    replies: list[AIMessage]
    position: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any):
        return self

    def _next(self) -> AIMessage:
        if self.position >= len(self.replies):
            raise AssertionError("ScriptedModel ran out of replies")
        reply = self.replies[self.position]
        self.position += 1
        return reply

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next())])

    def _chunks(self, reply: AIMessage) -> list[AIMessageChunk]:
        if reply.tool_calls:
            return [
                AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
                        for i, c in enumerate(reply.tool_calls)
                    ],
                )
            ]
        words = str(reply.content).split(" ")
        return [AIMessageChunk(content=w if i == 0 else f" {w}") for i, w in enumerate(words)]

    def _stream(self, messages, stop=None, run_manager=None, **kwargs) -> Iterator[ChatGenerationChunk]:
        for chunk in self._chunks(self._next()):
            yield ChatGenerationChunk(message=chunk)

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs) -> AsyncIterator[ChatGenerationChunk]:
        for chunk in self._chunks(self._next()):
            yield ChatGenerationChunk(message=chunk)


def scripted(*replies: Any) -> ScriptedModel:
    return ScriptedModel(replies=[r if isinstance(r, AIMessage) else AIMessage(content=r) for r in replies])


def tool_call(name: str, args: dict, call_id: str = "call-1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@tool("agent_ops_catalog__policy_blueprint__list_policies")
def list_policies(persona: str | None = None) -> str:
    """List the ids and titles of the published policies."""
    return json.dumps({"columns": ["policy_id", "title"], "rows": [["POL-005", "Annual Leave for Flight Crew"]]})


@tool("agent_ops_catalog__policy_blueprint__get_policy")
def get_policy(policy_id: str) -> str:
    """Return the full text of one published policy by id."""
    return json.dumps({"columns": ["policy_id", "body"], "rows": [[policy_id, "42 days."]]})


@tool
def remember(fact: str, topic: str) -> str:
    """Persist a durable fact about the user."""
    return "saved"


POLICY_TOOLS = [list_policies, get_policy]
