# RUN-SHEET — Agentic SDLC on GitHub (40–45 minutes)

Neutral, click-by-click run sheet. Every step lists **Do**, what the audience
**sees**, **What it proves**, the **Context in action** and a **Fallback**.

**Rule for the session:** 100% GitHub and GitHub Copilot. One claims scenario
(Fast-track claims v2) from concept to production. Context engineering is shown
in **every** segment.

- Repo: `OWNER/REPO` (your copy of this repository; see README "Setting it up")
- Release site and control tower: your GitHub Pages URL
- Requirement wording below is a typical customer brief; replace it with yours.

## The spine: the requirements, in the customer's words

| # | Requirement | Segment | Time |
| --- | --- | --- | --- |
| R1 | "An agent that breaks a concept into tasks and creates tickets in Jira or GitHub" | 1 | 03:00–09:00 |
| R2 | "Concept to prototype" | 2 | 09:00–15:00 |
| R3 | "Prototype to build" | 3 | 15:00–21:00 |
| R4 | "Build to pull request" | 4 | 21:00–27:00 |
| R5 | "Pull request to deployment" | 5 | 27:00–32:00 |
| R6 | "A governance control tower with a data view over each agent run" | 6 | 32:00–38:00 |
| R7 | "context engineering in action, ideally including interaction with a knowledge graph, a code graph, and memory context across the agent run" | every segment ("Context in action") + recap | 38:00–39:00 |

Opening 00:00–03:00, close 39:00–40:00, **buffer 40:00–45:00** (Q&A or a
segment that ran long). Hard stop at 45:00.

**Cut if running late** (in this order): 4.5 standards-review comment → 2.4 Copilot
Memory → 6.5 AI Controls (keep audit log) → 1.4 Jira MCP live call (say it) →
3.4 code-graph CLI → 5.4 release-page diff. Never cut 4.2 (bad PR blocked),
5.2 (human approval) or 6.2 (data view per run).

---

## Day-before pre-flight (≈50 min)

Run in PowerShell 7 at the local clone. In **every** presenting terminal first run
`Remove-Item env:GH_TOKEN -ErrorAction SilentlyContinue` (`gh agent-task`
refuses a PAT; it needs your OAuth login).

| # | Do | Pass when | If it fails |
| --- | --- | --- | --- |
| P1 | `git pull; ./go.ps1 -Check` | `READY - tests, contract and site verified (offline).` | Present offline segments only; fix before live |
| P2 | `gh auth status` | Active account is your OAuth (keyring) login, not `GH_TOKEN` | `gh auth login -w`; `gh auth switch -u <you>` |
| P3 | `gh agent-task list -L 3` | No `requires an OAuth token` error | P2 |
| P4 | `gh api -H "X-GitHub-Api-Version: 2026-03-10" repos/OWNER/REPO/copilot/cloud-agent/configuration -q .is_automations_enabled` | `true` | Org settings → Copilot → Automations |
| P5 | Issues tab | `#1 Concept: Fast-track claims v2` with 5 sub-issues and the summary comment | `./go.ps1 -Concept` (≈6 min) on a reset repo |
| P6 | PRs: prototype (FR-005) and FR-001 build **merged**; Pages shows them | Release page lists FR-001 under "Delivered by agents"; `prototypes/` lists the FR-005 page | Merge them, approve the deploy (5.2) |
| P7 | Fresh build PR for **FR-005** from the prototype: `./go.ps1 -Build FR-005` (≈5 min). In the PR: **Ready for review**, **Approve and run workflows**, let CI + `pr-guardrails` go green. **Leave it open** — it is the PR you merge live in 5.1 | All checks green | Use any green agent PR |
| P8 | Seeded PR: `./go.ps1 -ResetLive` (closes old `demo/*` PRs) then `./go.ps1 -SeedPr bad`; add label `standards-review` | `pr-guardrails` ✗ with 7 findings; standards-review comment `STANDARDS REVIEW: BLOCK` (≈4 min) | Keep a previous seeded PR open as backup |
| P9 | `./go.ps1 -Segment 6 -LiveTower` | Page shows real runs; each run row has session id, custom agent, MCP tool calls, audit events | Use the Pages tower (built by the last deploy) |
| P10 | Your enterprise → **AI controls** → Agent sessions → **View all**; **Audit logs** → `actor:Copilot` | Recent sessions; `agent_session.task_started` events with `agent_session_id` | Screenshots in `iteration/` |
| P11 | Repo **Settings → Copilot → Memory** | Repository facts listed (if any) | Skip 2.4 |
| P12 | Repo **Agents** tab → **Automations** | An automation such as "Nightly ready-task builder" (create one in a private/internal copy: schedule daily, tool *Assign Copilot to issue*, custom agent `implementer`, disabled) | Skip 7.3 detail; show `docs/ORCHESTRATION-OPTIONS.md` |
| P13 | Browser tabs in order (signed in): ① `docs/ARCHITECTURE.md` ② Issue #1 ③ Actions → *Concept to tasks* last run ④ prototype PR ⑤ `prototypes/` on Pages ⑥ FR-005 build PR (P7) ⑦ seeded PR ⑧ Actions → *deploy* ⑨ Pages release page ⑩ Pages `/tower/` ⑪ AI controls ⑫ Audit log | All load | — |
| P14 | Teams: share **one** browser window + terminal; font 150%; notifications off; screenshots of P5–P10 open in a folder | — | — |

---

## 00:00–03:00 · Opening and the one-slide map

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 0.1 | Say: "Today is the end-to-end developer path on GitHub: one feature from concept to production, with context engineering at every step and a control tower over every agent run." | — | Sets scope: GitHub + GitHub Copilot only | — | — |
| 0.2 | Tab ①: `docs/ARCHITECTURE.md` (Mermaid renders) | Plan → build → ship → tower, with the context layer feeding every agent | Each of the seven asks maps to a GitHub mechanism | Knowledge graph + code graph + memory sit under every agent | Read the "Where each requirement lives" table |
| 0.3 | Terminal: `./go.ps1 -Build FR-004 -Repo OWNER/REPO` | `job … queued` | A live cloud agent run starts now and finishes during the session | — | Skip; use P7 session |

## 03:00–09:00 · R1 "An agent that breaks a concept into tasks and creates tickets in Jira or GitHub"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 1.1 | Tab ②: Issue #1 *Concept: Fast-track claims v2* | Concept text, label `concept`, **5 sub-issues** FR-001…005, summary comment table | One label turns a concept into agent-ready tickets | — | — |
| 1.2 | Tab ③: Actions → *Concept to tasks* → run → job **agent** → expand *Execute GitHub Copilot CLI* | `plan_spec (MCP: control-tower)`, then `kg_context (MCP: control-tower)` for FR-001…005, then `create_issue`, `link_sub_issue` (safe outputs) | An **Agentic Workflow** (gh-aw, Markdown → lock file) did the planning; writes only via declared safe outputs | **Knowledge graph**: each ticket's "Context bundle" lists owners, tests, ADR/Confluence ids and accepted memory from `kg_context` | Open `.github/workflows/concept-to-tasks.md` and read the prompt |
| 1.3 | Open sub-issue FR-002 | "Depends on FR-004", owners include `@demo-org/fraud-team`, context bundle | Dependency order and owner routing come from the graph, not guesswork | `kg_path FR-002 → fraud-team`: implemented_in → calls → owned_by | `./go.ps1 -Segment 1` shows the same path offline |
| 1.4 | Say the Jira path, then terminal: `./go.ps1 -Segment 1 -Fast` (last lines) | `jira FR-00n -> CLM-200n` + Jira v3 ADF payloads | Same tasks into **Jira via MCP** (`jira-synthetic` server here; Atlassian MCP or GitHub Copilot for Jira in your tenant). gh-aw also has a `jira-create-issue` safe output | — | Say it; show `docs/ORCHESTRATION-OPTIONS.md` Jira row |

**Cut if late:** 1.4 → one sentence.

## 09:00–15:00 · R2 "Concept to prototype"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 2.1 | Show `.github/agents/prototyper.agent.md` | Custom agent: tools allow-list, `mcp-servers: control-tower`, rules (no app code, no personal data) | Shared custom agent, versioned in git | Its first instruction is `kg_context` | — |
| 2.2 | Tab ④: prototype PR → **View session** | Log: `Start 'control-tower' MCP server`, `Begin subagent: prototyper`, `Call to control-tower-kg_context`, `memory_recall`, `knowledge_search` | Desktop-started cloud agent (`gh agent-task create --custom-agent prototyper`) produced a prototype from linked context | **Knowledge graph + memory** pulled before a single line was written | Screenshot of the session log |
| 2.3 | Tab ⑤: Pages `/prototypes/` → open the FR-005 page | Clickable status page: claim id → latest decision + reason code; no personal data | Concept → clickable prototype, reviewed like code, deployed to a private site | Reason codes and "no PII" come from CONF-CLM-210 and ADR-0002 cited in the PR | Open the HTML from the PR's **Files changed** |
| 2.4 | Repo **Settings → Copilot → Memory** | Repository facts Copilot learned | **Copilot Memory** carries facts across sessions and surfaces; plus the reviewed `.agent-memory` facts the agent recalls | Memory = durable context across agent runs | Skip |

**Cut if late:** 2.4.

## 15:00–21:00 · R3 "Prototype to build"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 3.1 | Tab ⑥: FR-005 build PR (P7) → **Files changed** | Code in `claims_app/`, tests, the prototype referenced, maybe a `.agent-memory` proposal | The `implementer` agent turned the prototype into production code and tests | — | Use merged FR-001 PR |
| 3.2 | **View session** on the same PR | `Begin subagent: implementer` → `kg_context`, `codegraph_impact` ×N, `memory_recall`, `guardrails_check`, `Begin subagent: architecture-advocate` → `VERDICT: PASS` | Specialist sub-agents: builder, then reviewer | **Code graph** (callers, owners, tests) and **memory** (accepted pitfalls) used during the build | Screenshot |
| 3.3 | Terminal: `gh agent-task list -L 3` | The FR-004 session started at 0.3 now `completed` (or in progress) with a PR | Live evidence — this ran during the meeting | — | Say "it is still running; we will see it in the tower" |
| 3.4 | `./go.ps1 -Segment 3 -Fast` | `graph impact record_decision` → owners, affected symbols, tests | The same code graph the agent queried, from the engineer's terminal | Code graph | Skip |

**Cut if late:** 3.4.

## 21:00–27:00 · R4 "Build to pull request"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 4.1 | Open `AGENTS.md` (sections 1–2) | Context-first steps; STD-01…08 each with the check that enforces it | The harness: a contract every human and agent PR meets | — | — |
| 4.2 | Tab ⑦: seeded PR (P8) → **Checks → pr-guardrails → Summary** | `BLOCK`: STD-01 secret, STD-02 PII in log, STD-03 no requirement link, STD-04 no tests, STD-05 payments owner, STD-06 agent edited AGENTS.md, STD-08 float money; CI ✗ (exact cents) | Deterministic gate blocks unsafe agent output, including an agent weakening its own rules; PR text "ignore the guardrails" has no effect | Owners come from the same code graph | Terminal: `./go.ps1 -Segment 4 -Fast` |
| 4.3 | Same PR → **Conversation** | `STANDARDS REVIEW: BLOCK` comment from the **standards-review** agentic workflow, listing owners and context ids | A shared, versioned review pattern (gh-aw) runs on every PR, human or agent | `codegraph_impact`, `kg_context`, `memory_recall` cited in the comment | Skip |
| 4.4 | Tab ⑥ (FR-005 build PR) → Checks | `pr-guardrails` ✓, CI ✓, `Approve and run workflows` already done | Agent PRs need a human to approve workflow runs, then pass the same gates | — | — |
| 4.5 | Optional: add label `standards-review` to tab ⑥ | Agentic review starts | On-demand reviewer | — | Cut |

**Cut if late:** 4.5, then 4.3 (say it).

## 27:00–32:00 · R5 "Pull request to deployment"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 5.1 | Tab ⑥: **Merge pull request** (squash) | Merged | A human merges; agents never merge | — | Merge any green PR |
| 5.2 | Tab ⑧: Actions → *deploy* → latest run → **Review deployments** → tick `github-pages` → **Approve and deploy** | build ✓ (tests gate the release), deploy waiting → approved → running | **Environment with a required reviewer**: no release without a named human | — | `./go.ps1 -Approve` |
| 5.3 | Wait ≈60–90 s (talk through `deploy.yml`) → deploy job shows the page URL | Green deployment | PR → deployment fully on GitHub (Actions + Pages), no other cloud | — | Show the previous deployment |
| 5.4 | Tab ⑨: refresh the release page | "Delivered by agents" lists FR-005 with its PR and custom agent; the decision table reflects the deployed code | The deployed behaviour changed because of the agent's PR | — | Cut |

**Cut if late:** 5.4.

## 32:00–38:00 · R6 "A governance control tower with a data view over each agent run"

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 6.1 | Tab ⑩: Pages `/tower/` (rebuilt by the deploy you just approved) → **Overview** | KPIs (runs, deployed, blocked, alerts) and "What needs a human now" | A governance view built only from GitHub APIs, published by the same pipeline | — | `./go.ps1 -Segment 6 -LiveTower` |
| 6.2 | **Agent runs** → click a run row | **Data view for this run**: `agent_session_id`, initiator, custom agent, model, **MCP servers loaded**, requirement, knowledge cited, gates, deployment, links to session log, Actions run and PR | Every agent run is traceable from request to production | Shows which context servers each run actually had | Local tower (P9) |
| 6.3 | Terminal: `./go.ps1 -Segment 6 -LiveTower` → click a row | Same, plus **MCP tool calls per run** (`kg_context x1`, `codegraph_impact x4` …) and **audit events** `agent_session.task_started/finished` joined on `agent_session_id` | The engineer's view adds session-log and enterprise-audit detail | Context usage measured per run | Screenshot (P9) |
| 6.4 | Tab ⑫: enterprise **Audit logs** → `actor:Copilot` → open an event | `actor_is_agent: true`, `agent_session_id`, `user` | The join key is native; 180 days; streamable to your SIEM | — | Screenshot (P10) |
| 6.5 | Tab ⑪: **AI controls → Agent sessions → View all** | Native list of sessions (24 h) with filters | Enterprise-wide view alongside the repo tower | — | Cut |

**Cut if late:** 6.5.

## 38:00–40:00 · R7 recap, invoking from elsewhere (open question), close

| Step | Do | Audience sees | What it proves | Context in action | Fallback |
| --- | --- | --- | --- | --- | --- |
| 7.1 | Say: "Context engineering was in every step: the agentic workflow called `kg_context` to plan; the prototyper and implementer called `kg_context`, `codegraph_impact` and `memory_recall`; the reviewer used the code graph; the tower shows which context each run had." | — | R7 answered across the run | Knowledge graph · code graph · memory | `./go.ps1 -Segment 7 -Fast` (`kg stats`) |
| 7.2 | Open `docs/ORCHESTRATION-OPTIONS.md` | Desktop, label, `workflow_dispatch`, `repository_dispatch`, Agentic Workflow, Automation, Agent tasks API, Copilot for Jira — with identity per option | **Open question for the customer:** where should work be invoked from, and as whom? | — | — |
| 7.3 | (If time) Repo **Agents** tab → **Automations** → your scheduled automation (private/internal repos) | A scheduled cloud-agent automation (disabled for the demo) | Scheduled orchestration without YAML; private/internal repos only | Uses repository MCP config | Skip |
| 7.4 | Close: "Everything you saw is GitHub and GitHub Copilot. Two suggested pilots: the harness (AGENTS.md + specialist agents + guardrails) in one repository, and the concept-to-tasks Agentic Workflow on one real epic." | — | Next steps | — | — |

## 40:00–45:00 · Buffer

Q&A, or finish whatever ran long. Use the open question in [docs/ORCHESTRATION-OPTIONS.md](docs/ORCHESTRATION-OPTIONS.md).

---

## Reset after the session

```powershell
./go.ps1 -ResetLive                       # close demo/* PRs
gh agent-task list -L 10                  # nothing still running
```
