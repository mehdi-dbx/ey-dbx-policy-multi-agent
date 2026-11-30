#!/usr/bin/env bash
# Deploy the Policy Platform blueprint to a Databricks workspace, in one command.
#
#   ./deploy.sh <databricks-cli-profile> [catalog] [schema] [sql-warehouse-id]
#
# Steps: record where the policies live, seed the fictional policies and the two tool functions,
# check them through MCP, deploy the app, grant the app's service principal access, print the
# app URL. Safe to run again. Without a warehouse id the setup scripts pick a warehouse.
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "usage: ./deploy.sh <databricks-cli-profile> [catalog] [schema] [sql-warehouse-id]" >&2
  exit 2
fi
PROFILE="$1"
cd "$(dirname "$0")"
current() { python3 -c "import json,sys; print(json.load(open('config/policy.json')).get(sys.argv[1], ''))" "$1"; }
CATALOG="${2:-${POLICY_CATALOG:-$(current catalog)}}"
SCHEMA="${3:-${POLICY_SCHEMA:-$(current schema)}}"
WAREHOUSE="${4:-${POLICY_WAREHOUSE_ID:-$(current warehouse_id)}}"
export AGENTBRICKS_DISABLE_AGENT_HINT=1 MLFLOW_DISABLE_AGENT_HINT=1
APP="agent-bricks-$(grep -E '^deployment_name' agent.toml | sed -E 's/.*"(.*)".*/\1/')"
COMMON=(--profile "$PROFILE" --catalog "$CATALOG" --schema "$SCHEMA")
if [ -n "$WAREHOUSE" ]; then COMMON+=(--warehouse-id "$WAREHOUSE"); fi

# The deployed app reads this file to know where the policies are. It ships with the source.
python3 - "$CATALOG" "$SCHEMA" "$WAREHOUSE" <<'PY'
import json, sys
json.dump({"catalog": sys.argv[1], "schema": sys.argv[2], "warehouse_id": sys.argv[3]},
          open("config/policy.json", "w"), indent=2)
open("config/policy.json", "a").write("\n")
PY
echo "==> Policies location recorded in config/policy.json: $CATALOG.$SCHEMA"

echo "==> 1/5 Seeding policies and tool functions in $CATALOG.$SCHEMA"
uv run python setup/seed.py "${COMMON[@]}"

echo "==> 2/5 Checking the policy tools through the workspace MCP endpoint"
uv run python setup/check_mcp.py "${COMMON[@]}"

echo "==> 3/5 Deploying $APP (a first deploy takes about three minutes)"
agentbricks -p "$PROFILE" deploy --no-wait
while true; do
  set +e
  agentbricks -p "$PROFILE" deployments wait "$APP" --timeout 95
  code=$?
  set -e
  if [ "$code" -eq 0 ]; then break; fi
  if [ "$code" -ne 75 ]; then
    echo "Deploy failed. Logs: agentbricks -p $PROFILE deployments logs $APP" >&2
    exit 1
  fi
done

echo "==> 4/5 Granting the app's service principal access to the data and the model provider"
uv run python setup/grants.py "${COMMON[@]}" --app "$APP"

echo "==> 5/5 Done"
agentbricks -p "$PROFILE" deployments get "$APP"
