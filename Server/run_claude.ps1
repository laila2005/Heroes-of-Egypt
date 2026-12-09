# Heroes of Egypt - OPTIONAL: run the NPC dialogue server with the Claude API (paid; needs a key).
# The default is the free local model: .un_server.ps1
#
# First, in the same PowerShell window, set your key for this session only:
#     $env:ANTHROPIC_API_KEY = "sk-ant-..."
# Then:
#     .\run_server.ps1                       # http://localhost:8787
#     .\run_server.ps1 -Port 9000
#     .\run_server.ps1 -BindHost 0.0.0.0     # let a 2nd PC on your LAN connect (trusted networks only)
#     .\run_server.ps1 --debug-text          # any extra option is passed to server.py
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
    Write-Host "Creating the Python virtual environment (.venv) and installing the Anthropic SDK..."
    python -m venv .venv
    & $py -m pip install --quiet -r requirements.txt
}

if (-not $env:ANTHROPIC_API_KEY) {
    Write-Host ""
    Write-Host "ANTHROPIC_API_KEY is not set in this PowerShell window." -ForegroundColor Yellow
    Write-Host '  Set it for this session:  $env:ANTHROPIC_API_KEY = "sk-ant-..."'
    Write-Host "  Or test without Claude:   .\run_mock.ps1"
    exit 1
}

$env:PYTHONIOENCODING = "utf-8"
& $py server.py --backend claude --host $BindHost --port $Port @Rest
exit $LASTEXITCODE
