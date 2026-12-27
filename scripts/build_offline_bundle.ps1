# DYNAMISM — build a versioned offline distribution package OUTSIDE the Git repository.
# Bundles `git archive` source code (no .git, no .env, no user DB/blobs), authorized local
# model artifacts + SHA-256 bundle-manifest.json, and optional Python wheelhouse.
#
# Examples:
#   .\scripts\build_offline_bundle.ps1 -OutDir ..\dynamism-offline-v1 -DryRun
#   .\scripts\build_offline_bundle.ps1 -OutDir ..\dynamism-offline-v1 -WithWheelhouse
param(
    [Parameter(Mandatory = $true)]
    [string]$OutDir,
    [string]$ModelsDir = "",
    [string]$Ref = "HEAD",
    [switch]$WithWheelhouse,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = (Get-Command python -ErrorAction Stop).Source }

$resolvedRoot = (Resolve-Path -LiteralPath $root).Path
$targetFull = [System.IO.Path]::GetFullPath($OutDir)
if ($targetFull.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to write offline bundle inside the Git repository ($targetFull). Choose a path outside $resolvedRoot."
}

$rev = (& git rev-parse --short $Ref).Trim()
Write-Host "== Building offline distribution package for $Ref ($rev) -> $targetFull ==" -ForegroundColor Cyan

if (-not $DryRun) {
    New-Item -ItemType Directory -Force -Path $targetFull | Out-Null
    $srcZip = Join-Path $targetFull "dynamism-source-$rev.zip"
    Write-Host "[1/3] Archiving clean Git source tree (no .git, no secrets, no user data) ..." -ForegroundColor Cyan
    & git archive --format=zip --output="$srcZip" $Ref
    if ($LASTEXITCODE -ne 0) { throw "git archive failed." }
    Write-Host ("  Source archive: " + $srcZip + " (" + [math]::Round((Get-Item $srcZip).Length / 1MB, 2) + " MB)") -ForegroundColor Green
} else {
    Write-Host "[PLAN] Would write dynamism-source-$rev.zip via git archive $Ref" -ForegroundColor DarkGray
}

Write-Host "[2/3] Exporting authorized local model artifacts ..." -ForegroundColor Cyan
$artArgs = @("scripts\artifacts.py", "export-bundle", "--out", $targetFull)
if ($ModelsDir) { $artArgs += @("--models-dir", $ModelsDir) }
if ($DryRun) { $artArgs += "--dry-run" }
& $py @artArgs
if ($LASTEXITCODE -ne 0) { throw "Artifact export failed." }

if ($WithWheelhouse) {
    $wheelDir = Join-Path $targetFull "wheelhouse"
    if ($DryRun) {
        Write-Host "[PLAN] Would download core/dev/media Python wheels into $wheelDir" -ForegroundColor DarkGray
    } else {
        Write-Host "[3/3] Downloading Python wheelhouse (core + dev) ..." -ForegroundColor Cyan
        New-Item -ItemType Directory -Force -Path $wheelDir | Out-Null
        & $py -m pip download -r apps\api\requirements-dev.txt -c apps\api\constraints-py312.txt -d $wheelDir
        if ($LASTEXITCODE -ne 0) { throw "Wheelhouse download failed." }
    }
} else {
    Write-Host "[3/3] Skipping wheelhouse (pass -WithWheelhouse to bundle Python wheels)." -ForegroundColor DarkGray
}

if (-not $DryRun) {
    $readmeText = @"
# DYNAMISM Offline Distribution Bundle ($rev)

1. Extract ``dynamism-source-$rev.zip`` to a clean folder.
2. Copy/import models on the offline host:
   ``python scripts/artifacts.py import-bundle --from <this-bundle-dir>``
3. Run offline setup (with pre-populated venv / wheelhouse and node_modules cache):
   ``.\scripts\setup.ps1 -Offline -OfflineBundle <this-bundle-dir>``
4. Ollama models are stored outside the repo; see ``bundle-manifest.json`` -> ``ollama_models``
   for the exact tags and digests to transfer via Ollama's model store on air-gapped machines.
5. Verify CC-BY-4.0 attribution notices inside ``models/tts/indic-tiny-hi/LICENSE.md`` and
   ``models/tts/indic-tiny-ta/LICENSE.md`` before redistribution.
"@
    Set-Content -LiteralPath (Join-Path $targetFull "OFFLINE_INSTALL.md") -Value $readmeText -Encoding UTF8
    Write-Host ""
    Write-Host "Offline bundle complete: $targetFull" -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "Dry run complete (no files written)." -ForegroundColor Green
}
