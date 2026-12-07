<#
.SYNOPSIS
    Agentic SDLC control tower demo: spec -> issues -> cloud agent -> guardrails -> control tower.

.DESCRIPTION
    Offline by default (Python 3.11+ standard library, synthetic data). Each
    segment prints what to say, runs the commands, and explains what it proves.
    Live paths are opt-in switches and never merge, approve or deploy.

.PARAMETER Check          Unit tests, repo contract, control tower build. Exit non-zero on failure.
.PARAMETER Segment        Run one segment (1-6) instead of all.
.PARAMETER Manual         Advance with Enter instead of a timer.
.PARAMETER NoBrowser      Do not open the control tower page.
.PARAMETER Fast           No pauses (CI / rehearsal).
.PARAMETER PublishIssues  LIVE: create the spec's GitHub issues in -Repo with your gh login.
.PARAMETER SeedPr         LIVE: open the 'bad' (guardrail-violating) or 'good' PR from a demo branch.
.PARAMETER Dispatch       LIVE: start a cloud agent task for an FR id with `gh agent-task create` (uses AI credits).
.PARAMETER LiveTower      Add your real `gh agent-task list` sessions to the control tower.
.PARAMETER Foundry        LIVE: query the Foundry IQ knowledge base described in out/foundry-iq.env.
.PARAMETER ResetLive      Close demo PRs and delete demo/* branches in -Repo.
.PARAMETER Repo           owner/name for live paths (default: this checkout's GitHub repo).
#>
[CmdletBinding()]
param(
    [switch]$Check,
    [ValidateRange(1, 6)][int]$Segment = 0,
    [switch]$Manual,
    [switch]$NoBrowser,
    [switch]$Fast,
    [switch]$PublishIssues,
    [ValidateSet('', 'bad', 'good')][string]$SeedPr = '',
    [string]$Dispatch = '',
    [switch]$LiveTower,
    [switch]$Foundry,
    [switch]$ResetLive,
    [string]$Repo = ''
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Push-Location $root
$env:PYTHONIOENCODING = 'utf-8'

function Rule([string]$t) { Write-Host ''; Write-Host ("== $t " + ('=' * [Math]::Max(0, 70 - $t.Length))) -ForegroundColor DarkGray }
function Say([string]$t) { Write-Host '   " ' -ForegroundColor DarkGray -NoNewline; Write-Host $t -ForegroundColor Cyan }
function Proves([string]$t) { Write-Host '   PROVES: ' -ForegroundColor Green -NoNewline; Write-Host $t }
function Run([string]$display, [scriptblock]$block) {
    Write-Host "   > $display" -ForegroundColor Yellow
    & $block | ForEach-Object { Write-Host "     $_" }
    $script:lastExit = $LASTEXITCODE
}
function Pause-Beat([int]$s = 4) {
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

try {
    & python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 2)"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required.' }

    if ($Check) {
        Rule 'Unit tests'
        & python -m unittest discover -s tests
        if ($LASTEXITCODE) { throw 'Unit tests failed.' }
        Rule 'Repository contract'
        & python scripts/check_repo.py
        if ($LASTEXITCODE) { throw 'Repository contract failed.' }
        Rule 'Control tower build'
        & python -m control_tower tower --out out/control-tower.html
        if ($LASTEXITCODE) { throw 'Control tower build failed.' }
        Write-Host ''; Write-Host '  READY - tests, contract and control tower verified (offline).' -ForegroundColor Green
        exit 0
    }

    if ($ResetLive) {
        $r = Get-Repo
        gh pr list --repo $r --state open --json number,headRefName -q '.[] | select(.headRefName | startswith("demo/")) | .number' |
            ForEach-Object { gh pr close $_ --repo $r --delete-branch --comment 'Demo reset.' }
        Write-Host "Closed demo PRs in $r."
        exit 0
    }

    if ($PublishIssues) {
        $r = Get-Repo
        Rule "LIVE: spec -> GitHub issues in $r (your gh identity)"
        Py -m control_tower publish --tracker github --repo $r --live
        exit 0
    }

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
            gh pr create --repo $r --base main --head $branch --title $meta.title --body-file $bodyFile --label simulated-agent
            Remove-Item $bodyFile
        } finally { git switch $start -q }
        Write-Host 'Watch the pr-guardrails check on the PR (Checks tab -> pr-guardrails -> Summary).' -ForegroundColor Green
        exit 0
    }

    if ($Dispatch) {
        $r = Get-Repo
        Rule "LIVE: desktop -> cloud agent for $Dispatch in $r (your gh login, uses AI credits)"
        Py -m control_tower dispatch --repo $r --task $Dispatch --live
        Write-Host "Follow it: gh agent-task list --repo $r ; gh agent-task view <id> --log --follow" -ForegroundColor Green
        exit 0
    }

    if ($Foundry) {
        $envFile = Join-Path $root 'out/foundry-iq.env'
        if (-not (Test-Path $envFile)) { throw 'Run infra/foundry-iq/deploy.ps1 first.' }
        Get-Content $envFile | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
        Rule "LIVE: Foundry IQ knowledge base over MCP ($env:FOUNDRY_IQ_KB, scope $env:FOUNDRY_IQ_SCOPE)"
        Py -m control_tower knowledge --foundry --list-tools
        Py -m control_tower knowledge --foundry 'When can a TPD claim be fast-tracked?'
        exit 0
    }

    $segments = @{
        1 = {
            Rule '1  Target architecture (0-8 min)'
            Say 'GitHub is the agent runtime and system of record; a shared knowledge layer answers design questions over MCP; Entra is the identity plane.'
            Run 'python -m control_tower identity' { Py -m control_tower identity }
            Proves 'Each operation has one allowed identity. Installation tokens cannot start cloud agent work; a repo secret cannot carry per-user trimming.'
        }
        2 = {
            Rule '2  Spec -> tasks -> tickets -> cloud agent (8-20 min)'
            Say 'A spec becomes dependency-ordered, agent-ready issues with acceptance criteria, risk labels and the context to load.'
            Run 'python -m control_tower plan --show-issue' { Py -m control_tower plan --show-issue }
            Run 'python -m control_tower publish --tracker jira' { Py -m control_tower publish --tracker jira }
            Run 'python -m control_tower dispatch --initiator schedule --in-flight FR-001' { Py -m control_tower dispatch --initiator schedule --repo demo-org/claims-platform --in-flight FR-001 }
            Proves 'Fan-out respects dependencies (FR-002 waits for FR-004) and a concurrency budget; schedules need a user token or a native automation.'
        }
        3 = {
            Rule '3  Harness: standards, specialist agents, guardrails (20-32 min)'
            Say 'AGENTS.md is the contract; four custom agents carry it; the same guardrails run on every PR, agent or human.'
            Run 'python -m control_tower guard --fixture seeded-bad' { Py -m control_tower guard --fixture seeded-bad }
            Run 'python -m control_tower guard --fixture good' { Py -m control_tower guard --fixture good }
            Proves 'Seven planted violations are blocked, including an agent relaxing AGENTS.md; the compliant PR passes.'
        }
        4 = {
            Rule '4  Context engineering: code graph, knowledge, memory (inside 20-32 / 52-60)'
            Run 'python -m control_tower graph impact calculate_benefit' { Py -m control_tower graph impact calculate_benefit }
            Run 'python -m control_tower knowledge "fraud repeat claim weight"' { Py -m control_tower knowledge 'fraud repeat claim weight' }
            Run 'python -m control_tower memory recall --all' { Py -m control_tower memory recall --all }
            Proves 'Agents get owners, tests, business rules and prior learnings before editing; a repo-secret identity sees a restricted fraud doc the engineer cannot.'
        }
        5 = {
            Rule '5  Identity + orchestration (32-42 min)'
            Run 'python -m control_tower identity --operation assign_copilot_or_create_agent_task --initiator schedule' { Py -m control_tower identity --operation assign_copilot_or_create_agent_task --initiator schedule }
            Run 'python -m control_tower dispatch --initiator engineer --done FR-004' { Py -m control_tower dispatch --initiator engineer --repo demo-org/claims-platform --done FR-004 --limit 1 }
            Proves 'Desktop invocation runs as the engineer (gh agent-task create); scheduled/triggered runs need a brokered user token or a native automation.'
        }
        6 = {
            Rule '6  Control tower (42-52 min)'
            if ($LiveTower) {
                $r = Get-Repo
                Run "python -m control_tower tower --live --repo $r" { Py -m control_tower tower --live --repo $r --out out/control-tower.html }
            } else {
                Run 'python -m control_tower tower' { Py -m control_tower tower --out out/control-tower.html }
            }
            if (-not $NoBrowser) { Start-Process (Join-Path $root 'out/control-tower.html') }
            Proves 'Runs, identities, gates and actor:Copilot audit events join on agent_session_id; an orphan audit event and an untrimmed knowledge call surface as alerts.'
        }
    }
    $order = if ($Segment) { @($Segment) } else { 1..6 }
    foreach ($n in $order) { & $segments[$n]; Pause-Beat }
    Rule 'Done'
    Write-Host '  Live options: -PublishIssues  -SeedPr bad|good  -Dispatch FR-001  -LiveTower  -Foundry  -ResetLive' -ForegroundColor DarkGray
} finally {
    Pop-Location
}
