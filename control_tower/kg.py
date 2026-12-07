"""Repository knowledge graph: requirements, design knowledge, code, tests, owners and memory as one graph.

Built deterministically from files in git (spec, Confluence/Jira/ADR documents,
the AST code graph, team ownership and the reviewed memory store). Agents query
it through the `kg_context`, `kg_neighbors` and `kg_path` MCP tools so that
every task starts from linked context rather than a keyword search.
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path

from control_tower import ROOT
from control_tower.codegraph import CodeGraph, owners_for
from control_tower.knowledge import load_corpus, load_principals
from control_tower.memory import MemoryStore
from control_tower.planner import load_spec

DOC_ID = re.compile(r"\b(?:CONF-[A-Z]{3}-\d{3}|ADR-\d{4}|CLM-\d{4}|FR-\d{3}|SPEC-[A-Z0-9]+)\b")
MODULE_REF = re.compile(r"\b(?:claims_app[./](\w+)(?:\.py)?)\b")


class KnowledgeGraph:
    def __init__(self, root: Path = ROOT):
        self.root = root
        self.nodes: dict[str, dict] = {}
        self.edges: list[tuple[str, str, str]] = []
        self.code = CodeGraph(root)
        self.principals = load_principals(root)
        self._build()

    def _node(self, node_id: str, kind: str, **attrs) -> None:
        self.nodes.setdefault(node_id, {"id": node_id, "kind": kind, **attrs})

    def _edge(self, src: str, rel: str, dst: str) -> None:
        if src in self.nodes and dst in self.nodes and (src, rel, dst) not in self.edges:
            self.edges.append((src, rel, dst))

    def _build(self) -> None:
        for qual, sym in self.code.symbols.items():
            self._node(qual, "symbol", location=f"{sym.path}:{sym.line}", module=sym.path[:-3])
            for team in owners_for(sym.path, self.code.rules):
                self._node(team, "team")
                self._edge(qual, "owned_by", team)
            for test in sym.tests:
                self._node(test, "test")
                self._edge(qual, "tested_by", test)
        for qual, sym in self.code.symbols.items():
            for callee in sym.calls:
                self._edge(qual, "calls", callee)

        docs = load_corpus(self.root)
        for doc in docs:
            self._node(doc.doc_id, "doc", source=doc.source, title=doc.title, path=doc.path,
                       allowed_groups=doc.allowed_groups)
        meta, tasks = load_spec(self.root / "specs" / "fast-track-v2.spec.md")
        spec_id = meta["spec-id"]
        self._node(spec_id, "spec", title="Fast-track claims v2", path="specs/fast-track-v2.spec.md")
        for task in tasks:
            self._node(task.task_id, "requirement", title=task.title, risk=task.risk, component=task.component)
            self._edge(spec_id, "contains", task.task_id)
            try:
                self._edge(task.task_id, "implemented_in", self.code.resolve(task.component).qualname)
            except KeyError:
                pass
            for dep in task.depends:
                self._edge(task.task_id, "depends_on", dep)
            for doc_id in task.knowledge:
                self._edge(task.task_id, "grounded_by", doc_id)

        for doc in docs:
            for ref in set(DOC_ID.findall(doc.body)) - {doc.doc_id}:
                rel = "constrains" if ref.startswith("FR-") else "references"
                self._edge(doc.doc_id, rel, ref)
            for module in set(MODULE_REF.findall(doc.body)):
                for qual, node in list(self.nodes.items()):
                    if node["kind"] == "symbol" and node["module"] == f"claims_app/{module}":
                        self._edge(doc.doc_id, "governs", qual)
            for word, module in (("payment", "payments"), ("fraud", "fraud"), ("fast-track", "assessment"),
                                 ("logs", "audit"), ("notification", "audit")):
                if word in doc.body.lower():
                    target = f"claims_app.{module}"
                    for qual in self.code.symbols:
                        if qual.startswith(target + ".") and qual.count(".") == 2:
                            self._edge(doc.doc_id, "governs", qual)

        for fact in MemoryStore(self.root / ".agent-memory" / "memory.jsonl").load():
            if fact.status == "rejected":
                continue
            self._node(fact.fact_id, "memory", status=fact.status, text=fact.text, scope=fact.scope)
            prefix = fact.scope.replace("/", ".")
            for qual in self.code.symbols:
                if qual.startswith(prefix + ".") and qual.count(".") == 2:
                    self._edge(fact.fact_id, "about", qual)
            for ref in DOC_ID.findall(fact.text):
                self._edge(fact.fact_id, "cites", ref)

    def _visible(self, node_id: str, groups: set[str] | None) -> bool:
        node = self.nodes[node_id]
        if node["kind"] != "doc" or groups is None:
            return True
        return bool(groups.intersection(node["allowed_groups"]))

    def _groups(self, principal: str) -> set[str] | None:
        groups = self.principals[principal]["knowledge_groups"]
        return None if groups == ["*"] else set(groups)

    def resolve(self, name: str) -> str:
        name = name.strip()
        if name in self.nodes:
            return name
        return self.code.resolve(name).qualname

    def adjacency(self) -> dict[str, list[tuple[str, str, str]]]:
        adj: dict[str, list[tuple[str, str, str]]] = {}
        for src, rel, dst in self.edges:
            adj.setdefault(src, []).append((rel, dst, "out"))
            adj.setdefault(dst, []).append((rel, src, "in"))
        return adj

    def neighbors(self, name: str, depth: int = 1, principal: str = "cloud-agent-scoped-kb") -> dict:
        start = self.resolve(name)
        groups = self._groups(principal)
        adj = self.adjacency()
        seen = {start}
        hidden: set[str] = set()
        frontier = deque([(start, 0)])
        edges = []
        while frontier:
            node, dist = frontier.popleft()
            if dist >= depth:
                continue
            for rel, other, direction in adj.get(node, []):
                if not self._visible(other, groups):
                    hidden.add(other)
                    continue
                edges.append((node, rel, other) if direction == "out" else (other, rel, node))
                if other not in seen:
                    seen.add(other)
                    frontier.append((other, dist + 1))
        return {"start": start, "principal": principal, "depth": depth,
                "nodes": [self.nodes[n] for n in sorted(seen)], "edges": sorted(set(edges)),
                "hidden_by_permissions": len(hidden)}

    def path(self, a: str, b: str, principal: str = "cloud-agent-scoped-kb") -> list[tuple[str, str, str]]:
        start, goal = self.resolve(a), self.resolve(b)
        groups = self._groups(principal)
        adj = self.adjacency()
        prev: dict[str, tuple[str, str, str] | None] = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for rel, other, direction in adj.get(node, []):
                if other in prev or not self._visible(other, groups):
                    continue
                prev[other] = (node, rel, other) if direction == "out" else (other, rel, node)
                queue.append(other)
        if goal not in prev:
            return []
        steps = []
        node = goal
        while prev[node] is not None:
            step = prev[node]
            steps.append(step)
            node = step[0] if step[2] == node else step[2]
        return list(reversed(steps))

    def context_for(self, requirement: str, principal: str = "cloud-agent-scoped-kb") -> dict:
        """Everything an agent should load before working on one requirement."""
        req = self.resolve(requirement)
        if self.nodes[req]["kind"] != "requirement":
            raise KeyError(f"{requirement} is not a requirement id")
        groups = self._groups(principal)
        out = [(rel, dst) for src, rel, dst in self.edges if src == req]
        symbol = next((dst for rel, dst in out if rel == "implemented_in"), None)
        impact = self.code.impact(symbol) if symbol else {}
        docs, hidden = set(), set()
        candidates = [dst for rel, dst in out if rel == "grounded_by"]
        candidates += [src for src, rel, dst in self.edges if rel in ("governs", "constrains") and dst in (symbol, req)]
        candidates += [dst for src, rel, dst in self.edges if rel == "references" and src in candidates]
        for doc_id in candidates:
            if doc_id in self.nodes and self.nodes[doc_id]["kind"] == "doc":
                (docs if self._visible(doc_id, groups) else hidden).add(doc_id)
        module = self.nodes[symbol]["module"] if symbol else ""
        memory = [self.nodes[src] for src, rel, dst in self.edges
                  if rel == "about" and self.nodes[dst].get("module") == module and self.nodes[src]["status"] == "accepted"]
        uniq_memory = {m["id"]: m for m in memory}
        return {
            "requirement": {k: v for k, v in self.nodes[req].items()},
            "principal": principal,
            "depends_on": [dst for rel, dst in out if rel == "depends_on"],
            "required_by": [src for src, rel, dst in self.edges if rel == "depends_on" and dst == req],
            "component": symbol,
            "owners_to_involve": impact.get("owners_to_involve", []),
            "tests_to_run": impact.get("tests_to_run", []),
            "affected_symbols": impact.get("affected_symbols", []),
            "knowledge": [{"doc_id": d, "title": self.nodes[d]["title"], "source": self.nodes[d]["source"],
                           "path": self.nodes[d]["path"]} for d in sorted(docs)],
            "hidden_by_permissions": sorted(hidden) if groups is None else len(hidden),
            "accepted_memory": [{"fact_id": m["id"], "text": m["text"]} for m in uniq_memory.values()],
        }

    def stats(self) -> dict:
        kinds: dict[str, int] = {}
        for node in self.nodes.values():
            kinds[node["kind"]] = kinds.get(node["kind"], 0) + 1
        rels: dict[str, int] = {}
        for _, rel, _ in self.edges:
            rels[rel] = rels.get(rel, 0) + 1
        return {"nodes": len(self.nodes), "edges": len(self.edges), "node_kinds": kinds, "edge_kinds": rels}
