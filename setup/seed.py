"""Create the blueprint's schema, the fictional policies table and the two tool functions.

Usage: uv run python setup/seed.py --profile <profile> [--catalog C] [--schema S] [--warehouse-id W]
                                   [--replace-functions]

Safe to run again, and it keeps existing grants: the table is created once and its rows
overwritten; the functions are created once. Replacing a function drops the grants on it, so
that only happens with --replace-functions (run setup/grants.py afterwards).
"""

from _common import base_parser, client, resolve_warehouse, run_sql
from policies import POLICIES


def main() -> None:
    parser = base_parser(__doc__)
    parser.add_argument("--replace-functions", action="store_true",
                        help="Redefine the two functions (drops the grants on them)")
    args = parser.parse_args()
    w = client(args.profile)
    fq = f"{args.catalog}.{args.schema}"
    warehouse_id = resolve_warehouse(w, args.warehouse_id)
    sql = lambda statement, params=None: run_sql(w, warehouse_id, statement, params)  # noqa: E731
    create_function = "CREATE OR REPLACE FUNCTION" if args.replace_functions else "CREATE FUNCTION IF NOT EXISTS"

    print(f"Creating schema {fq} (starts the warehouse if it is stopped)")
    sql(f"CREATE SCHEMA IF NOT EXISTS {fq}")

    print(f"Creating table {fq}.policies")
    sql(
        f"CREATE TABLE IF NOT EXISTS {fq}.policies ("
        "policy_id STRING, title STRING, persona STRING, country STRING, version STRING, body STRING) "
        "COMMENT 'Fictional policies for the Policy Platform blueprint'"
    )
    sql(f"TRUNCATE TABLE {fq}.policies")  # rows are replaced; the table and its grants stay
    for policy in POLICIES:
        sql(
            f"INSERT INTO {fq}.policies VALUES (:policy_id, :title, :persona, :country, :version, :body)",
            policy,
        )
    print(f"Wrote {len(POLICIES)} policies")

    print("Creating functions list_policies and get_policy")
    sql(
        f"""{create_function} {fq}.list_policies(
            persona STRING DEFAULT NULL COMMENT 'Core, Pilot, Crew, Technical or Executive. Omit to list all personas.')
        RETURNS TABLE (policy_id STRING, title STRING, persona STRING)
        COMMENT 'List the ids and titles of the published policies, optionally for one persona.'
        RETURN SELECT p.policy_id, p.title, p.persona FROM {fq}.policies p
               WHERE list_policies.persona IS NULL OR lower(p.persona) = lower(list_policies.persona)
               ORDER BY p.policy_id"""
    )
    sql(
        f"""{create_function} {fq}.get_policy(
            policy_id STRING COMMENT 'Policy id such as POL-005')
        RETURNS TABLE (policy_id STRING, title STRING, persona STRING, version STRING, body STRING)
        COMMENT 'Return the full text of one published policy by id.'
        RETURN SELECT p.policy_id, p.title, p.persona, p.version, p.body FROM {fq}.policies p
               WHERE p.policy_id = get_policy.policy_id"""
    )

    count = sql(f"SELECT count(*) FROM {fq}.policies")[0][0]
    pilots = sql(f"SELECT policy_id, title FROM {fq}.list_policies('Pilot')")
    one = sql(f"SELECT policy_id, title FROM {fq}.get_policy('POL-005')")
    print(f"Rows in policies: {count}")
    print(f"list_policies('Pilot'): {pilots}")
    print(f"get_policy('POL-005'): {one}")
    if int(count) != len(POLICIES) or len(pilots) != 4 or len(one) != 1:
        raise SystemExit("Seed check failed")
    print("Seed OK")


if __name__ == "__main__":
    main()
