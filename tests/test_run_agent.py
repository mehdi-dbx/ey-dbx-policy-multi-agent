import pytest

from agent import agent as agent_module
from agent.agent import _intro_events


def test_intro_events_for_ui_path(monkeypatch):
    monkeypatch.delenv("AGENT_SESSION_STORE", raising=False)
    events = _intro_events("orchestrator", "12345678-aaaa")
    assert [(e.get("node"), e.get("state")) for e in events if e["type"] == "node"] == [
        ("ui", "done"), ("sessions", "active"), ("sessions", "done")]
    assert events[-1]["text"] == "In-process · not persisted"
    monkeypatch.setenv("AGENT_SESSION_STORE", "some-store")
    assert _intro_events("orchestrator", "12345678")[-1]["text"] == "Managed session store"


def test_intro_events_for_zella_path():
    events = _intro_events("policy_query", "abc")
    assert events[0]["node"] == "zella"
    assert events[1] == {"type": "edge", "from": "zella", "to": "policy_query"}
    assert "sessions" not in {e.get("node") for e in events}


@pytest.mark.asyncio
async def test_unknown_entry_is_rejected():
    with pytest.raises(ValueError, match="entry must be one of"):
        await agent_module.create_agent_graph("actor", None, entry="back_door")


def test_missing_policy_tools_fail_loudly():
    from types import SimpleNamespace

    from agent.agent import PolicyToolsUnavailable, _require_policy_tools
    from tests.fakes import POLICY_TOOLS

    client = SimpleNamespace(config=SimpleNamespace(host="https://example.cloud.databricks.com"))
    _require_policy_tools(POLICY_TOOLS, client)  # both present: no error
    with pytest.raises(PolicyToolsUnavailable, match="get_policy"):
        _require_policy_tools(POLICY_TOOLS[:1], client)
    with pytest.raises(PolicyToolsUnavailable, match="POLICY_CATALOG"):
        _require_policy_tools([], client)


@pytest.mark.asyncio
async def test_run_agent_marks_policy_tools_failed_when_graph_cannot_be_built(monkeypatch):
    from agent.agent import PolicyToolsUnavailable, run_agent

    async def broken(*args, **kwargs):
        raise PolicyToolsUnavailable("MCP tools ['get_policy'] not found")

    monkeypatch.setattr(agent_module, "create_agent_graph", broken)
    events = []
    with pytest.raises(PolicyToolsUnavailable):
        async for _ns, _mode, payload in run_agent({"messages": []}, session_id="s-1"):
            events.append(payload)
    assert events[-1]["node"] == "policy_tools" and events[-1]["state"] == "error"
    assert events[0]["node"] == "ui"


@pytest.mark.asyncio
async def test_unreachable_mcp_endpoint_is_a_policy_tools_failure(monkeypatch):
    from types import SimpleNamespace

    from agent.agent import PolicyToolsUnavailable

    async def refused(*args, **kwargs):
        raise ConnectionError("403 from the MCP endpoint")

    client = SimpleNamespace(config=SimpleNamespace(host="https://example.cloud.databricks.com"))
    monkeypatch.setattr(agent_module, "_app_workspace_client", lambda: client)
    monkeypatch.setattr(agent_module.models, "build_chat_model", lambda entry, c: object())
    monkeypatch.setattr(agent_module, "build_mcp_servers", lambda c: [])
    monkeypatch.setattr(agent_module, "mcp_tools", refused)
    with pytest.raises(PolicyToolsUnavailable, match="MCP endpoint"):
        await agent_module.create_agent_graph("actor")
