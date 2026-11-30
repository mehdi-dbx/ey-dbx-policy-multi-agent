import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent.parent


def _load(name):
    import sys

    sys.path.insert(0, str(ROOT / "setup"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "setup" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_foundry_provider_config_shape():
    module = _load("register_foundry")
    body = module.provider_config("https://res.services.ai.azure.com", "claude-deploy", "k")
    config = body["config"]
    assert config["provider_type"] == "EXTERNAL_MODEL_PROVIDER_TYPE_MICROSOFT_FOUNDRY"
    assert config["microsoft_foundry"]["direct"] == {
        "base_url": "https://res.services.ai.azure.com", "api_key": {"plaintext": "k"}}
    assert config["targets"] == [{"model": "claude-deploy", "native_api_types": ["anthropic/v1/messages"]}]
    assert config["allow_all_targets"] is False


def test_foundry_base_url_is_the_resource_root():
    module = _load("register_foundry")
    assert module.normalise_base_url("https://res.services.ai.azure.com/anthropic/") == "https://res.services.ai.azure.com"
    assert module.normalise_base_url("https://res.services.ai.azure.com") == "https://res.services.ai.azure.com"


def test_deploy_script_runs_the_four_steps_in_order():
    script = (ROOT / "deploy.sh").read_text()
    order = [script.index(step) for step in (
        "setup/seed.py", "setup/check_mcp.py", "deploy --no-wait", "setup/grants.py")]
    assert order == sorted(order)
    assert "set -euo pipefail" in script


def test_settings_resolution_env_then_file_then_default(monkeypatch, tmp_path):
    import json

    from agent import config

    monkeypatch.delenv("POLICY_CATALOG", raising=False)
    monkeypatch.delenv("POLICY_SCHEMA", raising=False)
    monkeypatch.delenv("POLICY_WAREHOUSE_ID", raising=False)
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({"catalog": "from_file", "schema": "", "warehouse_id": ""}))
    monkeypatch.setattr(config, "POLICY_FILE", path)
    assert config.settings().catalog == "from_file"
    assert config.settings().schema == "policy_blueprint"  # empty in the file: built-in default
    monkeypatch.setenv("POLICY_CATALOG", "from_env")
    assert config.settings().catalog == "from_env"
    assert config.settings().mcp_url("https://h/") == "https://h/api/2.0/mcp/functions/from_env/policy_blueprint"


def test_seed_keeps_grants_unless_asked_to_replace():
    seed = (ROOT / "setup" / "seed.py").read_text()
    assert "CREATE TABLE IF NOT EXISTS" in seed and "CREATE OR REPLACE TABLE" not in seed
    assert "CREATE FUNCTION IF NOT EXISTS" in seed and "--replace-functions" in seed
