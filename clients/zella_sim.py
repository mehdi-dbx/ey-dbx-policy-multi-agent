"""Zella simulator: an outside system calling the Policy Query Agent directly.

Usage:
  uv run python clients/zella_sim.py --url <app-url> "What is the layover accommodation policy?"

Against a deployed app, authenticate as a service principal that has CAN USE on the app:
  export DATABRICKS_HOST=https://<workspace>  DATABRICKS_CLIENT_ID=...  DATABRICKS_CLIENT_SECRET=...
(Personal access tokens do not work for Databricks Apps.) Use --profile to call with a CLI
profile instead. Against http://localhost:8000 (agentbricks dev) no authentication is sent.

Each call is stateless: a new session id, no actor, entry "policy_query". Run it twice to see
that the second call knows nothing about the first.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid


def auth_headers(url: str, profile: str | None) -> dict[str, str]:
    """OAuth headers for a deployed app; none for a local dev server."""
    if url.startswith(("http://localhost", "http://127.0.0.1")):
        return {}
    from databricks.sdk import WorkspaceClient

    client = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
    return client.config.authenticate()


def answer_text(result: dict) -> str:
    """The last assistant text in an invocation result."""
    output = result.get("output") or {}
    items = output.get("output") if isinstance(output, dict) else output
    for item in reversed(items or []):
        if not isinstance(item, dict) or item.get("type") not in ("ai", "AIMessageChunk"):
            continue
        content = item.get("content")
        if isinstance(content, list):
            content = "".join(
                block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"
            )
        if content:
            return content
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--url", required=True, help="App URL, or http://localhost:8000")
    parser.add_argument("--model", default=None, help="Model entry id from config/models.json")
    parser.add_argument("--profile", default=None, help="Databricks CLI profile (instead of a service principal)")
    args = parser.parse_args()

    payload = {
        "id": str(uuid.uuid4()),
        "session_id": str(uuid.uuid4()),  # a throwaway id: nothing is kept between calls
        "input": {"messages": [{"role": "user", "content": args.question}], "entry": "policy_query"},
    }
    if args.model:
        payload["input"]["model"] = args.model
    request = urllib.request.Request(
        f"{args.url.rstrip('/')}/api/invocations",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **auth_headers(args.url, args.profile)},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f"HTTP {error.code}: {error.read().decode()[:500]}")
    print(f"status: {result.get('status')}")
    if result.get("error"):
        sys.exit(f"error: {result['error']}")
    print(answer_text(result) or json.dumps(result)[:1000])


if __name__ == "__main__":
    main()
