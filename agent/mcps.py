"""MCP servers offered to the agents.

The policy tools are Unity Catalog functions. The workspace exposes every function of a schema
as MCP tools at ``/api/2.0/mcp/functions/<catalog>/<schema>``, so no MCP server has to be hosted.
"""

from databricks.sdk import WorkspaceClient
from databricks_langchain import DatabricksMCPServer

from agent.config import settings


def build_mcp_servers(workspace_client: WorkspaceClient) -> list[DatabricksMCPServer]:
    """The MCP servers to offer the agents: the policy tools, called as the app's identity."""
    return [
        DatabricksMCPServer(
            name="policy-tools",
            url=settings().mcp_url(workspace_client.config.host),
            workspace_client=workspace_client,
        ),
    ]
