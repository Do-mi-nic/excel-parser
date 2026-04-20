$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Python in .venv not found. Create the virtual environment and install dependencies first."
}

& $python -m uvicorn app.main:app --reload
