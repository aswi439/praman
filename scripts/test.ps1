# DYNAMISM — run every automated check. Exits non-zero on the first failure.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONPATH = "apps\api"

function Step($name, $block) {
    Write-Host ""
    Write-Host "== $name ==" -ForegroundColor Cyan
    & $block
    if ($LASTEXITCODE -ne 0) {
        Write-Host "$name FAILED (exit $LASTEXITCODE)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
    Write-Host "$name OK" -ForegroundColor Green
}

Step "Python lint" { & .\.venv\Scripts\ruff.exe check apps services tests benchmarks scripts }
Step "Python tests" { & .\.venv\Scripts\python.exe -m pytest --cov=dynamism --cov-report=term-missing --cov-fail-under=60 -q }
Step "Frontend typecheck" { Push-Location apps\web; npm run typecheck; $code = $LASTEXITCODE; Pop-Location; exit $code }
Step "Frontend tests" { Push-Location apps\web; npm test; $code = $LASTEXITCODE; Pop-Location; exit $code }
Step "Frontend build" { Push-Location apps\web; npm run build; $code = $LASTEXITCODE; Pop-Location; exit $code }

Write-Host ""
Write-Host "All checks passed." -ForegroundColor Green
