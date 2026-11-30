"""Model entries and the chat model behind each one.

Two ways to reach a model through Unity Gateway, chosen per entry in ``config/models.json``:

- ``unified``: the gateway's unified route (``/ai-gateway/mlflow/v1``). Used for model services
  served by Databricks (``system.ai.*``). The gateway translates the request for the model.
- ``native_anthropic``: the gateway's native Anthropic route (``/ai-gateway/anthropic``). Used for
  Claude hosted on Azure Foundry and registered as a model provider service. The gateway
  authenticates and forwards the Anthropic Messages request as it is.

Newer Claude models on Foundry reject the ``temperature`` the unified route adds, so Foundry
entries must use the native route.
"""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks_langchain import ChatDatabricks
from langchain.agents.middleware import wrap_model_call
from langchain_core.language_models import BaseChatModel

from agent.config import settings
from agent.events import emit_node, short_error
from databricks_agentkit import workspace_headers
from databricks_agentkit.langgraph.messages import gateway_messages

ROUTES = ("unified", "native_anthropic")
ANTHROPIC_MAX_TOKENS = 1024


@dataclass(frozen=True)
class ModelEntry:
    id: str
    label: str
    route: str
    model: str
    provider_service: str | None = None

    @property
    def route_label(self) -> str:
        if self.route == "unified":
            return "unified route · system.ai"
        return f"native Anthropic route · {self.provider_service}"


def parse_models(raw: Any) -> list[ModelEntry]:
    """Validate the content of the models file and return its entries, default first."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("models file must be a non-empty JSON list")
    entries: list[ModelEntry] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("each model entry must be an object")
        missing = [key for key in ("id", "label", "route", "model") if not item.get(key)]
        if missing:
            raise ValueError(f"model entry is missing {missing}: {item}")
        if item["route"] not in ROUTES:
            raise ValueError(f"model {item['id']!r}: route must be one of {ROUTES}")
        if item["route"] == "native_anthropic" and not item.get("provider_service"):
            raise ValueError(f"model {item['id']!r}: native_anthropic needs provider_service")
        entries.append(
            ModelEntry(
                id=item["id"],
                label=item["label"],
                route=item["route"],
                model=item["model"],
                provider_service=item.get("provider_service"),
            )
        )
    ids = [entry.id for entry in entries]
    if len(set(ids)) != len(ids):
        raise ValueError("model ids must be unique")
    return entries


@lru_cache(maxsize=4)
def _load(path: str) -> tuple[ModelEntry, ...]:
    return tuple(parse_models(json.loads(Path(path).read_text())))


def load_models() -> list[ModelEntry]:
    """The model entries from the configured models file. The first entry is the default."""
    return list(_load(str(settings().models_file)))


def resolve(model_id: str | None) -> ModelEntry:
    """The entry for ``model_id``; the default entry when it is missing or unknown."""
    entries = load_models()
    for entry in entries:
        if entry.id == model_id:
            return entry
    return entries[0]


class RoutedChatDatabricks(ChatDatabricks):
    """ChatDatabricks that forwards account-host workspace routing to its OpenAI clients."""

    def _get_client_kwargs(self) -> dict[str, Any]:
        kwargs = super()._get_client_kwargs()
        if headers := workspace_headers():
            kwargs["default_headers"] = headers
        return kwargs

    def _prepare_inputs(self, messages: list[Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
        # Send Claude 5.x reasoning (and its signature) back to the model on the next turn.
        return super()._prepare_inputs(gateway_messages(messages), *args, **kwargs)


def build_chat_model(entry: ModelEntry, workspace_client: WorkspaceClient) -> BaseChatModel:
    """The chat model for ``entry``, on the gateway route the entry declares.

    Built once per request, so the Databricks token placed in the native route's headers is
    fresh for that request.
    """
    if entry.route == "unified":
        # use_ai_gateway routes to `<host>/ai-gateway/mlflow/v1`; `model` is a model service name.
        return RoutedChatDatabricks(
            endpoint=entry.model, workspace_client=workspace_client, use_ai_gateway=True
        )
    from langchain_anthropic import ChatAnthropic

    host = workspace_client.config.host.rstrip("/")
    return ChatAnthropic(
        model=entry.model,  # the Foundry deployment name
        base_url=f"{host}/ai-gateway/anthropic",
        api_key="unused",  # the gateway authenticates with the Databricks token below
        max_tokens=ANTHROPIC_MAX_TOKENS,
        default_headers={
            **workspace_client.config.authenticate(),
            "Databricks-Model-Provider-Service": entry.provider_service,
        },
    )


@contextmanager
def announce_model(entry: ModelEntry):
    """Light the Model card around one model call, and mark it failed if the call raises."""
    emit_node("model", "active", entry.label)
    try:
        yield
    except Exception as error:
        emit_node("model", "error", short_error(error))
        raise
    emit_node("model", "done", entry.route_label)


def make_model_announcer(entry: ModelEntry, agent_name: str):
    """Middleware that announces every model call an agent makes."""

    async def announce(request, handler):
        with announce_model(entry):
            return await handler(request)

    announce.__name__ = f"{agent_name}_model_announcer"
    return wrap_model_call(announce)
