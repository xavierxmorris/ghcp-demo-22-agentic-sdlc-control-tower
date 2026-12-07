# ghcp-demo-22 — Agentic SDLC on GitHub: concept → tasks → prototype → build → PR → deployment, with a control tower

A runnable, customer-neutral reference for an **end-to-end agentic SDLC that runs
entirely on GitHub and GitHub Copilot**. One synthetic life-insurance claims
feature (Fast-track claims v2) goes from a concept issue to production:

1. An **Agentic Workflow** (gh-aw) breaks the concept into agent-ready sub-issues (Jira via MCP as an option).
2. A **`prototyper` custom agent** builds a clickable HTML prototype.
3. An **`implementer` custom agent** builds it, then delegates review to specialist sub-agents.
4. **Guardrails**, a **standards-review Agentic Workflow** and owner routing gate the PR (a seeded bad PR is blocked).
5. A human merges; the **`github-pages` environment** waits for a required reviewer before deploying.
6. A **control tower** gives a data view over each agent run: session, custom agent, MCP servers, requirement, knowledge cited, gates, deployment and audit events.
7. **Context engineering at every step**: a repository **knowledge graph**, a **code graph** and **reviewed memory**, served to every agent through MCP.

Offline paths run on Python 3.11+ with the standard library only. Live paths use
real GitHub issues, cloud agent sessions, Agentic Workflows, Actions and Pages.

| Start here | |
| --- | --- |
| Run sheet (40–45 min, click by click) | [RUN-SHEET.md](RUN-SHEET.md) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Starting agents from other systems | [docs/ORCHESTRATION-OPTIONS.md](docs/ORCHESTRATION-OPTIONS.md) |
| Prompts | [PROMPTS.md](PROMPTS.md) |
| Sources (dated) | [docs/SOURCES.md](docs/SOURCES.md) |
| Evidence | [iteration/](iteration/) |

## Quick start

```powershell
./go.ps1 -Check              # tests, repo contract, site build (offline)
./go.ps1                     # seven segments with presenter notes (offline)
./go.ps1 -Segment 6          # the control tower page
python -m control_tower kg context FR-003     # what an agent loads first
```

Live switches (they act on `-Repo`, default this checkout's GitHub repo):
`-Concept`, `-Prototype FR-005`, `-Build FR-005`, `-SeedPr bad|good`, `-Approve`,
`-Segment 6 -LiveTower`, `-ResetLive`. Clear `GH_TOKEN` first: `gh agent-task`
needs your OAuth login.

## What is in the box

| Path | Purpose |
| --- | --- |
| `specs/` | Concept text and SPEC-FT2 (FR-001…005 with dependencies, risk, acceptance) |
| `claims_app/` | Synthetic claims service the agents change |
| `.github/workflows/concept-to-tasks.md` | Agentic Workflow: concept → sub-issues (safe outputs) |
| `.github/workflows/standards-review.md` | Agentic Workflow: shared PR review pattern |
| `.github/agents/` | `spec-planner`, `prototyper`, `implementer`, `architecture-advocate`, `security-advocate` |
| `AGENTS.md`, `pr-guardrails.yml` | Harness contract (STD-01…08) and its deterministic gate |
| `deploy.yml` | Tests → build → `github-pages` environment (required reviewer) → Pages |
| `invoke-agent.yml` | Start agent work from a label, `workflow_dispatch` or `repository_dispatch` |
| `control_tower/kg.py` | Knowledge graph over spec, ADRs, Confluence/Jira exports, code, owners, tests, memory |
| `control_tower/codegraph.py`, `memory.py` | Code graph; memory that agents propose and humans accept |
| `control_tower/mcp_server.py` | `control-tower` and `jira-synthetic` MCP servers (stdio + HTTP for gh-aw) |
| `control_tower/github_tower.py`, `tower.py`, `site.py` | Control tower from GitHub APIs (+ enterprise audit log) and the Pages site |
| `copilot-setup-steps.yml` | Installs the MCP launchers that cloud agent sessions start |
| `docs/mcp/repo-mcp-config.json` | Repository MCP settings (Settings → Copilot → MCP servers) |

## Setting it up in your own repository

1. **Pages:** Settings → Pages → Source: **GitHub Actions**.
2. **Gate:** Settings → Environments → `github-pages` → **Required reviewers**. On
   private repositories this needs GitHub Enterprise; public repositories work on any plan.
3. **MCP for every session:** paste `docs/mcp/repo-mcp-config.json` into
   Settings → Copilot → MCP servers. Custom agents also declare it in their profiles.
4. **Agentic Workflows:** in an organisation repository with organisation-billed
   Copilot, `copilot-requests: write` is enough. In a personal repository, remove
   that permission, set `COPILOT_GITHUB_TOKEN` (`gh aw secrets set`) and run `gh aw compile`.
5. **Labels:** `./go.ps1 -Concept` creates `concept` and `agent-ready`.

## What is verified live

Observed on 7–8 December 2026; see [iteration/](iteration/):

- The concept-to-tasks Agentic Workflow called `plan_spec` and `kg_context` for
  every requirement through the `control-tower` MCP server. It then created and
  linked five sub-issues.
- Desktop-started `prototyper` and `implementer` sessions logged
  `Start 'control-tower' MCP server` and called `kg_context`, `codegraph_impact`,
  `memory_recall` and `knowledge_search`. The FR-005 build delegated to the
  `architecture-advocate` and `security-advocate` sub-agents.
- `pr-guardrails` passed the agent PRs and blocked the seeded PR on seven rules.
  CI's exact-cents test also failed it.
- A merge waited at the `github-pages` environment until a reviewer approved it.
  The deployed release page showed the agent's change.
- The live control tower joined enterprise audit events
  (`agent_session.task_started/finished`) to runs by `agent_session_id`.

## Honesty notes

- **Synthetic data only.** Claims, teams (`@demo-org/*`), Confluence pages, Jira
  issues, runs and audit fixtures are invented.
- **GitHub only.** No other cloud is used. The knowledge graph is built from files
  in git, not a graph database or a live Confluence/Jira connector. Jira is a
  synthetic MCP server.
- **Identity does not flow to MCP servers.** Cloud agents call them with a
  configured service identity. The server, not the prompt, decides what is
  visible. Per-user trimming is modelled.
- **The control tower is a joined view, not a GitHub product.** Native pieces: the
  Agents tab and session logs, AI Controls agent sessions and the audit log. MCP
  tool-call counts need the presenter's OAuth login (session logs). The Pages build
  shows which servers each run loaded.
- **Guardrails are pattern checks.** Pair them with secret scanning, CodeQL and rulesets.
- **Custom-agent MCP servers need a launcher.** The profile's `python -m …` server
  did not start in the first live run (7 Dec). Absolute-path launchers installed by
  `copilot-setup-steps.yml` fixed it (8 Dec).
- **Automations need private or internal repositories**, and environment required
  reviewers on private repositories need GitHub Enterprise.
- **Preview features:** the Agent tasks API and `gh agent-task`, Automations, the
  cloud-agent configuration API, audit-log streaming and Agentic Workflows.
- **No agent merges, approves or deploys.**

## Related demos

[16 agent orchestrator](https://github.com/xavierxmorris/ghcp-demo-16-copilot-agent-migration-orchestrator) ·
[18 Entra–GitHub identity broker](https://github.com/xavierxmorris/ghcp-demo-18-entra-github-agent-identity) ·
[19 issue to cloud agent](https://github.com/xavierxmorris/ghcp-demo-19-issue-to-cloud-agent) ·
[20 governance, usage and security](https://github.com/xavierxmorris/ghcp-demo-20-copilot-governance-usage-security)

## License

MIT
