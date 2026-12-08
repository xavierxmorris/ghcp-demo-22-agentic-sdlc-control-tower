<#
.SYNOPSIS
    Agentic SDLC on GitHub: concept -> tasks -> prototype -> build -> PR -> deployment -> control tower,
    with context engineering (knowledge graph, code graph, memory) at every step.

.DESCRIPTION
    Offline by default (Python 3.11+ standard library, synthetic data). Segments 1-7 follow the
    seven requirements. Live switches act on -Repo and never merge, approve a PR, or bypass a gate.

.PARAMETER Check        Unit tests, repo contract, site build. Exit non-zero on failure.
.PARAMETER Segment      Run one segment (1-7).
.PARAMETER Manual       Advance with Enter. .PARAMETER Fast  No pauses. .PARAMETER NoBrowser  Don't open pages.
.PARAMETER Concept      LIVE: open a concept issue and label it `concept` (starts the concept-to-tasks agentic workflow).
.PARAMETER Prototype    LIVE: start the `prototyper` custom agent for an FR id from this desktop (gh agent-task).
.PARAMETER Build        LIVE: start the `implementer` custom agent for an FR id from this desktop (gh agent-task).
.PARAMETER SeedPr       LIVE: open the 'bad' (guardrail-violating) or 'good' PR from a demo/* branch.
.PARAMETER Approve      LIVE: approve the waiting github-pages deployment (same as clicking Review deployments).
.PARAMETER LiveTower    Build the control tower from GitHub APIs (+ org or enterprise audit log named in config/demo.json).
.PARAMETER ResetLive    Close demo/* PRs.
.PARAMETER Repo         owner/name for live paths (default: this checkout's GitHub repo).
#>
[CmdletBinding()]
param(
    [switch]$Check,
    [ValidateRange(1, 7)][int]$Segment = 0,
    [switch]$Manual,
    [switch]$Fast,
    [switch]$NoBrowser,
    [switch]$Concept,
    [string]$Prototype = '',
    [string]$Build = '',
    [ValidateSet('', 'bad', 'good')][string]$SeedPr = '',
    [switch]$Approve,
    [switch]$LiveTower,
    [switch]$ResetLive,
    [string]$Repo = ''
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Push-Location $root
$env:PYTHONIOENCODING = 'utf-8'
$config = Get-Content (Join-Path $root 'config/demo.json') -Raw | ConvertFrom-Json

function Rule([string]$t) { Write-Host ''; Write-Host ("== $t " + ('=' * [Math]::Max(0, 70 - $t.Length))) -ForegroundColor DarkGray }
function Say([string]$t) { Write-Host '   " ' -ForegroundColor DarkGray -NoNewline; Write-Host $t -ForegroundColor Cyan }
function Ctx([string]$t) { Write-Host '   CONTEXT: ' -ForegroundColor Magenta -NoNewline; Write-Host $t }
function Proves([string]$t) { Write-Host '   PROVES: ' -ForegroundColor Green -NoNewline; Write-Host $t }
function Run([string]$display, [scriptblock]$block) {
    Write-Host "   > $display" -ForegroundColor Yellow
    & $block | ForEach-Object { Write-Host "     $_" }
}
function Pause-Beat([int]$s = 3) {
    if ($Fast) { return }
    if ($Manual) { Write-Host '   [Enter] next' -ForegroundColor DarkGray -NoNewline; [void](Read-Host); return }
    Start-Sleep -Seconds $s
}
function Py { & python @args; if ($LASTEXITCODE -gt 1) { throw "python $args failed ($LASTEXITCODE)" } }
function Get-Repo {
    if ($Repo) { return $Repo }
    $r = gh repo view --json nameWithOwner -q .nameWithOwner 2>$null
    if (-not $r) { throw 'Pass -Repo owner/name (no GitHub remote found).' }
    return $r
}
function Use-OAuth { if ($env:GH_TOKEN) { Write-Host '   (clearing GH_TOKEN: gh agent-task needs your OAuth login)' -ForegroundColor DarkGray; Remove-Item env:GH_TOKEN } }
function Start-AgentTask([string]$fr, [string]$agent) {
    Use-OAuth
    $r = Get-Repo
    $title = (Py -m control_tower plan --json | ConvertFrom-Json).tasks | Where-Object task_id -eq $fr | Select-Object -First 1
    if (-not $title) { throw "Unknown requirement $fr" }
    $issue = gh issue list --repo $r --state open --search "[SPEC-FT2/$fr] in:title" --json number -q '.[0].number'
    $ref = if ($issue) { "Issue #$issue. " } else { '' }
    $verb = if ($agent -eq 'prototyper') { 'Prototype' } else { 'Implement' }
    $prompt = "$verb $fr ($($title.title)) from specs/fast-track-v2.spec.md. ${ref}Start with the control-tower MCP tool kg_context for $fr and follow AGENTS.md."
    Rule "LIVE: desktop -> cloud agent ($agent) for $fr in $r"
    gh agent-task create $prompt --repo $r --base main --custom-agent $agent
    Write-Host "   Follow: gh agent-task list --repo $r -L 3 ; gh agent-task view <id> --log" -ForegroundColor Green
}

try {
    & python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 2)"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required.' }

    if ($Check) {
        Rule 'Unit tests'; & python -m unittest discover -s tests; if ($LASTEXITCODE) { throw 'Unit tests failed.' }
        Rule 'Repository contract'; & python scripts/check_repo.py; if ($LASTEXITCODE) { throw 'Repository contract failed.' }
        Rule 'Site build (offline)'; & python -m control_tower site --out out/_site; if ($LASTEXITCODE) { throw 'Site build failed.' }
        Write-Host ''; Write-Host '  READY - tests, contract and site verified (offline).' -ForegroundColor Green
        exit 0
    }

    if ($ResetLive) {
        $r = Get-Repo
        gh pr list --repo $r --state open --json number,headRefName -q '.[] | select(.headRefName | startswith("demo/")) | .number' |
            ForEach-Object { gh pr close $_ --repo $r --delete-branch --comment 'Demo reset.' }
        gh run list --repo $r --workflow deploy.yml --status waiting --json databaseId -q '.[1:][].databaseId' |
            ForEach-Object { gh run cancel $_ --repo $r | Out-Null }
        Write-Host "Closed demo/* PRs and cancelled stale deploys waiting for review in $r."; exit 0
    }

    if ($Concept) {
        $r = Get-Repo
        Rule "LIVE: concept issue -> concept-to-tasks agentic workflow in $r"
        gh label create concept --repo $r --force --color 0e8a16 --description 'Starts the concept-to-tasks agentic workflow' | Out-Null
        gh label create agent-ready --repo $r --force --color 5319e7 | Out-Null
        $body = Get-Content (Join-Path $root 'specs/concept-fast-track-v2.md') -Raw
        $url = gh issue create --repo $r --title 'Concept: Fast-track claims v2' --body $body
        $n = ($url -split '/')[-1]
        gh issue edit $n --repo $r --add-label concept | Out-Null
        Write-Host "   $url labelled 'concept'. Watch: Actions -> concept-to-tasks (about 3-6 min)." -ForegroundColor Green
        exit 0
    }

    if ($Prototype) { Start-AgentTask $Prototype 'prototyper'; exit 0 }
    if ($Build) { Start-AgentTask $Build 'implementer'; exit 0 }

    if ($SeedPr) {
        $r = Get-Repo
        $meta = Get-Content "fixtures/prs/$(if ($SeedPr -eq 'bad') { 'seeded-bad' } else { 'good' }).json" -Raw | ConvertFrom-Json
        $branch = "demo/$SeedPr-pr-$(Get-Date -Format 'MMddHHmm')"
        if (git status --porcelain) { throw 'Working tree must be clean.' }
        $start = git rev-parse --abbrev-ref HEAD
        git switch -c $branch | Out-Null
        try {
            Py scripts/seed_pr.py $SeedPr
            git commit -am $meta.title -q
            git push -u origin $branch -q
            $bodyFile = New-TemporaryFile
            Set-Content $bodyFile $meta.body
            gh label create simulated-agent --repo $r --force --color fbca04 --description 'Treat this PR as agent-authored in pr-guardrails' | Out-Null
            gh label create standards-review --repo $r --force --color 1d76db --description 'Runs the standards-review agentic workflow' | Out-Null
            gh pr create --repo $r --base main --head $branch --title $meta.title --body-file $bodyFile --label simulated-agent
            Remove-Item $bodyFile
        } finally { git switch $start -q }
        Write-Host 'Checks tab -> pr-guardrails -> Summary. Add label standards-review for the agentic reviewer.' -ForegroundColor Green
        exit 0
    }

    if ($Approve) {
        $r = Get-Repo
        $run = gh run list --repo $r --workflow deploy.yml --status waiting --json databaseId -q '.[0].databaseId'
        if (-not $run) { throw 'No deploy run is waiting for review.' }
        $envs = gh api "repos/$r/actions/runs/$run/pending_deployments" -q '[.[].environment.id]' | ConvertFrom-Json
        $payload = @{ environment_ids = @($envs); state = 'approved'; comment = 'Approved in the demo after reviewing gates.' } | ConvertTo-Json
        $payload | gh api -X POST "repos/$r/actions/runs/$run/pending_deployments" --input - | Out-Null
        Write-Host "Approved deploy run $run. Watch: gh run watch $run --repo $r" -ForegroundColor Green
        exit 0
    }

    $segments = @{
        1 = {
            Rule '1  "An agent that breaks a concept into tasks and creates tickets in Jira or GitHub"'
            Run 'python -m control_tower plan' { Py -m control_tower plan }
            Ctx 'knowledge graph: FR-002 depends on FR-004 and reaches the fraud team through the code it calls'
            Run 'python -m control_tower kg path FR-002 @demo-org/fraud-team' { Py -m control_tower kg path FR-002 '@demo-org/fraud-team' }
            Run 'python -m control_tower publish --tracker jira' { Py -m control_tower publish --tracker jira }
            Proves 'Dependency-ordered, agent-ready tickets; the same tasks can be filed in GitHub (agentic workflow) or Jira (MCP).'
        }
        2 = {
            Rule '2  "Concept to prototype"'
            Ctx 'kg_context FR-005: status page rules, ADR-0002 (no personal data), accepted memory'
            Run 'python -m control_tower kg context FR-005' { Py -m control_tower kg context FR-005 }
            Proves 'The prototyper agent starts from linked context, not a blank prompt. Live: ./go.ps1 -Prototype FR-005'
        }
        3 = {
            Rule '3  "Prototype to build"'
            Ctx 'code graph: who calls record_decision, who owns it, which tests prove it'
            Run 'python -m control_tower graph impact record_decision' { Py -m control_tower graph impact record_decision }
            Run 'python -m control_tower memory recall --scope claims_app' { Py -m control_tower memory recall --scope claims_app }
            Proves 'The implementer builds from the prototype with owners, tests and accepted memory in hand. Live: ./go.ps1 -Build FR-005'
        }
        4 = {
            Rule '4  "Build to pull request"'
            Run 'python -m control_tower guard --fixture seeded-bad' { Py -m control_tower guard --fixture seeded-bad }
            Run 'python -m control_tower guard --fixture good' { Py -m control_tower guard --fixture good }
            Ctx 'the guardrails and the standards-review agentic workflow use the same code graph and AGENTS.md'
            Proves 'Seven planted violations block; the compliant PR passes. Live: ./go.ps1 -SeedPr bad'
        }
        5 = {
            Rule '5  "Pull request to deployment"'
            Run 'python -m control_tower site --out out/_site' { Py -m control_tower site --out out/_site }
            if (-not $NoBrowser) { Start-Process (Join-Path $root 'out/_site/index.html') }
            Proves 'Merge -> deploy workflow -> github-pages environment waits for a human -> release page shows new behaviour. Live: approve in Actions or ./go.ps1 -Approve'
        }
        6 = {
            Rule '6  "A governance control tower with a data view over each agent run"'
            if ($LiveTower) {
                Use-OAuth
                $r = Get-Repo
                $ent = if ($config.audit_org) { @('--audit-org', $config.audit_org) } elseif ($config.enterprise) { @('--enterprise', $config.enterprise) } else { @() }
                Run "python -m control_tower tower --github --repo $r" { Py -m control_tower tower --github --repo $r @ent --out out/control-tower.html }
            } else {
                Run 'python -m control_tower tower' { Py -m control_tower tower --out out/control-tower.html }
            }
            if (-not $NoBrowser) { Start-Process (Join-Path $root 'out/control-tower.html') }
            Proves 'Per run: session id, initiator, custom agent, model, MCP servers loaded, requirement, knowledge cited, gates, deployment, audit events.'
        }
        7 = {
            Rule '7  Context engineering + invoking agents from elsewhere'
            Run 'python -m control_tower kg stats' { Py -m control_tower kg stats }
            Run 'python -m control_tower identity --hops' { Py -m control_tower identity --hops }
            Proves 'One graph links requirements, knowledge, code, owners, tests and memory; every entry point has an explicit identity.'
        }
    }
    $order = if ($Segment) { @($Segment) } else { 1..7 }
    foreach ($n in $order) { & $segments[$n]; Pause-Beat }
    Rule 'Done'
    Write-Host '  Live: -Concept  -Prototype FR-005  -Build FR-005  -SeedPr bad|good  -Approve  -LiveTower  -ResetLive' -ForegroundColor DarkGray
} finally {
    Pop-Location
}
