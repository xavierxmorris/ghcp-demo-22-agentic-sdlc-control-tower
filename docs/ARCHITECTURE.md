# Architecture: a target agentic SDLC on GitHub

This is a reference shape, not a product. Each box names the asset in this repo
that demonstrates it and whether that part runs offline, live, or is described only.

```mermaid
flowchart LR
  subgraph Identity["Identity plane (Entra ID)"]
    ENG[Engineer<br/>delegated user]
    WL[Workload identity<br/>automation / broker]
  end
  subgraph Plan["Concept → tasks"]
    SPEC[specs/*.spec.md] --> PLAN[control_tower plan]
    PLAN --> GHI[GitHub Issues<br/>spec-to-issues.yml]
    PLAN --> JIRA[Jira adapter<br/>synthetic fixture]
  end
  subgraph Run["GitHub: agent runtime + system of record"]
    GHI --> DISP{Start work}
    DISP -->|engineer desktop<br/>gh agent-task create| CCA[Copilot cloud agent<br/>custom agents]
    DISP -->|label / schedule<br/>issue-to-agent, scheduled-dispatch| CCA
    DISP -->|native automation<br/>private/internal repos| CCA
    JIRA -.->|GitHub Copilot for Jira| CCA
    CCA --> PR[Pull request]
    PR --> GATES[CI + pr-guardrails<br/>owner review, rulesets]
    GATES --> HUMAN[Human merge]
    HUMAN --> DEPLOY[Environment with<br/>required reviewers]
  end
  subgraph Context["Context engineering over MCP"]
    CG[code graph<br/>symbols, callers, owners, tests]
    MEM[memory<br/>proposed → human-accepted]
    KB[knowledge<br/>offline corpus or Foundry IQ KB]
  end
  CCA <-->|control-tower MCP<br/>stdio| CG
  CCA <--> MEM
  CCA <-->|knowledge_base_retrieve<br/>repo secret| KB
  subgraph Tower["Control tower"]
    AUDIT[Enterprise audit log<br/>actor:Copilot, agent_session_id]
    SESS[AI Controls agent sessions]
    TOWER[control_tower tower<br/>runs × identity × gates × audit]
  end
  CCA --> AUDIT
  CCA --> SESS
  GATES --> TOWER
  AUDIT --> TOWER
  ENG --> DISP
  WL --> DISP
```

## Responsibilities

| Concern | Owner in the target state | In this repo | Mode |
| --- | --- | --- | --- |
| Break a concept into tasks | Spec in git + planner agent | `specs/`, `control_tower/planner.py`, `spec-planner` agent | offline + live (Issues) |
| Tickets | GitHub Issues; Jira where the business plans | `publish --tracker github` (live), `--tracker jira` (fixture payloads) | live / synthetic |
| Prototype → build → PR | Copilot cloud agent with custom agents | `implementer` agent, `gh agent-task create`, issue assignment | live (opt-in) |
| Engineering standards | `AGENTS.md` + specialist agents + deterministic checks | `AGENTS.md`, 4 agents, `pr-guardrails.yml` | offline + live |
| PR → deployment | Rulesets, required reviews, environments | Guard + CODEOWNERS model; deployment described only | described |
| Code graph | MCP tool over the repository | `codegraph_impact`, `codegraph_find` | offline |
| Memory across runs | Reviewed facts in git | `.agent-memory/memory.jsonl`, `memory_propose/recall` | offline |
| Knowledge graph / design context | Foundry IQ knowledge base over Confluence, Jira, repo docs | `knowledge_search` offline, `infra/foundry-iq` live | offline + live |
| Orchestration | Native automations; Actions + user-token broker; desktop CLI | `scheduled-dispatch.yml`, `issue-to-agent.yml`, `dispatch` | offline + live |
| Identity | Entra for people and workloads; GitHub identities per operation | `control_tower/identity.py` | offline |
| Control tower | AI Controls sessions, audit log, metrics, plus a joined view | `control_tower/tower.py`, `out/control-tower.html` | offline + live sessions |

## Identity flows to explain

1. **Engineer at a desktop.** `gh agent-task create` (or VS Code, the Copilot
   app, Copilot CLI) starts a session as the engineer. The engineer's seat is
   billed and the audit log records them as `user` on `actor:Copilot` events.
2. **Issue event or schedule in Actions.** The workflow token and GitHub App
   installation tokens cannot start agent tasks; the docs require user-to-server
   tokens. Use a dedicated managed user's token in a protected environment, or
   an Entra-authorised broker that holds it (see the identity-broker pattern).
3. **Native automation.** A shared automation runs as Copilot and bills the
   repository owner; a personal one runs as its creator. Private/internal repos only.
4. **Agent → MCP server.** Repository and custom-agent MCP configs inject
   `COPILOT_MCP_*` Agents secrets. OAuth remote servers are not supported, so the
   engineer's token does not reach the server: the agent calls as a service.
5. **Knowledge permission trimming.** Foundry IQ trims results only when the
   user's token arrives in `x-ms-query-source-authorization`. A cloud agent's
   static secret cannot carry it, so scope the knowledge base to what every
   repository writer may read (this repo's deploy script uses `engineering-all`).
   Per-user trimming is available where a broker or Foundry Agent Service can
   pass the user's token.

## What stays human

Merge, approval of owner-protected code, guardrail changes, acceptance of
agent memory, and deployment. The guardrails treat an agent's attempt to edit
`AGENTS.md`, workflows, agent profiles or ownership as critical.
