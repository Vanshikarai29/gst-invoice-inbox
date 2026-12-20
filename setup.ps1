# One command: environment, packages, sample data, then start the app.
# Run with: powershell -ExecutionPolicy Bypass -File .\setup.ps1
param([switch]$Pipeline)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Check($step) { if ($LASTEXITCODE -ne 0) { throw "$step failed. Read the message above." } }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python 3.12 or newer is required: https://www.python.org/downloads/" }
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 or newer is required." }

if (-not (Test-Path .venv\Scripts\python.exe)) {
    Write-Host "Creating the environment (this can take a minute; please wait)..."
    if (Test-Path .venv) { Remove-Item -Recurse -Force .venv }
    python -m venv .venv; Check "Creating the environment"
}
Write-Host "Installing packages (the first run takes a minute)..."
.venv\Scripts\python -m pip install --quiet -r requirements.txt
Check "Installing packages"

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    $secure = Read-Host "Paste your Gemini API key, or press Enter to skip (sample data works without it)" -AsSecureString
    $key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    if ($key) { (Get-Content .env) -replace '^GEMINI_API_KEY=.*', "GEMINI_API_KEY=$key" | Set-Content .env }
}

$tesseract = "C:\Program Files\Tesseract-OCR\tesseract.exe"
if (-not (Get-Command tesseract -ErrorAction SilentlyContinue) -and -not (Select-String -Path .env -Pattern '^TESSERACT_CMD=' -Quiet)) {
    if (Test-Path $tesseract) { Add-Content .env "TESSERACT_CMD=$tesseract" }
    else { Write-Warning "Tesseract is not installed, so photos and scans will fail. Install it from https://github.com/UB-Mannheim/tesseract/wiki" }
}

$seedArgs = @()
if ($Pipeline) { $seedArgs += "--pipeline" }
.venv\Scripts\python -m tools.seed @seedArgs
Check "Loading the sample data"
Write-Host "Starting at http://127.0.0.1:8000 (press Ctrl+C to stop)"
.venv\Scripts\python -m uvicorn app.main:app --env-file .env
