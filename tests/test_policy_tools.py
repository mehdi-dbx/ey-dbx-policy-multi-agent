import json
from types import SimpleNamespace

import pytest

from agent import policy_tools
from agent.policy_tools import MEMORY_TOOL_NAMES, announce_tool_call, row_count, short_name


@pytest.fixture
def seen(monkeypatch):
    events = []
    monkeypatch.setattr(policy_tools, "emit_node", lambda node, state, text: events.append((node, state, text)))
    monkeypatch.setattr(policy_tools, "emit_edge", lambda src, dst: events.append(("edge", src, dst)))
    return events


def _request(name):
    return SimpleNamespace(tool_call={"name": name, "args": {}, "id": "c1"})


def test_short_name_and_row_count():
    assert short_name("agent_ops_catalog__policy_blueprint__list_policies") == "list_policies"
    assert short_name("recall") == "recall"
    assert row_count(SimpleNamespace(content=json.dumps({"rows": [[1], [2]]}))) == 2
    assert row_count(SimpleNamespace(content=[{"type": "text", "text": json.dumps({"rows": []})}])) == 0
    assert row_count(SimpleNamespace(content="not json")) is None


@pytest.mark.asyncio
async def test_announcer_maps_memory_tools_to_memory_node(seen):
    async def handler(request):
        return SimpleNamespace(content="saved")

    await announce_tool_call("policy_query", MEMORY_TOOL_NAMES, _request("remember"), handler)
    assert seen == [("memory", "active", "Memory tool: remember"), ("memory", "done", "Memory tool: remember")]


@pytest.mark.asyncio
async def test_announcer_reports_row_count_for_json_list(seen):
    async def handler(request):
        return SimpleNamespace(content=json.dumps({"rows": [["POL-005"], ["POL-006"], ["POL-007"]]}))

    await announce_tool_call(
        "policy_query", MEMORY_TOOL_NAMES, _request("agent_ops_catalog__policy_blueprint__list_policies"), handler)
    assert seen == [
        ("edge", "policy_query", "policy_tools"),
        ("policy_tools", "active", "MCP call: list_policies"),
        ("policy_tools", "done", "MCP call: list_policies"),
        ("edge", "policy_tools", "policy_repo"),
        ("policy_repo", "done", "3 rows from policies"),
    ]


@pytest.mark.asyncio
async def test_announcer_emits_error_and_reraises(seen):
    async def handler(request):
        raise PermissionError("no EXECUTE on function")

    with pytest.raises(PermissionError):
        await announce_tool_call("policy_author", MEMORY_TOOL_NAMES, _request("c__s__get_policy"), handler)
    assert seen[-1] == ("policy_tools", "error", "PermissionError: no EXECUTE on function")
