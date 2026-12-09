# Walkthrough

One request, start to finish: **a claims analyst wants claimants told, in plain
English, which documents are still missing.** Each scene below says which
question it answers, what to click, what you'll see and why it matters.

Repository: your copy of this one (see [README](README.md#setting-it-up-in-your-own-repository)). Scenes marked **(org)** need an organisation on GitHub Enterprise Cloud.

---

## 0 · Who's who (0–3 min)

> **Question it answers:** How does identity flow from the engineer's desktop, or a workflow, through to MCP?

1. Open [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Your laptop is on the left, then GitHub, the cloud agents, the tools they reach over MCP, the gates, and the tower.
2. In a terminal: `python -m control_tower identity --hops`

You'll see five hops and who acts at each:

```text
1 Engineer desktop -> GitHub            acts as: the engineer
2 GitHub -> cloud agent session         acts as: Copilot, on behalf of the initiator
3 Cloud agent -> MCP server             acts as: the repository / organisation, not the engineer
4 MCP server -> Jira, Confluence, API   acts as: the MCP server's service identity
5 Pull request -> merge -> deployment   acts as: named humans
```

**Why it matters:** hop 3 is the honest answer to the MCP question. A cloud agent
reaches your tools with a stored secret, so you decide what that secret can see.

## 1 · Idea → tickets (3–7 min)

> **Question it answers:** Can a ticket go to an agent or an engineer, with the agent reporting back on it?

1. Open the concept issue (**Issues**, label `concept`). An agentic workflow read it and created five tickets, each with the owners, tests and design notes an agent will need.
2. Open the ticket *Tell the claimant which documents are outstanding*. A cloud agent built it (its pull request) and it shipped.
3. Open the follow-up ticket *Tell claimants in plain English which documents are still missing*. The analyst came back: the message says `medical_report, income_evidence`. Claimants need plain English.

**Why it matters:** the ticket is the hand-off point. A person or an agent picks it
up, and the agent reports back into it. If you plan in Jira, the same pattern works
there over MCP.

## 2 · My laptop → cloud agent (7–15 min)

> **Question it answers:** Can I fire and forget a cloud agent from my desktop? Does my MCP setup work inside a cloud agent? Can a cloud agent review what my local agents built?

1. **The inner loop.** An engineer started the follow-up ticket on their laptop with a local Copilot CLI agent, which made the change and the tests on branch `inner-loop/missing-docs-wording`.
2. **★ Live: hand it to the cloud.** In the terminal:
   ```powershell
   gh agent-task create "Review the missing-documents wording (the follow-up ticket): check it against AGENTS.md, add any missing tests, refactor, run the tests." --custom-agent platform-reviewer --base inner-loop/missing-docs-wording
   ```
   It answers `job … queued`. Close the laptop; the work carries on. (VS Code has a **Delegate to cloud agent** button, and Copilot CLI has `/delegate`.)
3. **Where the cloud agent gets its tools.** Open [docs/MCP-IN-CLOUD-AGENTS.md](docs/MCP-IN-CLOUD-AGENTS.md), then repo **Settings → Copilot → MCP servers**, **Secrets and variables → Agents**, and the **Internet access** tab. The doc shows your VS Code `mcp.json`, the repo MCP settings and an agent's own `mcp-servers` side by side, plus one URL and header secret for a central MCP endpoint (your API centre).
4. **(org) The agent is shared by the whole organisation.** Open `agents/platform-reviewer.agent.md` in the organisation's `.github-private` repository (template: [examples/org-agents/](examples/org-agents/)). It is written once and works in every repo.
5. **The finished review.** Open the review PR (the same command, run during preparation) and click **View session**. You'll see the MCP servers start (`control-tower`, `playwright`, `github-mcp-server`), what the agent looked up, the tests it ran, and the specialist reviewer agents it called.

**Why it matters:** local agents stay in the inner loop. The cloud agent takes over
the outer loop with the same tools, reached over MCP, and with its work recorded.

## 3 · Guardrails say no (15–21 min)

> **Question it answers:** How do our CI/CD and security scanners fit in?

1. Open the careless PR *Speed up payments and simplify logging* (`./go.ps1 -SeedPr bad`) → **Checks → pr-guardrails → Summary**.
2. You'll see **BLOCK** with seven reasons: a hard-coded secret, personal data in a log line, no ticket link, no tests, a payments change without the payments owner, the agent editing its own rules, and money held as a float.
3. **Conversation** tab: a second, AI reviewer (an agentic workflow) also says `BLOCK` and names the owners.
4. Open [AGENTS.md](AGENTS.md): every rule names the check that enforces it.

**Why it matters:** every PR meets the same gates, whether a person or an agent
wrote it. Snyk or any other scanner joins as one more required check. Cloud agents
also run CodeQL, secret scanning and a dependency check on their own work before
they finish.

## 4 · A human ships it (21–25 min)

> **Question it answers:** How do we regulate what agents ship?

1. Open the change PR, the engineer's branch plus the cloud agent's review. Every check is green. Click **Squash and merge**.
2. **★ Live:** **Actions → deploy →** the new run → **Review deployments** → tick `github-pages` → **Approve and deploy**.
3. After about a minute, refresh the release page (your Pages site). The waiting claim now reads *awaiting documents: medical report, income evidence*.

![Release page after the change](docs/img/release-page.png)

**Why it matters:** an agent can open a PR but cannot merge it or release it. A
named reviewer is recorded on every release.

## 5 · The control tower (25–32 min)

> **Question it answers:** How do we see how our agents, and workflows made of agents, are doing?

1. **Native first.** Open [github.com/copilot/agents](https://github.com/copilot/agents) and select the session started in scene 2: it is live, with a log and a PR. If it shows **Waiting for user**, the agent is asking to comment on the ticket; read the request out and click **Allow**.
2. **(org)** Organisation **Settings → Audit log**, search `actor:Copilot`, then open `agent_session.task_started`. It shows `agent_session_id`, the `user` who started it and `actor_is_agent: true`.
3. **The view you build on GitHub APIs.** Open the tower (`/tower/` on your Pages site), then **Agent runs**, then click a run.

![Control tower overview](docs/img/tower-overview.png)

One run's data view: who started it, the custom agent, the MCP servers and tool calls, the requirement, the gates, and the audit events joined on `agent_session_id`.

![One agent run's data view](docs/img/tower-run.png)

4. Scroll down to **Agentic workflow runs**: the ticket-writer, the reviewer and the orchestrator, beside the single agent runs.

**Why it matters:** each run is traceable from who asked, to which agent and tools,
to the gates it hit, to whether it shipped. The join key, `agent_session_id`, is native.

## 6 · Fire and forget (32–37 min)

> **Question it answers:** Can agents run on a schedule or a trigger, be orchestrated, and be exposed to other teams?

1. Open [docs/ORCHESTRATION-OPTIONS.md](docs/ORCHESTRATION-OPTIONS.md). It lists nine ways to start an agent (laptop, hand-off, ticket, label, any other system, schedule, Automation, API, Jira), each with who it runs as.
2. Open the next ready ticket and read the **Orchestrator** comment. A scheduled agentic workflow chose the next ready ticket, explained why the others must wait, and handed it to the assignment workflow.
3. Any system can start the same path with one call:
   ```powershell
   gh api -X POST repos/OWNER/REPO/dispatches -f event_type=start-agent-task -F "client_payload[issue]=3"
   ```

**Why it matters:** these are GitHub primitives you can call from anywhere. Which
systems should start work, and as whom, is the decision to make for your organisation.

## 7 · What the agent knew (37–40 min)

> **Question it answers:** Can cloud agents query a graph over our repos and our Confluence/Jira material?

1. Go back to the scene 2 session log. Before changing any code, the agent asked one context service (over MCP) for:
   - the requirement, its owners, its tests and its design notes (knowledge graph)
   - who calls the code it was about to change (code graph)
   - lessons a person had already accepted (reviewed memory)
2. The same service served the ticket-writer (scene 1) and the orchestrator (scene 6).

**Why it matters:** this demo builds the graph from one repository. Running it as one
central MCP endpoint over all your repos, Confluence and Jira is the architecture
decision behind pilot A.

**Two pilots to discuss**
- **A. Your tools in cloud agents:** connect one MCP/API-centre server to cloud agents, plus a shared review agent for work your local agents start.
- **B. Orchestrate and observe:** one scheduled orchestrator, plus the tower on the same repository.
