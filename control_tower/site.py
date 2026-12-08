"""Build the GitHub Pages site: the claims service release page, prototypes and the control tower.

`python -m control_tower site --out _site [--github --repo owner/name]`

The release page runs the deployed code against synthetic claims, so a merged
requirement visibly changes what production does (for example TPD fast-track).
"""

from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

from control_tower import ROOT
from control_tower import tower
from control_tower.planner import load_spec

CSS = """body{margin:0;font:15px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:#0d1117;color:#e6edf3}
main{max-width:1100px;margin:0 auto;padding:28px}a{color:#58a6ff}h1{font-size:24px;margin:0 0 4px}.mute{color:#8b949e}
table{width:100%;border-collapse:collapse;background:#161b22;border:1px solid #30363d;margin:12px 0 24px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #30363d}th{color:#8b949e;font-size:12px;text-transform:uppercase}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid #30363d}
.fast_tracked{color:#3fb950;border-color:#3fb950}.referred{color:#d29922;border-color:#d29922}.in_assessment{color:#58a6ff;border-color:#58a6ff}
nav a{margin-right:16px}code{background:#1f2630;padding:1px 5px;border-radius:4px}"""


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def decisions(root: Path = ROOT) -> list[dict]:
    from claims_app.assessment import assess_claim
    from claims_app.intake import lodge_claim
    from claims_app.models import ClaimType, Policy

    rows = []
    sample = json.loads((root / "fixtures" / "sample-claims.json").read_text(encoding="utf-8"))["claims"]
    for item in sample:
        policy = Policy(f"POL-{item['claim_id'][-3:]}", "life", Decimal("500000"), date.fromisoformat(item["policy_start"]),
                        monthly_benefit=Decimal("6000"), waiting_period_days=30)
        claim = lodge_claim(item["claim_id"], policy, ClaimType(item["claim_type"]), date.fromisoformat(item["event"]),
                            date(2026, 3, 10), Decimal(item["amount"]), list(item["documents"]))
        claim = assess_claim(claim)
        extra = getattr(claim, "notifications", None)
        rows.append({"claim_id": item["claim_id"], "label": item["label"], "status": claim.status.value,
                     "notes": "; ".join(claim.notes), "notifications": extra or []})
    return rows


def rules() -> dict:
    import claims_app.assessment as a
    import claims_app.fraud as f

    return {name: str(getattr(mod, name)) for mod, names in ((a, ("FAST_TRACK_LIMIT", "FAST_TRACK_MAX_RISK")),
                                                             (f, ("EARLY_CLAIM_DAYS",))) for name in names if hasattr(mod, name)}


def _detail(row: dict) -> str:
    parts = [row["notes"]] if row["notes"] else []
    parts += [f"notification{' ' + n['template'] if n.get('template') else ''}: {', '.join(n.get('document_types', []))}"
              for n in row["notifications"]]
    return "; ".join(parts)


def release_page(data: dict) -> str:
    rows = "".join(
        f"<tr><td><code>{html.escape(r['claim_id'])}</code></td><td>{html.escape(r['label'])}</td>"
        f"<td><span class='pill {html.escape(r['status'])}'>{html.escape(r['status'])}</span></td>"
        f"<td class='mute'>{html.escape(_detail(r))}</td></tr>"
        for r in data["decisions"])
    rule_rows = "".join(f"<tr><td><code>{html.escape(k)}</code></td><td>{html.escape(v)}</td></tr>" for k, v in data["rules"].items())
    delivered = "".join(
        f"<tr><td><code>{html.escape(d['requirement'])}</code></td><td>{html.escape(d['title'])}</td>"
        f"<td><a href='{html.escape(d['pr_url'])}'>PR #{d['pr']}</a></td><td>{html.escape(d['custom_agent'] or '')}</td></tr>"
        for d in data["delivered"]) or "<tr><td colspan=4 class='mute'>No agent-delivered requirement merged yet.</td></tr>"
    protos = "".join(f"<li><a href='prototypes/{html.escape(p)}'>{html.escape(p)}</a></li>" for p in data["prototypes"]) \
        or "<li class='mute'>none yet</li>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Claims service — release {html.escape(data['commit'][:7])}</title><style>{CSS}</style></head><body><main>
<nav><a href="./">Release</a><a href="tower/">Control tower</a><a href="prototypes/">Prototypes</a></nav>
<h1>Claims fast-track service</h1><p class="mute">Synthetic demo · release <code>{html.escape(data['commit'][:7])}</code> · built {html.escape(data['built'])} · {html.escape(data['spec'])}</p>
<h2>What production decides today</h2><p class="mute">The deployed code assessed these synthetic claims at build time.</p>
<table><tr><th>Claim</th><th>Scenario</th><th>Decision</th><th>Detail</th></tr>{rows}</table>
<h2>Rules in this release</h2><table><tr><th>Constant</th><th>Value</th></tr>{rule_rows}</table>
<h2>Delivered by agents (merged and deployed)</h2><table><tr><th>Requirement</th><th>Title</th><th>Pull request</th><th>Custom agent</th></tr>{delivered}</table>
<h2>Prototypes</h2><ul>{protos}</ul></main></body></html>"""


def build_site(out: Path, live: dict | None = None, root: Path = ROOT) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "tower").mkdir(parents=True)
    (out / "prototypes").mkdir()
    protos = sorted(p.name for p in (root / "prototypes").glob("*.html")) if (root / "prototypes").exists() else []
    for name in protos:
        shutil.copy2(root / "prototypes" / name, out / "prototypes" / name)
    (out / "prototypes" / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Prototypes</title><style>" + CSS + "</style><main><h1>Prototypes</h1><ul>"
        + "".join(f"<li><a href='{html.escape(n)}'>{html.escape(n)}</a></li>" for n in protos) + "</ul></main>", encoding="utf-8")
    titles = {t.task_id: t.title for t in load_spec(root / "specs" / "fast-track-v2.spec.md")[1]}
    delivered = []
    for run in (live or {}).get("runs", []):
        pr = run.get("pr") or {}
        if pr.get("state") == "merged":
            for req in pr.get("requirements") or []:
                delivered.append({"requirement": req, "title": titles.get(req, pr.get("title", "")), "pr": pr["number"],
                                  "pr_url": pr["url"], "custom_agent": run.get("custom_agent")})
    data = {"commit": os.environ.get("GITHUB_SHA") or _git("rev-parse", "HEAD") or "local", "built": date.today().isoformat(),
            "spec": "SPEC-FT2", "decisions": decisions(root), "rules": rules(), "delivered": delivered, "prototypes": protos}
    (out / "index.html").write_text(release_page(data), encoding="utf-8")
    tower_data = tower.build(root, live=live)
    (out / "tower" / "index.html").write_text(tower.render_html(tower_data), encoding="utf-8")
    (out / "tower" / "data.json").write_text(json.dumps(tower_data, indent=1, default=str), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return {"release": data, "tower_kpis": tower_data["kpis"], "source": tower_data["generated_from"]}
