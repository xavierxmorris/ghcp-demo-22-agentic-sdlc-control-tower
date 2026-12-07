---
doc_id: ADR-0003
source: repo
title: "ADR-0003: Agent memory is proposed by agents and accepted by humans"
allowed_groups: [engineering-all]
updated: 2026-12-02
---
Status: accepted. Agents may propose durable facts (conventions, pitfalls,
decisions) to `.agent-memory/memory.jsonl` through the `memory_propose` MCP tool.
Proposals ride in the agent's pull request and are only marked `accepted` by a
human reviewer. Recall returns accepted facts by default, so one run cannot
silently change the behaviour of the next. Secrets and personal data are refused
at write time.
