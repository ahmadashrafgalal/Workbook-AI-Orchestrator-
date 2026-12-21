# Contributing to Workbook AI Orchestrator

## Setup

Follow the [README quick start](README.md#quick-start-5-minutes) (or the detailed
[WSL guide](docs/GETTING_STARTED.md)). For hot reload, use the dev stack described in
[README → Development](README.md#development).

## Git workflow

`main` is always runnable. Work on a branch and merge through a pull request.

```bash
git checkout main && git pull
git checkout -b feature/short-description      # or fix/…, docs/…

# … work, then
git add -A
git commit -m "Add hybrid search weight to agent settings"
git push -u origin feature/short-description
```

Open a pull request on GitHub, ask the other person to review, and merge once tests pass.
Keep pull requests focused: one feature or fix each.

**Commit messages:** imperative, present tense, ≤ 72 characters in the first line
(`Fix worker retry on embedding timeout`, not `fixed stuff`).

## Before you push

```bash
# Backend: ruff lint + format check, unit + integration tests
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test

# Frontend: type-check and production build
cd web && npm run typecheck && npm run build
```

Auto-format the backend:

```bash
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test \
  sh -c "ruff format src tests migrations && ruff check --fix src tests migrations"
```

## Where things go

- **New backend feature** → a module under `api/src/workbook/modules/<name>/`
  (`models.py`, `schemas.py`, `service.py`, `router.py`). Read
  [docs/ARCHITECTURE.md → Adding a feature](docs/ARCHITECTURE.md) first — the layering rules matter.
- **Changed a SQLAlchemy model** → generate an Alembic migration (command in the README) and review it.
- **New API endpoint** → document it in [docs/API.md](docs/API.md).
- **New UI text** → add it to **both** `web/src/i18n/en.ts` and `web/src/i18n/ar.ts`.
- **New UI component** → follow [docs/DESIGN.md](docs/DESIGN.md) and reuse `web/src/components/ui`.

## Never commit

- `.env` or any real secret, API key or password (`.env` is git-ignored — keep it that way).
- `node_modules/`, build output, caches, local `*.local.html` pages.
