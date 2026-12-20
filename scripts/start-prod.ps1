# DYNAMISM — reproducible local production start (Windows 11, loopback only).
# Starts gateway (8100), API (8000), worker and web (3000) in the background.
# Logs and PID files are written under the data directory and .run/.
param(
    [switch]$Build,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    throw "The virtual environment is missing. Run .\scripts\setup.ps1 first."
}
$python = Join-Path $root ".venv\Scripts\python.exe"
if (Test-Path ".env") {
    Write-Host "Note: .env is loaded by the API and worker through the application settings." -ForegroundColor DarkGray
}

$dataDir = $env:DYNAMISM_DATA_DIR
if (-not $dataDir) {
    $localBase = $env:LOCALAPPDATA
    if (-not $localBase) { $localBase = Join-Path $HOME "AppData\Local" }
    $dataDir = Join-Path $localBase "Dynamism"
}
$logsDir = Join-Path $dataDir "logs"
$runDir = Join-Path $root ".run"
New-Item -ItemType Directory -Force -Path $logsDir, $runDir | Out-Null

foreach ($name in @("gateway", "api", "worker", "web")) {
    $pidFile = Join-Path $runDir "$name.pid"
    if (Test-Path $pidFile) {
        $oldPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($oldPid -and (Get-Process -Id ([int]$oldPid) -ErrorAction SilentlyContinue)) {
            throw "DYNAMISM already appears to run ($name PID $oldPid). Run .\scripts\stop-prod.ps1 first."
        }
        Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    }
}

if ($SkipBuild -and $Build) {
    throw "Use either -Build or -SkipBuild, not both."
}
$webBuild = Join-Path $root "apps\web\.next\BUILD_ID"
if (-not $SkipBuild -and ($Build -or -not (Test-Path $webBuild))) {
    Write-Host "Building the production web application ..." -ForegroundColor Cyan
    Push-Location (Join-Path $root "apps\web")
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed." }
    } finally {
        Pop-Location
    }
}

$env:PYTHONPATH = "$(Join-Path $root 'apps\api');$root"
$env:DYNAMISM_REPO_ROOT = $root
if (-not $env:DYNAMISM_REQUIRE_AUTH) { $env:DYNAMISM_REQUIRE_AUTH = "true" }

function Start-DynamismProcess {
    param([string]$Name, [string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory)
    $outLog = Join-Path $logsDir "$Name.out.log"
    $errLog = Join-Path $logsDir "$Name.err.log"
    $process = Start-Process -FilePath $FilePath -ArgumentList $Arguments `
        -WorkingDirectory $WorkingDirectory -WindowStyle Hidden `
        -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
    Set-Content -Path (Join-Path $runDir "$Name.pid") -Value $process.Id -Encoding ascii
    Write-Host ("Started {0,-7} PID {1}" -f $Name, $process.Id) -ForegroundColor DarkGray
}

$webDir = Join-Path $root "apps\web"
$nodeExe = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $nodeExe) { throw "Node.js is not on PATH. Run .\scripts\setup.ps1 first." }
# Use a path relative to apps/web; Start-Process does not quote absolute paths with spaces.
$nextBin = "node_modules\next\dist\bin\next"

Start-DynamismProcess -Name "gateway" -FilePath $python `
    -Arguments @("-m", "services.model_gateway.app") `
    -WorkingDirectory $root
Start-DynamismProcess -Name "api" -FilePath $python `
    -Arguments @("-m", "uvicorn", "dynamism.main:app", "--host", "127.0.0.1", "--port", "8000", "--app-dir", "apps/api") `
    -WorkingDirectory $root

Write-Host "Waiting for API readiness ..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/health/ready" -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ready) {
    Write-Host "API readiness failed. See logs: $logsDir" -ForegroundColor Red
    & (Join-Path $PSScriptRoot "stop-prod.ps1") -Quiet
    exit 1
}

# Start the worker only after migrations finish; starting both together on a fresh
# data directory caused a table-creation race during Phase 12 deployment testing.
Start-DynamismProcess -Name "worker" -FilePath $python `
    -Arguments @("-m", "dynamism.worker", "--poll-interval", "1") `
    -WorkingDirectory $root
Start-DynamismProcess -Name "web" -FilePath $nodeExe `
    -Arguments @($nextBin, "start", "--hostname", "127.0.0.1", "--port", "3000") `
    -WorkingDirectory $webDir

$webReady = $false
for ($i = 0; $i -lt 40; $i++) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:3000" -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) { $webReady = $true; break }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $webReady) {
    Write-Host "Web start check failed. See logs: $logsDir" -ForegroundColor Red
    & (Join-Path $PSScriptRoot "stop-prod.ps1") -Quiet
    exit 1
}

$readyBody = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health/ready" -TimeoutSec 5
Write-Host ""
Write-Host ("Readiness: " + $readyBody.status) -ForegroundColor Green
Write-Host "Web:  http://127.0.0.1:3000"
Write-Host "API:  http://127.0.0.1:8000/api/docs"
Write-Host "Logs: $logsDir"
Write-Host "Stop with .\scripts\stop-prod.ps1"
