"""Policy Query Agent: answers questions from the published policies.

Reached two ways: through the Orchestrator (UI path, with memory tools), and directly as the
root graph (Zella path, stateless, no memory tools).
"""

from collections.abc import Sequence

from langchain.agents import create_agent
from langchain.agents.middleware import after_agent, before_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agent.events import emit_node
from agent.models import ModelEntry, make_model_announcer
from agent.policy_tools import make_tool_announcer

NAME = "policy_query"

QUERY_PROMPT = """You are the Policy Query Agent of a demo policy platform. The policies are fictional.
Answer only from the policy tools: call list_policies to find the relevant policy, then
get_policy to read it, then answer in at most five sentences and name the policy id and title.
If no policy covers the question, say so. Never invent policy content.
If you have memory tools: when the user states a lasting fact or preference about themselves,
save it with remember; when a question may depend on what you know about the user, call recall first."""


def lifecycle(agent_name: str):
    """Middleware pair lighting the agent's card when it starts and when it has answered."""

    async def start(state, runtime):
        emit_node(agent_name, "active", "Working on the request")
        return None

    async def end(state, runtime):
        emit_node(agent_name, "done", "Answer ready")
        return None

    start.__name__ = f"{agent_name}_start"
    end.__name__ = f"{agent_name}_end"
    return [before_agent(start), after_agent(end)]


def build(
    model: BaseChatModel,
    entry: ModelEntry,
    mcp_tools: Sequence[BaseTool],
    memory_tools: Sequence[BaseTool] = (),
    *,
    checkpointer=None,
):
    """Build the Policy Query Agent graph."""
    return create_agent(
        model=model,
        tools=[*mcp_tools, *memory_tools],
        system_prompt=QUERY_PROMPT,
        middleware=[
            *lifecycle(NAME),
            make_model_announcer(entry, NAME),
            make_tool_announcer(NAME),
        ],
        checkpointer=checkpointer,
        name=NAME,
    )
