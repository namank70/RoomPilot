$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python virtual environment setup failed.' }
}
& $pythonPath -c "import fastapi,uvicorn,httpx,PIL,uagents"
if ($LASTEXITCODE -ne 0) {
    & $pythonPath -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
& $pythonPath scripts\configure.py
if ($LASTEXITCODE -ne 0) { throw 'Configuration setup failed.' }
Write-Host 'RoomPilot: http://127.0.0.1:8765' -ForegroundColor Green
Write-Host 'Add API keys to .env, set ENABLE_PAID_CALLS=true, then restart this process.'
& $pythonPath -m uvicorn app:app --host 127.0.0.1 --port 8765
