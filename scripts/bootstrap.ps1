$ErrorActionPreference = "Stop"

$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$venvPip = Join-Path $projectRoot ".venv\Scripts\pip.exe"
$envFile = Join-Path $projectRoot ".env"
$envExampleFile = Join-Path $projectRoot ".env.example"

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating virtual environment..."
    python -m venv (Join-Path $projectRoot ".venv")
}

Write-Host "Upgrading pip..."
& $venvPython -m pip install --upgrade pip

Write-Host "Installing dependencies..."
& $venvPip install -r (Join-Path $projectRoot "requirements.txt")

if (-not (Test-Path $envFile) -and (Test-Path $envExampleFile)) {
    Copy-Item $envExampleFile $envFile
    Write-Host "Created .env from .env.example"
}

Write-Host ""
Write-Host "Bootstrap complete."
Write-Host "Next steps:"
Write-Host "1. Open .env and set a real SECRET_KEY."
Write-Host "2. Run .\scripts\run-app.ps1"
Write-Host "3. Open http://127.0.0.1:8000/"
