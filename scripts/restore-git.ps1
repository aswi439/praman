# Restore the .git directory after downloading a source ZIP from GitHub.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (Test-Path ".git") {
    Write-Host ".git directory already exists in $root" -ForegroundColor Green
    exit 0
}

$bundle = Join-Path $root "git-history\praman.bundle"
if (-not (Test-Path $bundle)) {
    throw "Missing $bundle. Clone directly via 'git clone https://github.com/aswi439/praman.git' instead."
}

$tmp = Join-Path $root ".tmp-git-restore"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
git clone $bundle $tmp
Move-Item (Join-Path $tmp ".git") (Join-Path $root ".git")
Remove-Item $tmp -Recurse -Force
git remote set-url origin https://github.com/aswi439/praman.git
git reset --mixed HEAD | Out-Null
Write-Host "Restored .git directory cleanly from git-history/praman.bundle." -ForegroundColor Green
