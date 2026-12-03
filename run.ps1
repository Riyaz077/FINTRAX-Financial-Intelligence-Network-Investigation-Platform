# Windows PowerShell launcher: creates a venv, installs deps, starts the server.
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not $env:FCIP_ADMIN_PASSWORD)   { $env:FCIP_ADMIN_PASSWORD   = Read-Host "Choose admin password" }
if (-not $env:FCIP_SENIOR_PASSWORD)  { $env:FCIP_SENIOR_PASSWORD  = Read-Host "Choose senior password" }
if (-not $env:FCIP_ANALYST_PASSWORD) { $env:FCIP_ANALYST_PASSWORD = Read-Host "Choose analyst password" }
python app.py
