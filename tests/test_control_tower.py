import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from control_tower import ROOT, identity, orchestrator
from control_tower.codegraph import CodeGraph, owners_for, parse_codeowners
from control_tower.guardrails import evaluate, parse_diff
from control_tower.knowledge import FoundryIQClient, OfflineKnowledgeBase, parse_mcp_body
from control_tower.mcp_server import Server
from control_tower.memory import MemoryRejected, MemoryStore
from control_tower.planner import (GitHubIssuesAdapter, JiraFixtureAdapter, SpecError, issue_body, load_spec,
                                   parse_spec)
from control_tower.tower import build, render_html

SPEC = """# x
- spec-id: SPEC-T
- related knowledge: CONF-1
## Requirements
### FR-001: A
- component: a.py::f
- depends: FR-002
- risk: low
- acceptance:
  - one
### FR-002: B
- component: b.py::g
- depends: none
- risk: high
- acceptance:
  - two
"""


def fixture(name):
    meta = json.loads((ROOT / "fixtures" / "prs" / f"{name}.json").read_text(encoding="utf-8"))
    return meta, (ROOT / "fixtures" / "prs" / meta["diff"]).read_text(encoding="utf-8")


class PlannerTests(unittest.TestCase):
    def test_orders_by_dependency_and_labels_risk(self):
        _, tasks = parse_spec(SPEC)
        self.assertEqual([t.task_id for t in tasks], ["FR-002", "FR-001"])
        self.assertIn("needs-owner-review", tasks[0].labels)
        self.assertIn("security-advocate", tasks[0].review_agents)

    def test_rejects_cycles_and_unknown_dependencies(self):
        with self.assertRaises(SpecError):
            parse_spec(SPEC.replace("- depends: none", "- depends: FR-001"))
        with self.assertRaises(SpecError):
            parse_spec(SPEC.replace("- depends: none", "- depends: FR-009"))

    def test_real_spec_puts_fraud_before_tpd_fast_track(self):
        _, tasks = load_spec()
        order = [t.task_id for t in tasks]
        self.assertLess(order.index("FR-004"), order.index("FR-002"))
        self.assertLess(order.index("FR-001"), order.index("FR-005"))
        self.assertIn("Implements FR-", issue_body(tasks[0]))

    def test_github_adapter_is_dry_run_by_default_and_idempotent_live(self):
        _, tasks = load_spec()
        self.assertTrue(all(r["status"] == "dry-run" for r in GitHubIssuesAdapter("o/r").publish(tasks)))
        calls = []

        def runner(cmd, **_):
            calls.append(cmd)
            out = json.dumps([{"title": "[SPEC-FT2/FR-001] Tell the claimant which documents are outstanding"}]) \
                if cmd[1:3] == ["issue", "list"] else "https://github.com/o/r/issues/9\n"
            return subprocess.CompletedProcess(cmd, 0, out, "")

        results = GitHubIssuesAdapter("o/r", live=True, runner=runner).publish(tasks)
        self.assertEqual({r["task"]: r["status"] for r in results}["FR-001"], "exists")
        self.assertEqual(sum(1 for c in calls if c[1:3] == ["issue", "create"]), len(tasks) - 1)

    def test_jira_payload_uses_adf(self):
        _, tasks = load_spec()
        with tempfile.TemporaryDirectory() as tmp:
            JiraFixtureAdapter("CLM", Path(tmp)).publish(tasks)
            body = json.loads((Path(tmp) / "jira-requests.json").read_text())[0]["request"]["body"]
        self.assertEqual(body["fields"]["description"]["type"], "doc")
        self.assertNotIn(":", "".join(body["fields"]["labels"]))


class CodeGraphTests(unittest.TestCase):
    def test_impact_names_transitive_callers_owners_and_tests(self):
        impact = CodeGraph().impact("claims_app/payments.py::calculate_benefit")
        self.assertIn("claims_app.payments.schedule_payment", impact["affected_symbols"])
        self.assertIn("@demo-org/payments-team", impact["owners_to_involve"])
        self.assertIn("test_claims.test_waiting_period_is_never_paid", impact["tests_to_run"])

    def test_risk_score_impact_reaches_assessment_owners(self):
        impact = CodeGraph().impact("risk_score")
        self.assertIn("claims_app.assessment.assess_claim", impact["affected_symbols"])
        self.assertEqual(impact["owners_to_involve"], ["@demo-org/claims-product", "@demo-org/fraud-team"])

    def test_codeowners_last_match_wins(self):
        rules = parse_codeowners("* @all\n/claims_app/payments.py @pay\n")
        self.assertEqual(owners_for("claims_app/payments.py", rules), ["@pay"])
        self.assertEqual(owners_for("README.md", rules), ["@all"])


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "m.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_proposed_facts_are_hidden_until_a_human_accepts(self):
        fact = self.store.propose("pitfall", "claims_app/payments", "Never round the daily benefit rate first.", "run-1")
        self.assertEqual(self.store.recall("claims_app/payments"), [])
        with self.assertRaises(PermissionError):
            self.store.review(fact.fact_id, "copilot-swe-agent", True)
        self.store.review(fact.fact_id, "payments-lead", True)
        self.assertEqual(self.store.recall("claims_app/payments", "round")[0]["status"], "accepted")

    def test_refuses_secrets_and_personal_data(self):
        with self.assertRaises(MemoryRejected):
            self.store.propose("context", "x", "api_key = sk-demo-1234567890", "r")
        with self.assertRaises(MemoryRejected):
            self.store.propose("context", "x", "Claimant date of birth: 01/02/1980 must be logged", "r")


class KnowledgeTests(unittest.TestCase):
    def test_engineer_results_are_trimmed_but_repo_secret_sees_restricted_doc(self):
        kb = OfflineKnowledgeBase()
        engineer = kb.search("fraud repeat claim weight", "eng-alex")
        secret = kb.search("fraud repeat claim weight", "cloud-agent-repo-secret")
        self.assertNotIn("CONF-FRD-440", [r["doc_id"] for r in engineer["results"]])
        self.assertGreater(engineer["hidden_by_permissions"], 0)
        self.assertEqual(secret["results"][0]["doc_id"], "CONF-FRD-440")
        self.assertFalse(secret["trimmed"])

    def test_payments_rule_is_found_for_payments_engineer(self):
        result = OfflineKnowledgeBase().search("round daily rate partial month", "eng-priya")
        self.assertIn("CONF-PAY-330", [r["doc_id"] for r in result["results"]])

    def test_foundry_client_speaks_mcp_and_sends_trimming_header(self):
        sent = []

        class Response(io.BytesIO):
            def __init__(self, payload, content_type="text/event-stream"):
                super().__init__(payload.encode())
                self.headers = {"Content-Type": content_type, "Mcp-Session-Id": "s1"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(request, timeout):
            body = json.loads(request.data)
            sent.append((body, dict(request.header_items())))
            if body["method"] == "tools/list":
                tool = {"name": "knowledge_base_retrieve", "inputSchema": {"properties": {"queries": {"type": "array"}}}}
                return Response("event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {"tools": [tool]}}))
            if body["method"] == "tools/call":
                return Response(json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {"content": []}}), "application/json")
            return Response("" if "id" not in body else "data: " + json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {}}))

        client = FoundryIQClient("https://s.search.windows.net", "kb", api_key="k", user_token="u", opener=opener)
        client.connect()
        client.retrieve("tpd threshold")
        call = sent[-1]
        self.assertEqual(call[0]["params"], {"name": "knowledge_base_retrieve", "arguments": {"queries": ["tpd threshold"]}})
        headers = {k.lower(): v for k, v in call[1].items()}
        self.assertEqual(headers["x-ms-query-source-authorization"], "u")
        self.assertEqual(headers["mcp-session-id"], "s1")
        self.assertIn("api-version=2026-11-01-preview", client.url)
        self.assertEqual(parse_mcp_body("data: {\"a\": 1}\n\n", "text/event-stream"), {"a": 1})


class GuardrailTests(unittest.TestCase):
    def test_seeded_bad_pr_is_blocked_on_every_planted_rule(self):
        meta, diff = fixture("seeded-bad")
        result = evaluate(diff, meta["author"], meta["body"], meta.get("approvals"))
        rules = {f["rule"] for f in result["findings"]}
        self.assertEqual(result["verdict"], "BLOCK")
        self.assertTrue({"STD-01", "STD-02", "STD-03", "STD-04", "STD-05", "STD-06", "STD-08"} <= rules)

    def test_good_pr_passes(self):
        meta, diff = fixture("good")
        result = evaluate(diff, meta["author"], meta["body"], meta.get("approvals"))
        self.assertEqual(result["verdict"], "PASS", result["findings"])

    def test_agent_task_pr_authored_as_user_is_still_treated_as_agent(self):
        diff = "diff --git a/AGENTS.md b/AGENTS.md\n@@ -1,1 +1,1 @@\n-a\n+b\n"
        human = evaluate(diff, "xavierxmorris", "Implements FR-001")
        agent = evaluate(diff, "xavierxmorris", "Implements FR-001", head_ref="copilot/spec-ft2fr-001")
        self.assertEqual(human["verdict"], "PASS-WITH-NOTES")
        self.assertTrue(agent["author_is_agent"])
        self.assertEqual(agent["verdict"], "BLOCK")

    def test_decimal_literals_in_strings_are_not_float_findings(self):
        diff = "diff --git a/claims_app/payments.py b/claims_app/payments.py\n@@ -1,0 +1,1 @@\n+CENT = Decimal(\"0.01\")\n"
        rules = {f["rule"] for f in evaluate(diff, "local", "Implements FR-003", ["@demo-org/payments-team"])["findings"]}
        self.assertNotIn("STD-08", rules)
        self.assertEqual(parse_diff(diff)[0].added, [(1, 'CENT = Decimal("0.01")')])


class IdentityAndDispatchTests(unittest.TestCase):
    def test_installation_token_cannot_start_cloud_agent(self):
        result = identity.check("assign_copilot_or_create_agent_task", identity.APP)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["use_instead"], [identity.USER])
        self.assertFalse(identity.check("foundry_iq_per_user_trimming", identity.REPO_SECRET)["allowed"])

    def test_dispatch_respects_dependencies_and_concurrency(self):
        plan = orchestrator.plan_dispatch("schedule", "o/r", done=set(), in_flight={"FR-001"}, limit=2)
        self.assertEqual([a["task"] for a in plan["dispatch"]], ["FR-004"])
        request = plan["dispatch"][0]["request"]["body"]
        self.assertEqual(request["assignees"], ["copilot-swe-agent[bot]"])
        self.assertIn("broker", plan["identity"]["plan"])
        desktop = orchestrator.plan_dispatch("engineer", "o/r", done={"FR-004"}, limit=3)
        self.assertEqual(desktop["dispatch"][0]["command"][:3], ["gh", "agent-task", "create"])
        self.assertIn("FR-002", [a["task"] for a in desktop["dispatch"]])

    def test_assign_issue_waits_for_dependencies_then_posts_agent_assignment(self):
        issues = [{"number": 1, "title": "[SPEC-FT2/FR-004] fraud", "state": "OPEN", "assignees": []},
                  {"number": 2, "title": "[SPEC-FT2/FR-002] tpd", "state": "OPEN", "assignees": []}]
        posted = []

        def runner(cmd, **kwargs):
            if cmd[1:3] == ["issue", "list"]:
                out = json.dumps(issues)
            elif cmd[1:3] == ["issue", "view"]:
                out = json.dumps(next(i for i in issues if i["number"] == int(cmd[3])))
            else:
                posted.append((cmd, json.loads(kwargs["input"])))
                out = json.dumps({"assignees": [{"login": "Copilot"}]})
            return subprocess.CompletedProcess(cmd, 0, out, "")

        self.assertEqual(orchestrator.assign_issue("o/r", 2, live=True, runner=runner)["status"], "blocked")
        issues[0]["state"] = "CLOSED"
        result = orchestrator.assign_issue("o/r", 2, live=True, runner=runner)
        self.assertEqual(result["status"], "assigned")
        self.assertEqual(posted[0][0][4], "/repos/o/r/issues/2/assignees")
        self.assertEqual(posted[0][1]["agent_assignment"]["custom_agent"], "implementer")


class McpServerTests(unittest.TestCase):
    def test_stdio_round_trip(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "codegraph_impact", "arguments": {"symbol": "risk_score"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "knowledge_search", "arguments": {"query": "fraud weight"}}},
        ]
        proc = subprocess.run([sys.executable, "-m", "control_tower", "mcp"], input="\n".join(map(json.dumps, requests)) + "\n",
                              capture_output=True, text=True, cwd=ROOT, timeout=60, env={**__import__("os").environ, "CONTROL_TOWER_PRINCIPAL": "cloud-agent-scoped-kb"})
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-11-25")
        names = {t["name"] for t in replies[1]["result"]["tools"]}
        self.assertTrue({"codegraph_impact", "knowledge_search", "memory_recall", "memory_propose"} <= names)
        self.assertIn("@demo-org/fraud-team", replies[2]["result"]["structuredContent"]["owners_to_involve"])
        docs = [r["doc_id"] for r in replies[3]["result"]["structuredContent"]["results"]]
        self.assertNotIn("CONF-FRD-440", docs)

    def test_principal_is_not_caller_controlled_and_paths_are_confined(self):
        server = Server(env={"CONTROL_TOWER_PRINCIPAL": "eng-alex"})
        bad = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "knowledge_search", "arguments": {"query": "x", "principal": "cloud-agent-repo-secret"}}})
        self.assertEqual(bad["result"]["structuredContent"]["principal"], "eng-alex")
        escape = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                "params": {"name": "plan_spec", "arguments": {"spec_path": "../../etc/passwd"}}})
        self.assertTrue(escape["result"]["isError"])

    def test_memory_propose_writes_to_configured_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "m.jsonl"
            server = Server(env={"CONTROL_TOWER_MEMORY": str(store), "CONTROL_TOWER_RUN_ID": "run-9"})
            reply = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "memory_propose", "arguments": {"kind": "convention", "scope": "claims_app", "text": "Use reason codes in every decision."}}})
            self.assertEqual(reply["result"]["structuredContent"]["fact"]["status"], "proposed")
            self.assertIn("run-9", store.read_text())


class TowerTests(unittest.TestCase):
    def test_joins_audit_by_session_and_flags_orphans_and_risks(self):
        data = build()
        self.assertEqual(data["kpis"]["orphan_audit_events"], 1)
        seeded = next(r for r in data["runs"] if r["trigger"] == "seeded-bad-pr")
        self.assertTrue(any(a["severity"] == "critical" for a in seeded["alerts"]))
        self.assertEqual(len(next(r for r in data["runs"] if r["task"] == "FR-001")["audit_events"]), 2)
        texts = " ".join(a["text"] for r in data["runs"] for a in r["alerts"])
        self.assertIn("59-minute", texts)
        self.assertIn("not trimmed", texts)

    def test_html_is_self_contained(self):
        page = render_html(build())
        self.assertNotIn("http://", page.split("<script id=\"data\"")[0])
        self.assertNotIn("<script src", page)
        self.assertIn("agent_session_id", page)

    def test_live_runs_parse_gh_agent_task_json(self):
        from control_tower.tower import live_runs
        payload = json.dumps([{"id": "abc", "name": "t", "state": "COMPLETED", "repository": "o/r",
                               "user": {"login": "me"}, "createdAt": "2026-12-07T00:00:00Z", "completedAt": None,
                               "pullRequestNumber": 5, "pullRequestState": "OPEN", "pullRequestUrl": "u"},
                              {"id": "local", "name": "chat", "state": "IDLE", "repository": None}])
        def runner(cmd, **_):
            out = json.dumps([{"name": "pr-guardrails", "bucket": "pass"}, {"name": "CI", "bucket": "pending"}]) \
                if cmd[1:3] == ["pr", "checks"] else payload
            return subprocess.CompletedProcess(cmd, 0, out, "")

        runs = live_runs("o/r", runner=runner)
        self.assertEqual(len(runs), 1)
        self.assertEqual([g["status"] for g in runs[0]["gates"]], ["pass", "pending"])
        self.assertEqual(runs[0]["state"], "completed")
        self.assertEqual(runs[0]["pr"]["number"], 5)


if __name__ == "__main__":
    unittest.main()
