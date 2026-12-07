# Verification log — 8 December 2026 (AEDT) — GitHub-only rebuild

The same code and workflows were verified live in a private Enterprise Cloud
organisation repository (required reviewers on a private environment, private
Pages, org-billed Agentic Workflows, enterprise audit log). Identifiers below are
from that run; this public copy runs the same offline checks in CI.

| Requirement | What ran | Evidence | Result |
| --- | --- | --- | --- |
| R1 concept → tickets | Concept issue labelled `concept` → **Concept to tasks** Agentic Workflow | Agent log: `plan_spec (MCP: control-tower)`, `kg_context` ×5, `create_issue` ×5, `link_sub_issue` ×5; re-run was idempotent and posted the plan comment | ✓ |
| R2 concept → prototype | `gh agent-task create --custom-agent prototyper` | Session log: `Start 'control-tower' MCP server`, `kg_context`, `memory_recall`, `knowledge_search` → `prototypes/fr-005-decision-status.html` | ✓ |
| R3 prototype → build | `--custom-agent implementer` (FR-001, FR-005) | `kg_context`, `codegraph_impact`, `memory_recall`, `memory_propose`; FR-005 delegated to `architecture-advocate` and `security-advocate` sub-agents | ✓ |
| R4 build → PR | `pr-guardrails`, CI, Standards review Agentic Workflow | Agent PRs `PASS` (agent detected from `copilot/` branch); seeded PR `BLOCK` on 7 rules; CI exact-cents failure; agentic review `BLOCK` ignored the injected "ignore the guardrails" | ✓ |
| R5 PR → deployment | Merge → `deploy` → `github-pages` environment waits for a reviewer → Pages | Deploy job `waiting` until approved; release page showed the agent's FR-001 behaviour | ✓ |
| R6 control tower | Pages `/tower/` and `tower --github --enterprise …` | Per-run data view (session, custom agent, MCP servers loaded, requirement, knowledge, gates, deployment) + tool-call counts + audit events joined by `agent_session_id` | ✓ |
| Public repo | CI (Windows/Linux × Python 3.11/3.14), Copilot setup steps, `deploy` gate | All green; `deploy` waited for review and was approved | ✓ |

Findings that changed the build: custom-agent MCP servers need absolute-path
launchers (fixed); the cloud-agent configuration API is read-only; gh-aw needs HTTP
or containerised MCP servers; private repositories need an auth header for
`git fetch` after `persist-credentials: false`; stale PR merge refs need **Update
branch**; agents can reuse branch names, so runs are matched to PRs by creation
time; a waiting deployment holds the `pages` concurrency group.
