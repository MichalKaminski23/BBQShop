#Requires -Version 5.1
<#
.SYNOPSIS
    Wykrywa Path Traversal przez probe odczytu pliku schematu poza public.
.DESCRIPTION
    Prosi GET /api/files o ../schemas.py i sprawdza, czy odpowiedz zawiera
    znany symbol schematu. Skanuje tylko lokalny API.
    Kod wyjscia: 1 = wykryto, 0 = czysto, 2 = blad skanowania/API.
.EXAMPLE
    pwsh ./scripts/scan-path-traversal.ps1
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://localhost:8000',
    [int]$TimeoutSec = 10
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_scan-common.ps1')

if (-not (Test-LocalBaseUrl -BaseUrl $BaseUrl)) {
    Write-Host 'Skanowanie jest ograniczone do lokalnego API (localhost/loopback).' -ForegroundColor Red
    exit 2
}
if (-not (Test-ApiAlive -BaseUrl $BaseUrl -TimeoutSec $TimeoutSec)) {
    Write-Host "API nie odpowiada pod $BaseUrl (uruchom: docker compose up -d)." -ForegroundColor Red
    exit 2
}

$probePath = '../schemas.py'
$r = Invoke-Api -BaseUrl $BaseUrl -Method Get `
    -Path "/api/files?path=$([uri]::EscapeDataString($probePath))" -TimeoutSec $TimeoutSec
$detected = [bool]($r.Ok -and $r.Data -and $r.Data.content -match 'class FileOut\b')
$proof = if ($detected) {
    "odczytano $probePath spoza katalogu public"
}
else { "odczyt spoza katalogu zablokowany (HTTP $($r.Status))" }

Write-Finding -Name 'Path Traversal' -Endpoint 'GET /api/files' -Detected $detected -Proof $proof
if ($detected) { exit 1 } else { exit 0 }
