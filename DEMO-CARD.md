# Demo card — 40 min + 5 buffer

**Story:** a claims analyst wants claimants told, in plain English, which documents are still missing.
**Live only twice:** ★ the hand-off (scene 2) and ★ the release approval (scene 4).
First, in every terminal: `Remove-Item env:GH_TOKEN`

| Time | Scene | Open | Click | Say | Fallback |
| --- | --- | --- | --- | --- | --- |
| 0–3 | 0 Who's who | Architecture · terminal | `python -m control_tower identity --hops` | "Engineers start the work; agents act for them; tools see a stored secret, never the engineer." | Read the README table |
| 3–7 | 1 Idea → tickets | Concept issue | Open the documents ticket, then its follow-up | "An agent turned the idea into tickets. Any ticket can go to an agent or an engineer." | Skip to #14 |
| 7–15 | 2 My laptop → cloud agent | Terminal · Settings → Copilot → MCP servers | ★ `gh agent-task create "Review the missing-documents wording (follow-up ticket)…" --custom-agent platform-reviewer --base inner-loop/missing-docs-wording` | "My laptop agent started it; a cloud agent finishes it while I close the lid, with our tools over MCP." | Pre-baked review PR's **View session** |
| 15–21 | 3 Guardrails say no | The careless PR | **Checks → pr-guardrails** | "Leaked secret, personal data in logs, no tests: blocked, even when an agent wrote it." | `./go.ps1 -Segment 4 -Fast` |
| 21–25 | 4 A human ships it | Change PR → Actions → deploy | **Merge**, then ★ **Review deployments → Approve** | "An agent can't merge or release. A named person does." | `./go.ps1 -Approve` |
| 25–32 | 5 Control tower | github.com/copilot/agents · Audit log · Pages /tower/ | Click one run | "Every agent run: who started it, which agent, which tools, which gates, did it ship." | Local tower from pre-flight |
| 32–37 | 6 Fire and forget | Ways to start an agent · next ready ticket | Orchestrator's note | "A scheduled agent picks the next ready ticket, says why, hands it on." | Read the options table |
| 37–40 | 7 What the agent knew | The review session log | Scroll to the look-ups | "It checked the spec, the owners, the callers and the tests before changing code." Then the two pilots. | Say it |
| 40–45 | Buffer | | | Questions | |

**Running late, cut in order:** org-agent file (2) → AI Controls (5) → Automations (6) → agentic review comment (3) → workflow log (1).
**Never cut:** both ★ steps, the MCP settings (2), the blocked PR (3), one run's data view (5).

**Pilots:** A — your MCP/API gateway in cloud agents, plus a shared review agent. B — a scheduled orchestrator, plus the tower.
