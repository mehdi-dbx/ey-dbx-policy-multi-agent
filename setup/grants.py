"""Grant the deployed app's service principal what the agents need.

Usage: uv run python setup/grants.py --profile <profile> [--app agent-bricks-policy-blueprint]
                                     [--catalog C] [--schema S] [--warehouse-id W]

Grants, to the app's service principal:
- on the policy data: USE CATALOG, USE SCHEMA, SELECT on the table, EXECUTE on both functions;
- on every Foundry provider in config/models.json (route "native_anthropic"): EXECUTE on the
  model provider service, plus USE CATALOG / USE SCHEMA on its catalog and schema.

Run it after the first deploy (the service principal exists only then). Idempotent.
"""

import json

from _common import base_parser, client, resolve_warehouse, run_sql

from agent.models import load_models


def grant_provider(w, provider: str, principal: str) -> None:
    """Give ``principal`` the right to call a Unity Gateway model provider service."""
    catalog, schema, _name = provider.split(".")
    changes = {"changes": [{"principal": principal, "add": ["EXECUTE"]}]}
    w.api_client.do(
        "PATCH",
        f"/api/2.1/unity-catalog/permissions/model_provider_service/{provider}",
        body=changes,
    )
    for securable, name, privilege in (
        ("catalog", catalog, "USE_CATALOG"),
        ("schema", f"{catalog}.{schema}", "USE_SCHEMA"),
    ):
        w.api_client.do(
            "PATCH",
            f"/api/2.1/unity-catalog/permissions/{securable}/{name}",
            body={"changes": [{"principal": principal, "add": [privilege]}]},
        )


def main() -> None:
    parser = base_parser(__doc__)
    parser.add_argument("--app", default="agent-bricks-policy-blueprint")
    args = parser.parse_args()
    w = client(args.profile)
    principal = w.apps.get(args.app).service_principal_client_id
    if not principal:
        raise SystemExit(f"App {args.app} has no service principal yet. Deploy it first.")
    print(f"App {args.app} runs as service principal {principal}")

    fq = f"{args.catalog}.{args.schema}"
    statements = [
        f"GRANT USE CATALOG ON CATALOG {args.catalog} TO `{principal}`",
        f"GRANT USE SCHEMA ON SCHEMA {fq} TO `{principal}`",
        f"GRANT SELECT ON TABLE {fq}.policies TO `{principal}`",
        f"GRANT EXECUTE ON FUNCTION {fq}.list_policies TO `{principal}`",
        f"GRANT EXECUTE ON FUNCTION {fq}.get_policy TO `{principal}`",
    ]
    warehouse_id = resolve_warehouse(w, args.warehouse_id)
    for statement in statements:
        run_sql(w, warehouse_id, statement)
        print(f"  {statement.replace(principal, '<app>')}")

    for entry in load_models():
        if entry.route != "native_anthropic":
            continue
        try:
            grant_provider(w, entry.provider_service, principal)
            print(f"  EXECUTE on model provider service {entry.provider_service}")
        except Exception as error:  # a missing provider must not undo the data grants
            print(f"  WARNING: could not grant on {entry.provider_service}: {error}")
            print("  The Foundry model entry will fail for the deployed app until this is granted.")
    print("Grants OK")


if __name__ == "__main__":
    main()
