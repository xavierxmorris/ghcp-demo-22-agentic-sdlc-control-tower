"""Repository contract for ghcp-demo-22-agentic-sdlc-control-tower."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from control_tower.guardrails import evaluate  # noqa: E402
from control_tower.planner import load_spec  # noqa: E402

REQUIRED = (
    "README.md", "DEMO-CARD.md", "WALKTHROUGH.md", "PROMPTS.md", "AGENTS.md", "go.ps1", "pyproject.toml",
    "docs/ARCHITECTURE.md", "docs/SOURCES.md", "docs/mcp/repo-mcp-config.json",
    ".github/copilot-instructions.md", ".github/workflows/ci.yml", ".github/workflows/pr-guardrails.yml",
    ".github/workflows/spec-to-issues.yml", ".github/workflows/invoke-agent.yml", ".github/workflows/deploy.yml",
    ".github/workflows/scheduled-dispatch.yml", ".github/workflows/copilot-setup-steps.yml",
    ".github/workflows/concept-to-tasks.md", ".github/workflows/concept-to-tasks.lock.yml",
    ".github/workflows/standards-review.md", ".github/workflows/standards-review.lock.yml",
    ".github/workflows/ready-task-orchestrator.md", ".github/workflows/ready-task-orchestrator.lock.yml",
    "docs/MCP-IN-CLOUD-AGENTS.md", "docs/ORCHESTRATION-OPTIONS.md",
    "fixtures/sample-claims.json", "config/demo.json",
    "config/CODEOWNERS.teams", "config/teams.json", "specs/fast-track-v2.spec.md",
    "fixtures/prs/seeded-bad.json", "fixtures/prs/good.json", "fixtures/runs/runs.json",
)
AGENTS = ("spec-planner", "prototyper", "implementer", "architecture-advocate", "security-advocate")
CUSTOMER = "T" + "AL"  # built so this checker does not match itself
FORBIDDEN = re.compile(rf"\b{CUSTOMER}\b|{CUSTOMER.lower()}\.com\.au")


def main() -> int:
    missing = [p for p in REQUIRED if not (ROOT / p).is_file()]
    if missing:
        raise SystemExit(f"missing: {missing}")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for heading in ("## Honesty notes", "## What is verified live"):
        if heading not in readme:
            raise SystemExit(f"README.md needs '{heading}'")
    config = json.loads((ROOT / "config" / "demo.json").read_text(encoding="utf-8"))
    runsheet = (ROOT / config["run_sheet"]).read_text(encoding="utf-8")
    for marker in ("Day-before pre-flight", "Fallback", "What it proves", "Cut if running late", "Context in action"):
        if marker not in runsheet:
            raise SystemExit(f"RUN-SHEET.md needs '{marker}'")
    for name in AGENTS:
        text = (ROOT / ".github" / "agents" / f"{name}.agent.md").read_text(encoding="utf-8")
        front = text.split("---", 2)[1]
        if "description:" not in front or "control-tower" not in front:
            raise SystemExit(f"{name}: frontmatter needs description and mcp-servers")
    for path in (ROOT.rglob("*") if config["customer_neutral"] else []):
        if path.is_file() and ".git" not in path.parts and "out" not in path.parts and path.suffix in {".md", ".py", ".json", ".yml", ".ps1"}:
            if FORBIDDEN.search(path.read_text(encoding="utf-8", errors="ignore")):
                raise SystemExit(f"customer name found in public repo: {path.relative_to(ROOT)}")
    json.loads((ROOT / "docs" / "mcp" / "repo-mcp-config.json").read_text(encoding="utf-8"))
    _, tasks = load_spec()
    bad = json.loads((ROOT / "fixtures" / "prs" / "seeded-bad.json").read_text(encoding="utf-8"))
    verdict = evaluate((ROOT / "fixtures" / "prs" / bad["diff"]).read_text(encoding="utf-8"), bad["author"], bad["body"])["verdict"]
    if verdict != "BLOCK":
        raise SystemExit("seeded bad PR must be blocked")
    if re.search(r"(?i)foundry", "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ROOT.rglob("*.py")
                                       if ".git" not in p.parts and p.name != "check_repo.py")):
        raise SystemExit("the live demo is GitHub-only: no Foundry code paths")
    print(f"Verified {len(REQUIRED)} artifacts, {len(AGENTS)} custom agents, {len(tasks)} spec tasks, "
          "seeded-PR block" + (" and customer-neutral content." if config["customer_neutral"] else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
