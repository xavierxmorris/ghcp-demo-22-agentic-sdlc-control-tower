## Concept: Fast-track claims v2

**Problem.** Simple trauma and income-protection claims wait days for manual
assessment even when every document is present and no fraud signal fires.
Claimants do not hear which documents are outstanding, so they call us.

**Outcome we want.** Faster decisions for low-risk claims, a claimant-visible
status with reason codes, and no weakening of fraud or payment controls.

**Scope.** The approved spec is `specs/fast-track-v2.spec.md` (SPEC-FT2,
requirements FR-001 to FR-005). Related knowledge: CONF-CLM-210,
CONF-PAY-330, CONF-FRD-440, ADR-0001, ADR-0002.

**Constraints.** Death claims never fast-track. No personal details in logs,
notifications or pages. Agents open pull requests; humans merge and approve
releases.

_Labelling this issue `concept` starts the **concept-to-tasks** agentic
workflow, which breaks it into agent-ready sub-issues._
