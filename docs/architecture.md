# Architecture: Policy Platform blueprint (teaching app)

> Status: BUILT, 2026-11-27. This describes what is in `app/` and deployed on the development
> workspace. The specification it was built from is the build plan; what was
> run and verified is in the build log kept with the plan.

## 1. Purpose

A small Databricks app for **builders**. They chat; real things happen behind it (orchestration,
agent calls, MCP calls, saved conversation, memory, model calls through Unity Gateway); a canvas
of cards lights up to show what is happening and which file does it.

- It teaches the wiring of Etihad's target architecture (Solution Intent, PDF p.7 and p.10) on
  current Databricks building blocks.
- Agents are simple and the policies are fictional. The hops between components are the content.
- The code is the deliverable: it is meant to be deployed, read and changed by Etihad's team.

## 2. What the builder sees

```
┌─ canvas ───────────────────────────────────────────────┐ ┌─ chat ───────┐
│ ACTORS & CHANNELS    [ Zella ]   [ Policy Platform UI ] │ │ You: ...     │
│ POLICY PLATFORM            [ Orchestrator ]  [ Model ]  │ │ Agent: ...▍  │
│        [ Policy Query ] [ Policy Author ] [ Approval* ] │ │              │
│ STATE & REPOSITORIES                                    │ │ example chips│
│  [ Sessions ] [ Policy tools ] [ Published Policy Repo ]│ │ [ input ]    │
│  [ Memory ]   [ Approval workflows* ] [ Exc.* ][ Ing.* ]│ │ model picker │
└─────────────────────────────────────────────────────────┘ │ Send as Zella│
   * greyed: in the target architecture, not built           └──────────────┘
```

- Each card shows a name, a one-line role, the Databricks technology, and the file and function
  that does the work.
- Card states: at rest, working now (lit, with one live line), visited, failed (red, with the
  reason), not in this blueprint (greyed).
- Cards change only when the running code emits an event. The browser plays events in arrival
  order with a minimum time on screen, so the path is readable.
- The chat shows the conversation only. Tool calls appear on the canvas, not as chat bubbles.

## 3. Scope

| Built and running | Greyed on the canvas (not built) |
|---|---|
| UI: chat + card canvas | Approval Assistant Agent |
| Orchestrator: intent routing (query / author / other) | Policy and Exception Approval workflows, DocuSign |
| Policy Query Agent | Exception Repository |
| Policy Author Agent (suggests, never saves) | Ingestion pipeline and knowledge graph |
| Policy tools over MCP, Published Policy Repo with 20 fictional policies | |
| Sessions (conversation survives a refresh) and memory, for UI users | |
| Zella path: direct entry to the Policy Query Agent, stateless | |
| Two models, switchable live: Claude served by Databricks, Claude on Azure Foundry | |

Not in this version: row-level security by persona, evaluation with LLM judges, enforcement of
the employee identity on the Zella path.

## 4. Mapping the target architecture to Databricks

| Target architecture | In this blueprint | Databricks building block |
|---|---|---|
| UI | Chat + canvas, served by the agent's own app | Static files on the agent server |
| Orchestrator Agent | Graph with an intent classifier | `DurableAgentServer` + LangGraph `StateGraph` |
| Policy Query / Author Agents | Two agents run as sub-graphs of the orchestrator | LangGraph agents (`create_agent`) |
| Models (Foundry hosted) | Two model entries in configuration | Unity Gateway: unified route for `system.ai`, native Anthropic route for Foundry |
| Policy tools | `list_policies`, `get_policy` | Unity Catalog functions exposed by the workspace MCP endpoint |
| Published Policy Repo | 20 fictional policies, five personas | Unity Catalog table |
| Conversation state, memory | Per signed-in user, UI path only | Agent sessions and agent memory (managed, on Lakebase) |
| Zella | Simulator script and a button in the UI | OAuth service principal calling `/api/invocations` |
| Hosting | One app | Agent Runtime on Databricks Apps |
| Governance, logging | One trace per request | MLflow tracing |

Etihad's document names "Responses Agent + Databricks Apps" and the current build runs on Model
Serving. Both are on the legacy list as of November 2026 (see
the Databricks agent documentation). This blueprint uses the current path: Agent Bricks CLI,
`DurableAgentServer`, Agent Runtime.

## 5. Runtime view

```
        Browser (builder)                              Zella (script or the UI's button)
              │ workspace sign-in                               │ OAuth, service principal
              ▼                                                 ▼
┌──────────── ONE app: agent-bricks-policy-blueprint (Agent Runtime) ─────────────────┐
│  GET /                 UI: chat + card canvas (static, no build step)               │
│  POST /api/invocations ◀── UI    input = {messages, actor, model}                   │
│        │               ◀── Zella input = {messages, entry: "policy_query", model}   │
│        │  streamed events: delta / message (chat) + node / edge (cards)             │
│        ▼                                                                            │
│  DurableAgentServer → runtime/adapter.py → agent/agent.py run_agent                 │
│     Orchestrator (LangGraph)                                                        │
│       classify ─▶ query  ─▶ Policy Query Agent  ◀── direct entry for Zella          │
│                ─▶ author ─▶ Policy Author Agent                                     │
│                ─▶ other  ─▶ "policy questions only"                                 │
└───────┬──────────────┬───────────────┬──────────────────────────┬───────────────────┘
        ▼              ▼               ▼ MCP                      ▼
  Agent sessions  Agent memory   /api/2.0/mcp/functions/     Unity Gateway
  (UI path only)  (UI path only)  <catalog>/<schema>          ├ unified route → Claude served by Databricks
        └── Lakebase ──┘          → list_policies, get_policy └ native Anthropic route → Claude on Azure Foundry
                                  → table policies
  MLflow tracing: one trace per request
```

Why one app: every Databricks App has its own always-on compute, and the agent server takes one
invocation handler. The agents are separate modules in one app. Giving one its own app later is a
deployment decision (own scaling, release cycle or permissions), described in the README.

The cost of one app: one service principal for everything, one failure domain, one scaling unit.

## 6. Design decisions

| Decision | Reason |
|---|---|
| Built on the Agent Bricks LangGraph template, keeping its adapter, checkpointer, memory tools and tracing | Sessions, recovery and history depend on them; the template's contract says not to replace them |
| Agents run as sub-graphs; the stream uses `subgraphs=True` | Without it the agents' text and canvas events never reach the stream (verified) |
| The classifier answers with one word, written to `route`, not to `messages` | Structured output is refused by this model (`tool_choice` not supported); the routing word must not appear in the chat |
| Tools are UC functions over the workspace MCP endpoint; list then read, no text search | A real MCP call with no MCP server to host; with 20 policies the model can choose from the list |
| Missing tools fail the request | With a wrong schema the endpoint returns no tools and the model improvised an answer |
| Zella is an entry flag (`input.entry`) on the same endpoint | The server has one handler; a separate route would bypass the event stream |
| Zella path has no checkpointer and no memory tools | Zella keeps its own conversation state (agreed in the meeting) |
| Foundry models use the gateway's native Anthropic route | The unified route adds a `temperature` that newer Claude models reject |
| A model change starts a new conversation | A conversation never mixes messages from two routes |
| Events through one ordered browser queue with a minimum dwell | Real events arrive in bursts and would flicker |
| Policy location in `config/policy.json`, written by `deploy.sh` | `agentbricks deploy` rewrites `app.yaml`, so environment entries there are not a safe place |
| Seed creates the table and functions once and only overwrites rows | Replacing a function drops the grants on it and breaks a deployed app |

## 7. Event contract

`agent/events.py` is the only place a card state is decided.

```json
{"type": "node", "node": "orchestrator", "state": "active", "text": "Classifying intent"}
{"type": "edge", "from": "orchestrator", "to": "policy_query"}
```

- Nodes: `ui`, `zella`, `orchestrator`, `policy_query`, `policy_author`, `policy_tools`,
  `policy_repo`, `sessions`, `memory`, `model`. States: `active`, `done`, `error`.
- Emitted on LangGraph's custom stream; `runtime/adapter.py` forwards them beside the chat's
  `delta` and `message` events.
- Tests keep the canvas card ids equal to this node list and check that the file and function
  printed on each card exist.

## 8. Identity and security

- The app, its tools, its stores and its model calls run as the app's service principal.
- Browser users sign in to the workspace and need `CAN USE` on the app. External callers use
  OAuth (personal access tokens do not work for Databricks Apps).
- Memory is partitioned by `actor`, a field of the request. It separates users and is not access
  control; the store is the security boundary.
- No per-user data access and no row-level security in this version.

## 9. Deployment

`./deploy.sh <profile> [catalog] [schema] [warehouse-id]` records the policy location, seeds the
data and functions, checks them through MCP, runs `agentbricks deploy`, grants the app's service
principal (data, functions, Foundry provider), and prints the URL.

Prerequisites on the workspace: Databricks Apps, Lakebase, the previews **Agent Memory Sessions**
and **Managed MCP Servers**, a tool-calling `system.ai` model service, a catalog to create a
schema in, a SQL warehouse.

This is not a bundle: the current Databricks path for agents is the Agent Bricks CLI.

## 10. Verified, and not verified

Verified by running (details and evidence in the build log):

- All paths on the deployed app: query, follow-up, author, off topic, no matching policy,
  persona-specific policy, refresh, memory save and recall, memory isolation between users, Zella
  from the UI and from an external service principal, invalid entry, model switch.
- Foundry: the app reaches the Foundry Claude through the native route. On the test deployment
  (capacity 1) the run then stops on HTTP 429, shown on the Model card.
- A clean copy of the project deploys with `deploy.sh` alone.

Not verified:

- Azure Databricks. Everything ran on an AWS-hosted workspace.
- `setup/register_foundry.py` end to end (the provider used here was created beforehand).
- A full answer from Foundry through all agent steps, because of the test deployment's quota.
- The contents of the MLflow traces (their existence was checked).
