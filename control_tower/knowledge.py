"""Repository knowledge: synthetic Confluence pages, Jira issues and ADRs kept in git.

Every document carries `allowed_groups`, and retrieval is trimmed to the caller's
groups. A cloud agent calls MCP servers with a configured service identity, not
as the engineer who started the run, so the server decides the principal.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from control_tower import ROOT

TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"the", "and", "for", "are", "with", "from", "that", "this", "into", "only", "when", "what", "which", "does", "how"}


@dataclass
class Doc:
    doc_id: str
    source: str
    title: str
    body: str
    allowed_groups: list[str]
    updated: str
    path: str


def _frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    _, head, body = text.split("---", 2)
    meta: dict = {}
    for line in head.strip().splitlines():
        key, _, value = line.partition(":")
        value = value.strip().strip('"')
        if value.startswith("[") and value.endswith("]"):
            meta[key.strip()] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = value
    return meta, body.strip()


def load_corpus(root: Path = ROOT) -> list[Doc]:
    docs: list[Doc] = []
    for path in sorted([*(root / "knowledge" / "confluence").glob("*.md"), *(root / "docs" / "adr").glob("*.md")]):
        meta, body = _frontmatter(path.read_text(encoding="utf-8"))
        docs.append(Doc(meta["doc_id"], meta["source"], meta["title"], body, meta["allowed_groups"], meta["updated"],
                        path.relative_to(root).as_posix()))
    jira = root / "knowledge" / "jira" / "issues.json"
    for item in json.loads(jira.read_text(encoding="utf-8")):
        docs.append(Doc(item["doc_id"], "jira", item["title"], item["body"], item["allowed_groups"], item["updated"],
                        "knowledge/jira/issues.json"))
    return docs


def load_principals(root: Path = ROOT) -> dict[str, dict]:
    return json.loads((root / "fixtures" / "identities.json").read_text(encoding="utf-8"))["principals"]


def tokens(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if len(t) > 2 and t not in STOP]


class OfflineKnowledgeBase:
    """BM25 over the synthetic corpus with group-based security trimming."""

    def __init__(self, root: Path = ROOT):
        self.docs = load_corpus(root)
        self.principals = load_principals(root)
        self._tf = [tokens(f"{d.title} {d.title} {d.body}") for d in self.docs]
        self._avg = sum(len(t) for t in self._tf) / max(1, len(self._tf))
        df: dict[str, int] = {}
        for terms in self._tf:
            for term in set(terms):
                df[term] = df.get(term, 0) + 1
        n = len(self.docs)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def groups_for(self, principal: str) -> set[str] | None:
        info = self.principals.get(principal)
        if info is None:
            raise KeyError(f"unknown principal {principal}")
        groups = info["knowledge_groups"]
        return None if groups == ["*"] else set(groups)

    def search(self, query: str, principal: str, top: int = 3) -> dict:
        groups = self.groups_for(principal)
        q = tokens(query)
        scored = []
        hidden = 0
        for doc, terms in zip(self.docs, self._tf):
            score = 0.0
            for term in q:
                f = terms.count(term)
                if f:
                    score += self._idf[term] * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(terms) / self._avg))
            if score <= 0:
                continue
            if groups is not None and not groups.intersection(doc.allowed_groups):
                hidden += 1
                continue
            scored.append((round(score, 3), doc))
        scored.sort(key=lambda item: (-item[0], item[1].doc_id))
        return {
            "mode": "offline-synthetic",
            "principal": principal,
            "identity_kind": self.principals[principal]["kind"],
            "trimmed": groups is not None,
            "hidden_by_permissions": hidden,
            "results": [
                {"doc_id": d.doc_id, "source": d.source, "title": d.title, "score": s, "path": d.path,
                 "allowed_groups": d.allowed_groups, "snippet": d.body[:280]}
                for s, d in scored[:top]
            ],
        }
