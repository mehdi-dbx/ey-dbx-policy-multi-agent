"""The blueprint's agent graph: what is built for each request, and how it is run.

Framework-native: nothing here depends on the Agent Bricks server. ``runtime/adapter.py`` calls
``run_agent`` and forwards what it yields.
"""

import os
from collections.abc import AsyncGenerator, Callable
from functools import lru_cache
from typing import Any

from databricks.sdk import WorkspaceClient

from agent import models, orchestrator, policy_author, policy_query
from agent.config import settings
from agent.events import edge_event, node_event, short_error
from agent.mcps import build_mcp_servers
from agent.policy_tools import short_name
from databricks_agentkit import workspace_client
from databricks_agentkit.langgraph import (
    checkpointer,
    configure_tracing,
    mcp_tools,
    memory_tools,
    start_trace,
    thread_config,
)
from databricks_agentkit.langgraph.session_store import (
    invocation_id_from_metadata,
    invocation_metadata,
)

# The two ways into the graph. "orchestrator" is the UI path: classify, then an agent, with saved
# conversation and memory. "policy_query" is the Zella path: straight to the Policy Query Agent,
# stateless.
ENTRIES = ("orchestrator", "policy_query")

# Default model, for the tools that read it (the chat app's picker pins it first).
MODEL = models.load_models()[0].id


@lru_cache(maxsize=1)
def _app_workspace_client() -> WorkspaceClient:
    """The App's own client, shared across turns.

    Constructing a WorkspaceClient resolves auth with blocking network calls (and, locally, a
    `databricks auth token` subprocess). Doing that per turn inside the async graph builder stalls
    every request on the event loop; the SDK refreshes tokens itself, so one client suffices.
    """
    return workspace_client()


def configure() -> None:
    """Wire up global state; call once at server startup (not at import)."""
    _check_databricks_auth()
    configure_tracing()


def _check_databricks_auth() -> None:
    """Fail fast at startup with a clear message if Databricks auth isn't configured.

    Without this, a missing/invalid profile only surfaces on the first model call — as a generic SDK
    error buried in a request traceback. Resolving a WorkspaceClient here validates the same config
    the model client uses, so the failure is immediate and actionable.
    """
    try:
        _app_workspace_client()
    except Exception as e:
        profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
        target = (
            f"profile {profile!r}" if profile else "the DEFAULT profile / DATABRICKS_HOST+TOKEN"
        )
        raise RuntimeError(
            f"Databricks auth is not configured — the agent can't call the model. Tried {target}.\n"
            "Fix one of:\n"
            "  • set DATABRICKS_CONFIG_PROFILE in .env to a profile from `databricks auth profiles`, or\n"
            "  • run `databricks auth login --profile <name>` to create one, or\n"
            "  • set DATABRICKS_HOST and DATABRICKS_TOKEN in .env.\n"
            f"(underlying error: {e})"
        ) from e


async def create_agent_graph(
    actor: str,
    model: str | None = None,
    *,
    entry: str = "orchestrator",
    workspace_client_for: Callable[[str], WorkspaceClient] | None = None,
):
    """Build the graph for one request.

    ``actor`` is the identity whose long-term memory the agent reads and writes; it is captured in
    the memory tools' closures and never shown to the model.

    ``model`` is a model entry id from ``config/models.json`` (the UI picker's choice); unknown or
    missing ids fall back to the default entry. The graph is rebuilt per request, so the model can
    change from one request to the next.

    ``entry`` selects the way in: the orchestrator (UI) or the Policy Query Agent alone (Zella).
    """
    if entry not in ENTRIES:
        raise ValueError(f"entry must be one of {ENTRIES}")
    client = _app_workspace_client()
    model_entry = models.resolve(model)
    chat = models.build_chat_model(model_entry, client)
    try:
        mcp = await mcp_tools(build_mcp_servers(client), workspace_client_for=workspace_client_for)
    except Exception as error:  # the MCP endpoint itself could not be reached or refused us
        raise PolicyToolsUnavailable(
            f"MCP endpoint {settings().mcp_url(client.config.host)} failed: {error}"
        ) from error
    _require_policy_tools(mcp, client)

    if entry == "policy_query":
        # Zella: no orchestrator, no memory tools, no checkpointer. Nothing is kept.
        return policy_query.build(chat, model_entry, mcp)

    query_agent = policy_query.build(chat, model_entry, mcp, memory_tools(actor))
    author_agent = policy_author.build(chat, model_entry, mcp)
    return orchestrator.build_orchestrator(
        query_agent, author_agent, chat, model_entry, checkpointer=checkpointer()
    )


async def recovery_input(
    agent_input: Any,
    *,
    session_id: str,
    actor: str,
    invocation_id: str,
) -> Any:
    """Return the input that should be passed to ``run_agent`` after worker loss.

    A checkpoint tagged with this invocation means LangGraph can continue by receiving ``None``.
    Otherwise recovery replays the original application input.
    """
    checkpoint = await checkpointer().aget_tuple(thread_config(session_id, actor))
    current_invocation_checkpointed = bool(
        checkpoint and invocation_id_from_metadata(checkpoint.metadata) == invocation_id
    )
    return None if current_invocation_checkpointed else agent_input


REQUIRED_TOOLS = frozenset({"list_policies", "get_policy"})


class PolicyToolsUnavailable(RuntimeError):
    """The MCP endpoint did not offer the policy tools."""


def _require_policy_tools(tools: list, client: WorkspaceClient) -> None:
    """Fail loudly when the policy tools are missing.

    Without them the agents would still run and the model would improvise. A wrong catalog or
    schema, or a missing EXECUTE grant, must show as a failure, not as a made-up answer.
    """
    found = {short_name(tool.name) for tool in tools}
    missing = sorted(REQUIRED_TOOLS - found)
    if missing:
        cfg = settings()
        raise PolicyToolsUnavailable(
            f"MCP tools {missing} not found at {cfg.mcp_url(client.config.host)}. "
            "Check POLICY_CATALOG / POLICY_SCHEMA and that this identity has EXECUTE on the functions."
        )


def _intro_events(entry: str, session_id: str) -> list[dict]:
    """Canvas events for the part of the journey that happens before the graph runs."""
    if entry == "policy_query":
        return [
            node_event("zella", "done", "Request from Zella · no session, no memory"),
            edge_event("zella", "policy_query"),
        ]
    managed = bool(os.getenv("AGENT_SESSION_STORE"))
    return [
        node_event("ui", "done", "Request sent"),
        edge_event("ui", "orchestrator"),
        node_event("sessions", "active", f"Loading conversation {session_id[:8]}"),
        node_event(
            "sessions", "done", "Managed session store" if managed else "In-process · not persisted"
        ),
    ]


async def run_agent(
    agent_input: Any,
    *,
    session_id: str,
    actor: str | None = None,
    model: str | None = None,
    entry: str = "orchestrator",
    invocation_id: str | None = None,
    workspace_client_for: Callable[[str], WorkspaceClient] | None = None,
    graph: Any = None,
) -> AsyncGenerator[tuple[tuple, str, Any], None]:
    """Run the graph and yield ``(namespace, mode, payload)`` stream items.

    ``namespace`` is ``()`` for the root graph and names the sub-graph otherwise (the agents run
    as sub-graphs of the orchestrator). ``mode`` is ``updates``, ``messages`` or ``custom``;
    ``custom`` items are the canvas events from ``agent/events.py``.
    """
    actor = actor or session_id
    for event in _intro_events(entry, session_id):
        yield (), "custom", event

    if graph is None:
        try:
            graph = await create_agent_graph(
                actor, model, entry=entry, workspace_client_for=workspace_client_for
            )
        except Exception as error:
            # The graph could not be built: say which component failed before the run fails.
            node = "policy_tools" if isinstance(error, PolicyToolsUnavailable) else "model"
            yield (), "custom", node_event(node, "error", short_error(error))
            raise
    config = thread_config(session_id, actor)
    if invocation_id:
        config["metadata"] = invocation_metadata(invocation_id)

    # Synchronous checkpoint writes only apply when there is a checkpointer (the UI path).
    durability = {"durability": "sync"} if entry == "orchestrator" else {}
    last_update: Any = None
    with start_trace(name="invoke", inputs=agent_input, session_id=session_id) as span:
        async for namespace, mode, payload in graph.astream(
            input=agent_input,
            config=config,
            stream_mode=["updates", "messages", "custom"],
            subgraphs=True,  # without this, the agents' tokens and canvas events never surface
            **durability,
        ):
            if mode == "updates" and not namespace:
                last_update = payload
            yield namespace, mode, payload
        if span is not None and last_update is not None:
            span.set_outputs(last_update)

    if entry == "orchestrator":
        yield (), "custom", node_event("sessions", "done", "Conversation saved")
