# Didi Saathi: one command to set up (first time) and run on Windows.
#   powershell -ExecutionPolicy Bypass -File .\start.ps1
# Then open http://localhost:8000
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env (fill in your keys later)" }

if (-not (Test-Path backend\.venv)) {
  Write-Host "Setting up Python environment (first time only)..."
  python -m venv backend\.venv
  & backend\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
}
Push-Location backend
& .\.venv\Scripts\python.exe -m pip install -q -e ".[dev]"
Pop-Location

Push-Location web
if (-not (Test-Path node_modules)) { Write-Host "Installing dashboard packages (first time only)..."; npm install --no-audit --no-fund }
npx vite build
Pop-Location

Write-Host ""
Write-Host "Didi Saathi is starting:  http://localhost:8000   (API docs: http://localhost:8000/docs)" -ForegroundColor Magenta
Push-Location backend
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
Pop-Location
