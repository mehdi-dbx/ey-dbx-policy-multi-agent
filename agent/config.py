"""Settings shared by the agent and the setup scripts.

Resolution order for each value: environment variable, then ``config/policy.json``, then the
built-in default. ``deploy.sh`` writes ``config/policy.json`` from its arguments; the file ships
with the app, so the deployed app and the setup scripts agree on where the policies are.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
POLICY_FILE = PROJECT_ROOT / "config" / "policy.json"
DEFAULTS = {"catalog": "agent_ops_catalog", "schema": "policy_blueprint", "warehouse_id": ""}


@dataclass(frozen=True)
class Settings:
    catalog: str
    schema: str
    warehouse_id: str  # used by the setup scripts only; empty means "pick one"
    models_file: Path

    def mcp_url(self, host: str) -> str:
        """Workspace MCP endpoint exposing the schema's Unity Catalog functions as tools."""
        return f"{host.rstrip('/')}/api/2.0/mcp/functions/{self.catalog}/{self.schema}"


def _from_file() -> dict:
    try:
        data = json.loads(POLICY_FILE.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def settings() -> Settings:
    file_values = _from_file()

    def value(key: str, env: str) -> str:
        return os.getenv(env) or str(file_values.get(key) or "") or DEFAULTS[key]

    models_file = Path(os.getenv("MODELS_FILE", "config/models.json"))
    if not models_file.is_absolute():
        models_file = PROJECT_ROOT / models_file
    return Settings(
        catalog=value("catalog", "POLICY_CATALOG"),
        schema=value("schema", "POLICY_SCHEMA"),
        warehouse_id=value("warehouse_id", "POLICY_WAREHOUSE_ID"),
        models_file=models_file,
    )
