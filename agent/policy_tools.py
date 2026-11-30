"""Announce tool calls on the canvas: MCP policy tools and memory tools."""

import json
from typing import Any

from langchain.agents.middleware import wrap_tool_call

from agent.events import emit_edge, emit_node, short_error

MEMORY_TOOL_NAMES = frozenset({"remember", "recall", "forget", "list_memories"})


def short_name(tool_name: str) -> str:
    """``catalog__schema__function`` → ``function`` (the name MCP gives UC function tools)."""
    return tool_name.split("__")[-1]


def row_count(result: Any) -> int | None:
    """Number of rows in a UC function tool result, or None when it cannot be read."""
    content = getattr(result, "content", result)
    if isinstance(content, list):
        content = "".join(
            block if isinstance(block, str) else block.get("text", "")
            for block in content
            if isinstance(block, (str, dict))
        )
    if not isinstance(content, str):
        return None
    try:
        data = json.loads(content)
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return len(data["rows"])
    if isinstance(data, list):
        return len(data)
    return None


async def announce_tool_call(agent_name: str, memory_tool_names: frozenset[str], request, handler):
    """Run one tool call, announcing it on the canvas before and after.

    Memory tools light the Memory card. Every other tool is an MCP policy tool: the request moves
    from the agent to Policy tools, then the Published Policy Repo reports what came back.
    """
    name = request.tool_call["name"]
    if name in memory_tool_names:
        node, label = "memory", f"Memory tool: {name}"
    else:
        node, label = "policy_tools", f"MCP call: {short_name(name)}"
        emit_edge(agent_name, "policy_tools")
    emit_node(node, "active", label)
    try:
        result = await handler(request)
    except Exception as error:
        emit_node(node, "error", short_error(error))
        raise
    emit_node(node, "done", label)
    if node == "policy_tools":
        emit_edge("policy_tools", "policy_repo")
        rows = row_count(result)
        if rows is None:
            text = "Result returned"
        else:
            text = f"{rows} row{'' if rows == 1 else 's'} from policies"
        emit_node("policy_repo", "done", text)
    return result


def make_tool_announcer(agent_name: str, memory_tool_names: frozenset[str] = MEMORY_TOOL_NAMES):
    """Middleware that announces every tool call an agent makes (see ``announce_tool_call``)."""

    async def announce(request, handler):
        return await announce_tool_call(agent_name, memory_tool_names, request, handler)

    announce.__name__ = f"{agent_name}_tool_announcer"
    return wrap_tool_call(announce)
