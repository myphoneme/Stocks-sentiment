# Start the Morning Board at http://localhost:8000
# First run creates the virtualenv and installs dependencies.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\pip install -r requirements.txt
}
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
