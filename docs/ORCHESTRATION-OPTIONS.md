# Orchestration: starting agent work from somewhere other than GitHub

**Open question to confirm with the customer:** where does work start today, and
who should the agent act as? The options below are all GitHub-native; pick by
the trigger source and the identity you want in the audit log.

| Option | Trigger | Runs as | Good for | Shown in this repo |
| --- | --- | --- | --- | --- |
| Desktop | `gh agent-task create "…" --custom-agent implementer` (or VS Code, Copilot app, Copilot CLI) | The engineer | Engineer-initiated tasks | `./go.ps1 -Prototype FR-005`, `-Build FR-005` (live) |
| Issue event | Label `dispatch-agent` on a task issue | Dispatch user token from the `agent-dispatch` environment | Triage-driven hand-off | `invoke-agent.yml` |
| Any external system | `POST /repos/{owner}/{repo}/dispatches` with `{"event_type":"start-agent-task","client_payload":{"issue":12}}` | Caller's token starts the workflow; assignment uses the dispatch user token | Jira automation, ServiceNow, schedulers, other agent platforms | `invoke-agent.yml` |
| Manual / API | `gh workflow run invoke-agent.yml -f issue=12` | Same as above | Runbooks | `invoke-agent.yml` |
| Agentic workflow | Any Actions event (label, schedule, PR) → gh-aw safe outputs `create-issue`, `assign-to-agent`, `dispatch-workflow` | Actions token + organisation-billed Copilot | Shared, versioned team patterns | `concept-to-tasks.md`, `standards-review.md` |
| Native Automation | Schedule, issue/PR events or the Automations API, from the repository **Agents** tab | Copilot (shared) or the creator (personal) | Recurring work without writing YAML | Private/internal repositories only |
| Agent tasks REST API | `POST /agents/repos/{owner}/{repo}/tasks` (public preview) | A user-to-server token | Programmatic clients | Documented; same identity rule as desktop |
| Jira | GitHub Copilot for Jira: assign, `@GitHub Copilot`, or Jira automation "Use GitHub Copilot" | The connected Jira user with write access | Teams that plan in Jira | Documented; synthetic Jira MCP shown |

Rules that hold for every option:

- GitHub App installation tokens and the Actions `GITHUB_TOKEN` cannot start
  cloud agent tasks; a user-to-server token can.
- Cap concurrency and AI credits (automation per-run/day limits; `--limit` in the
  dispatcher) and check dependencies before starting work.
- Every option produces the same artefacts: a session log, a PR, gates, and
  `actor:Copilot` audit events with an `agent_session_id`.

Example external trigger:

```powershell
'{"event_type":"start-agent-task","client_payload":{"issue":4}}' |
  gh api -X POST repos/OWNER/REPO/dispatches --input -
```
