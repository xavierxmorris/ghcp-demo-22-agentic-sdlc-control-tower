"""Shared knowledge layer: offline synthetic corpus, or a live Foundry IQ knowledge base over MCP.

Offline mode models what matters for the identity discussion: every document
carries `allowed_groups`, and retrieval is trimmed to the caller's groups.
A GitHub cloud agent calls MCP servers with a stored repository secret, so it
retrieves as a *service* identity, not as the engineer who started the run.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from control_tower import ROOT

TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"the", "and", "for", "are", "with", "from", "that", "this", "into", "only", "when", "what", "which", "does", "how"}
FOUNDRY_IQ_API_VERSION = "2026-11-01-preview"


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


class FoundryIQClient:
    """Minimal MCP Streamable HTTP client for a Foundry IQ knowledge base endpoint.

    Auth: `FOUNDRY_IQ_API_KEY` (api-key header, dev only) or `FOUNDRY_IQ_BEARER`
    (Entra token for https://search.azure.com/.default with Search Index Data Reader).
    `FOUNDRY_IQ_USER_TOKEN` is sent as x-ms-query-source-authorization when present;
    without it, permission-enabled sources return results unfiltered.
    """

    def __init__(self, endpoint: str, knowledge_base: str, api_key: str = "", bearer: str = "", user_token: str = "",
                 api_version: str = FOUNDRY_IQ_API_VERSION, opener=urllib.request.urlopen):
        self.url = f"{endpoint.rstrip('/')}/knowledgebases/{knowledge_base}/mcp?api-version={api_version}"
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if api_key:
            self.headers["api-key"] = api_key
        if bearer:
            self.headers["Authorization"] = f"Bearer {bearer}"
        if user_token:
            self.headers["x-ms-query-source-authorization"] = user_token
        self.opener = opener
        self.session_id = ""
        self._next = 0

    @classmethod
    def from_env(cls) -> "FoundryIQClient":
        endpoint = os.environ.get("FOUNDRY_IQ_ENDPOINT", "")
        kb = os.environ.get("FOUNDRY_IQ_KB", "")
        if not endpoint or not kb:
            raise RuntimeError("set FOUNDRY_IQ_ENDPOINT and FOUNDRY_IQ_KB (see infra/foundry-iq/README.md)")
        return cls(endpoint, kb, os.environ.get("FOUNDRY_IQ_API_KEY", ""), os.environ.get("FOUNDRY_IQ_BEARER", ""),
                   os.environ.get("FOUNDRY_IQ_USER_TOKEN", ""))

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict:
        message: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notify:
            self._next += 1
            message["id"] = self._next
        headers = dict(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        request = urllib.request.Request(self.url, json.dumps(message).encode(), headers, method="POST")
        with self.opener(request, timeout=60) as response:
            self.session_id = response.headers.get("Mcp-Session-Id", self.session_id) or ""
            body = response.read().decode("utf-8")
            content_type = response.headers.get("Content-Type", "")
        if notify or not body.strip():
            return {}
        payload = parse_mcp_body(body, content_type)
        if "error" in payload:
            raise RuntimeError(f"MCP error from Foundry IQ: {payload['error']}")
        return payload.get("result", {})

    def connect(self) -> dict:
        result = self._rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                          "clientInfo": {"name": "control-tower", "version": "0.1.0"}})
        self._rpc("notifications/initialized", notify=True)
        return result

    def list_tools(self) -> list[dict]:
        return self._rpc("tools/list", {}).get("tools", [])

    def retrieve(self, query: str, tool: str = "knowledge_base_retrieve") -> dict:
        tools = {t["name"]: t for t in self.list_tools()}
        if tool not in tools:
            raise RuntimeError(f"{tool} not offered; tools: {sorted(tools)}")
        props = tools[tool].get("inputSchema", {}).get("properties", {})
        arg = next((name for name in ("query_variants", "query", "queries", "request", "input") if name in props), None)
        if arg is None:
            raise RuntimeError(f"unrecognised {tool} input schema: {sorted(props)}")
        value = [query] if props[arg].get("type") == "array" else query
        return self._rpc("tools/call", {"name": tool, "arguments": {arg: value}})


def summarize_retrieval(result: dict) -> list[dict]:
    """Compact view of a knowledge_base_retrieve result: one row per cited source document."""
    rows = []
    for item in result.get("content", []):
        text = item.get("text", "")
        if not text.startswith("{"):
            continue
        data = json.loads(text).get("sourceData", {})
        if data:
            rows.append({"doc_id": data.get("doc_id"), "title": data.get("title"), "source": data.get("source"),
                         "allowed_groups": data.get("allowed_groups"), "snippet": (data.get("content") or "")[:200]})
    return rows


def parse_mcp_body(body: str, content_type: str) -> dict:
    if "text/event-stream" in content_type or body.lstrip().startswith(("event:", "data:")):
        data = [line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
        for chunk in reversed(data):
            if chunk:
                return json.loads(chunk)
        return {}
    return json.loads(body)
