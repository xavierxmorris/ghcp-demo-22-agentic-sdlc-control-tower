"""Stdio MCP servers for Copilot (cloud agent, CLI, VS Code) and Agentic Workflows.

Two profiles share one implementation (newline-delimited JSON-RPC 2.0, stdlib only):

- `context` (`python -m control_tower mcp`): knowledge graph, code graph, repository
  knowledge, reviewed memory, spec planning and guardrails.
- `jira` (`python -m control_tower jira-mcp`): a synthetic Jira project so the
  "tickets in Jira" path can be shown without a Jira tenant. Swap it for the
  Atlassian remote MCP server in a real organisation.

The knowledge principal comes from the environment, never from a tool argument,
so an agent cannot ask for someone else's permissions.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from control_tower import ROOT
from control_tower.codegraph import CodeGraph
from control_tower.guardrails import evaluate, git_diff
from control_tower.kg import KnowledgeGraph
from control_tower.knowledge import OfflineKnowledgeBase
from control_tower.memory import MemoryRejected, MemoryStore
from control_tower.planner import jira_payload, load_spec, plan_summary

SUPPORTED_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _tool(name: str, description: str, props: dict, required: list[str], annotations: dict = READ_ONLY) -> dict:
    return {"name": name, "description": description, "inputSchema": _schema(props, required), "annotations": annotations}


S = {"type": "string"}
CONTEXT_TOOLS = [
    _tool("kg_context", "Knowledge graph bundle for one requirement (e.g. FR-003): dependencies, component, owners, tests, "
          "linked design knowledge (permission-trimmed) and human-accepted memory. Call this first for any task.",
          {"requirement": S}, ["requirement"]),
    _tool("kg_neighbors", "Neighbourhood of any node in the knowledge graph (requirement, doc id, symbol, team, test, memory).",
          {"node": S, "depth": {"type": "integer", "minimum": 1, "maximum": 3}}, ["node"]),
    _tool("kg_path", "Shortest explained path between two nodes, e.g. FR-002 to @demo-org/fraud-team.",
          {"from": S, "to": S}, ["from", "to"]),
    _tool("codegraph_find", "Find symbols by name fragment; returns location, owners, callers, callees and tests.",
          {"query": S}, ["query"]),
    _tool("codegraph_impact", "Blast radius of changing a symbol: transitive callers, owners to involve and tests to run.",
          {"symbol": S}, ["symbol"]),
    _tool("knowledge_search", "Search design knowledge (Confluence, Jira, ADRs). Results are trimmed to the server's principal.",
          {"query": S, "top": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]),
    _tool("memory_recall", "Recall human-accepted facts (conventions, pitfalls, decisions) from earlier agent runs.",
          {"scope": S, "query": S}, []),
    _tool("memory_propose", "Propose a durable fact for future runs. It stays 'proposed' until a human accepts it in review.",
          {"kind": {"type": "string", "enum": ["convention", "pitfall", "decision", "context"]}, "scope": S, "text": S},
          ["kind", "scope", "text"], WRITE),
    _tool("plan_spec", "Break a feature spec into dependency-ordered, agent-ready tasks with labels and acceptance criteria.",
          {"spec_path": S}, []),
    _tool("guardrails_check", "Run the AGENTS.md guardrails against the current branch diff before opening a pull request.",
          {"base": S, "pr_body": S}, ["pr_body"]),
]
JIRA_TOOLS = [
    _tool("jira_search", "Search the synthetic Jira project (CLM) by text.", {"query": S}, ["query"]),
    _tool("jira_get_issue", "Get one synthetic Jira issue by key, e.g. CLM-1188.", {"key": S}, ["key"]),
    _tool("jira_create_issue", "Create a Story in the synthetic Jira project from a spec requirement id (FR-nnn). "
          "Returns the Jira Cloud v3 request body that a real tenant would receive.",
          {"requirement": S}, ["requirement"], WRITE),
]
PROFILES = {
    "context": ({"name": "control-tower", "version": "0.2.0"}, CONTEXT_TOOLS,
                "Call kg_context for the requirement first, then codegraph_impact and memory_recall; run guardrails_check before opening a PR."),
    "jira": ({"name": "jira-synthetic", "version": "0.2.0"}, JIRA_TOOLS,
             "Synthetic Jira project CLM. Use jira_create_issue with an FR id; nothing leaves the repository."),
}


class Server:
    def __init__(self, root: Path = ROOT, env: dict | None = None, profile: str = "context"):
        self.root = root
        self.env = dict(os.environ if env is None else env)
        self.profile = profile
        self.server_info, self.tools, self.instructions = PROFILES[profile]
        self.principal = self.env.get("CONTROL_TOWER_PRINCIPAL", "cloud-agent-scoped-kb")
        self.memory = MemoryStore(Path(self.env.get("CONTROL_TOWER_MEMORY", root / ".agent-memory" / "memory.jsonl")))
        self.run_id = self.env.get("CONTROL_TOWER_RUN_ID") or self.env.get("GITHUB_RUN_ID") or "local"
        self.jira_store = Path(self.env.get("CONTROL_TOWER_JIRA_STORE", root / "out" / "jira-synthetic.jsonl"))
        self.log_path = self.env.get("CONTROL_TOWER_MCP_LOG", "")
        self._graph: CodeGraph | None = None
        self._kg: KnowledgeGraph | None = None
        self._kb: OfflineKnowledgeBase | None = None

    @property
    def graph(self) -> CodeGraph:
        if self._graph is None:
            self._graph = CodeGraph(self.root)
        return self._graph

    @property
    def kg(self) -> KnowledgeGraph:
        if self._kg is None:
            self._kg = KnowledgeGraph(self.root)
        return self._kg

    def log(self, event: dict) -> None:
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), "profile": self.profile, **event}) + "\n")

    def _jira_issues(self) -> list[dict]:
        issues = json.loads((self.root / "knowledge" / "jira" / "issues.json").read_text(encoding="utf-8"))
        items = [{"key": i["doc_id"], "summary": i["title"], "status": i["status"], "description": i["body"]} for i in issues]
        if self.jira_store.exists():
            items += [json.loads(line) for line in self.jira_store.read_text(encoding="utf-8").splitlines() if line.strip()]
        return items

    def call(self, name: str, args: dict) -> dict:
        if name == "kg_context":
            return self.kg.context_for(args["requirement"], self.principal)
        if name == "kg_neighbors":
            return self.kg.neighbors(args["node"], int(args.get("depth", 1)), self.principal)
        if name == "kg_path":
            return {"path": [{"from": a, "rel": r, "to": b} for a, r, b in self.kg.path(args["from"], args["to"], self.principal)]}
        if name == "codegraph_find":
            return {"matches": self.graph.find(args["query"])}
        if name == "codegraph_impact":
            return self.graph.impact(args["symbol"])
        if name == "knowledge_search":
            if self._kb is None:
                self._kb = OfflineKnowledgeBase(self.root)
            return self._kb.search(args["query"], self.principal, int(args.get("top", 3)))
        if name == "memory_recall":
            return {"facts": self.memory.recall(args.get("scope", ""), args.get("query", ""))}
        if name == "memory_propose":
            fact = self.memory.propose(args["kind"], args["scope"], args["text"], self.run_id)
            return {"fact": fact.__dict__, "next": "Include .agent-memory/memory.jsonl in the PR; a human accepts it."}
        if name == "plan_spec":
            path = self.root / args.get("spec_path", "specs/fast-track-v2.spec.md")
            if not path.resolve().is_relative_to(self.root.resolve()):
                raise ValueError("spec_path must stay inside the repository")
            meta, tasks = load_spec(path)
            return {"spec": meta, "tasks": plan_summary(tasks)}
        if name == "guardrails_check":
            diff = git_diff(args.get("base", "origin/main"))
            author = "copilot-swe-agent[bot]" if self.env.get("COPILOT_AGENT") or self.env.get("GITHUB_ACTIONS") else "local"
            return evaluate(diff, author, args["pr_body"])
        if name == "jira_search":
            q = args["query"].lower()
            return {"issues": [i for i in self._jira_issues() if q in json.dumps(i).lower()]}
        if name == "jira_get_issue":
            match = [i for i in self._jira_issues() if i["key"] == args["key"]]
            if not match:
                raise KeyError(f"unknown Jira key {args['key']}")
            return match[0]
        if name == "jira_create_issue":
            task = next((t for t in load_spec()[1] if t.task_id == args["requirement"]), None)
            if task is None:
                raise KeyError(f"unknown requirement {args['requirement']}")
            existing = [i for i in self._jira_issues() if i.get("requirement") == task.task_id]
            if existing:
                return {"result": "exists", **existing[0]}
            created = [i for i in self._jira_issues() if i["key"].startswith("CLM-2")]
            key = f"CLM-{2001 + len(created)}"
            record = {"key": key, "summary": task.title, "status": "To Do", "requirement": task.task_id,
                      "request": {"method": "POST", "path": "/rest/api/3/issue", "body": jira_payload(task, "CLM")}}
            self.jira_store.parent.mkdir(parents=True, exist_ok=True)
            with self.jira_store.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
            return {"result": "created (synthetic)", **record}
        raise KeyError(f"unknown tool {name}")

    def handle(self, message: dict) -> dict | None:
        method = message.get("method")
        msg_id = message.get("id")
        self.log({"method": method, "tool": (message.get("params") or {}).get("name")})
        if msg_id is None:
            return None
        try:
            if method == "initialize":
                requested = (message.get("params") or {}).get("protocolVersion", SUPPORTED_VERSIONS[0])
                version = requested if requested in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
                result = {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": self.server_info, "instructions": self.instructions}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.tools}
            elif method == "tools/call":
                params = message.get("params") or {}
                name = params.get("name", "")
                try:
                    if name not in {t["name"] for t in self.tools}:
                        raise KeyError(f"unknown tool {name}")
                    data = self.call(name, params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": json.dumps(data, indent=1)}], "structuredContent": data,
                              "isError": False}
                except (KeyError, ValueError, MemoryRejected, RuntimeError, OSError) as exc:
                    result = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
            else:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
        except Exception as exc:  # noqa: BLE001 - a server must answer every request
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve(stdin=sys.stdin, stdout=sys.stdout, profile: str = "context") -> None:
    server = Server(profile=profile)
    print(f"{server.server_info['name']} MCP server ready (root={server.root})", file=sys.stderr, flush=True)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            stdout.flush()
            continue
        response = server.handle(message)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()


def serve_http(port: int = 8765, profile: str = "context", host: str = "127.0.0.1") -> None:
    """Minimal MCP Streamable HTTP transport (JSON responses) for runners and gateways."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    server = Server(profile=profile)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # quiet
            return

        def _send(self, code: int, body: bytes = b"", ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Mcp-Session-Id", "control-tower")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/health":
                self._send(200, json.dumps({"ok": True, "server": server.server_info}).encode())
            else:
                self._send(405)

        def do_DELETE(self) -> None:
            self._send(200)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            try:
                message = json.loads(self.rfile.read(length) or b"null")
            except json.JSONDecodeError:
                self._send(400, json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}).encode())
                return
            batch = message if isinstance(message, list) else [message]
            replies = [r for r in (server.handle(m) for m in batch) if r is not None]
            if not replies:
                self._send(202)
                return
            self._send(200, json.dumps(replies if isinstance(message, list) else replies[0]).encode())

    print(f"{server.server_info['name']} MCP HTTP server on http://{host}:{port}/mcp", file=sys.stderr, flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    serve(profile=sys.argv[1] if len(sys.argv) > 1 else "context")
