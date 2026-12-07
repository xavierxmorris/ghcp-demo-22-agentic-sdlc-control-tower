# ghcp-demo-22 — Agentic SDLC control tower

A runnable reference for **orchestrating GitHub Copilot cloud agents with
governance**: a spec becomes tickets, tickets become cloud agent sessions, a
harness of standards and specialist agents shapes every pull request, MCP tools
give agents a code graph, a knowledge layer and memory, and a control tower
joins agent runs, identities, gates and audit events.

Everything runs **offline** on a synthetic life-insurance claims service
(Python 3.11+, standard library only). **Live** paths are opt-in: real GitHub
issues, a seeded bad PR, a real cloud agent session, and a real
**Foundry IQ** knowledge base queried over MCP.

> Positioning: GitHub is the runtime and system of record for coding agents.
> Foundry IQ is used for one thing only — a shared knowledge layer that agents
> query over MCP. The demo does not force the two platforms together.

## The 60-minute session this supports

| Minutes | Segment | Run | What it proves |
| --- | --- | --- | --- |
| 0–8 | Target architecture | `./go.ps1 -Segment 1`, [ARCHITECTURE](docs/ARCHITECTURE.md) | Who owns what: GitHub runtime + governance, knowledge over MCP, Entra identity |
| 8–20 | Spec → issues → cloud agent | `-Segment 2`, `-PublishIssues`, `-Dispatch FR-001` | Dependency-ordered, agent-ready tickets; triggered, scheduled and desktop starts |
| 20–32 | Harness | `-Segment 3`, `-SeedPr bad` | `AGENTS.md` + four custom agents + guardrails block a seeded bad PR |
| 32–42 | Identity + orchestration | `-Segment 5` | Which identity each operation needs; why installation tokens cannot start agents |
| 42–52 | Control tower | `-Segment 6`, AI Controls, audit log | Runs × identity × gates × `agent_session_id` audit events, with alerts |
| 52–60 | Knowledge layer | `-Segment 4`, `-Foundry` | Code graph, memory and a Foundry IQ knowledge base over MCP; the permission-trimming limit |

Click-by-click steps, fallbacks and pre-flight checks: **[RUN-SHEET.md](RUN-SHEET.md)**.
Prompts for Copilot: **[PROMPTS.md](PROMPTS.md)**.

## Quick start

```powershell
./go.ps1 -Check            # tests, repo contract, control tower build
./go.ps1                   # all six segments with presenter notes; opens the control tower
./go.ps1 -Segment 3 -Manual
python -m control_tower --help
```

## What is in the box

| Path | Purpose |
| --- | --- |
| `claims_app/` | Synthetic claims service the agents work on (intake, assessment, fraud, payments, audit) |
| `specs/fast-track-v2.spec.md` | Feature spec with five requirements, dependencies, risk and acceptance criteria |
| `control_tower/planner.py` | Spec → ordered tasks → GitHub issues (live, idempotent) or Jira v3 payloads (synthetic, ADF) |
| `control_tower/codegraph.py` | AST code graph: symbols, call graph, ownership, linked tests, blast radius |
| `control_tower/memory.py` | Cross-run memory: agents propose, humans accept; secrets and personal data refused |
| `control_tower/knowledge.py` | Offline knowledge search with group trimming; Foundry IQ MCP client |
| `control_tower/mcp_server.py` | Stdio MCP server exposing the context tools to Copilot |
| `control_tower/guardrails.py` | STD-01…08 checks on a diff + PR metadata; same code offline and in Actions |
| `control_tower/identity.py` | Operation → allowed identity matrix with sources |
| `control_tower/orchestrator.py` | Desktop (`gh agent-task create`), issue-label and scheduled dispatch with dependency and concurrency control |
| `control_tower/tower.py` | Control tower page: runs, gates, identity, audit join, context, plan |
| `AGENTS.md`, `.github/agents/` | Harness contract and four custom agents (each declares the MCP server in `mcp-servers`) |
| `.github/workflows/` | `ci`, `pr-guardrails`, `spec-to-issues`, `issue-to-agent`, `scheduled-dispatch`, `copilot-setup-steps` |
| `knowledge/`, `docs/adr/` | Synthetic Confluence pages, Jira issues and ADRs with `allowed_groups` |
| `infra/foundry-iq/` | Free-tier Foundry IQ knowledge base over the corpus (no model needed) |
| `fixtures/` | Seeded bad and good PRs, synthetic runs and an `actor:Copilot` audit excerpt |

## Live paths (opt-in)

| Live path | Setup | Command |
| --- | --- | --- |
| Spec → GitHub issues | `gh auth login`; or run the `spec-to-issues` workflow with `live: true` | `./go.ps1 -PublishIssues` |
| Seeded bad / good PR | Clean tree on `main`, push access | `./go.ps1 -SeedPr bad` then watch **pr-guardrails** |
| Desktop → cloud agent | Copilot plan with cloud agent enabled; uses AI credits | `./go.ps1 -Dispatch FR-001` |
| Label → cloud agent | Environment `agent-dispatch` with secret `COPILOT_USER_TOKEN` (fine-grained user token: actions, contents, issues, pull requests RW; metadata R) and variable `AGENT_DISPATCH_ENABLED=true` | add label `dispatch-agent` to a task issue |
| Scheduled fan-out | Same environment; or a native **automation** in a private/internal copy | `scheduled-dispatch` workflow |
| MCP for cloud agent | Custom agents already declare `control-tower`; for all sessions paste [docs/mcp/repo-mcp-config.json](docs/mcp/repo-mcp-config.json) in **Settings → Copilot → MCP servers** | — |
| Foundry IQ | `az login`; free tier, Australia East by default | `./infra/foundry-iq/deploy.ps1`, then `./go.ps1 -Foundry` |
| Real sessions in the tower | `gh` login that started sessions | `./go.ps1 -Segment 6 -LiveTower` |
| Reset | — | `./go.ps1 -ResetLive`; `./infra/foundry-iq/deploy.ps1 -Teardown` |

## What is verified live

See [iteration/2026-12-07-verification-log.md](iteration/2026-12-07-verification-log.md)
for dated evidence. In summary, on 7 December 2026:

- **Foundry IQ over MCP:** free-tier knowledge base created by `infra/foundry-iq/deploy.ps1`;
  `initialize`, `tools/list` and `knowledge_base_retrieve` answered with citations, using a
  read-only query key. The tool's input is `query_variants`.
- **Scoped knowledge base:** with `-Scope engineering-all` the restricted fraud and
  payments pages are absent, so a shared agent credential cannot surface them.
- **Spec → issues:** the `spec-to-issues` workflow created issues #1–#5 as `github-actions`.
- **Seeded bad PR (#7):** `pr-guardrails` blocked it with the same seven findings as offline;
  CI's exact-cents test and the GitGuardian app also failed it.
- **Cloud agent (PR #8):** `gh agent-task create --custom-agent implementer` ran the
  `implementer` agent, which delegated to the `architecture-advocate` sub-agent, ran the
  code graph, knowledge, memory and guardrail commands, and opened a draft PR that passed
  `pr-guardrails`. Its CI waited for a human to approve workflow runs.
- **Not as designed:** the `control-tower` MCP server declared in the agent profile's
  `mcp-servers` did not start in that session; the agent used the CLI equivalents. Configure
  repository MCP settings for reliable loading.

## Honesty notes

- **Synthetic everything.** Claims data, teams (`@demo-org/*`), Confluence pages, Jira
  issues, agent runs and audit events are invented. Fixture shapes follow the documented
  GitHub and Jira formats; they are not exports from a real tenant.
- **Team ownership is modelled.** `config/CODEOWNERS.teams` and `config/teams.json` stand
  in for real CODEOWNERS and team membership; the real `.github/CODEOWNERS` names only
  the repository owner. In an organisation, enforce STD-05 with code-owner review in a ruleset.
- **Guardrails are pattern checks.** They catch the planted violations and similar code;
  they are not a SAST, secret scanner or DLP product. Pair them with secret scanning
  push protection, CodeQL and rulesets.
- **The control tower is a joined view, not a GitHub feature.** GitHub provides AI Controls
  agent sessions (24 hours), the audit log (`actor:Copilot`, 180 days) and usage metrics.
  `tower.py` shows how to join them by `agent_session_id`; offline it uses fixtures, and
  `-LiveTower` adds real sessions from the preview `gh agent-task list`. It does not read
  the enterprise audit log for you.
- **Identity does not flow end to end.** A cloud agent calls MCP servers with a stored
  repository or organisation secret. The engineer's Entra token does not reach Foundry IQ,
  so per-user trimming does not apply; this repo scopes the knowledge base instead.
- **Automations need private or internal repositories.** This public repo uses Actions
  workflows plus a user token for scheduled and triggered starts; run a private copy to
  demo native automations.
- **Preview features:** agent tasks API, `gh agent-task`, issue-assignment parameters,
  Foundry IQ `2026-11-01-preview`, audit log streaming. Expect change.
- **Agent PRs can be authored as a person.** Sessions started with `gh agent-task create`
  open PRs authored by the initiating user. The guardrails also treat a `copilot/` branch
  or the Copilot PR marker as agent-authored.
- **`gh agent-task` needs an OAuth login.** A `GH_TOKEN` PAT in the environment makes it fail.
- **No merge, approval or deployment is automated.** The deployment step is described,
  not run.
- **Cost.** Cloud agent sessions consume AI credits and Actions minutes. The Foundry IQ
  path uses the free tier and minimal (model-free) retrieval.

## Related demos

[16 agent orchestrator](https://github.com/xavierxmorris/ghcp-demo-16-copilot-agent-migration-orchestrator) (App discovery + managed-user assignment) ·
[18 Entra–GitHub identity broker](https://github.com/xavierxmorris/ghcp-demo-18-entra-github-agent-identity) ·
[19 issue to cloud agent](https://github.com/xavierxmorris/ghcp-demo-19-issue-to-cloud-agent) ·
[20 governance, usage and security](https://github.com/xavierxmorris/ghcp-demo-20-copilot-governance-usage-security) ·
[.NET modernization harness](https://github.com/xavierxmorris/dotnet-modernization-harness-demo)

## License

MIT
