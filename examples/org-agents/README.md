# Organisation custom agents

Agents in `agents/` are available to every member in every repository of this
organisation (Copilot cloud agent, VS Code, Copilot CLI), without copying them
into each repository.

| Agent | Purpose |
| --- | --- |
| `platform-reviewer` | Outer-loop review and refactor of work built by local agents |

Repository agents in `.github/agents/` stay for repository-specific roles.
Enterprise owners can publish enterprise-wide agents the same way from the
`.github-private` repository of an organisation chosen in enterprise settings.
