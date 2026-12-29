# Builds the whole environment. -Reset also deletes the Keycloak database first.
# Kept in ASCII: Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
param([switch]$Reset, [int]$TimeoutSeconds = 240)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Assert-LastExit($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed (exit code $LASTEXITCODE)" }
}

if ($Reset) {
    docker compose down -v
    Assert-LastExit 'docker compose down'
}
docker compose up -d --wait
Assert-LastExit 'docker compose up'

if (-not (Test-Path .venv\Scripts\python.exe)) {
    python -m venv .venv
    Assert-LastExit 'python -m venv'
}
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt
Assert-LastExit 'pip install'
.venv\Scripts\python.exe -m playwright install chromium
Assert-LastExit 'playwright install'

# An open port does not mean Keycloak is ready, so wait for status UP.
Write-Host 'Waiting for Keycloak...'
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$status = ''
while ($status -ne 'UP') {
    if ((Get-Date) -gt $deadline) {
        throw "Keycloak not ready after $TimeoutSeconds s. See: docker compose logs keycloak"
    }
    try {
        $status = (Invoke-RestMethod http://127.0.0.1:9180/health/ready -TimeoutSec 5).status
    } catch { $status = '' }
    if ($status -ne 'UP') { Start-Sleep -Seconds 2 }
}
Write-Host 'Keycloak is ready: http://localhost:8180'
