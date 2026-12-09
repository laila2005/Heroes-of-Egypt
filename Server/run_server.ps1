# Heroes of Egypt - start the NPC dialogue server with a FREE, open-source model on this PC (default).
#
# One-time setup:
#   1. Install Ollama (ollama.com) - it is free and open source; it starts in the tray.
#   2. Download an open model (about 1.9 GB):   ollama pull qwen2.5:3b
#      (qwen2.5:7b is better if your GPU has 8 GB or more; llama3.2:3b also works)
# Then:
#     .\run_server.ps1                                   # http://localhost:8787, model qwen2.5:3b
#     .\run_server.ps1 --local-model qwen2.5:7b
#     .\run_server.ps1 --local-url http://127.0.0.1:1234  # LM Studio instead of Ollama
#     .\run_mock.ps1                                     # no model at all (canned replies)
#     .\run_claude.ps1                                   # optional: Claude API (paid, needs a key)
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\run_server.ps1

[CmdletBinding(PositionalBinding = $false)]
param(
    [int]$Port = 8787,
    [string]$BindHost = "127.0.0.1",
    [Parameter(ValueFromRemainingArguments = $true)] [string[]]$Rest = @()
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Creating the Python virtual environment (.venv)..."
    python -m venv .venv
    & $py -m pip install --quiet -r requirements.txt
}

# make sure the Ollama server is up (the tray app usually runs it already)
try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:11434/api/tags | Out-Null }
catch {
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollama) { Write-Host "Starting Ollama..."; Start-Process -WindowStyle Hidden $ollama.Source "serve"; Start-Sleep -Seconds 3 }
    else { Write-Host "Ollama is not installed (ollama.com). The game will use the NPCs' offline lines until it is." -ForegroundColor Yellow }
}

$env:PYTHONIOENCODING = "utf-8"
& $py server.py --backend local --host $BindHost --port $Port @Rest
exit $LASTEXITCODE
