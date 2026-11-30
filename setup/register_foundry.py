"""Register a Claude deployment on Azure Foundry as a Unity Gateway model provider service.

Run this once on your workspace to plug in your own Foundry-hosted Claude. It creates the
provider the agents call through the gateway's native Anthropic route.

Usage:
  export FOUNDRY_BASE_URL=https://<resource>.services.ai.azure.com
  export FOUNDRY_DEPLOYMENT=<claude deployment name>
  export FOUNDRY_API_KEY=<key>            # read from the environment, never written to disk
  uv run python setup/register_foundry.py --profile <profile> --catalog <catalog> --schema <schema> \
      --name foundry_claude

Then put the printed provider_service and your deployment name in config/models.json, and run
setup/grants.py so the deployed app may call the provider.

FOUNDRY_BASE_URL must be the resource root. The gateway appends /anthropic/v1/messages itself;
a base URL ending in /anthropic returns 404 from Foundry.
"""

import argparse
import os

from _common import client


def provider_config(base_url: str, deployment: str, api_key: str) -> dict:
    """The request body for a Microsoft Foundry provider exposing one Claude deployment."""
    return {
        "config": {
            "provider_type": "EXTERNAL_MODEL_PROVIDER_TYPE_MICROSOFT_FOUNDRY",
            "microsoft_foundry": {"direct": {"base_url": base_url, "api_key": {"plaintext": api_key}}},
            "allow_all_targets": False,
            "targets": [{"model": deployment, "native_api_types": ["anthropic/v1/messages"]}],
        }
    }


def normalise_base_url(base_url: str) -> str:
    base_url = base_url.strip().rstrip("/")
    if base_url.endswith("/anthropic"):
        print("Note: removing the trailing /anthropic from FOUNDRY_BASE_URL (the gateway adds it).")
        base_url = base_url[: -len("/anthropic")]
    return base_url


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", default=None)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--name", default="foundry_claude", help="Name of the provider service to create")
    args = parser.parse_args()

    missing = [v for v in ("FOUNDRY_BASE_URL", "FOUNDRY_DEPLOYMENT", "FOUNDRY_API_KEY") if not os.getenv(v)]
    if missing:
        raise SystemExit(f"Set these environment variables first: {', '.join(missing)}")
    base_url = normalise_base_url(os.environ["FOUNDRY_BASE_URL"])
    deployment = os.environ["FOUNDRY_DEPLOYMENT"]
    full_name = f"{args.catalog}.{args.schema}.{args.name}"
    path = "/api/2.1/unity-catalog/model-provider-services"

    w = client(args.profile)
    body = provider_config(base_url, deployment, os.environ["FOUNDRY_API_KEY"])
    try:
        w.api_client.do(
            "POST",
            path,
            query={"parent": f"schemas/{args.catalog}.{args.schema}", "model_provider_service_id": args.name},
            body=body,
        )
    except Exception as error:
        # The create call can report an error after the provider was created: read it back.
        print(f"Create returned an error ({type(error).__name__}); reading the provider back.")
    try:
        w.ai_gateway.get_model_provider_service(name=f"model-provider-services/{full_name}")
    except Exception as error:
        raise SystemExit(
            f"Provider {full_name} was not created ({type(error).__name__}).\n"
            "You can also create it with the CLI: databricks ai-gateway create-model-provider-service --help"
        ) from error

    print(f"Provider service ready: {full_name}")
    print("Add this entry to config/models.json:")
    print(
        '  {"id": "foundry-claude", "label": "Claude · Azure Foundry", "route": "native_anthropic",\n'
        f'   "model": "{deployment}", "provider_service": "{full_name}"}}'
    )
    print("Then run: uv run python setup/grants.py --profile <profile>")


if __name__ == "__main__":
    main()
