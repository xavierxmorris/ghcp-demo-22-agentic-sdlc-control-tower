"""Live control tower data from GitHub APIs only (works with the Actions GITHUB_TOKEN).

For every Copilot cloud agent run in a repository this joins:
- the cloud agent's Actions run (start, end, conclusion) and its log facts: the
  agent_session_id, custom agent, model, the MCP servers it actually loaded and
  the task it was given;
- the pull request it opened (requirement links, cited knowledge and memory);
- the PR's checks, human approvals and whether the merge reached the
  `github-pages` environment;
- optionally, enterprise audit-log events (`actor:Copilot`) with the same
  agent_session_id, when run with an enterprise owner's token.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import zipfile
from datetime import datetime

SESSION = re.compile(r"/agents/sessions/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
CUSTOM_AGENT = re.compile(r'Using "([^"]+)" \(')
MCP_SERVER = re.compile(r"Discovered MCP server: (\S+)")
MODEL = re.compile(r'Model resolution: .*resolved="([^"]+)"')
PROBLEM = re.compile(r"Problem statement \(\d+ chars, source=(\w+)\): (.+)")
FR = re.compile(r"\bFR-\d{3}\b")
ISSUE_REF = re.compile(r"(?i)\b(?:fixes|closes|resolves|implements)?\s*#(\d+)\b")
CITED = re.compile(r"\b(?:CONF-[A-Z]{3}-\d{3}|ADR-\d{4}|CLM-\d{4})\b")
MEMORY = re.compile(r"\bmem-[0-9a-z]{6,12}\b")
TOOL_CALL = re.compile(r"Call to ([a-z0-9-]+)-([a-z_]+)")
SUBAGENT = re.compile(r"Begin subagent: (\S+)")
REQ_LINK = re.compile(r"(?i)\b(implements|fixes|closes|resolves|prototype for)\s+(FR-\d{3}|#\d+|[A-Z]{2,}-\d+)")


def _gh(args: list[str], runner=subprocess.run, binary: bool = False):
    result = runner(["gh", *args], capture_output=True, text=not binary)
    if result.returncode:
        err = result.stderr if isinstance(result.stderr, str) else result.stderr.decode(errors="ignore")
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {err.strip()[:300]}")
    return result.stdout


def gh_json(path: str, runner=subprocess.run):
    return json.loads(_gh(["api", path], runner) or "null")


def parse_log_facts(text: str) -> dict:
    sessions = list(dict.fromkeys(SESSION.findall(text)))
    agent = CUSTOM_AGENT.search(text)
    model = MODEL.search(text)
    problem = PROBLEM.search(text)
    return {
        "agent_session_id": sessions[0] if sessions else None,
        "custom_agent": agent.group(1) if agent else None,
        "mcp_servers": list(dict.fromkeys(MCP_SERVER.findall(text))),
        "model": model.group(1) if model else None,
        "task_source": problem.group(1) if problem else None,
        "task_title": problem.group(2).strip()[:160] if problem else None,
    }


def run_log_text(repo: str, run_id: int, runner=subprocess.run) -> str:
    raw = _gh(["api", f"repos/{repo}/actions/runs/{run_id}/logs"], runner, binary=True)
    texts = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for name in zf.namelist():
            if name.endswith(".txt"):
                texts.append(zf.read(name).decode("utf-8", errors="ignore"))
    return "\n".join(texts)


def session_tool_calls(session_id: str, runner=subprocess.run) -> dict | None:
    """MCP tool calls from the agent session log. Needs an OAuth gh login; returns None in Actions."""
    try:
        text = _gh(["agent-task", "view", session_id, "--log"], runner)
    except (RuntimeError, OSError):
        return None
    calls: dict[str, int] = {}
    for server, tool in TOOL_CALL.findall(text):
        key = f"{server}/{tool}"
        calls[key] = calls.get(key, 0) + 1
    return {"mcp_tool_calls": calls, "subagents": list(dict.fromkeys(SUBAGENT.findall(text)))}


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def deployments(repo: str, runner=subprocess.run, environment: str = "github-pages") -> list[dict]:
    out = []
    for dep in gh_json(f"repos/{repo}/deployments?environment={environment}&per_page=30", runner) or []:
        statuses = gh_json(f"repos/{repo}/deployments/{dep['id']}/statuses?per_page=5", runner) or []
        state = statuses[0]["state"] if statuses else "pending"
        out.append({"id": dep["id"], "sha": dep["sha"], "created_at": dep["created_at"], "state": state,
                    "url": next((s.get("environment_url") for s in statuses if s.get("environment_url")), None)})
    return out


def pr_facts(repo: str, branch: str, runner=subprocess.run, started_at: str | None = None) -> dict | None:
    """The PR this run opened. Branch names can be reused, so pick the PR created closest to the run start."""
    owner = repo.split("/")[0]
    prs = gh_json(f"repos/{repo}/pulls?state=all&head={owner}:{branch}&per_page=20", runner) or []
    if not prs:
        return None
    start = _ts(started_at)
    if start:
        prs.sort(key=lambda p: abs((_ts(p["created_at"]) - start).total_seconds()))
    pr = prs[0]
    body = pr.get("body") or ""
    checks = gh_json(f"repos/{repo}/commits/{pr['head']['sha']}/check-runs?per_page=50", runner) or {}
    gates = []
    for check in checks.get("check_runs", []):
        if check["name"].lower().startswith(("copilot", "running copilot")):
            continue
        status = check.get("conclusion") or check.get("status")
        gates.append({"name": check["name"], "status": {"success": "pass", "failure": "fail", "neutral": "pass",
                                                         "skipped": "pass", "action_required": "pending"}.get(status, "pending")})
    reviews = gh_json(f"repos/{repo}/pulls/{pr['number']}/reviews?per_page=50", runner) or []
    approvers = sorted({r["user"]["login"] for r in reviews if r.get("state") == "APPROVED"})
    gates.append({"name": "human-review", "status": "approved" if approvers else "pending",
                  "detail": ", ".join(approvers)})
    return {
        "number": pr["number"], "title": pr["title"], "url": pr["html_url"], "author": pr["user"]["login"],
        "state": "merged" if pr.get("merged_at") else pr["state"], "draft": pr.get("draft", False),
        "merged_at": pr.get("merged_at"), "merge_commit_sha": pr.get("merge_commit_sha"),
        "body_links": [" ".join(m) for m in REQ_LINK.findall(body)],
        "requirements": sorted(set(FR.findall(pr["title"] + " " + body))),
        "knowledge_cited": sorted(set(CITED.findall(body))), "memory_cited": sorted(set(MEMORY.findall(body))),
        "gates": gates,
    }


# Audit fields that are not needed for the per-run view and can expose internal
# names (enterprise slug) or network details on screen.
REDACTED_AUDIT_FIELDS = frozenset({"business", "business_id", "actor_ip", "actor_location", "user_agent",
                                   "hashed_token", "programmatic_access_type", "request_id", "external_identity_nameid",
                                   "external_identity_username"})


def _iso(value):
    # Organisation audit-log events carry epoch milliseconds; the tower sorts ISO strings.
    if isinstance(value, (int, float)):
        from datetime import datetime, timezone
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return value


def redact_audit(events: list) -> list:
    out = []
    for e in events:
        if isinstance(e, dict):
            kept = {k: v for k, v in e.items() if k not in REDACTED_AUDIT_FIELDS}
            for key in ("@timestamp", "created_at"):
                if key in kept:
                    kept[key] = _iso(kept[key])
            out.append(kept)
    return out


def collect(repo: str, runner=subprocess.run, enterprise: str = "", limit: int = 20, session_logs: bool = False,
            release_sha: str = "", audit_org: str = "") -> dict:
    runs = gh_json(f"repos/{repo}/actions/runs?event=dynamic&per_page=50", runner) or {}
    agent_runs = [r for r in runs.get("workflow_runs", []) if str(r.get("path", "")).startswith("dynamic/copilot-swe-agent")]
    deps = deployments(repo, runner)
    audit = []
    phrase = f"actor:Copilot repo:{repo}".replace(" ", "+")
    if audit_org:
        audit = gh_json(f"orgs/{audit_org}/audit-log?phrase={phrase}&per_page=100", runner) or []
    elif enterprise:
        audit = gh_json(f"enterprises/{enterprise}/audit-log?phrase={phrase}&per_page=100", runner) or []
    audit = redact_audit(audit)
    out_runs = []
    for wr in agent_runs[:limit]:
        try:
            facts = parse_log_facts(run_log_text(repo, wr["id"], runner))
        except (RuntimeError, zipfile.BadZipFile):
            facts = parse_log_facts("")
        pr = pr_facts(repo, wr["head_branch"], runner, wr.get("run_started_at")) if wr.get("head_branch") else None
        gates = pr["gates"] if pr else []
        deployment = None
        if pr and pr.get("merged_at"):
            merged = _ts(pr["merged_at"])
            hits = [d for d in deps if d["sha"] == pr["merge_commit_sha"]
                    or (_ts(d["created_at"]) and merged and _ts(d["created_at"]) >= merged)]
            ok = [d for d in hits if d["state"] == "success"]
            deployment = (ok or hits or [None])[-1]
            if not ok and release_sha:
                deployment = {"sha": release_sha, "state": "in this release (awaiting approval)", "url": None,
                              "created_at": None}
            gates.append({"name": "deploy:github-pages", "status": "pass" if ok else "pending",
                          "detail": deployment["state"] if deployment else "not deployed yet"})
        sid = facts["agent_session_id"]
        calls = session_tool_calls(sid, runner) if session_logs and sid else None
        requirements = (pr or {}).get("requirements") or sorted(set(FR.findall(facts.get("task_title") or "")))
        issue = ISSUE_REF.search(facts.get("task_title") or "")
        out_runs.append({
            "agent_session_id": sid or f"run-{wr['id']}",
            "task": requirements[0] if requirements else None,
            "issue": int(issue.group(1)) if issue else None,
            "tracker_ref": None,
            "trigger": f"cloud agent ({facts.get('task_source') or 'job'})",
            "initiator": (pr or {}).get("author") or wr.get("triggering_actor", {}).get("login"),
            "executing_identity": "Copilot cloud agent on behalf of " + ((pr or {}).get("author") or "initiator"),
            "environment": "github-actions",
            "custom_agent": facts["custom_agent"],
            "model": facts["model"],
            "mcp_servers": facts["mcp_servers"],
            "state": "completed" if wr.get("conclusion") == "success" else (wr.get("conclusion") or wr.get("status")),
            "started_at": wr.get("run_started_at"), "completed_at": wr.get("updated_at") if wr.get("conclusion") else None,
            "ai_credits": None,
            "pr": pr, "gates": gates, "deployment": deployment,
            "mcp_calls": ([{"server": k.split("/")[0], "tool": f"{k.split('/')[1]} x{v}", "identity": "configured MCP server"}
                           for k, v in calls["mcp_tool_calls"].items()] if calls else
                          [{"server": s, "tool": "(loaded)", "identity": "configured MCP server"} for s in facts["mcp_servers"]]),
            "subagents": (calls or {}).get("subagents", []),
            "audit_events": [e for e in audit if sid and e.get("agent_session_id") == sid],
            "links": {"actions_run": wr.get("html_url"),
                      "session": f"https://github.com/{repo}/pull/{pr['number']}/agent-sessions/{sid}" if pr and sid else None},
            "live": True,
        })
    aw_runs = [{"name": r["name"], "event": r["event"], "conclusion": r.get("conclusion") or r.get("status"),
                "created_at": r["created_at"], "url": r["html_url"]}
               for r in (gh_json(f"repos/{repo}/actions/runs?per_page=60", runner) or {}).get("workflow_runs", [])
               if str(r.get("path", "")).endswith(".lock.yml")][:10]
    known = {r["agent_session_id"] for r in out_runs}
    orphans = [e for e in audit if e.get("agent_session_id") and e["agent_session_id"] not in known]
    return {"repo": repo, "runs": out_runs, "agentic_workflow_runs": aw_runs, "deployments": deps[:10],
            "audit": audit, "orphan_audit_events": orphans, "enterprise": enterprise or None,
            "audit_source": f"organisation audit log ({audit_org})" if audit_org else (f"enterprise audit log ({enterprise})" if enterprise else None)}
