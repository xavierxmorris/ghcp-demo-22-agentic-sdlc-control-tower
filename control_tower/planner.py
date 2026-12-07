"""Spec -> task breakdown -> tracker tickets (GitHub Issues live, Jira via adapter).

A spec is Markdown with `### FR-nnn: title` sections. Each section carries
`component`, `depends`, `risk` and an `acceptance` list. The planner turns it
into dependency-ordered, agent-ready tasks and renders them for a tracker.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from control_tower import ROOT

FR_HEADING = re.compile(r"^###\s+(FR-\d{3}):\s*(.+?)\s*$")
FIELD = re.compile(r"^-\s+(component|depends|risk):\s*(.+?)\s*$")
META = re.compile(r"^-\s+(spec-id|status|related knowledge):\s*(.+?)\s*$")
RISK_LABEL = {"low": "risk:low", "medium": "risk:medium", "high": "risk:high"}
REVIEW_AGENTS_FOR_RISK = {"low": ["architecture-advocate"], "medium": ["architecture-advocate", "security-advocate"], "high": ["architecture-advocate", "security-advocate"]}


class SpecError(ValueError):
    """Raised when a spec is malformed or its dependencies are inconsistent."""


@dataclass
class Task:
    task_id: str
    title: str
    component: str
    depends: list[str]
    risk: str
    acceptance: list[str]
    spec_id: str
    knowledge: list[str] = field(default_factory=list)
    order: int = 0

    @property
    def labels(self) -> list[str]:
        labels = ["agent-ready", RISK_LABEL[self.risk], f"spec:{self.spec_id}"]
        if self.risk == "high":
            labels.append("needs-owner-review")
        return labels

    @property
    def custom_agent(self) -> str:
        return "implementer"

    @property
    def review_agents(self) -> list[str]:
        return REVIEW_AGENTS_FOR_RISK[self.risk]


def parse_spec(text: str) -> tuple[dict[str, str], list[Task]]:
    meta: dict[str, str] = {}
    tasks: list[Task] = []
    current: Task | None = None
    in_acceptance = False
    for raw in text.splitlines():
        line = raw.rstrip()
        heading = FR_HEADING.match(line)
        if heading:
            current = Task(heading.group(1), heading.group(2), "", [], "", [], "")
            tasks.append(current)
            in_acceptance = False
            continue
        if current is None:
            match = META.match(line)
            if match:
                meta[match.group(1)] = match.group(2)
            continue
        if line.startswith("## "):
            current = None
            continue
        match = FIELD.match(line)
        if match:
            key, value = match.groups()
            if key == "depends":
                current.depends = [] if value.lower() == "none" else [v.strip() for v in value.split(",")]
            else:
                setattr(current, key, value)
            in_acceptance = False
        elif line.strip() == "- acceptance:":
            in_acceptance = True
        elif in_acceptance and line.startswith("  - "):
            current.acceptance.append(line[4:].strip())
    spec_id = meta.get("spec-id")
    if not spec_id:
        raise SpecError("spec is missing '- spec-id:'")
    knowledge = [k.strip() for k in meta.get("related knowledge", "").split(",") if k.strip()]
    for task in tasks:
        task.spec_id = spec_id
        task.knowledge = knowledge
        if not task.component:
            raise SpecError(f"{task.task_id} has no component")
        if task.risk not in RISK_LABEL:
            raise SpecError(f"{task.task_id} risk must be low, medium or high")
        if not task.acceptance:
            raise SpecError(f"{task.task_id} has no acceptance criteria")
    return meta, order_tasks(tasks)


def order_tasks(tasks: list[Task]) -> list[Task]:
    by_id = {task.task_id: task for task in tasks}
    for task in tasks:
        unknown = [dep for dep in task.depends if dep not in by_id]
        if unknown:
            raise SpecError(f"{task.task_id} depends on unknown {unknown}")
    ordered: list[Task] = []
    state: dict[str, str] = {}

    def visit(task_id: str, path: tuple[str, ...]) -> None:
        if state.get(task_id) == "done":
            return
        if state.get(task_id) == "active":
            raise SpecError("dependency cycle: " + " -> ".join(path + (task_id,)))
        state[task_id] = "active"
        for dep in by_id[task_id].depends:
            visit(dep, path + (task_id,))
        state[task_id] = "done"
        ordered.append(by_id[task_id])

    for task in tasks:
        visit(task.task_id, ())
    for index, task in enumerate(ordered, 1):
        task.order = index
    return ordered


def issue_title(task: Task) -> str:
    return f"[{task.spec_id}/{task.task_id}] {task.title}"


def issue_body(task: Task) -> str:
    deps = ", ".join(task.depends) or "none"
    lines = [
        f"<!-- control-tower:task {task.spec_id}/{task.task_id} -->",
        f"**Requirement:** {task.task_id} from `specs/` ({task.spec_id})",
        f"**Component:** `{task.component}`",
        f"**Risk:** {task.risk} · **Depends on:** {deps} · **Custom agent:** `{task.custom_agent}` · **Review agents:** {', '.join(task.review_agents)}",
        "",
        "### Acceptance criteria",
        *[f"- [ ] {item}" for item in task.acceptance],
        "",
        "### Context the agent must load first",
        f"- `codegraph_impact` for `{task.component}` (callers, owners, tests)",
        f"- `knowledge_search` for: {', '.join(task.knowledge) or task.title}",
        "- `memory_recall` for the component's module",
        "",
        "### Definition of done",
        "- PR body contains `Implements " + task.task_id + "` and passes `pr-guardrails`.",
        "- Tests cover every acceptance criterion; AGENTS.md standards hold.",
        "- No merge or deployment by the agent; owners review high-risk changes.",
    ]
    return "\n".join(lines)


def to_text_paragraph(text: str) -> dict:
    return {"type": "paragraph", "content": [{"type": "text", "text": text}]}


def jira_payload(task: Task, project_key: str) -> dict:
    """Jira Cloud REST v3 create-issue body; description uses Atlassian Document Format."""
    content = [
        to_text_paragraph(f"Requirement {task.task_id} ({task.spec_id}). Component: {task.component}."),
        {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Acceptance criteria"}]},
        {
            "type": "bulletList",
            "content": [{"type": "listItem", "content": [to_text_paragraph(item)]} for item in task.acceptance],
        },
    ]
    return {
        "fields": {
            "project": {"key": project_key},
            "issuetype": {"name": "Story"},
            "summary": issue_title(task),
            "labels": [label.replace(":", "-") for label in task.labels],
            "description": {"type": "doc", "version": 1, "content": content},
        }
    }


class GitHubIssuesAdapter:
    """Creates GitHub issues with `gh`. Dry-run unless live=True; idempotent by title."""

    name = "github"

    def __init__(self, repo: str | None, live: bool = False, runner=subprocess.run):
        self.repo = repo
        self.live = live
        self.runner = runner

    def _gh(self, *args: str) -> str:
        cmd = ["gh", *args] + (["--repo", self.repo] if self.repo else [])
        result = self.runner(cmd, capture_output=True, text=True, check=True)
        return result.stdout

    def existing_titles(self) -> set[str]:
        out = self._gh("issue", "list", "--state", "all", "--limit", "200", "--json", "title")
        return {item["title"] for item in json.loads(out or "[]")}

    def ensure_labels(self, labels: set[str]) -> None:
        for label in sorted(labels):
            self._gh("label", "create", label, "--force", "--color", "5319e7")

    def publish(self, tasks: list[Task]) -> list[dict]:
        results = []
        existing = self.existing_titles() if self.live else set()
        if self.live:
            self.ensure_labels({label for task in tasks for label in task.labels})
        for task in tasks:
            title = issue_title(task)
            record = {"tracker": "github", "task": task.task_id, "title": title, "labels": task.labels}
            if title in existing:
                record["status"] = "exists"
            elif not self.live:
                record["status"] = "dry-run"
            else:
                args = ["issue", "create", "--title", title, "--body", issue_body(task)]
                for label in task.labels:
                    args += ["--label", label]
                record["url"] = self._gh(*args).strip()
                record["status"] = "created"
            results.append(record)
        return results


class JiraFixtureAdapter:
    """Writes Jira v3 create-issue payloads to a synthetic project instead of calling Jira.

    Replace with a live client (POST /rest/api/3/issue) or the Atlassian MCP
    server in a real tenant. Keys are assigned deterministically.
    """

    name = "jira"

    def __init__(self, project_key: str = "CLM", out_dir: Path | None = None, start: int = 2001):
        self.project_key = project_key
        self.out_dir = out_dir
        self.start = start

    def publish(self, tasks: list[Task]) -> list[dict]:
        results = []
        payloads = []
        for offset, task in enumerate(tasks):
            key = f"{self.project_key}-{self.start + offset}"
            payload = jira_payload(task, self.project_key)
            payloads.append({"key": key, "request": {"method": "POST", "path": "/rest/api/3/issue", "body": payload}})
            results.append({"tracker": "jira", "task": task.task_id, "key": key, "status": "fixture"})
        if self.out_dir:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            (self.out_dir / "jira-requests.json").write_text(json.dumps(payloads, indent=2) + "\n", encoding="utf-8")
        return results


def load_spec(path: Path | None = None) -> tuple[dict[str, str], list[Task]]:
    spec_path = path or ROOT / "specs" / "fast-track-v2.spec.md"
    return parse_spec(spec_path.read_text(encoding="utf-8"))


def plan_summary(tasks: list[Task]) -> list[dict]:
    return [
        {**asdict(task), "labels": task.labels, "custom_agent": task.custom_agent, "review_agents": task.review_agents, "issue_title": issue_title(task)}
        for task in tasks
    ]
