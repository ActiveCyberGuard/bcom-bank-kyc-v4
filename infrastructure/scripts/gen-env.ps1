# Windows version of gen-env.sh. Run from anywhere:  powershell infrastructure\scripts\gen-env.ps1
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root
if (Test-Path .env) { Write-Error ".env already exists, not overwriting."; exit 1 }
function Rand($n) { python -c "import secrets;print(secrets.token_urlsafe($n))" }
$fk = python -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
(Get-Content .env.example) `
  -replace '^POSTGRES_PASSWORD=.*', "POSTGRES_PASSWORD=$(Rand 24)" `
  -replace '^SECRET_KEY=.*', "SECRET_KEY=$(Rand 48)" `
  -replace '^FIELD_ENCRYPTION_KEY=.*', "FIELD_ENCRYPTION_KEY=$fk" `
  -replace '^GRAFANA_ADMIN_PASSWORD=.*', "GRAFANA_ADMIN_PASSWORD=$(Rand 18)" | Set-Content -Encoding ascii .env
Write-Host "Created .env with fresh secrets. Back it up: losing FIELD_ENCRYPTION_KEY makes stored PII unrecoverable."
