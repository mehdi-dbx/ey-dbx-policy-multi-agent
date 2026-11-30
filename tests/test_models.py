import json

from types import SimpleNamespace

import pytest

from agent import models
from agent.models import ModelEntry, RoutedChatDatabricks, build_chat_model, parse_models

RAW = [
    {"id": "a", "label": "A", "route": "unified", "model": "system.ai.a"},
    {"id": "b", "label": "B", "route": "native_anthropic", "model": "deploy-b",
     "provider_service": "cat.sch.prov"},
]


@pytest.fixture
def models_file(tmp_path, monkeypatch):
    path = tmp_path / "models.json"
    path.write_text(json.dumps(RAW))
    monkeypatch.setenv("MODELS_FILE", str(path))
    return path


def _client():
    # Stands in for a WorkspaceClient: only host and authenticate() are read. A real client would
    # contact the workspace when it is built.
    config = SimpleNamespace(
        host="https://example.cloud.databricks.com/",
        authenticate=lambda: {"Authorization": "Bearer not-a-real-token"},
    )
    return SimpleNamespace(config=config)


def test_default_is_first_entry(models_file):
    assert models.resolve(None).id == "a"
    assert models.load_models()[0].id == "a"


def test_unknown_model_id_falls_back_to_default(models_file):
    assert models.resolve("does-not-exist").id == "a"
    assert models.resolve("b").id == "b"


def test_model_entries_come_from_config(models_file):
    assert [(e.id, e.route) for e in models.load_models()] == [("a", "unified"), ("b", "native_anthropic")]


def test_shipped_models_file_is_valid_and_has_both_routes(monkeypatch):
    monkeypatch.delenv("MODELS_FILE", raising=False)
    assert {e.route for e in models.load_models()} == {"unified", "native_anthropic"}


def test_unified_entry_builds_gateway_chat_model(monkeypatch):
    built = {}

    def fake_chat(**kwargs):
        built.update(kwargs)
        return "unified-model"

    monkeypatch.setattr(models, "RoutedChatDatabricks", fake_chat)
    client = _client()
    assert build_chat_model(parse_models(RAW)[0], client) == "unified-model"
    assert built == {"endpoint": "system.ai.a", "workspace_client": client, "use_ai_gateway": True}
    assert issubclass(RoutedChatDatabricks, models.ChatDatabricks)


def test_native_entry_uses_anthropic_route_and_provider_header():
    from langchain_anthropic import ChatAnthropic

    model = build_chat_model(parse_models(RAW)[1], _client())
    assert isinstance(model, ChatAnthropic)
    assert model.model == "deploy-b"
    assert model.anthropic_api_url == "https://example.cloud.databricks.com/ai-gateway/anthropic"
    headers = model.default_headers
    assert headers["Databricks-Model-Provider-Service"] == "cat.sch.prov"
    assert headers["Authorization"] == "Bearer not-a-real-token"


def test_native_entry_without_provider_is_rejected():
    with pytest.raises(ValueError, match="provider_service"):
        parse_models([{"id": "x", "label": "X", "route": "native_anthropic", "model": "m"}])


def test_unknown_route_and_duplicate_ids_are_rejected():
    with pytest.raises(ValueError, match="route"):
        parse_models([{"id": "x", "label": "X", "route": "carrier-pigeon", "model": "m"}])
    with pytest.raises(ValueError, match="unique"):
        parse_models([RAW[0], RAW[0]])


def test_route_labels():
    assert ModelEntry("a", "A", "unified", "m").route_label == "unified route · system.ai"
    assert ModelEntry("b", "B", "native_anthropic", "m", "c.s.p").route_label == "native Anthropic route · c.s.p"
