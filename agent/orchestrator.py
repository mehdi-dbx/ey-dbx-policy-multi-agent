"""Orchestrator Agent: decides which agent handles the request.

A LangGraph StateGraph: classify → policy_query | policy_author | other. The two agents are
added as sub-graphs, so their own steps (model calls, tool calls) stream through the parent.
"""

from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from agent.events import emit_edge, emit_node
from agent.models import ModelEntry, announce_model

ROUTES = ("query", "author", "other")
CONTEXT_MESSAGES = 6

CLASSIFY_PROMPT = """Classify the user's last message, using the earlier messages only as context.
Reply with exactly one word:
query  - asks what a policy says, a follow-up to such a question, or anything about the user's own preferences or what you remember about them
author - asks to write, draft, reword or update a policy
other  - anything else"""

OTHER_ANSWER = "I only handle policy questions in this blueprint. Try one of the examples."


class OrchestratorState(TypedDict):
    messages: Annotated[list, add_messages]
    route: str


def message_text(content: Any) -> str:
    """Plain text of a model reply, whether it is a string or a list of content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block if isinstance(block, str) else block.get("text", "")
            for block in content
            if isinstance(block, str) or (isinstance(block, dict) and block.get("type") == "text")
        )
    return ""


def parse_route(text: str) -> str:
    """First word of the classifier's reply, if it is a known route; otherwise ``other``."""
    words = text.strip().lower().split()
    word = words[0].strip(".,:;!\"'`*") if words else ""
    return word if word in ROUTES else "other"


def build_orchestrator(
    query_agent: Any,
    author_agent: Any,
    model: BaseChatModel,
    entry: ModelEntry,
    checkpointer: Any = None,
):
    """Build the orchestrator graph around the two agents."""

    async def classify(state: OrchestratorState) -> dict:
        emit_node("orchestrator", "active", "Classifying intent")
        recent = [m for m in state["messages"] if getattr(m, "type", None) in ("human", "ai")]
        recent = [m for m in recent if message_text(m.content).strip()][-CONTEXT_MESSAGES:]
        with announce_model(entry):
            reply = await model.ainvoke([("system", CLASSIFY_PROMPT), *recent])
        route = parse_route(message_text(reply.content))
        emit_node("orchestrator", "done", f"Intent: {route}")
        if route in ("query", "author"):
            emit_edge("orchestrator", f"policy_{route}")
        return {"route": route}  # never written to `messages`: the routing word is not chat text

    async def other(state: OrchestratorState) -> dict:
        emit_node("orchestrator", "done", "Not a policy request")
        return {"messages": [AIMessage(content=OTHER_ANSWER)]}

    def choose(state: OrchestratorState) -> str:
        return {"query": "policy_query", "author": "policy_author"}.get(state["route"], "other")

    graph = StateGraph(OrchestratorState)
    graph.add_node("classify", classify)
    graph.add_node("policy_query", query_agent)
    graph.add_node("policy_author", author_agent)
    graph.add_node("other", other)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", choose, ["policy_query", "policy_author", "other"])
    graph.add_edge("policy_query", END)
    graph.add_edge("policy_author", END)
    graph.add_edge("other", END)
    return graph.compile(checkpointer=checkpointer)
