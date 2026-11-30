import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent import orchestrator, policy_author, policy_query
from agent.orchestrator import OTHER_ANSWER, build_orchestrator, parse_route
from tests.fakes import ENTRY, POLICY_TOOLS, scripted, tool_call


def test_classifier_parses_one_word_and_defaults_to_other():
    assert parse_route("query") == "query"
    assert parse_route(" Author.\n") == "author"
    assert parse_route("**other**") == "other"
    assert parse_route("I think this is a query") == "other"
    assert parse_route("") == "other"


def _stub(name, calls):
    async def node(state):
        calls.append(name)
        return {"messages": [AIMessage(content=f"answer from {name}")]}

    return node


async def _run(route_word):
    calls = []
    graph = build_orchestrator(_stub("policy_query", calls), _stub("policy_author", calls), scripted(route_word), ENTRY)
    result = await graph.ainvoke({"messages": [HumanMessage(content="hello")]})
    return calls, result


@pytest.mark.asyncio
async def test_query_route_runs_policy_query_only():
    calls, result = await _run("query")
    assert calls == ["policy_query"]
    assert result["messages"][-1].content == "answer from policy_query"


@pytest.mark.asyncio
async def test_author_route_runs_policy_author_only():
    calls, result = await _run("author")
    assert calls == ["policy_author"]
    assert result["messages"][-1].content == "answer from policy_author"


@pytest.mark.asyncio
async def test_other_route_returns_fixed_answer_and_runs_no_agent():
    calls, result = await _run("other")
    assert calls == []
    assert result["messages"][-1].content == OTHER_ANSWER


@pytest.mark.asyncio
async def test_classifier_never_writes_to_messages():
    _, result = await _run("query")
    contents = [m.content for m in result["messages"]]
    assert "query" not in contents
    assert result["route"] == "query"
    assert len(result["messages"]) == 2  # the user's message and the agent's answer


@pytest.mark.asyncio
async def test_real_agents_run_as_subgraphs_of_the_orchestrator():
    model = scripted(
        "query",
        tool_call("agent_ops_catalog__policy_blueprint__list_policies", {"persona": "Pilot"}),
        "POL-005 says 42 days.",
    )
    graph = build_orchestrator(
        policy_query.build(model, ENTRY, POLICY_TOOLS),
        policy_author.build(model, ENTRY, POLICY_TOOLS),
        model,
        ENTRY,
    )
    result = await graph.ainvoke({"messages": [HumanMessage(content="leave for pilots?")]})
    assert [m.type for m in result["messages"]] == ["human", "ai", "tool", "ai"]
    assert result["messages"][-1].content == "POL-005 says 42 days."
    assert orchestrator.ROUTES == ("query", "author", "other")
