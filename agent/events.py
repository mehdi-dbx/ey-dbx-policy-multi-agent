"""Canvas events: the one place where the running code says what it is doing.

Every card on the UI canvas is driven by these events and nothing else. A node name that is not
in ``NODES`` is rejected, so the canvas cannot show a step the back end does not know.
Events travel on LangGraph's custom stream; ``runtime/adapter.py`` forwards them to the client.
"""

import re
from typing import Any

from langgraph.config import get_stream_writer

NODES = (
    "ui",
    "zella",
    "orchestrator",
    "policy_query",
    "policy_author",
    "policy_tools",
    "policy_repo",
    "sessions",
    "memory",
    "model",
)
STATES = ("active", "done", "error")
MAX_TEXT = 80


def node_event(node: str, state: str, text: str) -> dict[str, Any]:
    """Build a node event, validating the node name and state."""
    if node not in NODES:
        raise ValueError(f"unknown canvas node: {node!r}")
    if state not in STATES:
        raise ValueError(f"unknown canvas state: {state!r}")
    text = " ".join(str(text).split())
    if len(text) > MAX_TEXT:
        text = text[: MAX_TEXT - 1] + "…"
    return {"type": "node", "node": node, "state": state, "text": text}


def edge_event(src: str, dst: str) -> dict[str, Any]:
    """Build an edge event: the request moves from one card to another."""
    for name in (src, dst):
        if name not in NODES:
            raise ValueError(f"unknown canvas node: {name!r}")
    return {"type": "edge", "from": src, "to": dst}


def _write(event: dict[str, Any]) -> None:
    try:
        writer = get_stream_writer()
    except Exception:
        return  # Not inside a graph run (tests, scripts): nothing to announce to.
    writer(event)


def emit_node(node: str, state: str, text: str) -> None:
    """Announce that a component became active, finished, or failed."""
    _write(node_event(node, state, text))


def emit_edge(src: str, dst: str) -> None:
    """Announce that the request moved from ``src`` to ``dst``."""
    _write(edge_event(src, dst))


def short_error(error: BaseException) -> str:
    """One-line description of a failure, suitable for a card."""
    text = str(error)
    status = getattr(error, "status_code", None)
    lowered = text.lower()
    rate_limited = "rate limit" in lowered or "rate_limit" in lowered or "ratelimit" in lowered
    if status == 429 or (rate_limited and re.search(r"\b429\b", text)):
        return "429 rate limit · quota reached"
    return f"{type(error).__name__}: {text}"
