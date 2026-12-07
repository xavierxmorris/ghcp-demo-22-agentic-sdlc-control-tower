"""Orchestration: start cloud agent work from a desktop, a schedule or an issue event.

Every path is a dry-run unless `live=True`. The plan records which identity is
used, so the control tower can show it next to the run.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from control_tower import ROOT
from control_tower.identity import route
from control_tower.planner import Task, issue_body, issue_title, load_spec

BOT = "copilot-swe-agent[bot]"


def desktop_command(task: Task, repo: str, base: str = "main") -> list[str]:
    """`gh agent-task create` runs as the engineer's own gh login (preview CLI command)."""
    prompt = f"{issue_title(task)}\n\n{issue_body(task)}"
    return ["gh", "agent-task", "create", prompt, "--repo", repo, "--base", base, "--custom-agent", task.custom_agent]


def assignment_request(repo: str, issue_number: int, task: Task, base: str = "main") -> dict:
    """REST body to assign an existing issue to Copilot (needs a user-to-server token)."""
    return {
        "method": "POST",
        "path": f"/repos/{repo}/issues/{issue_number}/assignees",
        "body": {
            "assignees": [BOT],
            "agent_assignment": {
                "target_repo": repo,
                "base_branch": base,
                "custom_instructions": "Load codegraph_impact, knowledge_search and memory_recall before editing. "
                                       "Follow AGENTS.md. Put 'Implements " + task.task_id + "' in the PR body.",
                "custom_agent": task.custom_agent,
                "model": "",
            },
        },
    }


def ready_tasks(done: set[str], in_flight: set[str], tasks: list[Task] | None = None, limit: int = 2) -> list[Task]:
    """Tasks whose dependencies are done and that are not already running, capped for cost control."""
    tasks = tasks if tasks is not None else load_spec()[1]
    ready = [t for t in tasks if t.task_id not in done | in_flight and all(d in done for d in t.depends)]
    return ready[: max(0, limit - len(in_flight))]


def plan_dispatch(initiator: str, repo: str, done: set[str] | None = None, in_flight: set[str] | None = None,
                  limit: int = 2) -> dict:
    tasks = ready_tasks(done or set(), in_flight or set(), limit=limit)
    identity = route("assign_copilot_or_create_agent_task", initiator)
    actions = []
    for task in tasks:
        if initiator == "engineer":
            actions.append({"task": task.task_id, "kind": "gh-agent-task", "command": desktop_command(task, repo)})
        else:
            actions.append({"task": task.task_id, "kind": "assign-issue",
                            "request": assignment_request(repo, 0, task)})
    return {"initiator": initiator, "repo": repo, "identity": identity, "concurrency_limit": limit,
            "dispatch": actions, "not_dispatched_now": sorted(
                t.task_id for t in load_spec()[1] if t.task_id not in {a["task"] for a in actions}
                and t.task_id not in (done or set()))}


def run_desktop(task_id: str, repo: str, live: bool = False, runner=subprocess.run) -> dict:
    task = next(t for t in load_spec()[1] if t.task_id == task_id)
    command = desktop_command(task, repo)
    if not live:
        return {"mode": "dry-run", "command": command}
    result = runner(command, capture_output=True, text=True)
    return {"mode": "live", "command": command[:3] + ["<prompt>"] + command[4:], "exit": result.returncode,
            "stdout": result.stdout.strip()[-2000:], "stderr": result.stderr.strip()[-2000:]}


def write_plan(path: Path, plan: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")


TASK_IN_TITLE = re.compile(r"^\[(?P<spec>[A-Z0-9-]+)/(?P<task>FR-\d{3})\]")
COPILOT_LOGINS = {"copilot", "copilot-swe-agent", "copilot-swe-agent[bot]"}


def _gh_json(args: list[str], runner) -> list | dict:
    out = runner(["gh", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out or "[]")


def tracker_state(repo: str, runner=subprocess.run) -> dict:
    """Read task issues from GitHub: which FR ids are done, in flight with Copilot, or waiting."""
    issues = _gh_json(["issue", "list", "--repo", repo, "--state", "all", "--limit", "200", "--label", "agent-ready",
                       "--json", "number,title,state,assignees"], runner)
    state = {"done": set(), "in_flight": set(), "open": {}}
    for issue in issues:
        match = TASK_IN_TITLE.match(issue["title"])
        if not match:
            continue
        task_id = match.group("task")
        if issue["state"].upper() == "CLOSED":
            state["done"].add(task_id)
            continue
        state["open"][task_id] = issue["number"]
        if {a.get("login", "").lower() for a in issue.get("assignees", [])} & COPILOT_LOGINS:
            state["in_flight"].add(task_id)
    return state


def assign_issue(repo: str, number: int, live: bool = False, runner=subprocess.run, base: str = "main") -> dict:
    """Assign one task issue to Copilot if its dependencies are done. Live needs GH_TOKEN = a user token."""
    issue = _gh_json(["issue", "view", str(number), "--repo", repo, "--json", "number,title,state,assignees"], runner)
    match = TASK_IN_TITLE.match(issue["title"])
    if not match:
        return {"issue": number, "status": "skipped", "reason": "not a control-tower task issue"}
    task = next((t for t in load_spec()[1] if t.task_id == match.group("task")), None)
    if task is None:
        return {"issue": number, "status": "skipped", "reason": "task not in spec"}
    state = tracker_state(repo, runner)
    missing = [d for d in task.depends if d not in state["done"]]
    if missing:
        return {"issue": number, "task": task.task_id, "status": "blocked", "reason": f"waiting on {missing}"}
    if task.task_id in state["in_flight"]:
        return {"issue": number, "task": task.task_id, "status": "exists", "reason": "already assigned to Copilot"}
    request = assignment_request(repo, number, task, base)
    if not live:
        return {"issue": number, "task": task.task_id, "status": "dry-run", "request": request}
    result = runner(["gh", "api", "--method", "POST", request["path"], "-H", "X-GitHub-Api-Version: 2022-11-28",
                     "--input", "-"], input=json.dumps(request["body"]), capture_output=True, text=True)
    if result.returncode:
        return {"issue": number, "task": task.task_id, "status": "error", "reason": result.stderr.strip()[-500:]}
    assignees = [a.get("login") for a in json.loads(result.stdout or "{}").get("assignees", [])]
    return {"issue": number, "task": task.task_id, "status": "assigned", "assignees": assignees}


def scheduled_dispatch(repo: str, live: bool = False, limit: int = 2, runner=subprocess.run) -> dict:
    """What a nightly schedule does: start ready tasks up to the concurrency limit."""
    state = tracker_state(repo, runner)
    ready = ready_tasks(state["done"], state["in_flight"], limit=limit)
    results = []
    for task in ready:
        number = state["open"].get(task.task_id)
        if number is None:
            results.append({"task": task.task_id, "status": "skipped", "reason": "no open issue; run spec-to-issues"})
        else:
            results.append(assign_issue(repo, number, live, runner))
    return {"repo": repo, "live": live, "limit": limit, "done": sorted(state["done"]),
            "in_flight": sorted(state["in_flight"]), "results": results}


def default_repo() -> str:
    try:
        out = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                             capture_output=True, text=True, cwd=ROOT, timeout=20)
        return out.stdout.strip() or "OWNER/ghcp-demo-22-agentic-sdlc-control-tower"
    except (OSError, subprocess.SubprocessError):
        return "OWNER/ghcp-demo-22-agentic-sdlc-control-tower"
