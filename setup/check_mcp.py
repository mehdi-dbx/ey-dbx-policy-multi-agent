"""List and call the policy tools through the workspace MCP endpoint.

Usage: uv run python setup/check_mcp.py --profile <profile> [--catalog C] [--schema S]
Exits non-zero when a tool is missing or a call fails.
"""

from _common import base_parser, client

from databricks_mcp import DatabricksMCPClient


def main() -> None:
    args = base_parser(__doc__).parse_args()
    w = client(args.profile)
    url = f"{w.config.host.rstrip('/')}/api/2.0/mcp/functions/{args.catalog}/{args.schema}"
    print(f"MCP server: {url}")
    mcp = DatabricksMCPClient(server_url=url, workspace_client=w)
    names = [tool.name for tool in mcp.list_tools()]
    print(f"Tools: {names}")
    by_short = {name.split("__")[-1]: name for name in names}
    for required in ("list_policies", "get_policy"):
        if required not in by_short:
            raise SystemExit(f"Missing tool: {required}")
    for short, arguments in (("list_policies", {"persona": "Pilot"}), ("get_policy", {"policy_id": "POL-005"})):
        result = mcp.call_tool(by_short[short], arguments)
        if getattr(result, "isError", False):
            raise SystemExit(f"{short} returned an error: {result}")
        text = " ".join(getattr(block, "text", "") for block in result.content)
        print(f"{short}({arguments}) -> {text[:300]}")
    print("MCP OK")


if __name__ == "__main__":
    main()
