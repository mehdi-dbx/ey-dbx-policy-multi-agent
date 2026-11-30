"""Policy Author Agent: a dummy that suggests wording and never saves anything."""

from collections.abc import Sequence

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agent.models import ModelEntry, make_model_announcer
from agent.policy_query import lifecycle
from agent.policy_tools import make_tool_announcer

NAME = "policy_author"

AUTHOR_PROMPT = """You are the Policy Author Agent of a demo policy platform. The policies are fictional.
When asked to reword or draft: call list_policies and get_policy to read the closest existing
policy, then return a short suggested text (at most 150 words) under the heading
"Suggested draft — not saved". You cannot publish or save anything; say that approval
workflows are outside this blueprint."""


def build(model: BaseChatModel, entry: ModelEntry, mcp_tools: Sequence[BaseTool], *, checkpointer=None):
    """Build the Policy Author Agent graph."""
    return create_agent(
        model=model,
        tools=list(mcp_tools),
        system_prompt=AUTHOR_PROMPT,
        middleware=[
            *lifecycle(NAME),
            make_model_announcer(entry, NAME),
            make_tool_announcer(NAME),
        ],
        checkpointer=checkpointer,
        name=NAME,
    )
