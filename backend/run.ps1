# Start the FastAPI backend (must run from backend/ so `app` is on PYTHONPATH).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual env not found. Run: python -m venv .venv; .\.venv\Scripts\activate; pip install -r requirements.txt"
}

& $venvPython -m uvicorn app.main:app --reload --port 8000
