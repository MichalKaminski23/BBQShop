#Requires -Version 5.1
<#
.SYNOPSIS
    Wykrywa Command Injection przez lokalny, nieszkodliwy znacznik echo.
.DESCRIPTION
    Wysyla do GET /api/cmdi/ping host z separatorem polecenia i sprawdza,
    czy odpowiedz zawiera znacznik. Skanuje tylko lokalny API.
    Kod wyjscia: 1 = wykryto, 0 = czysto, 2 = blad skanowania/API.
.EXAMPLE
    pwsh ./scripts/scan-cmdi.ps1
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

$marker = 'BBQSHOP_CMDI_CANARY'
$probeHost = "127.0.0.1 & echo $marker"
$r = Invoke-Api -BaseUrl $BaseUrl -Method Get `
    -Path "/api/cmdi/ping?host=$([uri]::EscapeDataString($probeHost))" -TimeoutSec $TimeoutSec
$detected = [bool]($r.Ok -and $r.Data -and $r.Data.output -match [regex]::Escape($marker))
$proof = if ($detected) {
    'znacznik testowy pojawil sie w odpowiedzi polecenia ping'
}
else { "wstrzykniecie polecenia odrzucone (HTTP $($r.Status))" }

Write-Finding -Name 'Command Injection' -Endpoint 'GET /api/cmdi/ping' -Detected $detected -Proof $proof
if ($detected) { exit 1 } else { exit 0 }
