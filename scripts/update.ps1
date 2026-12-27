# DYNAMISM — safe incremental developer update (Windows 11).
# Synchronizes Git fast-forward ONLY on a clean tree, installs only changed dependency
# groups, detects changed model manifests, applies DB migrations safely, and validates
# runtime readiness. Never discards uncommitted changes, resets history, or force-pushes.
#
# Examples:
#   .\scripts\update.ps1                  # Fetch + ff-only pull + incremental updates
#   .\scripts\update.ps1 -CheckOnly       # Read-only report (no pull, no installs, no migrations)
#   .\scripts\update.ps1 -SkipPull        # Apply dep/model/DB checks on current working tree
#   .\scripts\update.ps1 -WithModels -Offline
param(
    [switch]$CheckOnly,
    [switch]$SkipPull,
    [switch]$WithMedia,
    [switch]$WithOcr,
    [switch]$WithModels,
    [switch]$CpuOnly,
    [switch]$SkipOllama,
    [switch]$Offline,
    [string]$ModelsDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($ModelsDir) { $env:DYNAMISM_MODELS_DIR = $ModelsDir }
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

Write-Host "== [1/5] Git branch and working-tree safety check ==" -ForegroundColor Cyan
$branch = (& git rev-parse --abbrev-ref HEAD).Trim()
$upstream = (& git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null)
if ($LASTEXITCODE -ne 0) { $upstream = "" } else { $upstream = $upstream.Trim() }
$dirty = @(& git status --porcelain)
Write-Host ("Branch: $branch | Upstream: " + $(if ($upstream) { $upstream } else { "(none)" }))
if ($dirty.Count -gt 0) {
    Write-Warning "Working tree has $($dirty.Count) uncommitted change(s). No Git pull/reset/stash will be performed."
}

if (-not $SkipPull -and -not $CheckOnly -and -not $Offline) {
    if ($dirty.Count -gt 0) {
        Write-Host "[SAFE-STOP] Skipping Git pull to protect uncommitted work. Commit/stash manually when ready." -ForegroundColor Yellow
    } elseif (-not $upstream) {
        Write-Host "[SKIP] Branch '$branch' has no upstream tracking branch configured." -ForegroundColor DarkGray
    } else {
        Write-Host "Fetching $upstream ..." -ForegroundColor Cyan
        & git fetch --prune
        if ($LASTEXITCODE -ne 0) { throw "git fetch failed." }
        $counts = (& git rev-list --left-right --count "HEAD...$upstream").Trim() -split '\s+'
        $ahead = [int]$counts[0]; $behind = [int]$counts[1]
        if ($ahead -gt 0 -and $behind -gt 0) {
            throw "Branch '$branch' has diverged from '$upstream' (ahead $ahead, behind $behind). Rebase or merge manually."
        } elseif ($behind -gt 0) {
            Write-Host "Fast-forwarding $behind commit(s) from $upstream ..." -ForegroundColor Cyan
            & git merge --ff-only $upstream
            if ($LASTEXITCODE -ne 0) { throw "Fast-forward merge failed. Resolve manually." }
        } else {
            Write-Host "Repository is already up to date (ahead $ahead)." -ForegroundColor Green
        }
    }
} elseif ($CheckOnly) {
    Write-Host "[CHECK] Skipping Git pull." -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "== [2/5] Checking dependency & manifest changes ==" -ForegroundColor Cyan
$stampFile = Join-Path $root ".run\deps.stamp"
$stamps = @{}
if (Test-Path -LiteralPath $stampFile) {
    try {
        $parsed = Get-Content -LiteralPath $stampFile -Raw | ConvertFrom-Json
        foreach ($p in $parsed.PSObject.Properties) { $stamps[$p.Name] = [string]$p.Value }
    } catch { $stamps = @{} }
}

$mediaMode = if ($CpuOnly) { "cpu" } else { "cu128" }
$groups = [ordered]@{
    core            = Get-GroupHash @("apps\api\requirements.txt", "apps\api\requirements-dev.txt", "apps\api\constraints-py312.txt")
    media           = (Get-GroupHash @("apps\api\requirements-media.txt", "apps\api\constraints-py312.txt")) + ":$mediaMode"
    ocr             = Get-GroupHash @("apps\api\requirements-ocr.txt", "apps\api\constraints-paddle-py312.txt")
    web             = Get-GroupHash @("apps\web\package.json", "apps\web\package-lock.json")
    models_manifest = Get-GroupHash @("models\artifacts.yaml")
}

$changed = @()
foreach ($k in $groups.Keys) {
    $state = if (-not $stamps.ContainsKey($k)) { "UNSTAMPED" } elseif ($stamps[$k] -ne $groups[$k]) { "CHANGED" } else { "UNCHANGED" }
    if ($state -ne "UNCHANGED") { $changed += $k }
    Write-Host ("  {0,-16} {1}" -f $k, $state) -ForegroundColor $(if ($state -eq "UNCHANGED") { "Green" } else { "Yellow" })
}

$needInstall = ($changed | Where-Object { $_ -in @("core", "web") }).Count -gt 0 -or
    ($WithMedia -and "media" -in $changed) -or
    ($WithOcr -and "ocr" -in $changed) -or
    ($WithModels -and "models_manifest" -in $changed)

if ($CheckOnly) {
    Write-Host ""
    Write-Host "== [3/5] Check-only mode: skipping installs and migrations ==" -ForegroundColor DarkGray
} elseif ($needInstall) {
    Write-Host ""
    Write-Host "== [3/5] Applying incremental setup for changed groups ==" -ForegroundColor Cyan
    $setupArgs = @()
    if ($WithMedia) { $setupArgs += "-WithMedia" }
    if ($WithOcr) { $setupArgs += "-WithOcr" }
    if ($WithModels) { $setupArgs += "-WithModels" }
    if ($CpuOnly) { $setupArgs += "-CpuOnly" }
    if ($SkipOllama) { $setupArgs += "-SkipOllama" }
    if ($Offline) { $setupArgs += "-Offline" }
    if ($ModelsDir) { $setupArgs += @("-ModelsDir", $ModelsDir) }
    & (Join-Path $PSScriptRoot "setup.ps1") @setupArgs
} else {
    Write-Host ""
    Write-Host "== [3/5] No dependency manifests changed — skipping pip/npm ==" -ForegroundColor Green
    if (-not $CheckOnly) {
        Write-Host "== [4/5] Applying safe database migrations ==" -ForegroundColor Cyan
        & (Join-Path $PSScriptRoot "migrate.ps1")
    }
}

Write-Host ""
Write-Host "== [5/5] Validating runtime & model readiness ==" -ForegroundColor Cyan
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Warning "Main .venv is missing. Run .\scripts\setup.ps1 first."
    exit 1
}
$artArgs = @("scripts\artifacts.py", "verify", "--quick")
if ($SkipOllama) { $artArgs += "--skip-ollama" }
if ($ModelsDir) { $artArgs += @("--models-dir", $ModelsDir) }
& $py @artArgs
$artExit = $LASTEXITCODE

Write-Host ""
if ($artExit -eq 0) {
    Write-Host "Update check complete: READY to launch (.\scripts\start-prod.ps1)." -ForegroundColor Green
} else {
    Write-Warning "Update check finished with missing/outdated model artifacts above. Core app still runs; fetch optional models when online via scripts/artifacts.py fetch."
}
exit 0
