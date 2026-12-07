<#
.SYNOPSIS
    Optional live path: a Foundry IQ (Azure AI Search) knowledge base over the synthetic corpus.

.DESCRIPTION
    Creates a FREE-tier search service, an index with a semantic configuration,
    a search-index knowledge source and a knowledge base with minimal retrieval
    effort and extractive output (no LLM deployment, no model charges).
    Writes out/foundry-iq.env (gitignored) with the MCP endpoint settings.

    Free tier: one per subscription, 3 knowledge bases, no SLA. Preview API.

.PARAMETER Scope
    engineering-all (default) uploads only documents every repo writer may read.
    all uploads restricted documents too, to demonstrate an untrimmed credential.

.PARAMETER Teardown
    Deletes the resource group.
#>
[CmdletBinding()]
param(
    [string]$ResourceGroup = 'rg-ghcp22-foundry-iq',
    [string]$Location = 'australiaeast',
    [string]$ServiceName = '',
    [ValidateSet('free', 'basic')][string]$Sku = 'free',
    [ValidateSet('engineering-all', 'all')][string]$Scope = 'engineering-all',
    [string]$KnowledgeBase = 'claims-engineering-kb',
    [switch]$Teardown
)

$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$api = '2026-11-01-preview'
$index = 'claims-knowledge'
$source = 'claims-knowledge-ks'

if ($Teardown) {
    az group delete --name $ResourceGroup --yes --no-wait
    Write-Host "Deleting $ResourceGroup (no-wait)."
    return
}

$account = az account show --query '{name:name,id:id}' -o json | ConvertFrom-Json
Write-Host "Subscription: $($account.name)"
az group create --name $ResourceGroup --location $Location -o none

if (-not $ServiceName) {
    $existing = az search service list -g $ResourceGroup --query '[0].name' -o tsv 2>$null
    $ServiceName = if ($existing) { $existing } else { 'srch-ghcp22-' + -join ((97..122) | Get-Random -Count 6 | ForEach-Object { [char]$_ }) }
}
$found = az search service show -g $ResourceGroup -n $ServiceName --query name -o tsv 2>$null
if (-not $found) {
    Write-Host "Creating $Sku search service $ServiceName in $Location ..."
    az search service create -g $ResourceGroup -n $ServiceName --sku $Sku -l $Location --semantic-search free -o none
}
$endpoint = "https://$ServiceName.search.windows.net"
$key = az search admin-key show -g $ResourceGroup --service-name $ServiceName --query primaryKey -o tsv
$headers = @{ 'api-key' = $key; 'Content-Type' = 'application/json' }

function Invoke-Search([string]$Method, [string]$Path, $Body) {
    $uri = "$endpoint/$Path" + ($(if ($Path.Contains('?')) { '&' } else { '?' })) + "api-version=$api"
    $json = if ($Body -is [string]) { $Body } else { $Body | ConvertTo-Json -Depth 20 }
    Invoke-RestMethod -Method $Method -Uri $uri -Headers $headers -Body $json
}

Write-Host 'Index ...'
Invoke-Search PUT "indexes/$index" @{
    name = $index
    fields = @(
        @{ name = 'id'; type = 'Edm.String'; key = $true; filterable = $true }
        @{ name = 'doc_id'; type = 'Edm.String'; filterable = $true; retrievable = $true }
        @{ name = 'title'; type = 'Edm.String'; searchable = $true; retrievable = $true }
        @{ name = 'content'; type = 'Edm.String'; searchable = $true; retrievable = $true }
        @{ name = 'source'; type = 'Edm.String'; filterable = $true; facetable = $true; retrievable = $true }
        @{ name = 'path'; type = 'Edm.String'; retrievable = $true }
        @{ name = 'allowed_groups'; type = 'Collection(Edm.String)'; filterable = $true; retrievable = $true }
        @{ name = 'updated'; type = 'Edm.String'; retrievable = $true; filterable = $true }
    )
    semantic = @{
        defaultConfiguration = 'default'
        configurations = @(@{
            name = 'default'
            prioritizedFields = @{
                titleField = @{ fieldName = 'title' }
                prioritizedContentFields = @(@{ fieldName = 'content' })
                prioritizedKeywordsFields = @(@{ fieldName = 'source' })
            }
        })
    }
} | Out-Null

Write-Host "Documents (scope: $Scope) ..."
$docs = & python (Join-Path $PSScriptRoot 'build_docs.py') --scope $Scope
if ($LASTEXITCODE) { throw 'build_docs.py failed' }
$upload = Invoke-Search POST "indexes/$index/docs/index" ($docs -join "`n")
Write-Host ("  uploaded {0} documents" -f @($upload.value | Where-Object status).Count)

Write-Host 'Knowledge source ...'
Invoke-Search PUT "knowledgesources/$source" @{
    name = $source
    kind = 'searchIndex'
    description = 'Synthetic claims engineering knowledge: Confluence exports, Jira issues and ADRs.'
    searchIndexParameters = @{
        searchIndexName = $index
        sourceDataFields = @(@{ name = 'doc_id' }, @{ name = 'title' }, @{ name = 'source' }, @{ name = 'path' }, @{ name = 'allowed_groups' })
    }
} | Out-Null

Write-Host 'Knowledge base (minimal effort, extractive, no model) ...'
Invoke-Search PUT "knowledgebases/$KnowledgeBase" @{
    name = $KnowledgeBase
    description = 'Design and business-rule context for coding agents working on the claims platform.'
    knowledgeSources = @(@{ name = $source })
    retrievalReasoningEffort = @{ kind = 'minimal' }
    outputMode = 'extractiveData'
} | Out-Null

$queryKey = az search query-key list -g $ResourceGroup --service-name $ServiceName --query '[0].key' -o tsv
$out = Join-Path $root 'out'
New-Item -ItemType Directory -Force $out | Out-Null
$envFile = Join-Path $out 'foundry-iq.env'
@(
    "FOUNDRY_IQ_ENDPOINT=$endpoint"
    "FOUNDRY_IQ_KB=$KnowledgeBase"
    "FOUNDRY_IQ_API_KEY=$queryKey"
    "FOUNDRY_IQ_SCOPE=$Scope"
) | Set-Content $envFile
Write-Host ''
Write-Host "MCP endpoint: $endpoint/knowledgebases/$KnowledgeBase/mcp?api-version=$api" -ForegroundColor Green
Write-Host "Settings written to $envFile (gitignored; read-only QUERY key, observed to work on the MCP endpoint on 7 Dec 2026)."
Write-Host 'Next: ./go.ps1 -Foundry   (or: python -m control_tower knowledge --foundry "fast-track TPD threshold")'
