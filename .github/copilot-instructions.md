# Copilot instructions

Follow `AGENTS.md`. It is the single source of truth for standards (STD-01 to
STD-08), the context-first workflow and the specialist agents.

- Python 3.11+, standard library only. Tests use `unittest`.
- Domain is a synthetic life-insurance claims service; never add real data.
- Before editing, call the `control-tower` MCP tools (`codegraph_impact`,
  `knowledge_search`, `memory_recall`). Before finishing, run the guardrails.
- Open a pull request; never merge, approve or deploy.
