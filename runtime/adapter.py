"""Translate between Agent Bricks invocations and the framework-native agent entrypoint."""

from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any

from agent import agent as agent_module
from agent.agent import recovery_input, run_agent
from langchain.messages import AIMessageChunk
from langgraph.types import Command

from databricks_agentkit import InvocationContext
from databricks_agentkit.langgraph.messages import delta_contents, message_items
from databricks_agentkit.langgraph.responses import checkpointed_messages
from databricks_agentkit.langgraph.session_store import thread_config
from databricks_agentkit.runtime.auth import AuthError


def _payload(value: Any) -> dict[str, Any]:
    if isinstance(value, list):
        return {"messages": value}
    if not isinstance(value, dict):
        raise ValueError("input must be a message list or an object")
    return value


def _session_id(context: InvocationContext) -> str:
    value = context.session_id
    if not isinstance(value, str) or not value:
        raise ValueError("session_id must be provided as a top-level invocation field")
    return value


def _actor(payload: dict[str, Any], session_id: str) -> str:
    value = payload.get("actor") or session_id
    if not isinstance(value, str) or not value:
        raise ValueError("actor must be a non-empty string")
    return value


def _entry(payload: dict[str, Any]) -> str:
    """Which way into the graph: the orchestrator (default, UI) or the Policy Query Agent (Zella)."""
    value = payload.get("entry")
    if value is None:
        return "orchestrator"
    if value != "policy_query":
        raise ValueError("entry must be 'policy_query' or omitted")
    return value


def _agent_input(payload: dict[str, Any]) -> Any:
    if (resume := payload.get("resume")) is not None:
        return Command(resume=resume)
    messages = payload.get("messages") or []
    if not isinstance(messages, list):
        raise ValueError("messages must be a list")
    return {"messages": messages}


async def invoke(value: Any, context: InvocationContext) -> dict:
    payload = _payload(value)
    return await _invoke_agent(_agent_input(payload), payload, context)


async def recover(value: Any, context: InvocationContext) -> dict:
    payload = _payload(value)
    if getattr(context, "request_auth", None) is not None:
        raise AuthError(
            "MCP_USER_AUTH_BACKGROUND_UNSUPPORTED",
            "Request-user invocations cannot be recovered in the background.",
            400,
        )
    session_id = _session_id(context)
    actor = _actor(payload, session_id)
    agent_input = await recovery_input(
        _agent_input(payload),
        session_id=session_id,
        actor=actor,
        invocation_id=context.invocation_id,
    )
    return await _invoke_agent(agent_input, payload, context)


async def _invoke_agent(
    agent_input: Any,
    payload: dict[str, Any],
    context: InvocationContext,
) -> dict:
    session_id = _session_id(context)
    actor = _actor(payload, session_id)
    auth = getattr(context, "request_auth", None)
    if auth and payload.get("actor"):
        actor = auth.namespace("actor", actor)
    user_auth = auth is not None
    run_kwargs = {"workspace_client_for": auth.client_for} if user_auth else {}
    model = payload.get("model")
    model = model if isinstance(model, str) else None
    entry = _entry(payload)
    outputs = []
    if agent_input is None:
        graph = await agent_module.create_agent_graph(actor, model, entry=entry, **run_kwargs)
        outputs = [
            {"type": "message", "message": item}
            for message in await checkpointed_messages(
                graph, thread_config(session_id, actor), context.invocation_id
            )
            for item in message_items(message)
        ]
        run_kwargs["graph"] = graph
    async for event in _serialize_events(
        run_agent(
            agent_input,
            session_id=session_id,
            actor=actor,
            model=model,
            entry=entry,
            invocation_id=context.invocation_id,
            **run_kwargs,
        ),
        entry=entry,
    ):
        await context.emit(event)
        if event.get("type") in ("message", "interrupt"):
            outputs.append(event)

    interrupted = bool(outputs and outputs[-1].get("type") == "interrupt")
    return {
        "output": [event["message"] if event["type"] == "message" else event for event in outputs],
        "status": "interrupted" if interrupted else "completed",
    }


# Root-graph nodes whose updates are not new conversation messages:
# - classify: its output is the route, not chat text;
# - policy_query / policy_author: agent sub-graphs. At the root their update carries the whole
#   thread (earlier turns included). The new messages are read from inside the sub-graph instead
#   (its `model` and `tools` nodes), one update per message.
_SILENT_NODES = frozenset({"classify", "policy_query", "policy_author"})


def _delta_parts(content: Any) -> list[Any]:
    """Readable parts of a streamed model chunk: reasoning blocks, then answer text.

    Tool-call fragments (Anthropic ``tool_use`` / ``input_json_delta`` blocks) carry no chat text
    and are dropped.
    """
    parts: list[Any] = []
    for part in delta_contents(content):
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, list):
            if all(isinstance(b, dict) and b.get("type") == "reasoning" for b in part):
                parts.append(part)
                continue
            text = "".join(
                b if isinstance(b, str) else b.get("text") or ""
                for b in part
                if isinstance(b, str) or (isinstance(b, dict) and b.get("type") == "text")
            )
            if text:
                parts.append(text)
    return parts


async def _serialize_events(
    async_stream: AsyncIterator[Any], *, entry: str = "orchestrator"
) -> AsyncGenerator[dict, None]:
    """Translate ``(namespace, mode, payload)`` stream items into invocation events.

    - ``custom``: canvas events from ``agent/events.py``, forwarded as they are.
    - ``messages``: answer text. Only an agent's own ``model`` node produces chat text; the
      orchestrator's classifier (root graph, node ``classify``) does not.
    - ``updates``: complete messages, each emitted once: from the node that produced it (an
      agent's ``model`` / ``tools`` nodes, or the root ``other`` node), never from the root-level
      summary of an agent sub-graph, which repeats the whole thread.
    """
    agent_is_root = entry == "policy_query"
    async for namespace, mode, payload in async_stream:
        if mode == "custom":
            if isinstance(payload, dict) and payload.get("type") in ("node", "edge"):
                yield payload
        elif mode == "updates":
            if interrupts := payload.get("__interrupt__"):
                for item in interrupts:
                    yield {"type": "interrupt", "id": item.id, "value": item.value}
                continue
            for node_name, node_data in payload.items():
                if not namespace and node_name in _SILENT_NODES:
                    continue
                messages = node_data.get("messages", []) if isinstance(node_data, dict) else []
                for message in messages:
                    # Claude reasoning comes out as its own item, before the answer message.
                    for item in message_items(message):
                        yield {"type": "message", "message": item}
        elif mode == "messages":
            try:
                chunk, metadata = payload[0], payload[1]
            except (KeyError, IndexError, TypeError):
                continue
            is_answer = metadata.get("langgraph_node") == "model" and (
                bool(namespace) or agent_is_root
            )
            if is_answer and isinstance(chunk, AIMessageChunk):
                for content in _delta_parts(chunk.content):
                    yield {"type": "delta", "content": content, "id": chunk.id}
