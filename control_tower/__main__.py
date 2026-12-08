"""Command line for the control tower demo. Run `python -m control_tower --help`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from control_tower import ROOT
from control_tower import guardrails, identity, orchestrator, tower
from control_tower.codegraph import CodeGraph
from control_tower.kg import KnowledgeGraph
from control_tower.knowledge import OfflineKnowledgeBase
from control_tower.memory import MemoryStore
from control_tower.planner import GitHubIssuesAdapter, JiraFixtureAdapter, issue_body, load_spec, plan_summary


def _print(data) -> None:
    print(json.dumps(data, indent=2, default=str))


def cmd_plan(args) -> int:
    meta, tasks = load_spec(Path(args.spec) if args.spec else None)
    if args.json:
        _print({"spec": meta, "tasks": plan_summary(tasks)})
        return 0
    print(f"{meta['spec-id']}: {len(tasks)} tasks in dependency order")
    for t in tasks:
        deps = ",".join(t.depends) or "-"
        print(f"  {t.order}. {t.task_id} [{t.risk:<6}] deps={deps:<7} {t.component:<45} {t.title}")
    if args.show_issue:
        print("\n--- issue body for", tasks[0].task_id, "---\n" + issue_body(tasks[0]))
    return 0


def cmd_publish(args) -> int:
    _, tasks = load_spec(Path(args.spec) if args.spec else None)
    if args.tracker == "github":
        adapter = GitHubIssuesAdapter(args.repo, live=args.live)
    else:
        adapter = JiraFixtureAdapter(args.project, ROOT / "out")
    results = adapter.publish(tasks)
    for r in results:
        print(f"  {r['tracker']:<6} {r['task']} -> {r.get('url') or r.get('key') or r['title']} ({r['status']})")
    if args.tracker == "jira":
        print("  wrote out/jira-requests.json (Jira Cloud REST v3 POST /rest/api/3/issue bodies, ADF descriptions)")
    return 0


def cmd_graph(args) -> int:
    graph = CodeGraph()
    if args.action == "stats":
        _print(graph.stats())
    elif args.action == "find":
        _print(graph.find(args.target))
    else:
        _print(graph.impact(args.target))
    return 0


def cmd_knowledge(args) -> int:
    kb = OfflineKnowledgeBase()
    principals = [args.as_principal] if args.as_principal else ["eng-alex", "eng-priya", "cloud-agent-repo-secret", "cloud-agent-scoped-kb"]
    for principal in principals:
        result = kb.search(args.query, principal, args.top)
        ids = ", ".join(f"{r['doc_id']}" for r in result["results"]) or "(none)"
        trim = "trimmed" if result["trimmed"] else "UNTRIMMED"
        print(f"  {principal:<24} {trim:<9} hidden={result['hidden_by_permissions']}  -> {ids}")
    return 0


def cmd_memory(args) -> int:
    store = MemoryStore(Path(args.store) if args.store else MemoryStore().path)
    if args.action == "recall":
        _print(store.recall(args.scope or "", args.query or "", include_proposed=args.all))
    elif args.action == "propose":
        _print(store.propose(args.kind, args.scope, args.text, args.run or "cli").__dict__)
    else:
        _print(store.review(args.fact_id, args.reviewer, accept=args.action == "accept").__dict__)
    return 0


def cmd_guard(args) -> int:
    if args.fixture:
        meta = json.loads((ROOT / "fixtures" / "prs" / f"{args.fixture}.json").read_text(encoding="utf-8"))
        diff = (ROOT / "fixtures" / "prs" / meta["diff"]).read_text(encoding="utf-8")
        author, body, approvals = meta["author"], meta["body"], meta.get("approvals", [])
    else:
        diff = guardrails.git_diff(args.base, args.head)
        body = Path(args.body_file).read_text(encoding="utf-8") if args.body_file else (args.body or "")
        author, approvals = args.author, [a for a in (args.approvals or "").split(",") if a]
        if args.approvers:
            approvals += guardrails.teams_for_approvers([a for a in args.approvers.split(",") if a])
    result = guardrails.evaluate(diff, author, body, approvals, head_ref=getattr(args, "head_ref", "") or "")
    if args.json:
        _print(result)
    else:
        print(guardrails.render(result))
    if args.summary:
        lines = [f"## pr-guardrails: {result['verdict']}", "", "| Rule | Severity | Where | Finding |", "|---|---|---|---|"]
        lines += [f"| {f['rule']} | {f['severity']} | `{f['where']}` | {f['message']} |" for f in result["findings"]]
        Path(args.summary).open("a", encoding="utf-8").write("\n".join(lines) + "\n")
    return 1 if result["verdict"] == "BLOCK" else 0


def cmd_identity(args) -> int:
    if args.hops:
        for row in identity.hops():
            print(f"  {row['hop']}")
            print(f"      acts as:   {row['acts_as']}")
            print(f"      credential:{' '}{row['credential']}")
            print(f"      audit:     {row['audit_shows']}")
            print(f"      note:      {row['honest_note']}")
        return 0
    if args.operation and args.initiator:
        _print(identity.route(args.operation, args.initiator))
    elif args.operation and args.identity:
        _print(identity.check(args.operation, args.identity))
    else:
        for row in identity.matrix():
            print(f"  {row['operation']:<38} allowed: {'; '.join(row['allowed'])}")
            if row["rejected"]:
                print(f"  {'':<38} NOT:     {'; '.join(row['rejected'])}")
    return 0


def cmd_dispatch(args) -> int:
    repo = args.repo or orchestrator.default_repo()
    if args.task:
        _print(orchestrator.run_desktop(args.task, repo, live=args.live))
        return 0
    if args.issue:
        result = orchestrator.assign_issue(repo, args.issue, live=args.live)
        _print(result)
        return 1 if result["status"] == "error" else 0
    if args.scheduled:
        result = orchestrator.scheduled_dispatch(repo, live=args.live, limit=args.limit)
        _print(result)
        return 1 if any(r["status"] == "error" for r in result["results"]) else 0
    plan = orchestrator.plan_dispatch(args.initiator, repo, set(args.done or []), set(args.in_flight or []), args.limit)
    if args.out:
        orchestrator.write_plan(Path(args.out), plan)
    _print(plan)
    return 0


def cmd_kg(args) -> int:
    kg = KnowledgeGraph()
    if args.action == "stats":
        _print(kg.stats())
    elif args.action == "context":
        _print(kg.context_for(args.a, args.principal))
    elif args.action == "neighbors":
        _print(kg.neighbors(args.a, args.depth, args.principal))
    else:
        for src, rel, dst in kg.path(args.a, args.b, args.principal):
            print(f"  {src} --{rel}--> {dst}")
    return 0


def cmd_site(args) -> int:
    from control_tower import github_tower, site
    live = (github_tower.collect(args.repo, enterprise=args.enterprise, audit_org=args.audit_org, release_sha=os.environ.get("GITHUB_SHA", ""))
            if args.github else None)
    result = site.build_site(Path(args.out), live)
    k = result["tower_kpis"]
    print(f"site: {args.out} (release {result['release']['commit'][:7]}, {len(result['release']['delivered'])} delivered, "
          f"{len(result['release']['prototypes'])} prototypes) tower from {result['source']}: {k['runs']} runs, "
          f"{k['deployed']} deployed, {k['high_alerts']} high alerts")
    return 0


def cmd_tower(args) -> int:
    live = None
    extra = None
    if args.github:
        from control_tower import github_tower
        live = github_tower.collect(args.repo or orchestrator.default_repo(), enterprise=args.enterprise, audit_org=args.audit_org, session_logs=True)
    elif args.live:
        extra = tower.live_runs(args.repo or orchestrator.default_repo())
    data = tower.build(extra_runs=extra, live=live)
    if args.json:
        _print(data["kpis"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(tower.render_html(data), encoding="utf-8")
    k = data["kpis"]
    print(f"control tower: {k['runs']} runs, {k['blocked_by_gates']} blocked by gates, {k['critical_alerts']} critical, "
          f"{k['high_alerts']} high, {k['orphan_audit_events']} orphan audit events -> {out}")
    return 0


def cmd_mcp(args) -> int:
    from control_tower.mcp_server import serve
    serve(profile=args.profile)
    return 0


def cmd_mcp_http(args) -> int:
    from control_tower.mcp_server import serve_http
    serve_http(args.port, args.profile, args.host)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m control_tower", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("plan", help="spec -> dependency-ordered tasks")
    s.add_argument("--spec"); s.add_argument("--json", action="store_true"); s.add_argument("--show-issue", action="store_true")
    s.set_defaults(func=cmd_plan)

    s = sub.add_parser("publish", help="tasks -> GitHub issues (live) or Jira (synthetic adapter)")
    s.add_argument("--tracker", choices=["github", "jira"], default="github"); s.add_argument("--repo")
    s.add_argument("--project", default="CLM"); s.add_argument("--spec"); s.add_argument("--live", action="store_true")
    s.set_defaults(func=cmd_publish)

    s = sub.add_parser("graph", help="code graph queries")
    s.add_argument("action", choices=["stats", "find", "impact"]); s.add_argument("target", nargs="?", default="")
    s.set_defaults(func=cmd_graph)

    s = sub.add_parser("knowledge", help="knowledge search over repository knowledge (permission-trimmed)")
    s.add_argument("query", nargs="?", default="fast-track TPD threshold"); s.add_argument("--as", dest="as_principal")
    s.add_argument("--top", type=int, default=3)
    s.set_defaults(func=cmd_knowledge)

    s = sub.add_parser("memory", help="cross-run memory")
    s.add_argument("action", choices=["recall", "propose", "accept", "reject"]); s.add_argument("--store")
    s.add_argument("--scope"); s.add_argument("--query"); s.add_argument("--kind", default="convention")
    s.add_argument("--text"); s.add_argument("--run"); s.add_argument("--fact-id"); s.add_argument("--reviewer")
    s.add_argument("--all", action="store_true", help="include proposed facts")
    s.set_defaults(func=cmd_memory)

    s = sub.add_parser("guard", help="PR guardrails (exit 1 on BLOCK)")
    s.add_argument("--fixture"); s.add_argument("--base", default="origin/main"); s.add_argument("--head", default="HEAD")
    s.add_argument("--body"); s.add_argument("--body-file"); s.add_argument("--author", default="local"); s.add_argument("--head-ref", default="")
    s.add_argument("--approvals"); s.add_argument("--approvers", help="comma-separated logins that approved; mapped via config/teams.json")
    s.add_argument("--json", action="store_true"); s.add_argument("--summary")
    s.set_defaults(func=cmd_guard)

    s = sub.add_parser("identity", help="identity matrix and routing")
    s.add_argument("--operation"); s.add_argument("--identity"); s.add_argument("--initiator")
    s.add_argument("--hops", action="store_true", help="who is the identity at each hop of one agent run")
    s.set_defaults(func=cmd_identity)

    s = sub.add_parser("dispatch", help="plan or start cloud agent work")
    s.add_argument("--initiator", choices=["engineer", "schedule", "issue-event", "jira"], default="engineer")
    s.add_argument("--repo"); s.add_argument("--done", nargs="*"); s.add_argument("--in-flight", nargs="*")
    s.add_argument("--limit", type=int, default=2); s.add_argument("--task"); s.add_argument("--live", action="store_true")
    s.add_argument("--issue", type=int, help="assign this task issue to Copilot if its dependencies are done")
    s.add_argument("--scheduled", action="store_true", help="assign every ready task up to --limit")
    s.add_argument("--out")
    s.set_defaults(func=cmd_dispatch)

    s = sub.add_parser("tower", help="build the control tower page")
    s.add_argument("--out", default=str(ROOT / "out" / "control-tower.html")); s.add_argument("--json", action="store_true")
    s.add_argument("--live", action="store_true", help="add sessions from gh agent-task list (fixtures kept)")
    s.add_argument("--github", action="store_true", help="real runs only, from GitHub APIs")
    s.add_argument("--enterprise", default="", help="enterprise slug to join actor:Copilot audit events")
    s.add_argument("--audit-org", default="", help="organisation to join actor:Copilot audit events (keeps the enterprise name off screen)")
    s.add_argument("--repo")
    s.set_defaults(func=cmd_tower)

    s = sub.add_parser("kg", help="knowledge graph: stats | context FR-003 | neighbors <node> | path <a> <b>")
    s.add_argument("action", choices=["stats", "context", "neighbors", "path"]); s.add_argument("a", nargs="?", default="FR-003")
    s.add_argument("b", nargs="?", default=""); s.add_argument("--depth", type=int, default=1)
    s.add_argument("--principal", default="cloud-agent-scoped-kb")
    s.set_defaults(func=cmd_kg)

    s = sub.add_parser("site", help="build the GitHub Pages site (release page, prototypes, control tower)")
    s.add_argument("--out", default=str(ROOT / "_site")); s.add_argument("--github", action="store_true")
    s.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "")); s.add_argument("--enterprise", default="")
    s.add_argument("--audit-org", default="")
    s.set_defaults(func=cmd_site)

    s = sub.add_parser("mcp", help="serve the MCP context tools on stdio")
    s.set_defaults(func=cmd_mcp, profile="context")
    s = sub.add_parser("jira-mcp", help="serve the synthetic Jira MCP tools on stdio")
    s.set_defaults(func=cmd_mcp, profile="jira")
    s = sub.add_parser("mcp-http", help="serve the MCP context tools over Streamable HTTP (for gh-aw)")
    s.add_argument("--port", type=int, default=8765); s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--profile", default="context", choices=["context", "jira"])
    s.set_defaults(func=cmd_mcp_http)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
