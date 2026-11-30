"""Run the API side of the critical user journey against a running app and report each step.

Usage:
  uv run python tests/live/cuj_deployed.py --url <app-url> --profile <profile> --actor <your email>
  uv run python tests/live/cuj_deployed.py --url http://localhost:8000          # local dev server

Each step sends a real request and checks the canvas events and the answer. Steps that need the
managed stores (refresh, memory) are skipped against localhost. The Foundry step passes on a
Claude answer or on a clean rate-limit failure: both prove the route. Not collected by pytest.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

RESULTS: list[tuple[str, str, str]] = []


class Run:
    def __init__(self, events: list[dict]):
        self.events = events
        self.nodes = [(e["node"], e["state"], e["text"]) for e in events if e.get("type") == "node"]
        self.edges = [(e["from"], e["to"]) for e in events if e.get("type") == "edge"]
        self.text = "".join(e["content"] for e in events if e.get("type") == "delta" and isinstance(e.get("content"), str))
        if not self.text:
            for e in events:
                message = e.get("message") or {}
                if e.get("type") == "message" and message.get("type") == "ai" and isinstance(message.get("content"), str):
                    self.text = message["content"]
        self.terminal = next((e["type"] for e in events if e.get("type") in ("run.completed", "run.failed")), None)

    def names(self) -> set[str]:
        return {node for node, _state, _text in self.nodes}

    def has(self, node: str, state: str, contains: str = "") -> bool:
        return any(n == node and s == state and contains in t for n, s, t in self.nodes)


class App:
    def __init__(self, url: str, headers: dict[str, str]):
        self.url, self.headers = url.rstrip("/"), headers

    def _request(self, path: str, body: dict | None = None):
        request = urllib.request.Request(
            f"{self.url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", **self.headers},
            method="POST" if body is not None else "GET",
        )
        return urllib.request.urlopen(request, timeout=300)

    def get(self, path: str) -> dict:
        with self._request(path) as response:
            return json.load(response)

    def invoke(self, text: str, *, session: str | None = None, actor: str | None = None,
               entry: str | None = None, model: str | None = None) -> Run:
        inp: dict = {"messages": [{"role": "user", "content": text}]}
        if entry:
            inp["entry"] = entry
        if actor and not entry:
            inp["actor"] = actor
        if model:
            inp["model"] = model
        body = {"id": str(uuid.uuid4()), "session_id": session or str(uuid.uuid4()), "stream": True, "input": inp}
        events = []
        with self._request("/api/invocations", body) as response:
            for raw in response:
                line = raw.decode().strip()
                if line.startswith("data:"):
                    try:
                        events.append(json.loads(line[5:]))
                    except ValueError:
                        pass
        return Run(events)

    def invoke_raw(self, body: dict) -> dict:
        try:
            with self._request("/api/invocations", body) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return json.loads(error.read().decode() or "{}")


def step(name: str, ok: bool, evidence: str) -> None:
    RESULTS.append((name, "PASS" if ok else "FAIL", evidence))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  — {evidence}", flush=True)


def skip(name: str, why: str) -> None:
    RESULTS.append((name, "SKIP", why))
    print(f"SKIP  {name}  — {why}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True)
    parser.add_argument("--profile", default=None)
    parser.add_argument("--actor", default="cuj.user@example.com")
    parser.add_argument("--skip-foundry", action="store_true")
    args = parser.parse_args()

    local = args.url.startswith(("http://localhost", "http://127.0.0.1"))
    headers: dict[str, str] = {}
    if not local:
        from databricks.sdk import WorkspaceClient

        client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
        headers = client.config.authenticate()
    app = App(args.url, headers)
    me, s1 = args.actor, str(uuid.uuid4())

    r = app.invoke("What is the annual leave policy for pilots?", session=s1, actor=me)
    order = [n for n, s, _ in r.nodes if s == "active"]
    step("C3 query path", r.terminal == "run.completed" and r.has("orchestrator", "done", "Intent: query")
         and ("orchestrator", "policy_query") in r.edges and ("policy_query", "policy_tools") in r.edges
         and ("policy_tools", "policy_repo") in r.edges and r.has("model", "done", "unified route")
         and "POL-005" in r.text and "policy_author" not in r.names() and "zella" not in r.names()
         and order.index("orchestrator") < order.index("policy_query") < order.index("policy_tools"),
         f"intent=query, edges={len(r.edges)}, answer names POL-005={'POL-005' in r.text}")
    step("C3 classifier word not in chat", not r.text.strip().lower().startswith("query"), f"answer starts: {r.text[:40]!r}")

    r = app.invoke("And how many days can be carried over?", session=s1, actor=me)
    step("C4 follow-up uses context", r.terminal == "run.completed" and ("7 days" in r.text or "seven days" in r.text.lower())
         and "POL-005" in r.text, f"answer: {r.text[:90]!r}")

    r = app.invoke("Reword the cabin crew uniform policy to be clearer.", actor=me)
    step("C5 author path", r.has("orchestrator", "done", "Intent: author") and "policy_author" in r.names()
         and "policy_query" not in r.names() and "not saved" in r.text.lower(),
         f"agents lit={sorted(r.names() & {'policy_query', 'policy_author'})}, 'not saved' in answer={'not saved' in r.text.lower()}")

    r = app.invoke("What's the weather in Abu Dhabi?", actor=me)
    step("C6 off topic", r.has("orchestrator", "done", "Not a policy request")
         and not (r.names() & {"policy_query", "policy_author", "policy_tools", "policy_repo"}) and "policy questions" in r.text,
         f"cards lit={sorted(r.names())}")

    r = app.invoke("What is the policy on pet insurance?", actor=me)
    lowered = r.text.lower()
    declined = any(phrase in lowered for phrase in ("no published policy", "no policy", "couldn't find", "could not find", "not covered", "doesn't cover", "does not cover", "none of"))
    step("C7 no matching policy", r.terminal == "run.completed" and "policy_tools" in r.names() and declined and "pet insurance" in lowered,
         f"tools called={'policy_tools' in r.names()}, answer: {r.text[:90]!r}")

    r = app.invoke("What is the alcohol policy for crew?", actor=me)
    step("C8 persona-specific policy", "POL-012" in r.text, f"POL-012 named={'POL-012' in r.text}, POL-007 named={'POL-007' in r.text}")

    if local:
        for name in ("C9 conversation read back from the session store", "C10 memory save",
                     "C11 memory recall in a new conversation", "C12 saved conversations listed", "C13 memory isolated per user"):
            skip(name, "needs the managed stores of a deployed app")
    else:
        r0 = app.invoke("Hello again", session=s1, actor=me)
        managed = r0.has("sessions", "done", "Managed session store")
        items = app.get(f"/api/demo/session/items?session_id={s1}").get("session_items", [])
        humans = [i for i in items if (i.get("data") or {}).get("type") == "human" or (i.get("data") or {}).get("role") == "user"]
        step("C9 conversation read back from the session store", managed and len(humans) >= 3,
             f"sessions card='Managed session store'={managed}, stored items={len(items)}, user turns={len(humans)}")

        fact = f"crew policies and project code {uuid.uuid4().hex[:6]}"
        code = fact.split()[-1]
        r = app.invoke(f"Remember that I work on {fact}.", session=s1, actor=me)
        step("C10 memory save", r.has("memory", "active", "remember") and r.has("memory", "done"), f"memory events={[t for n, _s, t in r.nodes if n == 'memory']}")
        time.sleep(8)
        r = app.invoke("What do you know about me?", actor=me)
        step("C11 memory recall in a new conversation", "memory" in r.names() and code in r.text,
             f"memory card lit={'memory' in r.names()}, answer contains the fact={code in r.text}")
        sessions = app.get(f"/api/demo/sessions?session_id={s1}").get("sessions", [])
        ids = [s.get("session_id") for s in sessions]
        step("C12 saved conversations listed", s1 in ids and all(len(i or "") != 64 for i in ids),
             f"listed={len(ids)}, contains this conversation={s1 in ids}, sub-graph entries hidden={all(len(i or '') != 64 for i in ids)}")
        r = app.invoke("What do you know about me?", actor=f"someone.else.{uuid.uuid4().hex[:6]}@example.com")
        step("C13 memory isolated per user", code not in r.text, f"other user's answer contains the fact={code in r.text}")

    r = app.invoke("What is the annual leave policy for pilots?", entry="policy_query")
    step("C14 Zella direct entry", r.terminal == "run.completed" and r.has("zella", "done") and ("zella", "policy_query") in r.edges
         and not (r.names() & {"orchestrator", "sessions", "memory", "ui"}) and "POL-005" in r.text,
         f"cards lit={sorted(r.names())}")
    r = app.invoke("What do you know about me?", entry="policy_query")
    step("C15 Zella has no memory", "memory" not in r.names() and "crew policies" not in r.text, f"memory card lit={'memory' in r.names()}")
    if not local:
        ids = [s.get("session_id") for s in app.get(f"/api/demo/sessions?session_id={s1}").get("sessions", [])]
        items = app.get(f"/api/demo/session/items?session_id={s1}").get("session_items", [])
        zella_in_history = any("What do you know about me?" in str((i.get("data") or {}).get("content")) for i in items)
        step("C16 Zella leaves the user's conversation alone", not zella_in_history, f"Zella question in the saved conversation={zella_in_history}")
    else:
        skip("C16 Zella leaves the user's conversation alone", "checked in the browser locally")

    bad = app.invoke_raw({"id": str(uuid.uuid4()), "session_id": str(uuid.uuid4()),
                          "input": {"messages": [{"role": "user", "content": "hi"}], "entry": "something_else"}})
    message = str((bad.get("error") or {}).get("message"))
    step("C18 invalid entry rejected", bad.get("status") == "failed" and "entry must be" in message, f"error: {message!r}")

    models = app.get(f"/api/demo/models?session_id={s1}")
    routes = {e["id"]: e["route"] for e in models.get("entries", [])}
    step("C19 model list from configuration", set(routes.values()) == {"unified", "native_anthropic"}, f"entries={routes}")
    native = next((i for i, route in routes.items() if route == "native_anthropic"), None)
    if args.skip_foundry or not native:
        skip("C21 Foundry through the native route", "skipped")
    else:
        r = app.invoke("What is the annual leave policy for pilots?", actor=me, model=native)
        native_route = any(n == "model" and "native Anthropic route" in t for n, _s, t in r.nodes)
        rate_limited = r.has("model", "error", "429")
        answered = r.terminal == "run.completed" and "POL-005" in r.text
        step("C21 Foundry through the native route", native_route and (answered or rate_limited),
             f"native route used={native_route}, answered={answered}, clean 429 on the Model card={rate_limited}")
    r = app.invoke("What is the remote working policy?", actor=me, model=next(i for i, route in routes.items() if route == "unified"))
    step("C22 back to the Databricks-served model", r.terminal == "run.completed" and r.has("model", "done", "unified route") and "POL-002" in r.text,
         f"unified route={r.has('model', 'done', 'unified route')}, POL-002 named={'POL-002' in r.text}")

    failed = [name for name, status, _ in RESULTS if status == "FAIL"]
    passed = sum(1 for _n, status, _e in RESULTS if status == "PASS")
    skipped = sum(1 for _n, status, _e in RESULTS if status == "SKIP")
    print(f"\n{passed} passed, {len(failed)} failed, {skipped} skipped")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
