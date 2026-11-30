"""Remove what the blueprint created on the workspace. Nothing is removed without --yes.

Usage: uv run python setup/teardown.py --profile <profile> [--catalog C] [--schema S] [--yes]

Removes the policy schema (table and both functions). It prints the commands for the rest
(app, session store, memory store) instead of running them, and never touches a Foundry
provider or anything on Azure.
"""

from _common import base_parser, client, resolve_warehouse, run_sql


def main() -> None:
    parser = base_parser(__doc__)
    parser.add_argument("--yes", action="store_true", help="Actually drop the schema")
    parser.add_argument("--app", default="agent-bricks-policy-blueprint")
    args = parser.parse_args()
    fq = f"{args.catalog}.{args.schema}"

    print(f"Will drop: schema {fq} with table policies and functions list_policies, get_policy")
    print("Run these yourself for the rest:")
    print(f"  agentbricks deployments delete {args.app}        # app, its service principal, its run-state store")
    print("  agentbricks sessions stores delete <name in agent.toml>")
    print("  agentbricks memory stores delete <store id>")
    if not args.yes:
        print("Nothing removed. Pass --yes to drop the schema.")
        return
    w = client(args.profile)
    run_sql(w, resolve_warehouse(w, args.warehouse_id), f"DROP SCHEMA IF EXISTS {fq} CASCADE")
    print(f"Dropped {fq}")


if __name__ == "__main__":
    main()
