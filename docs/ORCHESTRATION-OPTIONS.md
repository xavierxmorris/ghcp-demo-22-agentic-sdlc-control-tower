# Orchestration: starting cloud agent work from anywhere

**Open question to confirm with the customer:** where should work be invoked
from, and as whom? Every option below is GitHub-native. Pick by the trigger
source and the identity you want in the audit log. Checked 8 Dec 2026.

| # | Pattern | Trigger (raw GitHub primitive) | Runs as | Shown in this repo |
| --- | --- | --- | --- | --- |
| 1 | Fire and forget from the desktop | `gh agent-task create "…" --custom-agent implementer [--base <branch>]` | The engineer | Live in the session |
| 2 | Hand-off from the inner loop | VS Code Chat → **Delegate to cloud agent** (GitHub Pull Requests extension); Copilot CLI `/delegate`; or push a branch and `gh agent-task create --base <branch>` | The engineer | `inner-loop/<fr>` → org agent `platform-reviewer` (template in `examples/org-agents/`) |
| 3 | Assign a ticket | Assign the issue to Copilot (or an engineer) — the agent reports back on the issue and in its PR | The assigner | Task issues |
| 4 | Event in GitHub | Label `dispatch-agent` on a task issue | Dispatch user token in the protected `agent-dispatch` environment | `invoke-agent.yml` |
| 5 | Any other system | `POST /repos/{o}/{r}/dispatches` `{"event_type":"start-agent-task","client_payload":{"issue":12}}` (Jira automation, ServiceNow, a scheduler, another agent platform) | Caller's token starts the workflow; the assignment uses the dispatch user token | `invoke-agent.yml` |
| 6 | Scheduled Agentic Workflow (orchestrator) | gh-aw `on: schedule` → agent decides → safe outputs `add-comment` + `dispatch-workflow` (also `assign-to-agent`, `create-agent-session`) | Actions token; org-billed Copilot inference; agent has no write permission | `ready-task-orchestrator.md` |
| 7 | Native Automation (no YAML) | Repo **Agents** tab → Automations: schedule or issue/PR events | Copilot (shared) or the creator (personal) | Example: a nightly ready-task builder (private/internal repos) |
| 8 | Programmatic client | Agent tasks REST API `POST /agents/repos/{o}/{r}/tasks` (preview) | A user-to-server token | Same rule as 1 |
| 9 | Jira | GitHub Copilot for Jira: assign, `@GitHub Copilot`, or Jira automation | The connected Jira user | Documented only |

## Multi-agent patterns

- **Pipeline:** concept-to-tasks (gh-aw) → orchestrator (gh-aw, scheduled) →
  `invoke-agent` → `implementer` (cloud) → `architecture-advocate` and
  `security-advocate` sub-agents → standards-review (gh-aw) → human merge →
  environment approval.
- **Sub-agents inside one session:** a custom agent calls other custom agents
  (`Begin subagent: …` in the session log).
- **Shared agents:** org agents live in the org's `.github-private/agents/`
  and work in every repo; enterprise agents use the `.github-private` repo of
  an organisation chosen in enterprise settings. Repo agents stay for
  repo-specific roles.
- **Reusable Agentic Workflows:** `gh aw add <owner>/<repo>/<workflow>` copies a
  shared workflow into a repo; `dispatch-workflow`/`call-workflow` safe outputs
  chain them, and `workflow_dispatch`/`repository_dispatch` expose them to
  other systems.

## Rules that hold for every option

- GitHub App installation tokens and the Actions `GITHUB_TOKEN` cannot start
  cloud agent tasks; a user-to-server token can (`python -m control_tower identity --hops`).
- Cap concurrency and credits (automation limits, `max:` on safe outputs, the
  dispatcher's dependency check) before starting work.
- Every option produces the same artefacts: a session log, a PR, gates, and
  `actor:Copilot` audit events with an `agent_session_id`.
