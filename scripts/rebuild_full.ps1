# DYNAMISM — full local environment + AI model weights rebuild (Windows 11).
# Thin wrapper around setup.ps1 so dependency and model provisioning live in one place.
param(
    [switch]$CpuOnly,
    [switch]$SkipModels,
    [switch]$SkipOllama,
    [string]$ModelsDir = ""
)

$ErrorActionPreference = "Stop"
$setupArgs = @("-WithMedia", "-WithOcr")
if ($CpuOnly) { $setupArgs += "-CpuOnly" }
if (-not $SkipModels) { $setupArgs += "-WithModels" }
if ($SkipOllama) { $setupArgs += "-SkipOllama" }
if ($ModelsDir) { $setupArgs += @("-ModelsDir", $ModelsDir) }

& (Join-Path $PSScriptRoot "setup.ps1") @setupArgs
exit $LASTEXITCODE
