# Workbook AI Orchestrator - run on Windows without the Docker app containers.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-local.ps1
#
# Runs on the host:  API (api\.venv, :8000)  +  worker  +  web dev server (Vite, :5173 or the next free port)
# Still in Docker:   only the database (Postgres 16 + pgvector, 127.0.0.1:5433)
# Not used:          Redis (in-memory rate limiting) and Ollama (add cloud models from the Models page)
#
# Needs once:  api\.venv  (py -3.12 -m venv api\.venv; api\.venv\Scripts\pip install -e "api[dev]")
#              web\node_modules  (cd web; npm ci)
#              .env  (bash scripts/setup.sh)
# Each part opens in its own window; close a window to stop that part.
# Stop the database too:  docker compose -f docker-compose.yml -f docker-compose.local.yml stop db

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root 'api\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'api\.venv is missing. Create it first (see the top of this script).' }
if (-not (Test-Path (Join-Path $root 'web\node_modules'))) { throw 'web\node_modules is missing. Run: cd web; npm ci' }
if (-not (Test-Path (Join-Path $root '.env'))) { throw '.env is missing. Run: bash scripts/setup.sh' }

# Secrets come from the same .env Docker uses.
$envFile = @{}
foreach ($line in Get-Content (Join-Path $root '.env')) {
    if ($line -match '^\s*([A-Z_][A-Z0-9_]*)=(.*)$') { $envFile[$Matches[1]] = $Matches[2].Trim() }
}
foreach ($key in 'SECRET_KEY', 'ENCRYPTION_KEY', 'POSTGRES_PASSWORD') {
    if (-not $envFile[$key]) { throw "$key is empty in .env. Run: bash scripts/setup.sh" }
}

# 1. Database in Docker, published on 127.0.0.1:5433
Write-Host '> Starting the database (Docker, 127.0.0.1:5433)...'
# Stop the rest of the Docker stack first: Ollama keeps its models in RAM, and a Docker worker would
# pick up files uploaded here that it cannot see. Bring it all back with: docker compose up -d
docker compose -f docker-compose.yml -f docker-compose.local.yml stop -t 5 ollama-init ollama web worker api redis
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --no-deps db
if ($LASTEXITCODE -ne 0) { throw 'Could not start the database. Is Docker Desktop running?' }
$healthy = $false
for ($i = 0; $i -lt 40; $i++) {
    $state = docker inspect -f '{{.State.Health.Status}}' workbook-db-1 2>$null
    if ($state -eq 'healthy') { $healthy = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $healthy) { throw 'The database did not become healthy: docker compose logs db' }

# 2. Settings for the host processes (inherited by the windows started below)
$storage = Join-Path $root '.local-data\uploads'
New-Item -ItemType Directory -Force $storage | Out-Null
$env:SECRET_KEY        = $envFile['SECRET_KEY']
$env:ENCRYPTION_KEY    = $envFile['ENCRYPTION_KEY']
$env:DATABASE_URL      = "postgresql+asyncpg://workbook:$($envFile['POSTGRES_PASSWORD'])@127.0.0.1:5433/workbook"
# A space, not '': PowerShell deletes a variable set to '', and the Docker defaults would apply.
$env:REDIS_URL         = ' '         # blank = in-memory rate limiting
$env:OLLAMA_BASE_URL   = ' '         # blank = no bundled local models; use cloud providers
$env:STORAGE_DIR       = $storage
$env:ENVIRONMENT       = 'development'
$env:LOG_JSON          = 'false'
$env:ENABLE_API_DOCS   = 'true'
$env:COOKIE_SECURE     = 'false'
$env:WORKER_CONCURRENCY = if ($envFile['WORKER_CONCURRENCY']) { $envFile['WORKER_CONCURRENCY'] } else { '2' }
foreach ($key in 'MAX_UPLOAD_MB', 'DOCUMENT_RESULT_TTL_HOURS', 'DOCUMENT_REVIEW_TTL_DAYS', 'OCR_TIMEOUT_SECONDS') {
    if ($envFile[$key]) { Set-Item "env:$key" $envFile[$key] }
}
$env:WORKBOOK_BACKEND_URL = 'http://127.0.0.1:8000'
$env:PYTHONUNBUFFERED  = '1'

# 3. Migrations
Write-Host '> Applying database migrations...'
Push-Location (Join-Path $root 'api')
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migrations failed.' }
} finally { Pop-Location }

# 4. API, worker and web, each in its own window
$api = Join-Path $root 'api'
$web = Join-Path $root 'web'
# First free port from 5173, in case another Vite project is already using it.
$webPort = 5173
while (Get-NetTCPConnection -State Listen -LocalPort $webPort -ErrorAction SilentlyContinue) { $webPort++ }
Start-Process powershell -WorkingDirectory $api -ArgumentList '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle='Workbook API :8000'; & '$python' -m uvicorn workbook.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -WorkingDirectory $api -ArgumentList '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle='Workbook worker'; & '$python' -m workbook.worker.main"
Start-Process powershell -WorkingDirectory $web -ArgumentList '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle='Workbook web :$webPort'; npm run dev -- --port $webPort --strictPort"

Write-Host ''
Write-Host "Started. Open http://localhost:$webPort  (API docs: http://localhost:8000/api/docs)"
Write-Host 'Models: add OpenAI / Gemini from the Models page.'
