# DYNAMISM — full local environment + AI model weights rebuild (Windows 11).
# Runs base setup, media/document packages, PyTorch, PaddleOCR venv, Hugging Face model
# fetch scripts (Whisper, diarization, Moondream 2, BGE reranker), and Ollama model pulls.
param(
    [switch]$CpuOnly,
    [switch]$SkipModels,
    [switch]$SkipOllama
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== [1/5] Base Python, Node, .env and SQLite migrations ==" -ForegroundColor Cyan
& (Join-Path $PSScriptRoot "setup.ps1")

$py = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "== [2/5] Installing media, PDF/DOCX/image rendering and transformers dependencies ==" -ForegroundColor Cyan
& $py -m pip install -r (Join-Path $root "apps\api\requirements-media.txt")
if ($CpuOnly) {
    & $py -m pip install --index-url https://download.pytorch.org/whl/cpu torch
} else {
    & $py -m pip install --index-url https://download.pytorch.org/whl/cu128 torch
}

if (-not (Test-Path ".venv-paddle\Scripts\python.exe")) {
    Write-Host "== [3/5] Setting up isolated .venv-paddle for PaddleOCR ==" -ForegroundColor Cyan
    python -m venv .venv-paddle
}
& (Join-Path $root ".venv-paddle\Scripts\python.exe") -m pip install paddleocr==3.8.0 paddlepaddle==3.3.1 "paddlex[ocr]==3.8.0" tokenizers==0.21.4

if (-not $SkipModels) {
    Write-Host "== [4/5] Downloading local Whisper, diarization, Moondream 2 and BGE reranker weights ==" -ForegroundColor Cyan
    & $py (Join-Path $PSScriptRoot "fetch_asr_model.py")
    & $py (Join-Path $PSScriptRoot "fetch_diarization_models.py")
    & $py (Join-Path $PSScriptRoot "fetch_vision_model.py")
    & $py -m pip install huggingface_hub | Out-Null
    & $py -c "from huggingface_hub import snapshot_download; snapshot_download('BAAI/bge-reranker-v2-m3', local_dir='models/rerank/bge-reranker-v2-m3')"
}

if (-not $SkipOllama) {
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollama) {
        Write-Host "== [5/5] Pulling local Ollama chat and embedding models ==" -ForegroundColor Cyan
        & ollama pull qwen3:4b-instruct-2507-q4_K_M
        & ollama pull nomic-embed-text
    } else {
        Write-Warning "Ollama CLI not found on PATH. Install from https://ollama.com then run: ollama pull qwen3:4b-instruct-2507-q4_K_M && ollama pull nomic-embed-text"
    }
}

Write-Host ""
Write-Host "Full DYNAMISM environment rebuild complete." -ForegroundColor Green
Write-Host "Start all services: .\scripts\start-prod.ps1   (or .\scripts\dev.ps1)"
