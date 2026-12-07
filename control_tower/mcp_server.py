"""Stdio MCP server exposing the context layer to Copilot (cloud agent, CLI, VS Code).

Newline-delimited JSON-RPC 2.0 on stdin/stdout, standard library only.
The knowledge principal comes from the environment, never from a tool argument,
so an agent cannot ask for someone else's permissions.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from control_tower import ROOT
from control_tower.codegraph import CodeGraph
from control_tower.guardrails import evaluate, git_diff
from control_tower.knowledge import FoundryIQClient, OfflineKnowledgeBase, summarize_retrieval
from control_tower.memory import MemoryRejected, MemoryStore
from control_tower.planner import load_spec, plan_summary

SUPPORTED_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "control-tower", "version": "0.1.0"}
READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOLS = [
    {"name": "codegraph_find", "description": "Find symbols in the claims codebase by name fragment; returns location, owners, callers, callees and tests.",
     "inputSchema": _schema({"query": {"type": "string"}}, ["query"]), "annotations": READ_ONLY},
    {"name": "codegraph_impact", "description": "Blast radius of changing a symbol: transitive callers, CODEOWNERS to involve and tests to run. Accepts module.func, path.py::func or a bare function name.",
     "inputSchema": _schema({"symbol": {"type": "string"}}, ["symbol"]), "annotations": READ_ONLY},
    {"name": "knowledge_search", "description": "Search design knowledge (Confluence, Jira, ADRs) for context. Results are trimmed to the server's configured principal.",
     "inputSchema": _schema({"query": {"type": "string"}, "top": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]), "annotations": READ_ONLY},
    {"name": "memory_recall", "description": "Recall human-accepted facts (conventions, pitfalls, decisions) from earlier agent runs.",
     "inputSchema": _schema({"scope": {"type": "string"}, "query": {"type": "string"}}, []), "annotations": READ_ONLY},
    {"name": "memory_propose", "description": "Propose a durable fact for future runs. It stays 'proposed' until a human accepts it in review. Secrets and personal data are refused.",
     "inputSchema": _schema({"kind": {"type": "string", "enum": ["convention", "pitfall", "decision", "context"]},
                             "scope": {"type": "string"}, "text": {"type": "string"}}, ["kind", "scope", "text"]),
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}},
    {"name": "plan_spec", "description": "Break the feature spec into dependency-ordered, agent-ready tasks with labels and acceptance criteria.",
     "inputSchema": _schema({"spec_path": {"type": "string"}}, []), "annotations": READ_ONLY},
    {"name": "guardrails_check", "description": "Run the AGENTS.md guardrails against the current branch diff before opening a pull request.",
     "inputSchema": _schema({"base": {"type": "string"}, "pr_body": {"type": "string"}}, ["pr_body"]), "annotations": READ_ONLY},
]


class Server:
    def __init__(self, root: Path = ROOT, env: dict | None = None):
        self.root = root
        self.env = dict(os.environ if env is None else env)
        self.principal = self.env.get("CONTROL_TOWER_PRINCIPAL", "cloud-agent-scoped-kb")
        self.memory = MemoryStore(Path(self.env.get("CONTROL_TOWER_MEMORY", root / ".agent-memory" / "memory.jsonl")))
        self.run_id = self.env.get("CONTROL_TOWER_RUN_ID") or self.env.get("GITHUB_RUN_ID") or "local"
        self._graph: CodeGraph | None = None
        self._kb: OfflineKnowledgeBase | None = None

    @property
    def graph(self) -> CodeGraph:
        if self._graph is None:
            self._graph = CodeGraph(self.root)
        return self._graph

    def knowledge(self, query: str, top: int) -> dict:
        if self.env.get("FOUNDRY_IQ_ENDPOINT") and self.env.get("FOUNDRY_IQ_KB"):
            client = FoundryIQClient(self.env["FOUNDRY_IQ_ENDPOINT"], self.env["FOUNDRY_IQ_KB"],
                                     self.env.get("FOUNDRY_IQ_API_KEY", ""), self.env.get("FOUNDRY_IQ_BEARER", ""))
            client.connect()
            return {"mode": "foundry-iq-live", "principal": "service credential from environment",
                    "trimmed": False, "results": summarize_retrieval(client.retrieve(query))}
        if self._kb is None:
            self._kb = OfflineKnowledgeBase(self.root)
        return self._kb.search(query, self.principal, top)

    def call(self, name: str, args: dict) -> dict:
        if name == "codegraph_find":
            return {"matches": self.graph.find(args["query"])}
        if name == "codegraph_impact":
            return self.graph.impact(args["symbol"])
        if name == "knowledge_search":
            return self.knowledge(args["query"], int(args.get("top", 3)))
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
        raise KeyError(f"unknown tool {name}")

    def handle(self, message: dict) -> dict | None:
        method = message.get("method")
        msg_id = message.get("id")
        if msg_id is None:
            return None
        try:
            if method == "initialize":
                requested = message.get("params", {}).get("protocolVersion", SUPPORTED_VERSIONS[0])
                version = requested if requested in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
                result = {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": SERVER_INFO,
                          "instructions": "Call codegraph_impact, knowledge_search and memory_recall before editing; guardrails_check before opening a PR."}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = message.get("params", {})
                try:
                    data = self.call(params.get("name", ""), params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": json.dumps(data, indent=1)}], "structuredContent": data,
                              "isError": False}
                except (KeyError, ValueError, MemoryRejected, RuntimeError, OSError) as exc:
                    result = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
            else:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
        except Exception as exc:  # noqa: BLE001 - a server must answer every request
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve(stdin=sys.stdin, stdout=sys.stdout) -> None:
    server = Server()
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


if __name__ == "__main__":
    serve()
