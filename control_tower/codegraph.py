"""Code graph: symbols, call graph, ownership and test links for a Python package.

Built with `ast` so it is deterministic and dependency-free. Agents query it
through the MCP server to answer "what breaks, who owns it, which tests prove
it" before they edit.
"""

from __future__ import annotations

import ast
import fnmatch
from dataclasses import dataclass, field
from pathlib import Path

from control_tower import ROOT


@dataclass
class Symbol:
    qualname: str
    kind: str
    path: str
    line: int
    calls: set[str] = field(default_factory=set)
    tests: set[str] = field(default_factory=set)


def parse_codeowners(text: str) -> list[tuple[str, list[str]]]:
    rules = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        pattern, *owners = line.split()
        rules.append((pattern, owners))
    return rules


def owners_for(path: str, rules: list[tuple[str, list[str]]]) -> list[str]:
    """Last matching CODEOWNERS rule wins, as on GitHub."""
    match: list[str] = []
    for pattern, owners in rules:
        pat = pattern.lstrip("/")
        if pat == "*" or fnmatch.fnmatch(path, pat) or (pat.endswith("/") and path.startswith(pat)):
            match = owners
    return match


class _Collector(ast.NodeVisitor):
    def __init__(self, module: str, rel: str):
        self.module = module
        self.rel = rel
        self.imports: dict[str, str] = {}
        self.symbols: dict[str, Symbol] = {}
        self.raw_calls: dict[str, set[str]] = {}
        self._stack: list[str] = []

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            for alias in node.names:
                self.imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def _define(self, node, kind: str) -> None:
        qual = ".".join([self.module, *self._stack, node.name])
        self.symbols[qual] = Symbol(qual, kind, self.rel, node.lineno)
        self.raw_calls[qual] = set()
        self._stack.append(node.name)
        self.generic_visit(node)
        self._stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._define(node, "function")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._define(node, "class")

    def visit_Call(self, node: ast.Call) -> None:
        if self._stack and isinstance(node.func, ast.Name):
            owner = ".".join([self.module, *self._stack])
            self.raw_calls.setdefault(owner, set()).add(node.func.id)
        self.generic_visit(node)


class CodeGraph:
    def __init__(self, root: Path = ROOT, package: str = "claims_app", tests_dir: str = "tests"):
        self.root = root
        self.package = package
        self.symbols: dict[str, Symbol] = {}
        codeowners = root / "config" / "CODEOWNERS.teams"
        self.rules = parse_codeowners(codeowners.read_text(encoding="utf-8")) if codeowners.exists() else []
        self._build(tests_dir)

    def _build(self, tests_dir: str) -> None:
        collectors = []
        for path in sorted((self.root / self.package).glob("*.py")):
            rel = path.relative_to(self.root).as_posix()
            module = rel[:-3].replace("/", ".").removesuffix(".__init__")
            collector = _Collector(module, rel)
            collector.visit(ast.parse(path.read_text(encoding="utf-8")))
            collectors.append(collector)
            self.symbols.update(collector.symbols)
        for collector in collectors:
            for owner, names in collector.raw_calls.items():
                for name in names:
                    target = collector.imports.get(name) or f"{collector.module}.{name}"
                    if target in self.symbols and owner in self.symbols:
                        self.symbols[owner].calls.add(target)
        self._link_tests(tests_dir)

    def _link_tests(self, tests_dir: str) -> None:
        by_name: dict[str, list[str]] = {}
        for qual in self.symbols:
            by_name.setdefault(qual.rsplit(".", 1)[-1], []).append(qual)
        for path in sorted((self.root / tests_dir).glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                    test_id = f"{path.stem}.{node.name}"
                    for call in ast.walk(node):
                        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                            for qual in by_name.get(call.func.id, []):
                                self.symbols[qual].tests.add(test_id)

    def resolve(self, name: str) -> Symbol:
        """Accept `module.func`, `path.py::func` or a unique bare function name."""
        name = name.strip()
        if "::" in name:
            path, func = name.split("::", 1)
            name = path.removesuffix(".py").replace("/", ".") + "." + func
        if name in self.symbols:
            return self.symbols[name]
        hits = [q for q in self.symbols if q.endswith("." + name)]
        if len(hits) == 1:
            return self.symbols[hits[0]]
        if not hits:
            raise KeyError(f"unknown symbol: {name}")
        raise KeyError(f"ambiguous symbol {name}: {sorted(hits)}")

    def find(self, query: str) -> list[dict]:
        q = query.lower()
        return [self.describe(s) for q2, s in sorted(self.symbols.items()) if q in q2.lower()]

    def callers(self, qual: str) -> list[str]:
        return sorted(q for q, s in self.symbols.items() if qual in s.calls)

    def describe(self, symbol: Symbol) -> dict:
        return {
            "symbol": symbol.qualname,
            "kind": symbol.kind,
            "location": f"{symbol.path}:{symbol.line}",
            "owners": owners_for(symbol.path, self.rules),
            "calls": sorted(symbol.calls),
            "called_by": self.callers(symbol.qualname),
            "tests": sorted(symbol.tests),
        }

    def impact(self, name: str) -> dict:
        """Transitive callers of a symbol, the owners to involve and the tests to run."""
        start = self.resolve(name)
        seen: set[str] = set()
        frontier = [start.qualname]
        while frontier:
            current = frontier.pop()
            for caller in self.callers(current):
                if caller not in seen:
                    seen.add(caller)
                    frontier.append(caller)
        affected = [start.qualname, *sorted(seen)]
        owners = sorted({o for q in affected for o in owners_for(self.symbols[q].path, self.rules)})
        tests = sorted({t for q in affected for t in self.symbols[q].tests})
        return {
            "symbol": start.qualname,
            "location": f"{start.path}:{start.line}",
            "direct_owners": owners_for(start.path, self.rules),
            "affected_symbols": affected,
            "owners_to_involve": owners,
            "tests_to_run": tests,
        }

    def stats(self) -> dict:
        return {
            "symbols": len(self.symbols),
            "edges": sum(len(s.calls) for s in self.symbols.values()),
            "tested_symbols": sum(1 for s in self.symbols.values() if s.tests),
        }
