# RUN-SHEET — From an analyst's idea to production with GitHub Copilot agents (40 min + 5 buffer)

Detailed, click-by-click run sheet. Friendlier versions: [WALKTHROUGH.md](WALKTHROUGH.md)
and the one-page [DEMO-CARD.md](DEMO-CARD.md). Every step lists **Do**, what the
audience **sees**, **What it proves**, the **question it answers** and a
**Fallback**; every scene has **Context in action** and a **Cut if running late** line.

**Story:** a claims analyst wants claimants told, in plain English, which documents
are still missing.

**Rules:** 100% GitHub and GitHub Copilot · one story throughout · only two live
actions, the hand-off (2.2) and the release approval (4.2); everything else is
pre-baked with a fallback.

Setup: `OWNER/REPO` is your copy of this repository. Steps marked **(org)** need an
organisation on GitHub Enterprise Cloud (org custom agents in `.github-private`,
org audit log, Automations, required reviewers on a private environment). Copy
`examples/org-agents/agents/platform-reviewer.agent.md` into your org's
`.github-private/agents/`. Create the follow-up ticket *Tell claimants in plain
English which documents are still missing* and pre-bake the inner-loop branch as in
Appendix A.

## Timeline at a glance

| Time | Segment | Question it answers | Requirement |
| --- | --- | --- | --- |
| 00:00–03:00 | 0 Map + who is the identity at each hop | Lifecycle for coding agents; who is the identity at each hop? | — |
| 03:00–07:00 | 1 Concept → tickets (agent or engineer picks them up) | Tickets picked up by agents or engineers | R1 |
| 07:00–15:00 | 2 Inner loop → cloud agent, and MCP inside cloud agents | Inner→outer loop; MCP inside cloud agents; platform agents | R2, R3 |
| 15:00–21:00 | 3 Harness: standards, specialist agents, security checks | CI/CD and security checks | R4 |
| 21:00–25:00 | 4 Merge → environment approval → deploy | Regulated release | R5 |
| 25:00–32:00 | 5 Control tower: native first, then the per-run data view | Visibility and governance over agents and workflows | R6 |
| 32:00–37:00 | 6 Orchestration patterns and exposing workflows | Orchestration, schedules, exposing workflows | — |
| 37:00–40:00 | 7 Context recap + two pilots | Knowledge and code graph for cloud agents | R7 |
| 40:00–45:00 | Buffer / Q&A | | |

**Global cut order if running late:** 2.4 → 5.3 → 6.4 → 3.3 → 1.2 → 7.1 (say it).
**Never cut:** 2.2 (live hand-off), 2.3 (MCP config), 3.2 (bad PR blocked),
4.2 (human approval), 5.1/5.4 (native sessions + per-run view), 6.2 (orchestrator).

---

## Day-before pre-flight (≈45 min)

PowerShell 7 at the local clone. In **every** presenting terminal first run
`Remove-Item env:GH_TOKEN -ErrorAction SilentlyContinue` (`gh agent-task`
needs your OAuth login, not a PAT).

| # | Do | Pass when | If it fails |
| --- | --- | --- | --- |
| P1 | `git pull; ./go.ps1 -Check` | `READY - tests, contract and site verified (offline).` | Fix before anything live |
| P2 | `gh auth status`; `gh agent-task list -L 3` | Account your OAuth (keyring) login; no OAuth error | `gh auth switch -u <you>` |
| P3 | **Repo MCP settings (2 min, once):** repo **Settings → Copilot → MCP servers** → paste `docs/mcp/repo-mcp-config.json` → **Save MCP configuration** | Page shows `control-tower` and `jira-synthetic` | Show the JSON file and `docs/MCP-IN-CLOUD-AGENTS.md` instead |
| P4 | Repo **Settings → Secrets and variables → Agents**: add variable `COPILOT_MCP_DEMO_SCOPE` = `claims` | It is listed under **Agents** (not Actions) | Say it; show the docs page |
| P5 | Repo **Settings → Copilot → Cloud agent** and **Internet access** | Cloud agent: CodeQL, secret scanning, dependency checks, Copilot code review ticked; firewall on with recommended allowlist | Show `gh api … copilot/cloud-agent/configuration` JSON |
| P6 | `git fetch; git log -1 origin/inner-loop/missing-docs-wording` | Commit "Tell claimants in plain English which documents are still missing " | Re-run the local session (see Appendix A) |
| P7 | `github.com/copilot/agents` → the review session for the follow-up ticket (the review PR; if **Waiting for user**, approve the pending `add_issue_comment` request — the agent posting its findings on the ticket). Merge the review PR into `inner-loop/missing-docs-wording` (a human accepts the review). Then the review PR → **View session** | Session resumes; findings comment on the follow-up ticket; log shows `Start 'control-tower' MCP server`, `Start 'playwright' MCP server`, `Begin subagent: platform-reviewer`, `Call to control-tower-kg_context` | Text evidence `iteration/evidence/pr13-session-excerpt.txt`; take a screenshot for P15 |
| P8 | the change PR (`inner-loop/missing-docs-wording` → `main`) | All checks green, mergeable. If "out of date": `gh pr update-branch <number>`, approve workflows, wait green. **Leave open** — merged live in 4.1 | Any green agent PR is the green backup |
| P9 | Seeded bad PR: `./go.ps1 -ResetLive; ./go.ps1 -SeedPr bad`, then add label `standards-review` | `pr-guardrails` ✗ with 7 findings; comment `STANDARDS REVIEW: BLOCK` (≈4 min) | Keep the previous seeded PR's screenshot |
| P10 | Actions → *Ready-task orchestrator* → **Run workflow** (or keep the last run) | Comment `Orchestrator: next ready task` on the next ready ticket; an *invoke-agent* run (workflow_dispatch) right after it | Screenshot |
| P11 | Cancel stale waiting `deploy` runs (`./go.ps1 -ResetLive` does it) so only today's merge will wait | No deploy run in `waiting` | `gh run cancel <id>` |
| P12 | `./go.ps1 -Segment 6 -LiveTower` | Runs listed with session id, custom agent, MCP tool calls; audit events joined from the **org** audit log; Agentic workflow runs table | Use the Pages tower |
| P13 | **Masking check:** open every tab below in the presenting window. No enterprise slug, internal email, other customers or unrelated repos visible (close the Edge tab strip of other work; use a clean browser profile) | Only `YOUR-ORG` and demo content visible | Show the AI Controls screenshot with the enterprise name blurred (5.3) |
| P14 | Browser tabs in order: ① `docs/ARCHITECTURE.md` ② the concept issue ③ the documents ticket and its follow-up ④ `.vscode/mcp.json` ⑤ `docs/MCP-IN-CLOUD-AGENTS.md` ⑥ Settings → Copilot → MCP servers ⑦ `.github-private` → `agents/platform-reviewer.agent.md` ⑧ the review PR session ⑨ `AGENTS.md` ⑩ seeded PR ⑪ the change PR ⑫ Actions → deploy ⑬ `github.com/copilot/agents` ⑭ Org **Settings → Audit log** ⑮ Pages `/tower/` ⑯ `docs/ORCHESTRATION-OPTIONS.md` ⑰ Actions → Ready-task orchestrator run ⑱ the next ready ticket | All load, signed in | — |
| P15 | Take screenshots of tabs ①–⑱ into `iteration/screens/` (private; not committed if they show anything sensitive). Teams: share **one** clean browser window + one terminal (font 150%), notifications off | Folder open, ready as fallbacks | — |

---

## 00:00–03:00 · Scene 0 · Who's who — The map, and who is the identity at each hop

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 0.1 | Say: "You asked how the lifecycle works *specifically for coding agents*: desktop and cloud, fire-and-forget, schedules, orchestration, MCP and identity, a control tower, and a code/knowledge graph the cloud agents can query. That is the next 40 minutes, all on GitHub." | — | Scope is the customer's own list | What is the end-to-end lifecycle for coding agents? | — |
| 0.2 | Tab ①: `docs/ARCHITECTURE.md` (Mermaid) | Engineer desktop → GitHub → cloud agent → MCP → tools; gates; deploy; tower | One picture for local + cloud + governance | How do IDE, GitHub and cloud agents fit together? | Read the table under the diagram |
| 0.3 | Terminal: `python -m control_tower identity --hops` | Hops 1–5: engineer → GitHub (engineer), GitHub → agent (Copilot on behalf of the initiator), agent → MCP (**a stored Agents secret, not the engineer**), MCP → Jira/API centre (service identity), merge/deploy (named humans) | Identity is explicit per hop, including the honest gap at hop 3 | Who is the identity from the desktop or a workflow through to MCP? | `docs/ORCHESTRATION-OPTIONS.md` "Rules" |

**Context in action:** the map shows one context service behind MCP feeding every agent.
**Cut if running late:** 0.2 → say it in one sentence while showing 0.3.

## 03:00–07:00 · Scene 1 · Idea → tickets — R1 "An agent that breaks a concept into tasks and creates tickets in Jira or GitHub"

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 1.1 | Tab ②: the concept issue *Concept: Fast-track claims v2* | Label `concept`, 5 sub-issues FR-001…005, a summary table comment by the agent | The `concept-to-tasks` **Agentic Workflow** created the tickets; it writes only through declared safe outputs | Can agents pick up tickets and work on them? | Screenshot |
| 1.2 | Open the run: Actions → *Concept to tasks* → agent job → *Execute GitHub Copilot CLI* | `plan_spec`, `kg_context` ×5, then `create_issue`, `link_sub_issue` | Planning used the knowledge graph; writes are validated outputs, not agent permissions | — | `.github/workflows/concept-to-tasks.md` |
| 1.3 | Tab ③: the documents ticket (delivered by a cloud agent) → the follow-up ticket | The documents ticket closed by the agent's PR; the follow-up links the engineer's branch and the cloud review PR, with the agent's findings | A ticket can go to an agent or an engineer; the agent surfaces findings back into the ticket | Can a ticket go to an agent or an engineer, with the agent reporting back on it? | — |
| 1.4 | Say: "You already do spec → Jira via MCP. The same workflow can file Jira tickets (gh-aw `jira-create-issue` safe output, or the Atlassian MCP server), and GitHub Copilot for Jira starts a cloud agent from a Jira ticket." | — | Jira stays an option, not a migration | We already push specs to Jira via MCP. | — |

**Context in action:** every ticket carries a *Context bundle* from `kg_context`: owners, tests, ADR/Confluence ids.
**Cut if running late:** 1.2.

## 07:00–15:00 · Scene 2 · My laptop → cloud agent — R2 "Concept to prototype" + R3 "Prototype to build": inner loop → cloud agent, and MCP inside cloud agents

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 2.1 | Terminal: `git log -1 --stat origin/inner-loop/missing-docs-wording`; Tab ④ `.vscode/mcp.json` | A local Copilot CLI session made the plain-English change and its tests (+21/−4) using the local MCP server as `eng-alex` | The inner loop stays local and transient | Do local, transient agents stay? | Appendix A transcript |
| 2.2 | **LIVE #1** — Terminal: `gh agent-task create "Review the missing-documents wording (the follow-up ticket) …" --custom-agent platform-reviewer --base inner-loop/missing-docs-wording` | `job … queued` | **Fire and forget** from the desktop to a cloud custom agent, starting from the engineer's branch. Same from VS Code (**Delegate to cloud agent** button) or Copilot CLI `/delegate` | Fire and forget from the desktop / VS Code? | Skip; use the review PR (the same command, run in preparation) |
| 2.3 | Tab ⑤ `docs/MCP-IN-CLOUD-AGENTS.md` table → Tab ⑥ **Settings → Copilot → MCP servers** → **Agents** secrets → **Internet access** | Three config places (local `mcp.json` · repo MCP settings · custom-agent `mcp-servers`); `COPILOT_MCP_*` Agents secrets; firewall allowlist; the `http` + `headers` example for a central endpoint | How the customer's existing MCP/API centre plugs into cloud agents: one remote URL + an Agents secret, shared by cloud agent, Automations and code review. GitHub and Playwright MCP are on by default. Honest: no OAuth remote servers, so the server sees the secret, not the engineer | Will our existing MCP / API-gateway config work inside a cloud agent? | Show the JSON file only |
| 2.4 | **(org)** Tab ⑦ `.github-private/agents/platform-reviewer.agent.md` | An **organisation** agent with its own `mcp-servers` and tool allow-list | Platform agents are defined once and work in every repo of the org (enterprise level works the same way) | Where do platform and enterprise agents live? | Say it |
| 2.5 | Tab ⑧ the review PR → **View session** | `Start 'control-tower' MCP server`, `Start 'playwright' MCP server`, `Begin subagent: platform-reviewer`, `Call to control-tower-kg_context`, `codegraph_impact`, `memory_recall`, then `Begin subagent: security-advocate` / `architecture-advocate` | The cloud agent reviewed and refactored what the local agent built (58 tests, 90/91-day boundary tests, a Playwright check of the prototype page) and called specialist sub-agents. Writing back to the ticket needed a human **Allow** (GitHub MCP write tools are permission-gated). (The same pattern took FR-005 from prototype — `prototyper`, the prototype PR — to build — `implementer`, the build PR.) | Can a cloud agent review and refactor what local agents built, with Playwright? | `iteration/evidence/pr13-session-excerpt.txt` or the P15 screenshot |

**Context in action:** the session log lists the context calls the agent made before editing: knowledge graph (`kg_context`), code graph (`codegraph_impact`), memory (`memory_recall`).
**Cut if running late:** 2.4 (one sentence), then shorten 2.3 to the table only.

## 15:00–21:00 · Scene 3 · Guardrails say no — R4 "Build to pull request": the harness

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 3.1 | Tab ⑨ `AGENTS.md` sections 1–2 | Context-first steps; STD-01…08, each with the check that enforces it | One contract for every human and agent PR | — | — |
| 3.2 | Tab ⑩ seeded PR → **Checks → pr-guardrails → Summary** | `BLOCK`: secret, PII in log, no requirement link, no tests, payments owner, agent edited `AGENTS.md`, float money | Deterministic gates block unsafe agent output, including an agent weakening its own rules | How do CI/CD and security scanners fit? | `./go.ps1 -Segment 4 -Fast` |
| 3.3 | Same PR → **Conversation** | `STANDARDS REVIEW: BLOCK` from the **standards-review** Agentic Workflow, citing owners and context ids | A shared, versioned review pattern runs on any PR | — | Say it |
| 3.4 | Say + show P5 (Settings → Copilot → **Cloud agent**) | CodeQL, secret scanning, dependency checks and Copilot code review run on the agent's own changes | Security checks run before the PR is ready; Snyk or any scanner joins as a required status check, exactly like `pr-guardrails` | How do CI/CD and security scanners fit? | — |

**Context in action:** guardrail owner checks (STD-05) come from the same code graph the agent queried.
**Cut if running late:** 3.3, then 3.4 as one sentence.

## 21:00–25:00 · Scene 4 · A human ships it — R5 "Pull request to deployment"

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 4.1 | Tab ⑪ the change PR → **Squash and merge** | Merged by a human: the engineer's branch plus the cloud agent's review | Agents never merge | — | Merge any green PR |
| 4.2 | **LIVE #2** — Tab ⑫ Actions → *deploy* → run → **Review deployments** → tick `github-pages` → **Approve and deploy** | build ✓ → deploy waiting → approved → running | Environment with a required reviewer: no release without a named human; recorded with the approver's login | How do we regulate cloud agents? | `./go.ps1 -Approve` |
| 4.3 | While it runs (≈60–90 s) show `deploy.yml`, then refresh the release page | Claim CLM-S-003 now reads *awaiting documents: medical report, income evidence* | PR → production entirely on GitHub | — | Previous deployment |

**Context in action:** the release page lists each delivered requirement with the agent and context it used.
**Cut if running late:** 4.3 (move on while the deploy runs).

## 25:00–32:00 · Scene 5 · The control tower — R6 "A governance control tower with a data view over each agent run"

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 5.1 | Tab ⑬ `github.com/copilot/agents` → the session from 2.2. If it shows **Waiting for user** (it wants to comment on the ticket), read the request aloud and click **Allow** | Live/finished session, streaming log, its PR, any pending tool approval | **Native** visibility first: every cloud agent session, its steps and its PR | How do we see how our agents are doing? | the review PR's session |
| 5.2 | **(org)** Tab ⑭ Org **Settings → Audit log** → `actor:Copilot` → open `agent_session.task_started` | `agent_session_id`, `user` (the initiator), `actor_is_agent: true`, repo | The join key for every run is native and streamable to the customer's SIEM | Is there a control plane over the coding agents? | Screenshot |
| 5.3 | **(org)** Screenshot only: Enterprise **AI Controls → Agent sessions** (enterprise name blurred) | Enterprise-wide list of agent sessions; agent and MCP policies | Enterprise governance of agents and MCP | Enterprise governance of agents? | Cut |
| 5.4 | Tab ⑮ Pages `/tower/` → **Agent runs** → click a run; then terminal `./go.ps1 -Segment 6 -LiveTower` | Per-run data view: session id, initiator, custom agent, model, MCP servers loaded, **MCP tool calls**, requirement, gates, deployment, audit events joined on `agent_session_id` | "The pattern you build on GitHub APIs": a data view over each run, published by the same pipeline | A data view over each agent run? | Tower built in P12 |
| 5.5 | Same page → **Agentic workflow runs (gh-aw)** | concept-to-tasks, standards-review, ready-task-orchestrator runs with event and result | Governance over **sets of agents wrapped in workflows**, not just single sessions | Governance over sets of agents wrapped in workflows? | Actions tab filtered to `.lock.yml` |

**Context in action:** the per-run view shows which context servers and tools each run actually used.
**Cut if running late:** 5.3.

## 32:00–37:00 · Scene 6 · Fire and forget — Orchestration patterns, and exposing workflows to a wider audience

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 6.1 | Tab ⑯ `docs/ORCHESTRATION-OPTIONS.md` | 9 options with the raw primitive and the identity: desktop, inner-loop hand-off, assign, label, `repository_dispatch`, scheduled gh-aw, native Automation, REST API, Jira | Every entry point the customer named, all GitHub-native, each with an explicit identity | Schedules, triggers, orchestration in the cloud? | — |
| 6.2 | Tab ⑰ *Ready-task orchestrator* (`ready-task-orchestrator.md` → run) → Tab ⑱ the next ready ticket | Front matter `schedule` + safe outputs `add-comment`, `dispatch-workflow`; the comment "Orchestrator: next ready task" (why FR-003 is ready, why FR-002 waits on FR-004); the dispatched *invoke-agent* run | **Multi-agent orchestration on a schedule**: an agent decides from the graph, another workflow assigns, an agent builds. The assignment step needs a user token (dry run here): the identity rule from 0.3 | Patterns for orchestrating cloud agents? | Screenshot |
| 6.3 | Say + show the snippet: `gh api -X POST repos/OWNER/REPO/dispatches -f event_type=start-agent-task -F "client_payload[issue]=3"` | One call from any system (Jira automation, ServiceNow, another agent platform) starts the same path | Workflows are exposed as APIs; org agents (`.github-private`) and `gh aw add` make them available to every team | Can workflows be exposed to a wider audience? | — |
| 6.4 | **(org)** Repo **Agents** tab → **Automations** → `Nightly ready-task builder` | A native scheduled automation (disabled for the demo) | Scheduling without YAML, using the repo MCP config | Workflows that trigger on a schedule? | Cut |

**Context in action:** the orchestrator decides readiness from `plan_spec` and `kg_context` dependencies, not from guesswork.
**Cut if running late:** 6.4, then 6.3 as one sentence.

## 37:00–40:00 · Scene 7 · What the agent knew — R7 context engineering recap, and two pilots

| Step | Do | Audience sees | What it proves | Question it answers | Fallback |
| --- | --- | --- | --- | --- | --- |
| 7.1 | Say: "Every agent today queried one context service behind MCP: the knowledge graph (specs, ADRs, Confluence/Jira ids), the code graph (symbols, callers, owners, tests), and reviewed memory. In the demo it runs per repo. Making it central across all your repos and Confluence/Jira is the architecture decision: one remote MCP endpoint that every cloud agent calls, as in 2.3." Copilot Memory is the built-in memory across sessions. | — | Knowledge graph + code graph available to cloud agents, end to end | Can cloud agents query a graph over our repos and Confluence/Jira? | `python -m control_tower kg stats` |
| 7.2 | Close with two pilots | **Pilot A — MCP + inner→outer loop:** connect one existing the customer MCP/API-centre server to cloud agents (repo MCP settings + Agents secret), plus the org `platform-reviewer` agent on one repo. **Pilot B — orchestrate + observe:** one scheduled gh-aw orchestrator and the per-run tower (Agents tab + audit log by `agent_session_id`) on the same repo | Concrete, small next steps tied to the customer's pain points | — | — |

**Cut if running late:** 7.1 → one sentence.

## 40:00–45:00 · Buffer

Q&A, or finish whatever ran long. Good questions to ask: where should agent work be started from, and as whom;
which tools need per-user identity; which scanners are required checks. Hard stop at 45:00.

---

## Appendix A — how the pre-baked inner-loop branch was made

```powershell
git worktree add ../tal-inner-loop -b inner-loop/missing-docs-wording origin/main
copilot -p "You are a local engineering agent in the inner loop. Follow-up to FR-001 (the follow-up ticket): name the missing documents in plain English … Run: python -m unittest discover -s tests -q. Do not commit or push." `
  --allow-tool=write --allow-tool='shell(python:*)' --deny-tool='shell(git push)'
git commit -am "Tell claimants in plain English which documents are still missing "; git push -u origin inner-loop/missing-docs-wording
gh agent-task create "Review the missing-documents wording (the follow-up ticket) …" --custom-agent platform-reviewer --base inner-loop/missing-docs-wording
gh pr create --base main --head inner-loop/missing-docs-wording   # after merging the review PR into the branch
```

## Reset after the session

```powershell
./go.ps1 -ResetLive          # close demo/* PRs, cancel stale waiting deploys
gh agent-task list -L 10     # nothing still running
```
Share the agreed next steps.
