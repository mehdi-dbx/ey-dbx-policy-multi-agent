# Policy Platform — blueprint

A small Databricks app that shows, while it runs, how a multi-agent policy platform is wired on
Databricks. You chat on the right; on the left, a canvas of cards lights up as your request
travels: orchestrator, agents, model, MCP tools, policy repository, saved conversation, memory.
Each card names the file and function that does the work.

It is a teaching tool for builders. The agents are deliberately simple and the policies are
fictional. What matters is the wiring, and that you can deploy it, read it and change it.

## 1. What it shows

| You do | You see | Where it is built |
|---|---|---|
| Ask what a policy says | Orchestrator classifies the intent, hands over to the Policy Query Agent, which calls two tools over MCP and answers from the policy it read | `agent/orchestrator.py`, `agent/policy_query.py`, `agent/policy_tools.py` |
| Ask to reword a policy | The other branch: Policy Author Agent, which suggests text and saves nothing | `agent/policy_author.py` |
| Ask something off topic | The orchestrator declines; no agent runs | `agent/orchestrator.py` |
| Refresh the page | The conversation comes back from the session store | `agent/agent.py` (`checkpointer()`), `runtime/ui.py` |
| "Remember that…", then a new conversation | Long-term memory written, then recalled, for the signed-in user | `agent/policy_query.py` (`memory_tools`) |
| Click **Send as Zella** | The request enters at the Policy Query Agent, skipping the orchestrator, with no session and no memory | `runtime/adapter.py` (`_entry`), `agent/agent.py` |
| Change the model | Same agents on Claude served by Databricks, or on Claude hosted on Azure Foundry, both through Unity Gateway | `agent/models.py`, `config/models.json` |
| Something fails | The card that failed turns red with the reason | `agent/events.py` |

## 2. Architecture

```mermaid
flowchart TD
    B["Builder<br/>browser"] --> A["One Databricks App<br/>UI + agents"]
    Z["Zella<br/>chatbot"] --> A
    A --> S["Sessions<br/>+ memory"]
    A -->|MCP| T["Policy tools"]
    A -->|LLM calls| G["Unity Gateway"]
    G --> C["Claude<br/>Databricks or Foundry"]
```

Inside the app:

```mermaid
flowchart LR
    U["UI"] --> O["Orchestrator<br/>classify"]
    O -->|query| Q["Policy Query<br/>Agent"]
    O -->|author| P["Policy Author<br/>Agent"]
    O -->|other| N["Declines"]
    Z["Zella"] --> Q
```

- **One app:** UI on `GET /`, agents on `POST /api/invocations`, hosted on Agent Runtime.
- **Orchestrator:** a LangGraph graph; one model call classifies the request, then hands over.
- **Zella:** enters at the Policy Query Agent and skips the orchestrator (`input.entry`).
- **Sessions + memory:** managed stores on Lakebase, used on the UI path only.
- **Policy tools:** `list_policies` and `get_policy`, two Unity Catalog functions served by the
  workspace MCP endpoint `/api/2.0/mcp/functions/<catalog>/<schema>`. They read the `policies` table.
- **Unity Gateway:** unified route for Claude served by Databricks, native Anthropic route for
  Claude on Azure Foundry.
- **Tracing:** MLflow, one trace per request.

How this maps to the target architecture of the Solution Intent:

| Target architecture | In this blueprint |
|---|---|
| Policy Platform UI | The app's page |
| Orchestrator Agent | LangGraph graph with an intent classifier |
| Policy Query Agent, Policy Author Agent | Two LangGraph agents, run as sub-graphs of the orchestrator, in the same app |
| Published Policy Repo | A Unity Catalog table of fictional policies, read through two functions |
| Zella → Policy Query Agent | A direct entry on the same endpoint (`input.entry`), plus a simulator script |
| Models hosted on Azure Foundry | A model entry that calls a Foundry Claude through Unity Gateway |
| Governance, logging | MLflow tracing |
| Approval Assistant, approval workflows, DocuSign, Exception Repository, ingestion and knowledge graph | Greyed cards. Not built |

Why one app: every Databricks App has its own always-on compute. Here the agents are separate
modules in one app; section 9 says what changes if you later give one its own app.

## 3. Prerequisites

On the workspace:

- Databricks Apps, and Lakebase (the agent server keeps its run state there; so do the managed
  session and memory stores).
- Two previews, enabled by a workspace admin (Settings > Previews):
  **Agent Memory Sessions** and **Managed MCP Servers**. A newly enabled preview can take a few
  minutes to take effect.
- A tool-calling model service in `system.ai` (default: `system.ai.claude-sonnet-5-5`).
- A catalog where you can create a schema, and a serverless SQL warehouse.

On your machine:

- Databricks CLI, `uv`, Python 3.11 or later.
- Agent Bricks CLI: `uv tool install --python 3.12 databricks-agentbricks`
  (built with CLI 0.10.0 and library 0.11.0; the CLI is in Beta and may change).

## 4. Deploy

```mermaid
flowchart LR
    S1["1. Seed<br/>policies"] --> S2["2. Check<br/>MCP"] --> S3["3. Deploy<br/>app"] --> S4["4. Grants"] --> S5["5. App URL"]
```

```bash
databricks auth login --host https://<your-workspace> --profile <profile>
./deploy.sh <profile> <catalog> [schema] [sql-warehouse-id]     # schema defaults to policy_blueprint
```

`deploy.sh` records the catalog and schema in `config/policy.json` (the deployed app reads that
file), seeds the fictional policies and the two tool functions, checks them through MCP, deploys
the app, grants the app's service principal access, and prints the app URL. Without a warehouse
id the setup scripts pick a SQL warehouse, serverless first. It is safe to run again: the seed
keeps existing grants.

Before the first deploy on your workspace:

- Choose your own deployment name in `agent.toml` (`deployment_name`, at most 17 characters) if
  `policy-blueprint` is taken. The memory store, session store and tracing experiment named in
  `agent.toml` are created on your workspace by the deploy.
- `agentbricks deploy` rewrites `app.yaml` with the values of the workspace it deploys to
  (experiment id, store names, run-state database). The file shipped here is the clean template;
  do not copy a generated `app.yaml` from one workspace to another.

The first deploy takes about three minutes. The app bills while it runs:
`agentbricks deployments stop agent-bricks-policy-blueprint` when you are done.

## 5. Using your own Claude on Azure Foundry

```mermaid
flowchart LR
    A["Agents"] --> M["agent/models.py<br/>picks the route"]
    M -->|unified| D["Claude<br/>Databricks"]
    M -->|native Anthropic| P["Provider<br/>service"] --> F["Claude<br/>Azure Foundry"]
```

The Foundry entry shipped in `config/models.json` points to a test deployment that will not
exist on your workspace. To plug in yours:

1. On Azure, deploy a Claude model in Foundry (see Microsoft's "Deploy and use Claude models in
   Microsoft Foundry"). Note the resource URL, the deployment name and a key.
2. Register it in Unity Gateway:

   ```bash
   export FOUNDRY_BASE_URL=https://<resource>.services.ai.azure.com   # the resource root
   export FOUNDRY_DEPLOYMENT=<deployment name>
   export FOUNDRY_API_KEY=<key>
   uv run python setup/register_foundry.py --profile <profile> --catalog <catalog> --schema <schema>
   ```

3. Put the printed `provider_service` and your deployment name in the `foundry-claude` entry of
   `config/models.json`.
4. `uv run python setup/grants.py --profile <profile>` so the app may call the provider, then
   redeploy.

Things to know:

- **The base URL is the resource root.** The gateway appends `/anthropic/v1/messages`. A base URL
  ending in `/anthropic` gets a 404 from Foundry.
- **Foundry models use the gateway's native Anthropic route**, not the unified route. The unified
  route adds a `temperature` parameter that newer Claude models reject. `agent/models.py` picks
  the route from the entry, so the agents do not change.
- **Throughput is the capacity of your Foundry deployment.** One question makes three to five
  model calls. A capacity-1 deployment allows one request per minute: the first call works, the
  next returns HTTP 429, and the Model card turns red with "429 rate limit". That is the expected
  behaviour of this blueprint on an under-provisioned deployment.
- `setup/register_foundry.py` was written from the shape of a working provider but was not run
  end to end during the build. If it fails, the same provider can be created with
  `databricks ai-gateway create-model-provider-service --help`.

## 6. Run locally

```bash
cp .env.example .env        # set DATABRICKS_CONFIG_PROFILE
agentbricks dev             # http://localhost:8000
uv run pytest
```

Locally the conversation is kept in the server process and long-term memory is off, unless you
set `AGENT_SESSION_STORE` and `AGENT_MEMORY_STORE` in `.env` to existing stores. Refresh and
memory are best shown on the deployed app.

## 7. Tour of the code, in the order a request travels

| File | What it does |
|---|---|
| `ui/app.js` | Sends the message to `/api/invocations` with `stream: true` and reads the event stream. `sendText` is the entry point; `handleEvent` hands every event to the canvas queue |
| `ui/canvas.js`, `ui/cards.js` | The canvas. `cards.js` is data: one card per component. `canvas.js` plays events in order with a minimum time on screen |
| `runtime/main.py` | Creates the `DurableAgentServer`, registers the `invoke` and `recover` hooks, installs the UI |
| `runtime/adapter.py` | Translates between the server and the agent. Reads `session_id`, `actor`, `model`, `entry`; turns the graph's stream into events (`_serialize_events`) |
| `agent/agent.py` | `create_agent_graph` builds the graph for one request; `run_agent` runs it and yields stream items. No dependency on the server |
| `agent/orchestrator.py` | The Orchestrator: `classify` (one model call returning one word), then a conditional edge to an agent |
| `agent/policy_query.py`, `agent/policy_author.py` | The two agents: a prompt, tools, and middleware that announces their steps |
| `agent/models.py` | Model entries and the chat model for each gateway route |
| `agent/mcps.py`, `agent/policy_tools.py` | The MCP server (the workspace endpoint for the schema's functions) and the announcer around every tool call |
| `agent/events.py` | The canvas events. The only place a card state is decided |
| `agent/config.py` | Settings read from the environment |
| `runtime/ui.py` | Serves the page and the small APIs it needs (signed-in user, saved conversations, memory entries, model list) |
| `setup/` | `seed.py`, `check_mcp.py`, `grants.py`, `register_foundry.py`, `teardown.py` |
| `clients/zella_sim.py` | An outside caller, as Zella would be |

Design choices worth knowing:

- **Agents as sub-graphs.** The two agents are nodes of the orchestrator graph. `run_agent`
  streams with `subgraphs=True`; without it the agents' text and canvas events never reach the
  stream.
- **The classifier's word is not chat.** It is written to `route`, never to `messages`, and the
  adapter only turns an agent's own model output into chat text.
- **Policy tools are Unity Catalog functions.** The workspace exposes a schema's functions as MCP
  tools, so there is no MCP server to host. The agent lists policies and reads one; there is no
  text search, because with twenty policies the model can choose from the list.
- **Missing tools fail loudly.** If the MCP endpoint does not offer both tools (wrong catalog or
  schema, missing grant), the request fails and the Policy tools card says why.
- **A model change starts a new conversation**, so a conversation never mixes messages produced
  through two different gateway routes.

## 8. The event contract

```mermaid
flowchart LR
    C["Agent code<br/>emits an event"] --> S["Event stream"] --> Q["Browser queue"] --> K["Card<br/>lights up"]
```

The canvas is driven only by events the running code emits (`agent/events.py`):

```json
{"type": "node", "node": "orchestrator", "state": "active", "text": "Classifying intent"}
{"type": "edge", "from": "orchestrator", "to": "policy_query"}
```

- `node` is one of: `ui`, `zella`, `orchestrator`, `policy_query`, `policy_author`,
  `policy_tools`, `policy_repo`, `sessions`, `memory`, `model`. An unknown name raises an error.
- `state` is `active`, `done` or `error`. `text` is one line.
- They travel on LangGraph's custom stream; the adapter forwards them next to the `delta` and
  `message` events of the chat.
- A test keeps the card ids of `ui/cards.js` equal to this list, and another checks that the
  file and function printed on each card exist.

## 9. How to extend

- **Add a tool.** Create a function in the policy schema with a clear `COMMENT` (it becomes the
  tool description). It appears through MCP on the next request. Grant the app `EXECUTE` on it.
- **Add an agent.** Create `agent/<name>.py` like `policy_author.py`. Add a route word to
  `CLASSIFY_PROMPT` and `ROUTES`, a node and a branch in `build_orchestrator`, build it in
  `create_agent_graph`, add its name to `NODES` in `agent/events.py` and to `_SILENT_NODES` in
  `runtime/adapter.py`, and add a card and an edge in `ui/cards.js`. The tests tell you if a
  card and a node name disagree.
- **Add or change a model.** Edit `config/models.json`. `route` is `unified` for a `system.ai`
  model service, `native_anthropic` for a Claude registered as a model provider service.
- **Replace the fictional policies.** Edit `setup/policies.py` and run `setup/seed.py`, or point
  the two functions at your own table.
- **Give an agent its own app later.** It becomes its own Agent Bricks project with its own
  service principal and compute. The orchestrator then reaches it over HTTP instead of as a
  graph node, and the target app must grant the caller `CAN USE`. Do it when an agent needs its
  own scaling, release cycle or permissions; until then a module boundary costs nothing.

## 10. The Zella path

```mermaid
flowchart LR
    Z["Zella<br/>service principal"] -->|OAuth| E["/api/invocations<br/>entry: policy_query"] --> Q["Policy Query<br/>Agent"] --> T["Policy tools"]
```

Zella is the employee chatbot. In the target architecture it reaches the Policy Query Agent
directly. Here that is one field on the same endpoint:

```json
{"id": "<uuid>", "session_id": "<uuid>", "input": {"messages": [...], "entry": "policy_query"}}
```

- The orchestrator is skipped, no memory tools are attached, and nothing is saved: Zella keeps
  its own conversation state.
- From outside, call as a service principal with OAuth (personal access tokens do not work for
  Databricks Apps). The service principal needs `CAN USE` on the app:

  ```bash
  export DATABRICKS_HOST=https://<workspace> DATABRICKS_CLIENT_ID=... DATABRICKS_CLIENT_SECRET=...
  uv run python clients/zella_sim.py --url <app-url> "What is the layover accommodation policy?"
  uv run python clients/zella_sim.py --url <app-url> "What did I just ask?"   # no memory of the first call
  ```

- The employee's identity is not enforced on this path. A real integration needs an agreed way
  for Zella to assert on whose behalf it calls.

## 11. Identity and limits

- Everything runs as the app's service principal: model calls, MCP tools, stores. There is no
  per-user data access and no row-level security in this version.
- Memory is partitioned by `actor`. The page sends the signed-in user's email, but `actor` is a
  field of the request: any caller of `/api/invocations` can name any actor and read that
  actor's memory. It separates users; it is not access control. The store is the security
  boundary, and the memory pane lets you browse another actor's entries.
- The chat column is the template's chat app, restyled. Its events log, tools pane, memory
  pipeline tab and transport selector are hidden with CSS rather than removed: the script binds
  their elements when it loads. Their code is still in `ui/app.js` and `runtime/ui.py`, and
  `agent/tools/` is the template's (empty) place for local Python tools.
- Built and tested on an AWS-hosted Databricks workspace. Not yet run on Azure Databricks.
- The Agent Bricks CLI and the managed session and memory stores are in Beta.

## 12. Stop, redeploy, remove

```bash
agentbricks deployments stop agent-bricks-policy-blueprint      # stop billing, keep everything
agentbricks deploy                                              # redeploy after a change
agentbricks deployments delete agent-bricks-policy-blueprint    # remove the app
uv run python setup/teardown.py --profile <profile> --yes       # drop the policy schema
```

## 13. Not in this blueprint

Approval Assistant Agent, approval workflows and DocuSign, exception requests and the Exception
Repository, the ingestion pipeline and knowledge graph, row-level security by persona, and
evaluation with LLM judges. The first five appear as greyed cards on the canvas.
