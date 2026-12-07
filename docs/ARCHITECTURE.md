# Architecture: an agentic SDLC that runs entirely on GitHub

One claims scenario (fast-track claims v2) moves from concept to production,
with every step running on GitHub and GitHub Copilot. Context engineering is not
a separate stage; the same knowledge graph, code graph and memory are used at
every step.

```mermaid
flowchart LR
  subgraph Plan["1 Concept → tasks → tickets"]
    C[Concept issue<br/>label: concept] --> AW[Agentic workflow<br/>concept-to-tasks.md]
    AW --> I[Sub-issues FR-001…005<br/>agent-ready]
    SP[spec-planner custom agent] -.-> J[Jira via MCP<br/>synthetic project]
  end
  subgraph Build["2-4 Prototype → build → PR"]
    I --> P[prototyper agent<br/>prototypes/*.html]
    P --> M[implementer agent<br/>code + tests]
    M --> PR[Pull request]
    PR --> G[pr-guardrails + CI<br/>standards-review agentic workflow<br/>owner review]
  end
  subgraph Ship["5 PR → deployment"]
    G --> MERGE[Human merge]
    MERGE --> D[deploy workflow]
    D --> ENV{github-pages environment<br/>required reviewer}
    ENV --> PAGES[GitHub Pages<br/>release page + tower]
  end
  subgraph Context["7 Context engineering (MCP, every step)"]
    KG[Knowledge graph<br/>specs · ADRs · Confluence/Jira exports · code · owners · tests · memory]
    CG[Code graph]
    MEM[Reviewed memory<br/>+ Copilot Memory]
  end
  AW <--> KG
  P <--> KG
  M <--> KG
  M <--> CG
  M <--> MEM
  G <--> CG
  subgraph Tower["6 Control tower"]
    LOGS[Agents tab · session logs]
    AIC[AI Controls · agent sessions]
    AUD[Audit log<br/>actor:Copilot · agent_session_id]
    DASH[Pages dashboard<br/>data view per agent run]
  end
  M --> LOGS
  M --> AUD
  PR --> DASH
  D --> DASH
  AUD --> DASH
```

## Where each requirement lives

| Requirement | GitHub mechanism | In this repo |
| --- | --- | --- |
| Concept → tasks → tickets | GitHub Agentic Workflow (gh-aw) with safe outputs `create-issue` + `link-sub-issue`; Jira via MCP | `.github/workflows/concept-to-tasks.md`, `spec-planner` agent, `jira-synthetic` MCP |
| Concept → prototype | Copilot cloud agent + `prototyper` custom agent | `.github/agents/prototyper.agent.md`, `prototypes/` |
| Prototype → build | Copilot cloud agent + `implementer` custom agent | `.github/agents/implementer.agent.md` |
| Build → PR | Guardrails workflow, standards-review agentic workflow, reviewer custom agents, CODEOWNERS model | `pr-guardrails.yml`, `standards-review.md`, `AGENTS.md` |
| PR → deployment | Actions environment `github-pages` with a required reviewer; GitHub Pages | `deploy.yml` |
| Control tower | Agents tab and session logs, AI Controls agent sessions, audit log `agent_session_id`, Pages dashboard from GitHub APIs | `control_tower/github_tower.py`, `site.py` |
| Context engineering | MCP servers from repository settings and custom agent profiles; Copilot Memory; reviewed memory file | `control_tower/kg.py`, `mcp_server.py`, `.agent-memory/` |

## How context reaches each agent

| Agent | How it gets the `control-tower` MCP server |
| --- | --- |
| Copilot cloud agent with a custom agent | `mcp-servers` in the agent profile, launched by `control-tower-mcp`, which `copilot-setup-steps.yml` installs with absolute paths |
| Any cloud agent session or Automation | Repository **Settings → Copilot → MCP servers** (`docs/mcp/repo-mcp-config.json`) |
| Agentic workflows (gh-aw) | `mcp-servers:` in the workflow front matter over HTTP; a setup step starts `python -m control_tower mcp-http` on the runner |
| VS Code / Copilot CLI | `.vscode/mcp.json` (stdio) |

## Identity at each entry point

| Entry point | Who the work runs as |
| --- | --- |
| Engineer at a desktop (`gh agent-task create`, VS Code, Copilot app) | The engineer; they are the session's `user` in the audit log |
| Agentic workflow | The Actions token; Copilot inference billed to the organisation with `copilot-requests: write`; writes only through declared safe outputs |
| Shared Automation | Copilot's identity; billed to the repository owner; private/internal repositories only |
| External system (`repository_dispatch`, `workflow_dispatch`) | The caller's token starts the workflow; assigning Copilot needs a user token held in a protected environment |
| MCP servers called by an agent | A configured service identity (`COPILOT_MCP_*` secrets or none); the engineer's token does not flow through, so the server decides what is visible |
| Deployment | A named human approves the `github-pages` environment |
