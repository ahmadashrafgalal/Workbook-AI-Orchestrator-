#!/usr/bin/env bash
# Workbook AI Orchestrator — first-time setup (Linux / macOS / WSL).
#
#   ./scripts/setup.sh            # create .env with fresh secrets (keeps an existing .env)
#   ./scripts/setup.sh --start    # same, then build and start the stack with Docker Compose
#   ./scripts/setup.sh --cloud    # no local Ollama models (use OpenAI / Gemini / … from the UI)
#
# Safe to run more than once: an existing .env is never overwritten.
set -euo pipefail

cd "$(dirname "$0")/.."

START=false
CLOUD=false
for arg in "$@"; do
  case "$arg" in
    --start) START=true ;;
    --cloud) CLOUD=true ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

if [ -f .env ]; then
  echo "• .env already exists — leaving it unchanged."
else
  cp .env.example .env
  for key in SECRET_KEY ENCRYPTION_KEY POSTGRES_PASSWORD REDIS_PASSWORD; do
    sed -i.bak "s|^${key}=.*|${key}=$(gen_secret)|" .env
  done
  if [ "$CLOUD" = true ]; then
    sed -i.bak 's|^COMPOSE_PROFILES=local-models|# COMPOSE_PROFILES=local-models|' .env
    printf '\n# Cloud-only mode: no bundled Ollama server.\nOLLAMA_BASE_URL=\n' >> .env
  fi
  rm -f .env.bak
  chmod 600 .env
  echo "• Created .env with freshly generated secrets."
fi

docker_problem=""
if ! command -v docker >/dev/null 2>&1; then
  docker_problem="Docker is not installed (or not on PATH). Install Docker Desktop (with WSL integration) or Docker Engine."
elif ! docker info >/dev/null 2>&1; then
  docker_problem="Docker is installed but the daemon is not running. Start Docker Desktop, or: sudo service docker start"
fi
if [ -n "$docker_problem" ]; then
  if [ "$START" = true ]; then echo "✗ $docker_problem" >&2; exit 1; fi
  echo "! $docker_problem"
fi

if [ "$START" = true ]; then
  docker compose up -d --build
  port=$(grep -E '^WEB_PORT=' .env | cut -d= -f2)
  echo
  echo "✓ Started. Open http://localhost:${port:-8080} and create the admin account."
  echo "  Logs:  docker compose logs -f api worker"
else
  echo
  echo "Next:  docker compose up -d --build"
fi
