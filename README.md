# ghcp-demo-22 — Agentic SDLC on GitHub: concept → tasks → prototype → build → PR → deployment, with a control tower

A runnable, customer-neutral reference for an **end-to-end agentic SDLC that runs
entirely on GitHub and GitHub Copilot**. One synthetic life-insurance claims
feature (Fast-track claims v2) goes from a concept issue to production:

1. **Concept → tickets:** an Agentic Workflow (gh-aw) breaks a concept into agent-ready sub-issues; agents or engineers pick them up (Jira via MCP as an option).
2. **Inner loop → outer loop:** a local Copilot CLI / VS Code agent builds on a branch; `gh agent-task create --base <branch> --custom-agent platform-reviewer` (or VS Code **Delegate to cloud agent**, CLI `/delegate`) hands it to an **organisation-level** cloud agent that reviews, refactors and tests it, with Playwright MCP.
3. **MCP inside cloud agents:** local `mcp.json` vs repository MCP settings vs custom-agent `mcp-servers`, Agents secrets `COPILOT_MCP_*`, the firewall, and a central remote MCP endpoint ([docs/MCP-IN-CLOUD-AGENTS.md](docs/MCP-IN-CLOUD-AGENTS.md)).
4. **Identity at each hop:** `python -m control_tower identity --hops` — desktop or workflow → cloud agent → MCP (a stored secret, not the engineer) → tools → humans at merge and deploy.
5. **Harness:** guardrails, a standards-review Agentic Workflow and Copilot's own CodeQL/secret/dependency checks gate the PR (a seeded bad PR is blocked).
6. **PR → deployment:** a human merges; the `github-pages` environment waits for a required reviewer.
7. **Control tower:** native first (Agents tab, audit log by `agent_session_id`, AI Controls), then a data view per agent run and per Agentic Workflow run, built from GitHub APIs.
8. **Orchestration:** a scheduled gh-aw orchestrator picks the next ready ticket from the graph, explains why on the ticket and dispatches the assignment workflow; plus `repository_dispatch`, native Automations and the raw primitives ([docs/ORCHESTRATION-OPTIONS.md](docs/ORCHESTRATION-OPTIONS.md)).
9. **Context engineering at every step:** one context service behind MCP — a knowledge graph, a code graph and reviewed memory.

Offline paths run on Python 3.11+ with the standard library only. Live paths use
real GitHub issues, cloud agent sessions, Agentic Workflows, Actions and Pages.

| Start here | |
| --- | --- |
| Run sheet (40–45 min, click by click) | [RUN-SHEET.md](RUN-SHEET.md) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Starting and orchestrating agents | [docs/ORCHESTRATION-OPTIONS.md](docs/ORCHESTRATION-OPTIONS.md) |
| MCP in cloud agents | [docs/MCP-IN-CLOUD-AGENTS.md](docs/MCP-IN-CLOUD-AGENTS.md) |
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
| `.github/workflows/ready-task-orchestrator.md` | Scheduled Agentic Workflow: pick the next ready task, comment why, `dispatch-workflow` |
| `examples/org-agents/` | Organisation custom agent `platform-reviewer` for an org's `.github-private` repo |
| `control_tower/identity.py` | Identity rules and `identity --hops` |
| `control_tower/kg.py` | Knowledge graph over spec, ADRs, Confluence/Jira exports, code, owners, tests, memory |
| `control_tower/codegraph.py`, `memory.py` | Code graph; memory that agents propose and humans accept |
| `control_tower/mcp_server.py` | `control-tower` and `jira-synthetic` MCP servers (stdio + HTTP for gh-aw) |
| `control_tower/github_tower.py`, `tower.py`, `site.py` | Control tower from GitHub APIs (+ org or enterprise audit log, internal fields redacted) and the Pages site |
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
6. **Org agent (organisation repos):** copy `examples/org-agents/agents/` into your org's `.github-private` repository.
7. **Agents secrets:** Settings → Secrets and variables → **Agents**; only `COPILOT_MCP_*` names reach MCP servers.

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
- The live control tower joined audit events
  (`agent_session.task_started/finished`) to runs by `agent_session_id`.
- In a private Enterprise Cloud demo org (8 Dec): a local Copilot CLI session
  built FR-004 on a branch; `gh agent-task create --base <branch> --custom-agent
  platform-reviewer` ran the **org-level** agent in the cloud, which loaded the
  `control-tower` and `playwright` MCP servers, called `kg_context`,
  `codegraph_impact` and `memory_recall`, and called the repo's advocate
  sub-agents. Its attempt to comment on the ticket through the GitHub MCP server
  paused for human approval. The scheduled orchestrator workflow commented its
  choice on the next ready issue and dispatched `invoke-agent`.

## Honesty notes

- **Synthetic data only.** Claims, teams (`@demo-org/*`), Confluence pages, Jira
  issues, runs and audit fixtures are invented.
- **GitHub only.** No other cloud is used. The knowledge graph is built from files
  in git, not a graph database or a live Confluence/Jira connector. Jira is a
  synthetic MCP server.
- **Identity does not flow to MCP servers.** Cloud agents call them with a
  configured service identity (`COPILOT_MCP_*` Agents secret); remote OAuth MCP
  servers are not supported. The server, not the prompt, decides what is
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
- **Repository MCP settings have no write API**; paste the JSON in the UI.
- **The orchestrator's assignment is a dry run** unless a user token is stored
  (installation tokens cannot start cloud agents).
- **No agent merges, approves or deploys.**

## Related demos

[16 agent orchestrator](https://github.com/xavierxmorris/ghcp-demo-16-copilot-agent-migration-orchestrator) ·
[18 Entra–GitHub identity broker](https://github.com/xavierxmorris/ghcp-demo-18-entra-github-agent-identity) ·
[19 issue to cloud agent](https://github.com/xavierxmorris/ghcp-demo-19-issue-to-cloud-agent) ·
[20 governance, usage and security](https://github.com/xavierxmorris/ghcp-demo-20-copilot-governance-usage-security)

## License

MIT
