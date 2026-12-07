# Verification log — 7 December 2026 (AEDT)

Tooling: Python 3.14.10 (CI also 3.11), PowerShell 7.6.10, GitHub CLI 2.103.3,
Azure CLI on a personal test subscription.
Repository: <https://github.com/xavierxmorris/ghcp-demo-22-agentic-sdlc-control-tower>

## Offline

| Check | Command | Result |
| --- | --- | --- |
| Unit tests | `python -m unittest discover -s tests` | 39 tests OK |
| Repo contract | `python scripts/check_repo.py` | 24 artifacts, 4 custom agents, 5 tasks, seeded-PR block, customer-neutral |
| Runner | `./go.ps1 -Check` | `READY - tests, contract and control tower verified (offline).` |
| CI | GitHub Actions `CI` on `main` | ubuntu/windows × Python 3.11/3.14: all success |

## Live GitHub

| Step | Evidence | What it shows |
| --- | --- | --- |
| Spec → issues | `spec-to-issues` run 47733645086 (`live: true`) created issues #1–#5, author `app/github-actions` | Concept → tickets with the **workflow identity**; idempotent re-runs report `exists` |
| Seeded bad PR | `./go.ps1 -SeedPr bad` → PR #7. `pr-guardrails` **failed** with `VERDICT: BLOCK` and STD-01, 02, 03, 04, 05, 06, 08 — identical to the offline fixture | Same deterministic gate offline and in Actions |
| Defence in depth on #7 | CI failed independently: `Decimal('2958.8999999999996') != Decimal('2958.90')` (exact-cents test). The GitGuardian app installed on the account flagged the planted fake key | Tests and third-party secret scanning catch what the planted change breaks |
| Desktop → cloud agent | `gh agent-task create … --custom-agent implementer` → session `b21dea0e-f502-4d8a-9572-3ed95a3ea5fa`, queued 02:11Z, completed 02:14Z, ran as "Running Copilot cloud agent" on Actions, opened draft PR #8 on `copilot/spec-ft2fr-001-…` | Engineer-initiated session from the terminal |
| Harness inside the session | Log shows `Begin subagent: implementer`, then `Begin subagent: architecture-advocate` → `VERDICT: PASS`; commands `python -m control_tower graph impact …`, `knowledge …`, `memory recall …`, `guard --base origin/main …`, `unittest` | Custom agent loaded, delegated review to a specialist sub-agent, used code graph, knowledge and memory, ran guardrails and tests |
| PR #8 content | 4 files: `assessment.py`, `audit.py`, `models.py`, `tests/test_claims.py`; body `Implements FR-001`, cites CONF-CLM-210 and ADR-0002, names `@demo-org/claims-product`, lists NOT VERIFIED | Essentially the same change as the hand-written `fixtures/prs/good.diff` |
| PR #8 gates | `pr-guardrails` **pass**, GitGuardian pass; `CI` = `action_required` until a human approves workflow runs for the agent PR | Agent PR is gated and its workflows need human approval |
| Live tower | `python -m control_tower tower --live --repo …` adds the session with initiator `xavierxmorris`, `user-to-server` identity and gates `guard: pass` | Real session joined to identity and gates |

## Findings that changed the demo

1. **`gh agent-task` needs an OAuth login.** With `GH_TOKEN` set to a PAT it fails:
   `this command requires an OAuth token`. Clearing `GH_TOKEN` so `gh` uses the keyring
   login fixed it. Added to the RUN-SHEET pre-flight.
2. **Agent-task PRs are authored as the initiating user** (`xavierxmorris`, type `User`),
   not `copilot-swe-agent[bot]`. Author-based agent detection would miss them, so the
   guardrails now also treat a `copilot/` head branch or the Copilot agent PR body marker
   as agent-authored (`is_agent_pr`, new test).
3. **The `control-tower` MCP server declared in the custom agent's `mcp-servers` was not
   started** in this session; only `runtime-tools`, `github-mcp-server` and `playwright`
   started. The agent fell back to the equivalent CLI commands that `AGENTS.md` now
   documents. For reliable loading, configure **Settings → Copilot → MCP servers** with
   `docs/mcp/repo-mcp-config.json` (UI step; not automated here).
4. **`gh agent-task list` returns local app sessions with no repository.** The tower now
   keeps only sessions whose repository matches, and adds each PR's check results as gates.
5. **The offline CLI lets a caller choose `--as <principal>`.** The agent used it. That is
   fine for a simulation over files already in the repo, but it is exactly why real
   trimming must happen in the knowledge service, and why the MCP server takes its
   principal from the environment rather than from tool arguments.

## Live Azure: Foundry IQ knowledge base

| Step | Evidence |
| --- | --- |
| Deploy | `infra/foundry-iq/deploy.ps1` created a free-tier search service in Australia East, index `claims-knowledge`, knowledge source `claims-knowledge-ks`, knowledge base `claims-engineering-kb` (minimal effort, extractive, no model); 9 documents uploaded with scope `engineering-all` |
| MCP handshake | `initialize` → server `…/knowledgeBases/claims-engineering-kb` version `1.2.0`, protocol `2025-11-25` |
| Tool | `tools/list` → `knowledge_base_retrieve`, input `query_variants` (array, 1–3 strings, ≤150 chars), `_meta.KnowledgeSourceMetadata` = `claims-knowledge-ks` (`searchIndex`) |
| Retrieval | "When can a TPD claim be fast-tracked?" → `CONF-CLM-210` with a reference URI; "income protection rounding partial month" → `CLM-1188`, `CONF-CLM-210` |
| Least privilege | A read-only **query key** in the `api-key` header worked (docs describe a bearer token or an admin key) |
| Scoping | "fraud repeat claim weight threshold" → `CONF-CLM-210`, `CONF-ENG-101` only: the restricted fraud playbook (`fraud-team`) and payments rules (`payments-team`) were never indexed |

Not tested: a GitHub cloud agent calling the Foundry IQ endpoint through repository MCP
settings (needs the UI configuration and an Agents secret). The protocol path a cloud
agent would use — HTTP MCP with a static header — is the one exercised above.
