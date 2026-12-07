"""Control tower: join agent runs, identities, gates and audit events by agent_session_id.

`build()` produces one JSON document; `render_html()` turns it into a single
self-contained page (no network, no external assets) for the presenter.
"""

from __future__ import annotations

import html
import json
import subprocess
from datetime import datetime
from pathlib import Path

from control_tower import ROOT
from control_tower.codegraph import CodeGraph
from control_tower.guardrails import evaluate
from control_tower.identity import matrix
from control_tower.kg import KnowledgeGraph
from control_tower.knowledge import OfflineKnowledgeBase
from control_tower.memory import MemoryStore
from control_tower.planner import load_spec, plan_summary

AGENT_TASK_FIELDS = "id,name,state,repository,user,createdAt,completedAt,pullRequestNumber,pullRequestState,pullRequestUrl"
BUCKET_STATUS = {"pass": "pass", "fail": "fail", "pending": "pending", "skipping": "pending", "cancel": "fail"}


def _minutes(run: dict) -> int | None:
    if not run.get("started_at") or not run.get("completed_at"):
        return None
    start = datetime.fromisoformat(run["started_at"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(run["completed_at"].replace("Z", "+00:00"))
    return int((end - start).total_seconds() // 60)


def run_alerts(run: dict, budget: dict) -> list[dict]:
    alerts = []
    for gate in run.get("gates", []):
        if gate["status"] == "fail":
            alerts.append({"severity": "high", "text": f"gate {gate['name']} failed: {gate.get('detail', '')}".strip()})
        if gate["status"] == "fail" and "STD-06" in gate.get("detail", ""):
            alerts.append({"severity": "critical", "text": "agent PR touched a guardrail file (AGENTS.md / workflows)"})
    pending = [g["name"] for g in run.get("gates", []) if g["status"] == "pending"]
    if pending:
        alerts.append({"severity": "info", "text": "waiting on " + ", ".join(pending)})
    for call in run.get("mcp_calls", []):
        if call.get("kb_scope") == "all-sources":
            alerts.append({"severity": "high", "text": f"{call['server']}/{call['tool']} ran with an untrimmed service "
                                                      "credential: knowledge was not limited to what the initiator may read"})
    if run.get("live") and "control-tower" not in (run.get("mcp_servers") or []):
        alerts.append({"severity": "high", "text": "context MCP server (control-tower) was not loaded: the agent ran without "
                                                   "the knowledge graph, code graph and memory tools"})
    pr = run.get("pr") or {}
    if pr.get("state") == "merged" and (run.get("deployment") or {}).get("state") != "success":
        alerts.append({"severity": "info", "text": "merged, not yet deployed to github-pages"})
    if run.get("pr") and not run["pr"].get("body_links"):
        alerts.append({"severity": "high", "text": "PR has no linked requirement"})
    if run["state"] == "timed_out":
        alerts.append({"severity": "high", "text": f"session hit the {budget['max_session_minutes']}-minute limit; split the task"})
    if (run.get("ai_credits") or 0) > budget["ai_credits_per_run"]:
        alerts.append({"severity": "medium", "text": f"{run['ai_credits']} AI credits > per-run budget {budget['ai_credits_per_run']}"})
    return alerts


def load_runs(root: Path = ROOT) -> tuple[dict, list[dict], list[dict]]:
    data = json.loads((root / "fixtures" / "runs" / "runs.json").read_text(encoding="utf-8"))
    audit = json.loads((root / "fixtures" / "runs" / "audit-log.json").read_text(encoding="utf-8"))["events"]
    return data["budget"], data["runs"], audit


def live_runs(repo: str, runner=subprocess.run) -> list[dict]:
    """Read real cloud agent sessions with the preview `gh agent-task list` command."""
    out = runner(["gh", "agent-task", "list", "--limit", "30", "--json", AGENT_TASK_FIELDS],
                 capture_output=True, text=True, check=True).stdout
    runs = []
    for item in json.loads(out or "[]"):
        repository = item.get("repository") or {}
        name = repository.get("nameWithOwner") if isinstance(repository, dict) else str(repository)
        if repo and (not name or name.lower() != repo.lower()):
            continue
        user = item.get("user") or {}
        login = user.get("login") if isinstance(user, dict) else str(user)
        number = item.get("pullRequestNumber")
        gates = []
        if number:
            checks = runner(["gh", "pr", "checks", str(number), "--repo", name, "--json", "name,bucket"],
                            capture_output=True, text=True)
            try:
                gates = [{"name": c["name"], "status": BUCKET_STATUS.get(c.get("bucket"), "pending")}
                         for c in json.loads(checks.stdout or "[]")]
            except (json.JSONDecodeError, TypeError, KeyError):
                gates = []
        runs.append({
            "agent_session_id": item.get("id"), "task": None, "issue": None, "tracker_ref": None,
            "trigger": "live (gh agent-task)", "initiator": login, "executing_identity": f"user-to-server ({login})",
            "environment": "unknown", "custom_agent": None, "state": str(item.get("state", "")).lower(),
            "started_at": item.get("createdAt"), "completed_at": item.get("completedAt"), "ai_credits": 0,
            "pr": {"number": number, "title": item.get("name"), "state": str(item.get("pullRequestState") or "").lower(),
                   "url": item.get("pullRequestUrl"), "body_links": ["live: not inspected"]} if number else None,
            "mcp_calls": [], "gates": gates, "live": True,
        })
    return runs


def guardrail_cases(root: Path = ROOT) -> list[dict]:
    cases = []
    for meta_path in sorted((root / "fixtures" / "prs").glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        diff = (root / "fixtures" / "prs" / meta["diff"]).read_text(encoding="utf-8")
        result = evaluate(diff, meta["author"], meta["body"], meta.get("approvals", []))
        cases.append({"case": meta_path.stem, "title": meta["title"], **result})
    return cases


def build(root: Path = ROOT, extra_runs: list[dict] | None = None, live: dict | None = None) -> dict:
    """Fixture view by default; with `live` (github_tower.collect output) only real runs are shown."""
    budget, runs, audit = load_runs(root)
    if live is not None:
        runs, audit = list(live["runs"]), list(live.get("audit", []))
    runs = runs + (extra_runs or [])
    by_session = {r["agent_session_id"]: r for r in runs}
    for run in runs:
        run["minutes"] = _minutes(run)
        run["alerts"] = run_alerts(run, budget)
        run["audit_events"] = [e for e in audit if e.get("agent_session_id") == run["agent_session_id"]]
    orphans = [e for e in audit if e.get("agent_session_id") and e["agent_session_id"] not in by_session]
    meta, tasks = load_spec(root / "specs" / "fast-track-v2.spec.md")
    kb = OfflineKnowledgeBase(root)
    question = "fraud repeat claim weight threshold"
    graph = CodeGraph(root)
    kg = KnowledgeGraph(root)
    states: dict[str, int] = {}
    for run in runs:
        states[run["state"]] = states.get(run["state"], 0) + 1
    severities = [a["severity"] for r in runs for a in r["alerts"]] + ["critical"] * len(orphans)
    if live is not None:
        source = f"live GitHub APIs: {live['repo']}" + (f" + enterprise audit log ({live['enterprise']})" if live.get("enterprise") else "")
    else:
        source = "synthetic fixtures" + (" + live gh agent-task" if extra_runs else "")
    return {
        "generated_from": source,
        "live": live is not None,
        "agentic_workflow_runs": (live or {}).get("agentic_workflow_runs", []),
        "spec": meta,
        "kpis": {
            "runs": len(runs), "states": states,
            "prs_open": sum(1 for r in runs if r.get("pr") and r["pr"].get("state") == "open"),
            "blocked_by_gates": sum(1 for r in runs if any(g["status"] == "fail" for g in r.get("gates", []))),
            "critical_alerts": severities.count("critical"), "high_alerts": severities.count("high"),
            "ai_credits": sum(r.get("ai_credits") or 0 for r in runs), "orphan_audit_events": len(orphans),
            "deployed": sum(1 for r in runs if (r.get("deployment") or {}).get("state") == "success"),
        },
        "budget": budget,
        "runs": runs,
        "orphan_audit_events": orphans,
        "identity_matrix": matrix(),
        "guardrails": guardrail_cases(root),
        "plan": plan_summary(tasks),
        "context": {
            "knowledge_graph": {**kg.stats(), "example": kg.context_for("FR-003"),
                                "path_example": [list(s) for s in kg.path("FR-002", "@demo-org/fraud-team")]},
            "codegraph": {**graph.stats(), "example": graph.impact("calculate_benefit")},
            "memory": MemoryStore(root / ".agent-memory" / "memory.jsonl").recall(include_proposed=True),
            "knowledge_question": question,
            "knowledge_as_engineer": kb.search(question, "eng-alex"),
            "knowledge_as_repo_secret": kb.search(question, "cloud-agent-repo-secret"),
        },
    }


def render_html(data: dict) -> str:
    payload = json.dumps(data, indent=1, sort_keys=True).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload).replace("__TITLE__", html.escape("Agentic SDLC control tower"))


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#0d1117;--panel:#161b22;--line:#30363d;--fg:#e6edf3;--mute:#8b949e;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--crit:#ff7b72;--acc:#58a6ff}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--fg)}
header{padding:18px 24px;border-bottom:1px solid var(--line);display:flex;gap:16px;align-items:baseline;flex-wrap:wrap}
h1{font-size:20px;margin:0}header .sub{color:var(--mute)}
nav{display:flex;gap:4px;padding:0 24px;border-bottom:1px solid var(--line);flex-wrap:wrap}
nav button{background:none;border:0;color:var(--mute);padding:10px 14px;cursor:pointer;font:inherit;border-bottom:2px solid transparent}
nav button[aria-selected=true]{color:var(--fg);border-color:var(--acc)}
main{padding:20px 24px;max-width:1400px}section{display:none;overflow-x:auto}section.on{display:block}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:18px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px}.kpi b{font-size:26px;display:block}.kpi span{color:var(--mute)}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden;margin-bottom:18px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--mute);font-weight:600;font-size:12px;text-transform:uppercase}
tr.run{cursor:pointer}tr.run:hover{background:#1c2330}tr.detail td{background:#0f141b}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--line);margin:1px 2px 1px 0}
.pass,.approved,.completed,.PASS,.allowed{color:var(--ok);border-color:var(--ok)}.pending,.queued,.info,.PASS-WITH-NOTES,.medium{color:var(--warn);border-color:var(--warn)}
.fail,.BLOCK,.high,.timed_out,.rejected{color:var(--bad);border-color:var(--bad)}.critical{color:#fff;background:#8e1519;border-color:var(--crit)}
code{background:#1f2630;padding:1px 5px;border-radius:4px;font-size:12px}.mute{color:var(--mute)}h2{font-size:16px;margin:22px 0 10px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:900px){.grid2{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:12px}
</style></head><body>
<header><h1>Agentic SDLC control tower</h1><span class="sub" id="sub"></span></header>
<nav role="tablist" id="tabs"></nav>
<main id="main"></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pill=(t,c)=>`<span class="pill ${esc(c||t)}">${esc(t)}</span>`;
document.getElementById('sub').textContent=`${D.spec['spec-id']} · ${D.generated_from} · join key: agent_session_id`;
const tabs=[['overview','Overview'],['runs','Agent runs'],['gates','Gates'],['identity','Identity'],['audit','Audit'],['context','Context'],['plan','Plan']];
const nav=document.getElementById('tabs'),main=document.getElementById('main');
tabs.forEach(([id,label],i)=>{const b=document.createElement('button');b.textContent=label;b.setAttribute('role','tab');b.dataset.id=id;b.onclick=()=>show(id);nav.appendChild(b);
 const s=document.createElement('section');s.id=id;main.appendChild(s);});
function show(id){document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-selected',b.dataset.id===id));document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===id));location.hash=id;}
const k=D.kpis;
document.getElementById('overview').innerHTML=`<div class="kpis">
${[['Agent runs',k.runs],['Open agent PRs',k.prs_open],['Deployed',k.deployed],['Blocked by gates',k.blocked_by_gates],['Critical alerts',k.critical_alerts],['High alerts',k.high_alerts],['AI credits',k.ai_credits],['Orphan audit events',k.orphan_audit_events]].map(([l,v])=>`<div class="kpi"><b>${v}</b><span>${l}</span></div>`).join('')}</div>
<h2>What needs a human now</h2><table><tr><th>Severity</th><th>Run</th><th>Alert</th></tr>
${D.runs.flatMap(r=>r.alerts.filter(a=>a.severity!=='info').map(a=>`<tr><td>${pill(a.severity)}</td><td><code>${esc(r.agent_session_id.slice(-4))}</code> ${esc(r.task||'—')}</td><td>${esc(a.text)}</td></tr>`)).join('')}
${D.orphan_audit_events.map(e=>`<tr><td>${pill('critical')}</td><td><code>${esc(e.agent_session_id.slice(-4))}</code></td><td>Audit event ${esc(e.action)} by ${esc(e.user)} has no known run or task</td></tr>`).join('')}</table>
<p class="mute">Budget: ${D.budget.ai_credits_per_run} AI credits per run · ${D.budget.max_session_minutes}-minute session limit · ${D.budget.max_concurrent_runs} concurrent runs.</p>`;
document.getElementById('runs').innerHTML=`<table><tr><th>Session</th><th>Task</th><th>Trigger</th><th>Initiator → executing identity</th><th>State</th><th>PR</th><th>Gates</th><th>Credits</th></tr>
${D.runs.map((r,i)=>`<tr class="run" onclick="document.getElementById('d${i}').hidden^=1"><td><code>…${esc(r.agent_session_id.slice(-4))}</code></td><td>${esc(r.task||'—')} ${r.tracker_ref?`<span class="mute">${esc(r.tracker_ref)}</span>`:''}</td><td>${esc(r.trigger)}</td>
<td>${esc(r.initiator)}<br><span class="mute">${esc(r.executing_identity)}</span></td><td>${pill(r.state)} ${r.minutes!=null?`<span class="mute">${r.minutes}m</span>`:''}</td>
<td>${r.pr?`#${esc(r.pr.number)} ${esc(r.pr.title)}`:'—'}</td><td>${r.gates.map(g=>pill(g.name.split(':')[0],g.status)).join('')}</td><td>${esc(r.ai_credits)}</td></tr>
<tr class="detail" id="d${i}" hidden><td colspan="8"><div class="card"><b>Data view for this run</b><br>agent_session_id <code>${esc(r.agent_session_id)}</code> · custom agent <code>${esc(r.custom_agent||'—')}</code> · model <code>${esc(r.model||'—')}</code> · ${r.minutes!=null?r.minutes+' min':''}
${r.mcp_servers?`<br>MCP servers loaded: ${r.mcp_servers.map(s=>pill(s,s==='control-tower'?'pass':'info')).join('')}`:''}
${r.pr&&r.pr.requirements?`<br>Requirements: ${r.pr.requirements.map(x=>`<code>${esc(x)}</code>`).join(' ')||'none'} · knowledge cited: ${(r.pr.knowledge_cited||[]).map(x=>`<code>${esc(x)}</code>`).join(' ')||'none'} · memory: ${(r.pr.memory_cited||[]).map(x=>`<code>${esc(x)}</code>`).join(' ')||'none'}`:''}
${r.deployment?`<br>Deployment: ${pill(r.deployment.state)} <code>${esc((r.deployment.sha||'').slice(0,7))}</code> ${r.deployment.url?`<a href="${esc(r.deployment.url)}">${esc(r.deployment.url)}</a>`:''}`:''}
${r.links?`<br>${r.links.session?`<a href="${esc(r.links.session)}">session log</a> · `:''}${r.links.actions_run?`<a href="${esc(r.links.actions_run)}">Actions run</a>`:''}${r.pr&&r.pr.url?` · <a href="${esc(r.pr.url)}">PR #${esc(r.pr.number)}</a>`:''}`:''}</div><div class="grid2"><div><b>MCP calls</b><br>${r.mcp_calls.map(c=>`<code>${esc(c.server)}/${esc(c.tool)}</code> as ${esc(c.identity)} ${c.kb_scope?pill(c.kb_scope,c.kb_scope==='all-sources'?'high':'pass'):''}`).join('<br>')||'none'}
<br><br><b>Gates</b><br>${r.gates.map(g=>`${pill(g.status)} ${esc(g.name)} <span class="mute">${esc(g.detail||'')}</span>`).join('<br>')||'none yet'}</div>
<div><b>Audit events (actor:Copilot, joined on agent_session_id)</b><br>${r.audit_events.map(e=>`<code>${esc(e['@timestamp'])}</code> ${esc(e.action)} · user ${esc(e.user)}`).join('<br>')||'none'}
<br><br><b>Alerts</b><br>${r.alerts.map(a=>`${pill(a.severity)} ${esc(a.text)}`).join('<br>')||'none'}</div></div></td></tr>`).join('')}</table>
<p class="mute">Click a row for the per-run data view: session, custom agent, MCP servers, requirements, cited knowledge, gates, deployment and audit events.</p>
${D.agentic_workflow_runs&&D.agentic_workflow_runs.length?`<h2>Agentic workflow runs (gh-aw)</h2><table><tr><th>Workflow</th><th>Event</th><th>Result</th><th>Started</th></tr>${D.agentic_workflow_runs.map(w=>`<tr><td><a href="${esc(w.url)}">${esc(w.name)}</a></td><td>${esc(w.event)}</td><td>${pill(w.conclusion==='success'?'pass':w.conclusion||'pending')}</td><td><code>${esc(w.created_at)}</code></td></tr>`).join('')}</table>`:''}`;
document.getElementById('gates').innerHTML=D.guardrails.map(c=>`<div class="card"><b>${esc(c.title)}</b> ${pill(c.verdict)} <span class="mute">author ${esc(c.author)} · ${c.files.length} files · ${c.changed_lines} lines</span>
<table><tr><th>Rule</th><th>Severity</th><th>Where</th><th>Finding</th></tr>${c.findings.map(f=>`<tr><td>${esc(f.rule)}</td><td>${pill(f.severity)}</td><td><code>${esc(f.where)}</code></td><td>${esc(f.message)}</td></tr>`).join('')||'<tr><td colspan=4>No findings</td></tr>'}</table></div>`).join('');
document.getElementById('identity').innerHTML=`<table><tr><th>Operation</th><th>Allowed identity</th><th>Not allowed</th><th>Why (source)</th></tr>
${D.identity_matrix.map(r=>`<tr><td><code>${esc(r.operation)}</code></td><td>${r.allowed.map(a=>pill(a,'allowed')).join('')}</td><td>${r.rejected.map(a=>pill(a,'rejected')).join('')||'—'}</td><td>${esc(r.note)}<br><a class="mute" href="${esc(r.source)}">${esc(r.source)}</a> <span class="mute">checked ${esc(r.checked)}</span></td></tr>`).join('')}</table>`;
const audit=D.runs.flatMap(r=>r.audit_events.map(e=>({...e,task:r.task}))).concat(D.orphan_audit_events.map(e=>({...e,task:'ORPHAN'}))).sort((a,b)=>a['@timestamp'].localeCompare(b['@timestamp']));
document.getElementById('audit').innerHTML=`<table><tr><th>Time</th><th>Action</th><th>actor / actor_is_agent</th><th>user (initiator)</th><th>agent_session_id</th><th>Task</th></tr>
${audit.map(e=>`<tr><td><code>${esc(e['@timestamp'])}</code></td><td>${esc(e.action)}</td><td>${esc(e.actor)} / ${esc(e.actor_is_agent)}</td><td>${esc(e.user)}</td><td><code>${esc(e.agent_session_id)}</code></td><td>${e.task==='ORPHAN'?pill('no matching run','critical'):esc(e.task||'—')}</td></tr>`).join('')}</table>`;
const C=D.context,kr=(r)=>r.results.map(x=>`${esc(x.doc_id)} <span class="mute">${esc(x.title)} · groups ${esc(x.allowed_groups.join(', '))}</span>`).join('<br>');
const KG=C.knowledge_graph,KX=KG.example;
document.getElementById('context').innerHTML=`<div class="card"><b>Knowledge graph</b> <span class="mute">${KG.nodes} nodes · ${KG.edges} edges · ${Object.entries(KG.node_kinds).map(([a,b])=>a+' '+b).join(' · ')}</span><br>
<code>kg_context("FR-003")</code> as <code>${esc(KX.principal)}</code>: component <code>${esc(KX.component)}</code> · owners ${KX.owners_to_involve.map(o=>pill(o,'info')).join('')} · tests ${KX.tests_to_run.length} · knowledge ${KX.knowledge.map(d=>`<code>${esc(d.doc_id)}</code>`).join(' ')} · hidden by permissions ${esc(KX.hidden_by_permissions)} · accepted memory ${KX.accepted_memory.map(m=>`<code>${esc(m.fact_id)}</code>`).join(' ')}<br>
<code>kg_path("FR-002","@demo-org/fraud-team")</code>: ${KG.path_example.map(s=>`<code>${esc(s[0])}</code> —${esc(s[1])}→ <code>${esc(s[2])}</code>`).join(' · ')}</div>
<div class="grid2"><div class="card"><b>Code graph</b> <span class="mute">${C.codegraph.symbols} symbols · ${C.codegraph.edges} call edges · ${C.codegraph.tested_symbols} tested</span><br>
impact(<code>calculate_benefit</code>): owners ${C.codegraph.example.owners_to_involve.map(o=>pill(o,'info')).join('')}<br>affected ${C.codegraph.example.affected_symbols.map(s=>`<code>${esc(s)}</code>`).join(' ')}<br>tests ${C.codegraph.example.tests_to_run.map(s=>`<code>${esc(s)}</code>`).join(' ')||'none'}</div>
<div class="card"><b>Agent memory</b> <span class="mute">proposed by agents, accepted by humans</span><br>${C.memory.map(m=>`${pill(m.status,m.status==='accepted'?'pass':'pending')} <code>${esc(m.scope)}</code> ${esc(m.text)}`).join('<br>')||'empty'}</div></div>
<div class="grid2"><div class="card"><b>Knowledge as engineer <code>eng-alex</code></b> <span class="mute">trimmed · ${C.knowledge_as_engineer.hidden_by_permissions} hidden</span><br>${kr(C.knowledge_as_engineer)}</div>
<div class="card"><b>Knowledge as cloud agent repo secret</b> ${pill('untrimmed','high')}<br>${kr(C.knowledge_as_repo_secret)}</div></div>
<p class="mute">Question: “${esc(C.knowledge_question)}”. A cloud agent calls MCP servers with a stored repository secret, so it does not inherit the engineer's permissions. Scope the knowledge base to what every repo writer may read.</p>`;
document.getElementById('plan').innerHTML=`<table><tr><th>#</th><th>Task</th><th>Component</th><th>Depends</th><th>Risk</th><th>Labels</th><th>Agents</th></tr>
${D.plan.map(t=>`<tr><td>${t.order}</td><td>${esc(t.task_id)} ${esc(t.title)}</td><td><code>${esc(t.component)}</code></td><td>${esc(t.depends.join(', ')||'—')}</td><td>${pill(t.risk,t.risk==='high'?'high':t.risk==='medium'?'medium':'pass')}</td><td>${t.labels.map(l=>pill(l,'info')).join('')}</td><td>${esc(t.custom_agent)} → ${esc(t.review_agents.join(', '))}</td></tr>`).join('')}</table>`;
show((location.hash||'#overview').slice(1));
</script></body></html>
"""
