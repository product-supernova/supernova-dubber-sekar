# Windows setup. Run from the repository folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File setup\windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { Write-Host "Install Python 3.11 from python.org first (keep 'py launcher' ticked)."; exit 1 }
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv; if ($LASTEXITCODE -ne 0) { Write-Host "Python 3.11 is not installed."; exit 1 } }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "Package install failed."; exit 1 }
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - open it and paste your GEMINI_API_KEY." }
.\.venv\Scripts\python.exe scripts\dub.py get-ctas
.\.venv\Scripts\python.exe scripts\dub.py check
Write-Host "Next time, use: .\.venv\Scripts\python.exe scripts\dub.py <command>"
