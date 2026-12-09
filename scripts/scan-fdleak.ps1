#Requires -Version 5.1
<#
.SYNOPSIS
    Sprawdza wyciek deskryptorow plikow i gniazd w lokalnym API.
.DESCRIPTION
    Wykonuje po dwa ograniczone zadania dla wybranego zasobu i porownuje
    outstanding_count. Wariant podatny pozostawia zasoby otwarte.
    Skrypt dziala tylko z adresem loopback. Wymaga restartu API po wykryciu
    wycieku. Kod wyjscia: 1 = wykryto, 0 = czysto, 2 = blad lub wynik nieznany.
.EXAMPLE
    pwsh ./scripts/scan-fdleak.ps1
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://localhost:8000',
    [int]$TimeoutSec = 10,
    [ValidateRange(1, 3)]
    [int]$Count = 2,
    [ValidateSet('file', 'socket', 'both')]
    [string]$ResourceType = 'both'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_scan-common.ps1')

$target = $null
if (-not [uri]::TryCreate($BaseUrl, [System.UriKind]::Absolute, [ref]$target) -or
    $target.Scheme -notin @('http', 'https') -or $target.UserInfo) {
    Write-Host 'Nieprawidlowy adres API. Uzyj lokalnego adresu HTTP(S), np. http://localhost:8000.' -ForegroundColor Red
    exit 2
}

$address = $null
$isLoopback = $target.DnsSafeHost -ieq 'localhost' -or
    ([System.Net.IPAddress]::TryParse($target.DnsSafeHost, [ref]$address) -and
        [System.Net.IPAddress]::IsLoopback($address))
if (-not $isLoopback) {
    Write-Host 'Skan FDLEAK jest dozwolony wylacznie dla adresu loopback (localhost/127.0.0.1/::1).' -ForegroundColor Red
    exit 2
}
$BaseUrl = $BaseUrl.TrimEnd('/')

if (-not (Test-ApiAlive -BaseUrl $BaseUrl -TimeoutSec $TimeoutSec)) {
    Write-Host "API nie odpowiada pod $BaseUrl (uruchom: docker compose up -d)." -ForegroundColor Red
    exit 2
}

function Get-FdLeakResult {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][string]$ExpectedType
    )
    $response = Invoke-Api -BaseUrl $BaseUrl -Method Get -Path $Path -TimeoutSec $TimeoutSec
    if (-not $response.Ok -or -not $response.Data) {
        Write-Host "Brak poprawnej odpowiedzi z $Path (HTTP $($response.Status)); modul moze byc wylaczony." -ForegroundColor Red
        exit 2
    }

    foreach ($field in @('resource_type', 'opened_count', 'closed_count', 'outstanding_count')) {
        if (-not $response.Data.PSObject.Properties[$field]) {
            Write-Host "Nieoczekiwany format odpowiedzi z $Path (brak pola $field)." -ForegroundColor Red
            exit 2
        }
    }
    foreach ($field in @('opened_count', 'closed_count', 'outstanding_count')) {
        $number = [long]0
        if (-not [long]::TryParse([string]$response.Data.$field, [ref]$number) -or $number -lt 0) {
            Write-Host "Nieprawidlowa wartosc pola $field w odpowiedzi z $Path." -ForegroundColor Red
            exit 2
        }
    }
    if ($response.Data.resource_type -ne $ExpectedType -or
        [long]$response.Data.opened_count -ne $Count -or
        [long]$response.Data.closed_count -notin @(0, $Count)) {
        Write-Host "Nieoczekiwany wynik demonstracji z $Path; nie mozna potwierdzic stanu zasobow." -ForegroundColor Red
        exit 2
    }
    return $response.Data
}

$resources = if ($ResourceType -eq 'both') { @('file', 'socket') } else { @($ResourceType) }
$detected = $false
foreach ($resource in $resources) {
    $endpoint = "/api/fdleak/$resource"
    $first = Get-FdLeakResult -Path "$endpoint`?count=$Count" -ExpectedType $resource
    $second = Get-FdLeakResult -Path "$endpoint`?count=$Count" -ExpectedType $resource
    $delta = [long]$second.outstanding_count - [long]$first.outstanding_count

    $leak = $delta -gt 0 -and
        [long]$first.closed_count -eq 0 -and [long]$second.closed_count -eq 0
    $clean = $delta -eq 0 -and
        [long]$first.closed_count -eq $Count -and
        [long]$second.closed_count -eq $Count -and
        [long]$second.outstanding_count -eq 0
    if (-not $leak -and -not $clean) {
        Write-Host "Wynik dla $resource jest niejednoznaczny (outstanding: $($first.outstanding_count) -> $($second.outstanding_count), zamknieto: $($first.closed_count)/$($second.closed_count))." -ForegroundColor Red
        exit 2
    }

    $proof = "po $Count zasobow na zadanie: outstanding_count $($first.outstanding_count) -> $($second.outstanding_count) (zmiana $delta)"
    Write-Finding -Name "FDLEAK ($resource)" -Endpoint "GET $endpoint" -Detected $leak -Proof $proof
    $detected = $detected -or $leak
}

if ($detected) {
    Write-Host 'Wariant podatny pozostawil otwarte zasoby. Zwolnij je przez: docker compose restart api' -ForegroundColor Yellow
    exit 1
}
exit 0
