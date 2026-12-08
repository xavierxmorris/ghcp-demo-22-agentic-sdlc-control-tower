# Architecture: coding agents end to end on GitHub

One claims scenario (fast-track claims v2) runs from concept to production on
GitHub and GitHub Copilot. Local agents stay in the inner loop; cloud agents
take the outer loop; one context service behind MCP feeds every agent; every
run is visible in one place.

```mermaid
flowchart LR
  subgraph Inner["Inner loop (engineer's machine)"]
    L[Local agent<br/>Copilot CLI / VS Code] --- LM[.vscode/mcp.json<br/>acts as the engineer]
  end
  subgraph Start["Ways in"]
    D1[gh agent-task create<br/>VS Code Delegate · CLI /delegate]
    D2[Assign issue / label]
    D3[repository_dispatch<br/>any system]
    D4[Scheduled gh-aw orchestrator<br/>or native Automation]
  end
  subgraph Plan["Concept → tickets"]
    C[Concept issue] --> AW[concept-to-tasks<br/>Agentic Workflow]
    AW --> T[Task issues FR-001…005]
  end
  subgraph Cloud["Cloud agents (outer loop)"]
    OA[Org agent platform-reviewer<br/>.github-private]
    RA[Repo agents: prototyper ·<br/>implementer · advocates]
  end
  subgraph Gates["Build → PR → deploy"]
    PR[Pull request] --> G[pr-guardrails · CI · CodeQL<br/>standards-review gh-aw]
    G --> M[Human merge] --> ENV{github-pages env<br/>required reviewer} --> P[GitHub Pages]
  end
  subgraph Ctx["Context service behind MCP"]
    KG[Knowledge graph<br/>specs · ADRs · Confluence/Jira ids]
    CG[Code graph<br/>symbols · callers · owners · tests]
    MEM[Reviewed memory]
  end
  subgraph Tower["Control tower"]
    N[Agents tab · session logs<br/>AI Controls · audit log]
    DV[Per-run data view<br/>GitHub APIs → Pages]
  end
  L -->|push branch| D1
  D1 --> OA
  D2 --> RA
  D3 --> RA
  D4 --> T
  T --> RA
  OA --> PR
  RA --> PR
  AW <--> Ctx
  OA <--> Ctx
  RA <--> Ctx
  D4 <--> Ctx
  OA --> N
  RA --> N
  N --> DV
  P --> DV
```

## Where each ask lives

| Ask | GitHub mechanism | In this repo |
| --- | --- | --- |
| Concept → tasks → tickets | Agentic Workflow with safe outputs `create-issue`, `link-sub-issue`, `add-comment`; Jira via MCP as an option | `concept-to-tasks.md`, `spec-planner`, `jira-synthetic` MCP |
| Inner loop → cloud agent | `gh agent-task create --base <branch> --custom-agent …`; VS Code **Delegate to cloud agent**; Copilot CLI `/delegate` | an `inner-loop/<fr>` branch → outer-loop PR |
| MCP inside cloud agents | Repo MCP settings, custom-agent `mcp-servers`, Agents secrets `COPILOT_MCP_*`, firewall | `docs/MCP-IN-CLOUD-AGENTS.md`, `docs/mcp/repo-mcp-config.json` |
| Platform / enterprise agents | Org agents in `.github-private/agents/`; enterprise agents via a designated org | your org's `.github-private` (template: `examples/org-agents/`) |
| Prototype → build | `prototyper` then `implementer` custom agents | Prototype and build PRs |
| Build → PR | Guardrails, CI, Copilot's own CodeQL/secret/dependency checks, standards-review gh-aw | `AGENTS.md`, `pr-guardrails.yml`, `standards-review.md` |
| PR → deployment | Environment `github-pages` with a required reviewer | `deploy.yml` |
| Orchestration | Scheduled gh-aw orchestrator → `dispatch-workflow` → `invoke-agent`; native Automations; `repository_dispatch` | `ready-task-orchestrator.md`, `invoke-agent.yml`, `docs/ORCHESTRATION-OPTIONS.md` |
| Control tower | Agents tab, AI Controls agent sessions, audit log by `agent_session_id`; per-run view from GitHub APIs | `control_tower/github_tower.py`, `site.py` |
| Knowledge + code graph | One MCP context server; per repo in the demo, central in production | `control_tower/kg.py`, `mcp_server.py` |

## How context reaches each agent

| Agent | How it gets the `control-tower` MCP server |
| --- | --- |
| Cloud agent with a repo or org custom agent | `mcp-servers` in the agent profile → `control-tower-mcp`, installed by `copilot-setup-steps.yml` |
| Any cloud agent session, Automation or Copilot code review | Repo **Settings → Copilot → MCP servers** (`docs/mcp/repo-mcp-config.json`) |
| Agentic Workflows | `mcp-servers:` over HTTP; a setup step starts `python -m control_tower mcp-http` on the runner |
| VS Code / Copilot CLI | `.vscode/mcp.json` (stdio, acts as the engineer) |
| Production (central) | One remote `http` MCP endpoint + `COPILOT_MCP_*` header secret, referenced by repo settings or org agents |

## Identity at each hop

Run `python -m control_tower identity --hops`. Summary: the engineer (or the
workflow/system) starts the work; the cloud agent acts as Copilot on behalf of
the initiator; **MCP servers see a stored Agents secret, not the engineer**;
downstream tools see the MCP server's service identity; named humans merge and
approve deployment. Audit events carry the initiator and `agent_session_id`.
