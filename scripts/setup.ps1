# DYNAMISM — idempotent Windows 11 developer setup. Safe to re-run.
# Creates Python venvs, installs only changed dependencies, prepares .env safely,
# optionally provisions/imports AI models, and applies SQLite migrations.
#
# Examples:
#   .\scripts\setup.ps1                                 # Base API + Web + DB (fast)
#   .\scripts\setup.ps1 -WithMedia -WithOcr -WithModels # Full local AI stack
#   .\scripts\setup.ps1 -ModelsDir D:\DynamismModels    # Shared cache across branches
#   .\scripts\setup.ps1 -Offline -OfflineBundle ..\dynamism-offline-v1
param(
    [switch]$WithMedia,
    [switch]$WithOcr,
    [switch]$WithModels,
    [switch]$CpuOnly,
    [switch]$SkipOllama,
    [switch]$Offline,
    [string]$OfflineBundle = "",
    [string]$ModelsDir = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($ModelsDir) {
    $resolved = Resolve-Path -LiteralPath $ModelsDir -ErrorAction SilentlyContinue
    $env:DYNAMISM_MODELS_DIR = if ($resolved) { $resolved.Path } else { $ModelsDir }
}
if ($Offline) { $env:DYNAMISM_OFFLINE_MODE = "true" }

function Get-GroupHash([string[]]$RelativePaths) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $sb = New-Object System.Text.StringBuilder
        foreach ($rel in $RelativePaths) {
            $full = Join-Path $root $rel
            if (Test-Path -LiteralPath $full -PathType Leaf) {
                $h = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLower()
                [void]$sb.AppendLine("$rel=$h")
            } else {
                [void]$sb.AppendLine("$rel=MISSING")
            }
        }
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($sb.ToString())
        return ([System.BitConverter]::ToString($sha.ComputeHash($bytes))).Replace("-", "").ToLower()
    } finally {
        $sha.Dispose()
    }
}

$runDir = Join-Path $root ".run"
$stampFile = Join-Path $runDir "deps.stamp"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
$stamps = @{}
if ((Test-Path -LiteralPath $stampFile) -and (-not $Force)) {
    try {
        $parsed = Get-Content -LiteralPath $stampFile -Raw | ConvertFrom-Json
        foreach ($p in $parsed.PSObject.Properties) { $stamps[$p.Name] = [string]$p.Value }
    } catch { $stamps = @{} }
}

function Save-Stamps {
    $stamps | ConvertTo-Json | Set-Content -LiteralPath $stampFile -Encoding UTF8
}

Write-Host "== Checking prerequisites ==" -ForegroundColor Cyan
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { throw "Python 3.12 is required. Install from https://www.python.org/downloads/windows/" }
$pyVer = (& python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')").Trim()
if (-not $pyVer.StartsWith("3.12.")) {
    throw "Python 3.12.x is required (found $pyVer). See pyproject.toml requires-python = '>=3.12,<3.13'."
}
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) { throw "Node.js 20+ is required. Install from https://nodejs.org/" }
$nodeMajor = [int]((& node -p "process.versions.node.split('.')[0]").Trim())
if ($nodeMajor -lt 20) { throw "Node.js 20+ is required (found v$nodeMajor)." }
Write-Host "Python: $pyVer | Node: v$((& node -p 'process.versions.node').Trim())"
if ($env:DYNAMISM_MODELS_DIR) { Write-Host "Shared models dir: $env:DYNAMISM_MODELS_DIR" -ForegroundColor DarkGray }

$freeGb = [math]::Round(((Get-PSDrive ($root.Substring(0,1))).Free / 1GB), 1)
if ($WithModels -and $freeGb -lt 15) {
    Write-Warning "Only $freeGb GB free on drive $($root.Substring(0,1)):. Full model set needs ~9 GB plus Ollama models."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "== Creating main virtual environment (.venv) ==" -ForegroundColor Cyan
    & python -m venv .venv
}
$py = Join-Path $root ".venv\Scripts\python.exe"

# 1. Core Python dependencies
$coreHash = Get-GroupHash @("apps\api\requirements.txt", "apps\api\requirements-dev.txt", "apps\api\constraints-py312.txt")
if ($stamps["core"] -ne $coreHash) {
    if ($Offline) {
        Write-Warning "Offline mode: skipping online pip install for core dependencies (using existing .venv)."
    } else {
        Write-Host "== Installing core & dev Python dependencies ==" -ForegroundColor Cyan
        & $py -m pip install -r apps\api\requirements-dev.txt -c apps\api\constraints-py312.txt
        if ($LASTEXITCODE -ne 0) { throw "Core Python dependency install failed." }
        $stamps["core"] = $coreHash
        Save-Stamps
    }
} else {
    Write-Host "[SKIP] Core Python dependencies unchanged." -ForegroundColor DarkGray
}

# 2. Optional Media / Torch / Transformers dependencies
if ($WithMedia) {
    $mediaMode = if ($CpuOnly) { "cpu" } else { "cu128" }
    $mediaHash = (Get-GroupHash @("apps\api\requirements-media.txt", "apps\api\constraints-py312.txt")) + ":$mediaMode"
    if ($stamps["media"] -ne $mediaHash) {
        if ($Offline) {
            Write-Warning "Offline mode: skipping online pip install for media dependencies."
        } else {
            Write-Host "== Installing media, PDF/DOCX/audio/video & transformers dependencies ($mediaMode) ==" -ForegroundColor Cyan
            $torchIdx = if ($CpuOnly) { "https://download.pytorch.org/whl/cpu" } else { "https://download.pytorch.org/whl/cu128" }
            & $py -m pip install --index-url $torchIdx torch==2.11.0
            if ($LASTEXITCODE -ne 0) { throw "PyTorch ($mediaMode) install failed." }
            & $py -m pip install -r apps\api\requirements-media.txt -c apps\api\constraints-py312.txt
            if ($LASTEXITCODE -ne 0) { throw "Media Python dependency install failed." }
            $stamps["media"] = $mediaHash
            Save-Stamps
        }
    } else {
        Write-Host "[SKIP] Media Python dependencies unchanged." -ForegroundColor DarkGray
    }
}

# 3. Optional isolated PaddleOCR environment
if ($WithOcr) {
    $ocrHash = Get-GroupHash @("apps\api\requirements-ocr.txt", "apps\api\constraints-paddle-py312.txt")
    if (-not (Test-Path ".venv-paddle\Scripts\python.exe")) {
        Write-Host "== Creating isolated PaddleOCR venv (.venv-paddle) ==" -ForegroundColor Cyan
        & python -m venv .venv-paddle
    }
    if ($stamps["ocr"] -ne $ocrHash) {
        if ($Offline) {
            Write-Warning "Offline mode: skipping online pip install for PaddleOCR."
        } else {
            Write-Host "== Installing isolated PaddleOCR dependencies ==" -ForegroundColor Cyan
            & .\.venv-paddle\Scripts\python.exe -m pip install -r apps\api\requirements-ocr.txt -c apps\api\constraints-paddle-py312.txt
            if ($LASTEXITCODE -ne 0) { throw "PaddleOCR dependency install failed." }
            $stamps["ocr"] = $ocrHash
            Save-Stamps
        }
    } else {
        Write-Host "[SKIP] PaddleOCR dependencies unchanged." -ForegroundColor DarkGray
    }
}

# 4. Frontend dependencies (reproducible npm ci when lockfile exists)
$webHash = Get-GroupHash @("apps\web\package.json", "apps\web\package-lock.json")
if ($stamps["web"] -ne $webHash -or (-not (Test-Path "apps\web\node_modules"))) {
    if ($Offline -and (Test-Path "apps\web\node_modules")) {
        Write-Host "[SKIP] Offline mode: reusing existing apps\web\node_modules." -ForegroundColor DarkGray
    } else {
        Write-Host "== Installing frontend dependencies ==" -ForegroundColor Cyan
        Push-Location apps\web
        try {
            if (Test-Path "package-lock.json") {
                if ($Offline) { npm ci --offline --no-audit --no-fund } else { npm ci --no-audit --no-fund }
            } else {
                npm install --no-audit --no-fund
            }
            if ($LASTEXITCODE -ne 0) { throw "Frontend dependency install failed." }
        } finally {
            Pop-Location
        }
        $stamps["web"] = $webHash
        Save-Stamps
    }
} else {
    Write-Host "[SKIP] Frontend dependencies unchanged." -ForegroundColor DarkGray
}

# 5. Local environment file (never overwrite existing .env)
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (edit locally; never commit)." -ForegroundColor Yellow
} else {
    Write-Host "[SKIP] Existing .env preserved." -ForegroundColor DarkGray
}

# 6. Model provisioning / offline import
if ($OfflineBundle) {
    Write-Host "== Importing AI models from offline bundle ==" -ForegroundColor Cyan
    $importArgs = @("scripts\artifacts.py", "import-bundle", "--from", $OfflineBundle)
    if ($ModelsDir) { $importArgs += @("--models-dir", $ModelsDir) }
    & $py @importArgs
    if ($LASTEXITCODE -ne 0) { throw "Offline bundle import failed." }
} elseif ($WithModels) {
    Write-Host "== Provisioning missing AI models via scripts/artifacts.py ==" -ForegroundColor Cyan
    $fetchArgs = @("scripts\artifacts.py", "fetch")
    if ($SkipOllama) { $fetchArgs += "--skip-ollama" }
    if ($Offline) { $fetchArgs += "--offline" }
    if ($ModelsDir) { $fetchArgs += @("--models-dir", $ModelsDir) }
    & $py @fetchArgs
    if ($LASTEXITCODE -ne 0) { Write-Warning "Some optional artifacts need follow-up (see messages above)." }
    $stamps["models_manifest"] = Get-GroupHash @("models\artifacts.yaml")
    Save-Stamps
}

# 7. Safe SQLite schema migration (preserves existing data)
Write-Host "== Applying database migrations ==" -ForegroundColor Cyan
& (Join-Path $PSScriptRoot "migrate.ps1")
if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Check models: .\.venv\Scripts\python.exe scripts\artifacts.py status"
Write-Host "Launch stack: .\scripts\start-prod.ps1   (or .\scripts\dev.ps1 for dev without gateway)"
Write-Host "Web: http://127.0.0.1:3000 | API docs: http://127.0.0.1:8000/api/docs"
