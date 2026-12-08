# MCP in cloud agents: where the config lives, which secret it uses, who it acts as

Checked against GitHub Docs on 8 Dec 2026 (links at the end). The same MCP
server can be reached from three places. They differ in scope, in where secrets
come from, and in who can change them.

| | Local (inner loop) | Repository MCP settings | Custom agent `mcp-servers` |
| --- | --- | --- | --- |
| File / place | `.vscode/mcp.json` or Copilot CLI `~/.copilot/mcp-config.json` | Repo **Settings → Copilot → MCP servers** (JSON) | YAML front matter of `*.agent.md` (repo `.github/agents/`, org/enterprise `.github-private/agents/`) |
| Used by | VS Code, Copilot CLI on the engineer's machine | Cloud agent, **Automations** and **Copilot code review** in that repo | Only that agent, wherever it runs (cloud, VS Code, CLI) |
| Secrets | The engineer's own login, `inputs`, env files | **Agents** secrets/variables named `COPILOT_MCP_*` (repo or org level) | Same `COPILOT_MCP_*` Agents secrets |
| Acts as | **The engineer** (OAuth works locally) | **A stored secret** (service identity) | **A stored secret** |
| Who changes it | The engineer | Repo admins | Whoever owns the agent file (org owners for org agents) |
| In this repo | `.vscode/mcp.json` | `docs/mcp/repo-mcp-config.json` (paste into Settings) | `.github/agents/*.agent.md`, org agent `platform-reviewer` |

Defaults: the **GitHub MCP server** (read-only token for this repo) and the
**Playwright MCP server** are on for every cloud agent session. You add your
own alongside them.

## Moving a VS Code `mcp.json` to a cloud agent

1. Add a `tools` allow-list to each server (read-only tools first; the cloud
   agent calls them without asking).
2. Replace `inputs` and `envFile` with `env` / `headers` that reference
   `$COPILOT_MCP_<NAME>`.
3. Create the Agents secret: repo **Settings → Secrets and variables → Agents**
   (or at org level to share it). Only `COPILOT_MCP_*` names reach MCP servers.
4. Stdio servers need their runtime on the runner: install it in
   `.github/workflows/copilot-setup-steps.yml` (this repo installs the
   `control-tower-mcp` launcher there).
5. Validate: start a task, open **View session**, expand **Start MCP Servers**;
   the tools are listed. The session log then shows each `Call to <server>-<tool>`.

## A central MCP endpoint (how an API centre plugs in)

A remote server is a URL plus headers. Point every repo, or one org-level
custom agent, at the same gateway:

```json
{
  "mcpServers": {
    "engineering-context": {
      "type": "http",
      "url": "https://mcp.example.internal/engineering-context/mcp",
      "headers": { "Authorization": "Bearer $COPILOT_MCP_CONTEXT_TOKEN" },
      "tools": ["kg_context", "codegraph_impact", "knowledge_search"]
    }
  }
}
```

The Atlassian (Jira/Confluence) MCP server uses the same shape with an API
token in `COPILOT_MCP_ATLASSIAN_AUTH`.

## Limits to state plainly

- **Remote servers that need OAuth are not supported** for repository or
  custom-agent MCP config. The engineer's own token does not flow to the MCP
  server; the server sees the stored secret. Per-user permission trimming needs
  a different design (scope the service identity instead).
- **Network:** the agent firewall ("Internet access" settings) covers the
  agent's shell and, in cloud sandboxes, the built-in Playwright server. It
  does not cover other MCP servers' own traffic. A private endpoint must be
  reachable from GitHub-hosted runners, or use self-hosted/larger runners with
  private networking.
- **Tools only:** cloud agent and code review use MCP tools, not resources or prompts.
- **Copilot connectors** (managed connections) work in cloud sandboxes but not
  yet in sessions on GitHub Actions (for example, issue assignment).
- Automations can only use the MCP tools you select for each automation.

Sources: [Configure MCP servers for your repository](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/configure-mcp-servers) ·
[Configure secrets and variables for Copilot cloud agent](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/configure-secrets-and-variables) ·
[Customizing the firewall](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-the-firewall) ·
[Creating custom agents](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/create-custom-agents)
