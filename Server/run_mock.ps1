# Heroes of Egypt - start the NPC dialogue server in MOCK mode.
# No Claude call and no API key needed: replies are built locally from the persona/knowledge text,
# so you can test Unity <-> server end to end for free.
#
#     .\run_mock.ps1                      # http://localhost:8787
#     .\run_mock.ps1 -Port 9000
#     .\run_mock.ps1 --debug-text         # any extra option is passed to server.py
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\run_mock.ps1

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

$env:PYTHONIOENCODING = "utf-8"
& $py server.py --mock --host $BindHost --port $Port @Rest
exit $LASTEXITCODE
