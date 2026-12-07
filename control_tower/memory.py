"""Cross-run agent memory: proposed by agents, accepted by humans (ADR-0003).

Stored as JSON Lines in `.agent-memory/memory.jsonl`, so every change is a
reviewable diff in the agent's pull request.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from control_tower import ROOT

DEFAULT_STORE = ROOT / ".agent-memory" / "memory.jsonl"
KINDS = {"convention", "pitfall", "decision", "context"}
SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(password|secret|api[_-]?key)\s*[:=]\s*\S{6,}"),
]
PII_PATTERNS = [
    re.compile(r"\b\d{1,2}/\d{1,2}/(19|20)\d{2}\b"),
    re.compile(r"(?i)\b(date of birth|dob)\s*[:=]"),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    re.compile(r"\b\d{3}[ -]?\d{3}[ -]?\d{3}\b"),
]


class MemoryRejected(ValueError):
    """Raised when a proposed fact would store a secret or personal data."""


@dataclass
class Fact:
    fact_id: str
    kind: str
    scope: str
    text: str
    source_run: str
    status: str = "proposed"
    reviewed_by: str = ""


def screen(text: str) -> None:
    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            raise MemoryRejected("looks like a secret; memory never stores credentials")
    for pattern in PII_PATTERNS:
        if pattern.search(text):
            raise MemoryRejected("looks like personal data; store identifiers and rules only")


class MemoryStore:
    def __init__(self, path: Path = DEFAULT_STORE):
        self.path = path

    def load(self) -> list[Fact]:
        if not self.path.exists():
            return []
        return [Fact(**json.loads(line)) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _save(self, facts: list[Fact]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(asdict(f), sort_keys=True) for f in facts]
        self.path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def propose(self, kind: str, scope: str, text: str, source_run: str) -> Fact:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        text = " ".join(text.split())
        if not 10 <= len(text) <= 500:
            raise ValueError("fact text must be 10-500 characters")
        screen(text)
        fact_id = "mem-" + hashlib.sha256(f"{scope}|{text}".encode()).hexdigest()[:10]
        facts = self.load()
        for fact in facts:
            if fact.fact_id == fact_id:
                return fact
        fact = Fact(fact_id, kind, scope, text, source_run)
        facts.append(fact)
        self._save(facts)
        return fact

    def review(self, fact_id: str, reviewer: str, accept: bool) -> Fact:
        if not reviewer or reviewer.lower().startswith("copilot"):
            raise PermissionError("only a named human reviewer can accept or reject memory")
        facts = self.load()
        for fact in facts:
            if fact.fact_id == fact_id:
                fact.status = "accepted" if accept else "rejected"
                fact.reviewed_by = reviewer
                self._save(facts)
                return fact
        raise KeyError(fact_id)

    def recall(self, scope: str = "", query: str = "", include_proposed: bool = False) -> list[dict]:
        words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
        results = []
        for fact in self.load():
            if fact.status == "rejected" or (fact.status == "proposed" and not include_proposed):
                continue
            if scope and not (fact.scope == "*" or scope.startswith(fact.scope) or fact.scope.startswith(scope)):
                continue
            score = sum(fact.text.lower().count(w) for w in words) if words else 1
            if score:
                results.append((score, asdict(fact)))
        return [fact for _, fact in sorted(results, key=lambda item: (-item[0], item[1]["fact_id"]))]
