---
doc_id: CONF-ARC-120
source: confluence
space: ARC
title: Target agentic SDLC reference architecture
allowed_groups: [engineering-all]
updated: 2026-12-01
---
GitHub is the runtime and system of record for coding agents: issues, cloud
agent sessions, pull requests, Actions gates, rulesets and the audit log. A
shared knowledge layer (Foundry IQ knowledge base over Confluence exports, Jira
and repository docs) answers design and context questions through MCP. Entra ID
is the identity plane: engineers sign in with their own identity, automations
use workload identities, and a broker decides which GitHub identity performs an
operation. The control tower joins agent sessions, identities, gates and audit
events by agent session id.
