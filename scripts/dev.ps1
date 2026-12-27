# DYNAMISM — development stack with hot reload & persistent Model Gateway (Windows 11).
#
# - Model Gateway (:8100): kept in its own process so API/frontend reloads NEVER drop loaded AI models.
#   If :8100 is already listening, it is reused untouched. Pass -NoGateway to skip starting it.
# - API (:8000): uvicorn --reload --reload-dir apps/api (built-in StatReload). Pass -NoReload to disable.
# - Worker: separate process (restart only when worker/pipeline/catalog code changes).
# - Web (:3000): Next.js dev server with Fast Refresh / HMR.
param(
    [switch]$NoGateway,
    [switch]$NoReload
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    throw "The virtual environment is missing. Run .\scripts\setup.ps1 first."
}
$py = Join-Path $root ".venv\Scripts\python.exe"
$env:PYTHONPATH = "$(Join-Path $root 'apps\api');$root"
$env:DYNAMISM_REPO_ROOT = $root

function Test-TcpPort([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne(300)) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

if (-not $NoGateway) {
    if (Test-TcpPort 8100) {
        Write-Host "Model Gateway already running on http://127.0.0.1:8100 (kept alive across reloads)." -ForegroundColor Green
    } else {
        Write-Host "Starting persistent Model Gateway on http://127.0.0.1:8100 ..." -ForegroundColor Cyan
        Start-Process -FilePath $py -ArgumentList "-m", "services.model_gateway.app" `
            -WorkingDirectory $root -WindowStyle Normal
        Start-Sleep -Seconds 2
    }
}

$uvicornArgs = @("-m", "uvicorn", "dynamism.main:app", "--host", "127.0.0.1", "--port", "8000", "--app-dir", "apps/api")
if (-not $NoReload) {
    $uvicornArgs += @("--reload", "--reload-dir", "apps/api")
    Write-Host "Starting API on http://127.0.0.1:8000 (auto-reload ON) ..." -ForegroundColor Cyan
} else {
    Write-Host "Starting API on http://127.0.0.1:8000 (auto-reload OFF) ..." -ForegroundColor Cyan
}
Start-Process -FilePath $py -ArgumentList $uvicornArgs -WorkingDirectory $root -WindowStyle Normal

Start-Sleep -Seconds 2

Write-Host "Starting background worker (separate from API reloader) ..." -ForegroundColor Cyan
Start-Process -FilePath $py -ArgumentList "-m", "dynamism.worker" `
    -WorkingDirectory $root -WindowStyle Normal

Write-Host "Starting web app on http://127.0.0.1:3000 (Next.js HMR / Fast Refresh) ..." -ForegroundColor Cyan
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" `
    -WorkingDirectory (Join-Path $root "apps\web") -WindowStyle Normal

Write-Host ""
Write-Host "Waiting for the API health endpoint ..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -TimeoutSec 2
        Write-Host ("API: " + $health.status) -ForegroundColor Green
        $ready = $true
        break
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ready) {
    Write-Warning "The API did not answer. Check the API window for errors."
}

Write-Host ""
Write-Host "Web:     http://127.0.0.1:3000  (HMR)"
Write-Host "API:     http://127.0.0.1:8000/api/docs  (--reload)"
Write-Host "Gateway: http://127.0.0.1:8100/health  (persistent; restart only for gateway/registry changes)"
Write-Host "GitSync: .\scripts\update.ps1 -Status   (or -Start -AutoIntegrate)"
Write-Host "Stop a process by closing its window."
