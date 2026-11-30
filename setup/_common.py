"""Shared helpers for the setup scripts."""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.service.sql import StatementParameterListItem, StatementState  # noqa: E402

from agent.config import settings  # noqa: E402


def base_parser(description: str) -> argparse.ArgumentParser:
    defaults = settings()
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--profile", default=None, help="Databricks CLI profile")
    parser.add_argument("--catalog", default=defaults.catalog)
    parser.add_argument("--schema", default=defaults.schema)
    parser.add_argument("--warehouse-id", default=defaults.warehouse_id or None,
                        help="SQL warehouse for the setup statements (default: pick one)")
    return parser


def client(profile: str | None) -> WorkspaceClient:
    return WorkspaceClient(profile=profile) if profile else WorkspaceClient()


def resolve_warehouse(w: WorkspaceClient, warehouse_id: str | None) -> str:
    """The SQL warehouse to run setup statements on.

    Uses ``warehouse_id`` when it exists on this workspace. Otherwise picks one: a running
    serverless warehouse first, then any serverless one, then any warehouse.
    """
    warehouses = list(w.warehouses.list())
    if warehouse_id and any(x.id == warehouse_id for x in warehouses):
        return warehouse_id
    if not warehouses:
        raise SystemExit("No SQL warehouse on this workspace. Create one, or pass --warehouse-id.")
    if warehouse_id:
        print(f"Warehouse {warehouse_id} not found on this workspace; picking another.")
    ranked = sorted(
        warehouses,
        key=lambda x: (not x.enable_serverless_compute, str(x.state) != "State.RUNNING"),
    )
    print(f"Using SQL warehouse {ranked[0].name} ({ranked[0].id})")
    return ranked[0].id


def run_sql(w: WorkspaceClient, warehouse_id: str, statement: str, params: dict | None = None):
    """Run one statement on the warehouse and return its rows. Waits for a stopped warehouse."""
    parameters = [StatementParameterListItem(name=k, value=v) for k, v in (params or {}).items()]
    response = w.statement_execution.execute_statement(
        warehouse_id=warehouse_id, statement=statement, parameters=parameters, wait_timeout="50s"
    )
    deadline = time.time() + 600
    while response.status.state in (StatementState.PENDING, StatementState.RUNNING):
        if time.time() > deadline:
            raise TimeoutError(f"Statement still running after 10 minutes: {statement[:80]}")
        time.sleep(3)
        response = w.statement_execution.get_statement(response.statement_id)
    if response.status.state != StatementState.SUCCEEDED:
        message = response.status.error.message if response.status.error else response.status.state
        raise RuntimeError(f"SQL failed: {message}\n{statement}")
    return response.result.data_array if response.result and response.result.data_array else []
