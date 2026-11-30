import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent import policy_author, policy_query
from agent.events import NODES
from agent.orchestrator import build_orchestrator
from runtime.adapter import _entry, _serialize_events
from tests.fakes import ENTRY, POLICY_TOOLS, remember, scripted, tool_call

SUB = ("policy_query:abc",)


async def _aiter(items):
    for item in items:
        yield item


async def _events(items, entry="orchestrator"):
    return [event async for event in _serialize_events(_aiter(items), entry=entry)]


@pytest.mark.asyncio
async def test_classifier_chunks_are_not_deltas():
    items = [((), "messages", (AIMessageChunk(content="query", id="c1"), {"langgraph_node": "classify"}))]
    assert await _events(items) == []


@pytest.mark.asyncio
async def test_subagent_chunks_become_deltas():
    items = [(SUB, "messages", (AIMessageChunk(content="42 days", id="c2"), {"langgraph_node": "model"}))]
    assert await _events(items) == [{"type": "delta", "content": "42 days", "id": "c2"}]


@pytest.mark.asyncio
async def test_tool_call_fragments_are_not_chat_text():
    chunk = AIMessageChunk(content=[{"type": "tool_use", "id": "t", "name": "x", "input": {}}], id="c3")
    assert await _events([(SUB, "messages", (chunk, {"langgraph_node": "model"}))]) == []
    text = AIMessageChunk(content=[{"type": "text", "text": "Hello", "index": 0}], id="c4")
    assert await _events([(SUB, "messages", (text, {"langgraph_node": "model"}))]) == [
        {"type": "delta", "content": "Hello", "id": "c4"}]


@pytest.mark.asyncio
async def test_messages_emitted_once_from_the_node_that_produced_them():
    answer = AIMessage(content="POL-005", id="m1")
    items = [
        (SUB, "updates", {"model": {"messages": [answer]}}),
        ((), "updates", {"policy_query": {"messages": [HumanMessage(content="q"), answer]}}),
        ((), "updates", {"classify": {"route": "query"}}),
    ]
    events = await _events(items)
    assert [e["type"] for e in events] == ["message"]
    assert events[0]["message"]["content"] == "POL-005"


@pytest.mark.asyncio
async def test_custom_events_pass_through_in_order():
    first = {"type": "node", "node": "orchestrator", "state": "active", "text": "Classifying intent"}
    second = {"type": "edge", "from": "orchestrator", "to": "policy_query"}
    items = [((), "custom", first), (SUB, "custom", second), ((), "custom", {"type": "something-else"})]
    assert await _events(items) == [first, second]


def test_invalid_entry_is_rejected():
    assert _entry({}) == "orchestrator"
    assert _entry({"entry": "policy_query"}) == "policy_query"
    with pytest.raises(ValueError, match="entry must be"):
        _entry({"entry": "something_else"})


def _nodes(events):
    return [(e["node"], e["state"]) for e in events if e["type"] == "node"]


async def _stream(graph, config=None):
    stream = graph.astream(
        {"messages": [HumanMessage(content="What is the leave policy for pilots?")]},
        config=config or {"configurable": {"thread_id": "t1"}},
        stream_mode=["updates", "messages", "custom"],
        subgraphs=True,
    )
    return stream


@pytest.mark.asyncio
async def test_query_path_event_sequence():
    model = scripted(
        "query",
        tool_call("agent_ops_catalog__policy_blueprint__list_policies", {"persona": "Pilot"}),
        "POL-005 says 42 days.",
    )
    graph = build_orchestrator(
        policy_query.build(model, ENTRY, POLICY_TOOLS, [remember]),
        policy_author.build(model, ENTRY, POLICY_TOOLS),
        model,
        ENTRY,
        checkpointer=InMemorySaver(),
    )
    events = [e async for e in _serialize_events(await _stream(graph))]

    assert _nodes(events) == [
        ("orchestrator", "active"),
        ("model", "active"), ("model", "done"),
        ("orchestrator", "done"),
        ("policy_query", "active"),
        ("model", "active"), ("model", "done"),
        ("policy_tools", "active"), ("policy_tools", "done"),
        ("policy_repo", "done"),
        ("model", "active"), ("model", "done"),
        ("policy_query", "done"),
    ]
    edges = [(e["from"], e["to"]) for e in events if e["type"] == "edge"]
    assert edges == [("orchestrator", "policy_query"), ("policy_query", "policy_tools"), ("policy_tools", "policy_repo")]
    assert {e["node"] for e in events if e["type"] == "node"} <= set(NODES)
    assert "policy_author" not in {e.get("node") for e in events}
    messages = [e["message"] for e in events if e["type"] == "message"]
    assert [m["type"] for m in messages] == ["ai", "tool", "ai"]
    assert messages[-1]["content"] == "POL-005 says 42 days."
    text = "".join(e["content"] for e in events if e["type"] == "delta" and isinstance(e["content"], str))
    assert "query" not in text  # the classifier's word never reaches the chat
    assert "POL-005" in text


@pytest.mark.asyncio
async def test_author_path_emits_no_policy_query_events():
    model = scripted("author", "Suggested draft — not saved")
    graph = build_orchestrator(
        policy_query.build(model, ENTRY, POLICY_TOOLS),
        policy_author.build(model, ENTRY, POLICY_TOOLS),
        model,
        ENTRY,
    )
    events = [e async for e in _serialize_events(await _stream(graph))]
    names = {e["node"] for e in events if e["type"] == "node"}
    assert "policy_author" in names and "policy_query" not in names


@pytest.mark.asyncio
async def test_zella_entry_skips_orchestrator_sessions_and_memory():
    model = scripted(
        tool_call("agent_ops_catalog__policy_blueprint__get_policy", {"policy_id": "POL-010"}),
        "POL-010 covers layovers.",
    )
    graph = policy_query.build(model, ENTRY, POLICY_TOOLS)  # no memory tools, no checkpointer
    events = [e async for e in _serialize_events(await _stream(graph), entry="policy_query")]
    names = {e["node"] for e in events if e["type"] == "node"}
    assert names == {"policy_query", "model", "policy_tools", "policy_repo"}
    text = "".join(e["content"] for e in events if e["type"] == "delta")
    assert "POL-010" in text
    assert [e["message"]["type"] for e in events if e["type"] == "message"] == ["ai", "tool", "ai"]


@pytest.mark.asyncio
async def test_memory_tool_lights_the_memory_card():
    model = scripted(tool_call("remember", {"fact": "works on crew policies", "topic": "work"}), "Noted.")
    graph = policy_query.build(model, ENTRY, POLICY_TOOLS, [remember])
    events = [e async for e in _serialize_events(await _stream(graph), entry="policy_query")]
    assert ("memory", "active") in _nodes(events) and ("memory", "done") in _nodes(events)
    assert "policy_tools" not in {e["node"] for e in events if e["type"] == "node"}
