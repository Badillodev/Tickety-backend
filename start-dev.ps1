$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    throw "No existe .env. Crea el archivo y configura STRIPE_SECRET_KEY y STRIPE_PUBLISHABLE_KEY."
}

python -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
