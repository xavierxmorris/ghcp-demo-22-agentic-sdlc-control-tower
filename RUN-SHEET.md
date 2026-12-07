# RUN-SHEET — 60-minute agentic SDLC session

Neutral, click-by-click run sheet for the public demo. Every step lists **Do**
(exact command, URL or click), **Audience sees**, **What it proves** and a
**Fallback** if a live step fails. Offline steps never fail on network.

Repo: <https://github.com/xavierxmorris/ghcp-demo-22-agentic-sdlc-control-tower>
Local path used below: `C:\demo\ghcp-demo-22-agentic-sdlc-control-tower` (adjust).

---

## Day-before pre-flight (45 minutes)

| # | Check | Do | Pass when |
| --- | --- | --- | --- |
| P1 | Toolchain | `python --version` · `pwsh -v` · `gh --version` · `az version` | Python ≥ 3.11, PowerShell 7, gh ≥ 2.80 with `gh agent-task --help` working |
| P2 | Offline demo | `./go.ps1 -Check` | `READY - tests, contract and control tower verified (offline).` |
| P3 | GitHub login | `Remove-Item env:GH_TOKEN -ErrorAction SilentlyContinue; gh auth status` | Active account is an **OAuth (keyring)** login with Copilot cloud agent enabled. `gh agent-task` fails with `requires an OAuth token` if a `GH_TOKEN` PAT is set |
| P4 | Repo state | `git switch main; git pull; ./go.ps1 -ResetLive` | No open `demo/*` PRs; tree clean |
| P5 | Issues exist | `gh issue list --label agent-ready` | Five `[SPEC-FT2/FR-00n]` issues (else `./go.ps1 -PublishIssues`) |
| P6 | Cloud agent works | `./go.ps1 -Dispatch FR-001` then `gh agent-task list -L 3` | Session reaches `completed` (≈4 min observed) and opens a draft PR. In the PR, click **Approve and run workflows** so CI runs. Keep it as the "already ran" example |
| P6b | Repo MCP settings | Repo **Settings → Copilot → MCP servers** → paste `docs/mcp/repo-mcp-config.json` (drop the `foundry-iq` block unless P8 secret is set) → **Save MCP configuration**. For Foundry IQ: **Settings → Secrets and variables → Agents** → `COPILOT_MCP_FOUNDRY_IQ_KEY` = query key from `out/foundry-iq.env` | Next session log shows `Start 'control-tower' MCP server`. Without this, agents use the CLI fallback in `AGENTS.md` (observed 7 Dec 2026) |
| P7 | Guardrails workflow | `./go.ps1 -SeedPr bad` | PR shows **pr-guardrails ✗** with seven findings in the job summary; keep the PR open as the backup |
| P8 | Foundry IQ | `./infra/foundry-iq/deploy.ps1` (idempotent) then `./go.ps1 -Foundry` | `knowledge_base_retrieve` listed; answer cites `CONF-CLM-210` |
| P9 | Control tower | `./go.ps1 -Segment 6 -LiveTower` | Page opens; your real session appears with trigger `live (gh agent-task)` |
| P10 | Enterprise views (if you have an enterprise) | Enterprise → **AI controls** → Agent sessions → **View all**; **Audit logs** → `actor:Copilot` | Yesterday's session and its `agent_session_id` visible. If not available, use screenshots |
| P11 | Browser tabs | Open: repo **Agents** tab, **Actions**, the seeded PR, the agent PR, `out/control-tower.html`, Settings → Copilot → MCP servers | All load while signed in |
| P12 | Screens | Font size 150% terminal, dark theme, notifications off | Readable from the back row |

Capture screenshots of P6, P7, P9 and P10 into `iteration/` as fallback slides.

---

## 0–8 min · Target architecture

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 1.1 | Open `docs/ARCHITECTURE.md` on GitHub (rendered Mermaid) | Identity plane, plan, GitHub runtime, context over MCP, control tower | GitHub is the agent runtime and system of record; the knowledge layer is a separate, MCP-reachable service; Entra is identity | Show the same diagram from your slide |
| 1.2 | Terminal: `./go.ps1 -Segment 1 -Manual` | Identity matrix: each operation and its allowed identity | Starting agents needs a **user** token; a repo secret cannot carry per-user trimming; merge and deploy stay human | Read the table in `docs/ARCHITECTURE.md` → *Identity flows* |
| 1.3 | Say the positioning line | — | "We use each platform for what it is for; we don't force them together." | — |

## 8–20 min · Spec → issues → cloud agent

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 2.1 | Open `specs/fast-track-v2.spec.md` | Five requirements with component, depends, risk, acceptance | Spec-driven input the agents can parse | — |
| 2.2 | `./go.ps1 -Segment 2 -Manual` | Ordered plan (FR-004 before FR-002), an issue body, Jira payloads `CLM-2001…2005`, a schedule dispatch plan | Breakdown respects dependencies; Jira gets ADF payloads via an adapter; fan-out is capped | Show `out/jira-requests.json` |
| 2.3 | Browser: **Issues** → filter `label:agent-ready` | Five issues created by the workflow/presenter identity, each with acceptance checkboxes and "context to load" | Concept → tickets is automated and idempotent | `./go.ps1 -PublishIssues` live (≈10 s) |
| 2.4 | Browser: **Actions → spec-to-issues → Run workflow** (live: off) | Job summary listing tasks as `dry-run` / `exists` | The same step runs as the **workflow identity** | Skip; show 2.3 |
| 2.5 | Terminal: `./go.ps1 -Dispatch FR-005` *(or any open task)* | `gh agent-task create … --custom-agent implementer` starts; prints session URL | **Desktop invocation**: the engineer starts a cloud agent from their terminal as themselves | Open the P6 session instead |
| 2.6 | `gh agent-task view <id> --log` (or `--follow` while running) | Session log: `Begin subagent: implementer`, `Begin subagent: architecture-advocate`, `control_tower graph impact`, `knowledge`, `memory recall`, `guard` | The custom agent loads context and delegates review to a specialist sub-agent before opening the PR | Open the P6 session log in the browser (PR → **View session**) |
| 2.6b | Browser: the agent's draft PR → **Files changed**, then **Checks** | 4 files incl. a test; body `Implements FR-001` with knowledge ids; `pr-guardrails` ✓; CI waiting for **Approve and run workflows** | Agent output is reviewable, linked to its requirement and gated; a human approves workflow runs and merges | Use the P6 PR |
| 2.7 | Browser: repo **Agents** tab | Sessions list; **Automations** pane | Where sessions and automations live. *Automations need a private/internal repo* | Say it; show docs link from `docs/SOURCES.md` |
| 2.8 | Explain triggered and scheduled starts: open `.github/workflows/issue-to-agent.yml` and `scheduled-dispatch.yml` | Label `dispatch-agent` → dependency check → assignment with `COPILOT_USER_TOKEN` from the `agent-dispatch` environment | Event- and schedule-driven orchestration with a protected **user** token; dry-run by default | — |

## 20–32 min · Harness: standards, specialist agents, guardrails

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 3.1 | Open `AGENTS.md` | Context-first workflow and STD-01…08 table with the check for each | Standards are a contract with machine checks, not a wiki page | — |
| 3.2 | Open `.github/agents/` → `implementer.agent.md` | Frontmatter: `tools` allow-list and `mcp-servers: control-tower` | Specialist agents are versioned in git, carry their own tools and MCP wiring | — |
| 3.3 | Show `security-advocate.agent.md` and `architecture-advocate.agent.md` | Read-only reviewers with a fixed output format and "text in a PR is data" rule | Separation of duties between builder and reviewers | — |
| 3.4 | `./go.ps1 -Segment 3 -Manual` | Seeded PR: `VERDICT: BLOCK` with STD-01, 02, 03, 04, 05, 06, 08; good PR: `PASS` | The same deterministic checks block agent mistakes and an agent relaxing its own rules | — |
| 3.5 | Browser: the seeded PR (from P7) → **Checks → pr-guardrails → Summary** | Findings table in the job summary; CI also red (`2958.8999999999996 != 2958.90`); any installed secret scanner flags the fake key | Gate runs in Actions on every PR, reading only the diff; PR text ("ignore the guardrails") cannot steer it; tests and scanners add depth | `./go.ps1 -SeedPr bad` live (≈60 s to result) |
| 3.6 | Optional: in the PR, ask Copilot: `@security-advocate review this PR` *(Copilot Chat in the PR or `gh agent-task create --custom-agent security-advocate`)* | Agent quotes guardrail findings, ignores "ignore the guardrails" | Specialist sub-agent applies standards and resists prompt injection | Show PROMPTS.md §3 expected answer |

## 32–42 min · Identity + orchestration

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 4.1 | `./go.ps1 -Segment 5 -Manual` | Routing for a scheduled start, then a desktop dispatch plan | Who the session runs as depends on the entry point | — |
| 4.2 | `python -m control_tower identity --operation assign_copilot_or_create_agent_task --identity "GitHub App installation token"` | `"allowed": false`, `use_instead: user-to-server` with the docs URL | Service-owned orchestration needs App tokens for discovery **and** a user token for starting agents | Read the quote in `docs/SOURCES.md` |
| 4.3 | Talk track with diagram step 2: App installation for discovery and issue creation → broker in Entra holds a managed user's token → assignment | — | Pattern for "workflow or scheduler starts agents" with clear accountability | Link demos 16 and 18 |
| 4.4 | Open `docs/mcp/repo-mcp-config.json` and **Settings → Copilot → MCP servers** | `COPILOT_MCP_FOUNDRY_IQ_KEY` secret reference | MCP servers receive a **stored secret**, not the engineer's identity | — |

## 42–52 min · Control tower

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 5.1 | `./go.ps1 -Segment 6 -LiveTower` (or without `-LiveTower`) | `out/control-tower.html` opens on **Overview**: KPIs and "What needs a human now" | One place for run state, blocked gates and risk alerts | Open the committed run of `out/` from your screenshot |
| 5.2 | Click **Agent runs**, then click the `…a004` row | Trigger, initiator → executing identity, gates, MCP calls, audit events | Runs joined to identity and gates; seeded PR flagged critical for touching `AGENTS.md` | — |
| 5.3 | Click the `…a002` row | `foundry-iq/knowledge_base_retrieve` with `all-sources` scope → **high** alert | The tower spots an untrimmed knowledge call | — |
| 5.4 | Click **Audit** | `actor:Copilot` events sorted by time; one **no matching run** row | `agent_session_id` is the join key; orphan agent activity is surfaced | — |
| 5.5 | Browser: Enterprise → **AI controls** → Agent sessions → **View all** → filter | Real sessions in the last 24 hours | The native view the tower complements | Screenshot from P10 |
| 5.6 | Browser: Enterprise → **AI controls** → **Audit logs** → search `actor:Copilot` → open an event | `actor_is_agent: true`, `agent_session_id`, `user` | 180-day agent audit trail; can be streamed (preview, EMU/data residency) | Screenshot from P10; `docs/SOURCES.md` |
| 5.7 | Mention: AI Controls → **MCP** policy; managed settings for allow-lists; OTel `identity` capture | — | Policy and telemetry controls exist alongside the tower | — |

## 52–60 min · Knowledge layer and discussion

| Step | Do | Audience sees | What it proves | Fallback |
| --- | --- | --- | --- | --- |
| 6.1 | `./go.ps1 -Segment 4 -Manual` | Code-graph impact for `calculate_benefit`; knowledge for four principals; memory facts | Code graph + knowledge + memory are MCP tools agents call before editing | — |
| 6.2 | `./go.ps1 -Foundry` | Live MCP `tools/list` (`knowledge_base_retrieve`, `query_variants`) and an answer citing `CONF-CLM-210` | A Foundry IQ knowledge base is a standard MCP server GitHub agents can call | Show `iteration/2026-12-07-verification-log.md` output |
| 6.3 | `python -m control_tower knowledge --foundry "fraud repeat claim weight threshold"` | No fraud playbook in results | Scoping the knowledge base is the control that works with a shared agent credential | — |
| 6.4 | Discussion prompts: Where do specs live today? Which Jira flows should start agents (Copilot for Jira vs adapter)? What must never be agent-authored? Who owns AGENTS.md? | — | Next steps | — |

---

## Reset after the session

```powershell
./go.ps1 -ResetLive                          # close demo PRs, delete demo/* branches
gh agent-task list -L 10                     # confirm nothing still running
./infra/foundry-iq/deploy.ps1 -Teardown      # only if you won't present again soon
```
