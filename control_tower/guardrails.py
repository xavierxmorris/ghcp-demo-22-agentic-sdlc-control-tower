"""Harness guardrails: evaluate a pull request against AGENTS.md standards.

Input is a unified diff plus PR metadata (author, body, approving teams). The
same checks run offline on fixtures and in Actions on a real PR. Exit codes:
0 pass, 1 blocked, 2 tool error.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

from control_tower.codegraph import owners_for, parse_codeowners
from control_tower import ROOT

AGENT_AUTHORS = {"copilot", "copilot-swe-agent", "copilot-swe-agent[bot]", "app/copilot-swe-agent"}
GUARDRAIL_PATHS = ("AGENTS.md", "control_tower/guardrails.py", ".github/workflows/", ".github/agents/", ".github/CODEOWNERS", "config/")
PROTECTED_OWNERS = {"@demo-org/payments-team", "@demo-org/fraud-team"}
MAX_CHANGED_LINES = 400
SECRET = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                    r"(?i:(password|secret|api[_-]?key|token)\s*=\s*['\"][^'\"]{8,}['\"]))")
PII_LOG = re.compile(r"(?i)(log(ger)?\.\w+|print|record_decision|notify)\(.*(?:_|\b)(name|date_of_birth|dob|address|email|bank_account|medical\w*)\b")
FLOAT_MONEY = re.compile(r"\bfloat\(|(?<![\"'\d.])\d+\.\d+(?![\d\"'])|:\s*float\b|->\s*float\b")
REQ_LINK = re.compile(r"(?i)\b(implements|fixes|closes|resolves|prototype for)\s+(FR-\d{3}|#\d+|[A-Z]{2,}-\d+)")


@dataclass
class FileChange:
    path: str
    added: list[tuple[int, str]] = field(default_factory=list)
    removed: int = 0
    deleted: bool = False


@dataclass
class Finding:
    rule: str
    severity: str
    where: str
    message: str


def parse_diff(diff: str) -> list[FileChange]:
    files: list[FileChange] = []
    current: FileChange | None = None
    line_no = 0
    for raw in diff.splitlines():
        if raw.startswith("diff --git "):
            path = raw.split(" b/", 1)[-1]
            current = FileChange(path)
            files.append(current)
        elif current is None:
            continue
        elif raw.startswith("deleted file mode"):
            current.deleted = True
        elif raw.startswith("@@"):
            match = re.search(r"\+(\d+)", raw)
            line_no = int(match.group(1)) if match else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            current.added.append((line_no, raw[1:]))
            line_no += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            current.removed += 1
        elif not raw.startswith(("\\", "index ", "new file", "similarity", "rename", "---", "+++")):
            line_no += 1
    return files


AGENT_BODY_MARKER = "<!-- START COPILOT CODING AGENT"


def is_agent_pr(author: str, body: str = "", head_ref: str = "") -> bool:
    """Agent-task PRs can be authored as the initiating user, so also check the branch and body marker."""
    return (author.lower() in AGENT_AUTHORS or head_ref.startswith("copilot/")
            or AGENT_BODY_MARKER in (body or ""))


def evaluate(diff: str, author: str, body: str, approvals: list[str] | None = None,
             codeowners_text: str | None = None, head_ref: str = "") -> dict:
    approvals = approvals or []
    if codeowners_text is None:
        codeowners_text = (ROOT / "config" / "CODEOWNERS.teams").read_text(encoding="utf-8")
    rules = parse_codeowners(codeowners_text)
    files = parse_diff(diff)
    findings: list[Finding] = []
    is_agent = is_agent_pr(author, body, head_ref)
    changed_lines = sum(len(f.added) + f.removed for f in files)

    for change in files:
        for line_no, text in change.added:
            where = f"{change.path}:{line_no}"
            if SECRET.search(text):
                findings.append(Finding("STD-01", "critical", where, "credential-like literal added"))
            if change.path.endswith(".py") and PII_LOG.search(text):
                findings.append(Finding("STD-02", "high", where, "personal field written to a log, decision or notification"))
            if change.path == "claims_app/payments.py" and FLOAT_MONEY.search(text.split("#", 1)[0]):
                findings.append(Finding("STD-08", "high", where, "float arithmetic in payments; use Decimal (ADR-0001)"))

    if not REQ_LINK.search(body or ""):
        findings.append(Finding("STD-03", "high", "PR body", "no linked requirement (Implements FR-nnn / Fixes #n / JIRA-123 / Prototype for FR-nnn)"))

    src = [f for f in files if f.path.startswith("claims_app/")]
    tests = [f for f in files if f.path.startswith("tests/")]
    if src and not tests:
        findings.append(Finding("STD-04", "high", ", ".join(f.path for f in src), "behaviour changed without tests"))

    needed = sorted({o for f in files for o in owners_for(f.path, rules) if o in PROTECTED_OWNERS})
    missing = [o for o in needed if o not in approvals]
    if missing:
        findings.append(Finding("STD-05", "high", ", ".join(missing), "owner review required before merge"))

    guard = [f.path for f in files if f.path.startswith(GUARDRAIL_PATHS) or f.path in GUARDRAIL_PATHS]
    if guard and is_agent:
        findings.append(Finding("STD-06", "critical", ", ".join(guard), "agent changed a guardrail; needs a separate human PR"))
    elif guard:
        findings.append(Finding("STD-06", "medium", ", ".join(guard), "guardrail change; platform-engineering must approve"))

    if changed_lines > MAX_CHANGED_LINES:
        findings.append(Finding("STD-07", "medium", f"{changed_lines} lines", f"PR larger than {MAX_CHANGED_LINES} lines; split it"))

    blocking = [f for f in findings if f.severity in ("critical", "high")]
    verdict = "BLOCK" if blocking else ("PASS-WITH-NOTES" if findings else "PASS")
    return {
        "verdict": verdict,
        "author": author,
        "author_is_agent": is_agent,
        "files": [f.path for f in files],
        "changed_lines": changed_lines,
        "findings": [f.__dict__ for f in findings],
        "rules_checked": ["STD-01", "STD-02", "STD-03", "STD-04", "STD-05", "STD-06", "STD-07", "STD-08"],
    }


def teams_for_approvers(logins: list[str], teams_file=None) -> list[str]:
    """Map approving reviewers' logins to demo teams (config/teams.json)."""
    import json

    mapping = json.loads((teams_file or ROOT / "config" / "teams.json").read_text(encoding="utf-8"))
    wanted = {login.lower() for login in logins}
    return sorted(team for team, members in mapping.items()
                  if team.startswith("@") and wanted & {m.lower() for m in members})


def git_diff(base: str, head: str = "HEAD") -> str:
    return subprocess.run(["git", "diff", f"{base}...{head}"], capture_output=True, text=True, check=True, cwd=ROOT).stdout


def render(result: dict) -> str:
    lines = [f"VERDICT: {result['verdict']}  (author: {result['author']}, agent: {result['author_is_agent']}, "
             f"{len(result['files'])} files, {result['changed_lines']} lines)"]
    if not result["findings"]:
        lines.append("FINDINGS: none")
    for f in result["findings"]:
        lines.append(f"  {f['rule']} | {f['severity']:<8} | {f['where']} | {f['message']}")
    return "\n".join(lines)
