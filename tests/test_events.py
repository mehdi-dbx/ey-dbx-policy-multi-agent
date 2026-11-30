import pytest

from agent import events


def test_rejects_unknown_node_or_state():
    with pytest.raises(ValueError):
        events.node_event("not_a_card", "active", "x")
    with pytest.raises(ValueError):
        events.node_event("orchestrator", "sleeping", "x")
    with pytest.raises(ValueError):
        events.edge_event("orchestrator", "nowhere")


def test_helpers_are_noops_outside_a_run():
    events.emit_node("orchestrator", "active", "no graph is running")
    events.emit_edge("ui", "orchestrator")


def test_event_shapes_and_text_limit():
    assert events.node_event("model", "done", "ok") == {
        "type": "node", "node": "model", "state": "done", "text": "ok"}
    assert events.edge_event("ui", "orchestrator") == {"type": "edge", "from": "ui", "to": "orchestrator"}
    assert len(events.node_event("model", "active", "x" * 500)["text"]) == events.MAX_TEXT


def test_short_error_names_rate_limits():
    class RateLimited(Exception):
        status_code = 429

    assert events.short_error(RateLimited("nope")) == "429 rate limit · quota reached"
    assert events.short_error(ValueError("bad thing")) == "ValueError: bad thing"


def test_short_error_does_not_call_every_429_digit_a_rate_limit():
    assert events.short_error(RuntimeError("Error code: 429 - rate limit exceeded")) == "429 rate limit · quota reached"
    assert events.short_error(RuntimeError("row 14297 is malformed")).startswith("RuntimeError")
