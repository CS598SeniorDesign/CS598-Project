# QuestLog

QuestLog is a web-based platform designed to help board game enthusiasts manage personal game collections, track their play sessions, and analyze gameplay statistics. The platform integrates game tracking, rating, discovery, and community features into a single platform.

## Table of Contents

- [QuestLog](#questlog)
  - [Table of Contents](#table-of-contents)
  - [Architecture Overview](#architecture-overview)
  - [Repository Structure](#repository-structure)
  - [Getting Started](#getting-started)
    - [Environment Variables](#environment-variables)
    - [Feature Flags](#feature-flags)
    - [Running with Docker Compose](#running-with-docker-compose)
    - [Accessing Services](#accessing-services)
    - [Running real frontend E2E tests](#running-real-frontend-e2e-tests)
    - [Running E2E and Accessibility Checks](#running-e2e-and-accessibility-checks)
  - [Frontend environment variables](#frontend-environment-variables)
  - [Health Checks](#health-checks)
  - [Running Tests \& Linting](#running-tests--linting)
  - [Running Performance Benchmarks](#running-performance-benchmarks)
  - [Production Builds](#production-builds)
  - [Further Documentation](#further-documentation)

## Architecture Overview

QuestLog uses a monorepo split into two top-level applications orchestrated together via Docker Compose:

| Layer | Stack |
| :--- | :--- |
| **Backend** | Django / Django REST Framework, Python 3.12, PostgreSQL 17 (with pgvector), Redis (cache, sessions, Celery broker), `uv` for dependency management |
| **Frontend** | Next.js (TypeScript), Tailwind CSS, `output: 'standalone'` build target |
| **Orchestration** | Docker Compose (local dev), multi-stage Dockerfiles per service (`dev` / `production` targets) |
| **CI/CD** | GitHub Actions — linting, type checking, secret scanning, automated tests on every PR |

```mermaid
flowchart LR
    browser(["Browser"]) -- ":3000" --> next["Next.js frontend"]
    next -- "/_allauth/* · /api/*" --> django["Django + DRF backend"]
    django --> pg[("PostgreSQL")]
    django --> redis[("Redis")]
    django -- "XML API2" --> bgg["BoardGameGeek"]
```

Full architecture and UML diagrams (containers, module structure, class diagrams, ERDs, request pipeline, sequence
flows and CI/CD) are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

All backend tool configuration (dependencies, Ruff, mypy, pytest, coverage) lives in `backend/pyproject.toml` as the single source of truth — there are no separate `requirements.txt`, `mypy.ini`, or `pytest.ini` files.

## Repository Structure

```bash
/backend
|- Django project — see backend/README.md for full details
/frontend
|- Next.js project
docker-compose.yml
|- Local development orchestration for db, redis, backend, and frontend
.env.example
|- Template for the root .env file consumed by Docker Compose
.gitignore
|- Single repo-wide ignore file (covers Python, Node, Docker, and OS/editor artifacts)
package.json
|- Root-level tooling: Husky + commitlint (conventional commits enforcement)
```

> **Note:** Husky and commitlint are installed at the **repo root**, not inside `frontend/`. After cloning, run `npm install` from the repository root once — skipping this causes commit hooks to hang silently rather than error clearly.

## Getting Started

1. Clone the repo
2. Install root tooling (required for commit hooks) by running:

    ```bash
    npm install
    ```

3. Set up environment variables — see [Environment Variables](#environment-variables) below.
4. Build and start the Docker containers — see [Running with Docker Compose](#running-with-docker-compose) below.
5. Run migrations:

    ```bash
      docker compose exec backend python manage.py migrate
    ```

### Environment Variables

QuestLog uses **three separate env files**, each with a distinct scope. Do not merge them — this separation is intentional (it keeps backend secrets out of the frontend container, and keeps Docker orchestration variables separate from Next.js's own env-file conventions).

| File | Scope | Consumed by |
| :--- | :--- | :--- |
| `/.env` | Docker Compose orchestration — variable interpolation inside `docker-compose.yml` (e.g. `${DATABASE_NAME}`), and env vars injected into the `db`, `redis`, and `backend` containers | Docker Compose |
| `/backend/.env` | Backend settings when running Django **outside** Docker (e.g. `uv run python manage.py runserver` directly on your host) | `django-environ` via `config/settings.py` |
| `/frontend/.env` | Frontend environment variables — Next.js's own built-in convention for local, uncommitted overrides | Next.js (`next dev` / `next build`) |

Copy each template and fill in real values:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

None of the real `.env` files are committed — only the `*.example` templates. Never commit real secret values.

### Feature Flags

Incomplete features are hidden behind `FEATURE_<NAME>` variables that are **off unless set**. The `.env.example` templates turn them on for local development; leave them unset in qa and production until the feature is finished.

| Variable | File | Effect when off |
| :--- | :--- | :--- |
| `FEATURE_ANALYTICS`, `FEATURE_BGG_SYNC`, `FEATURE_RECOMMENDATIONS` | `/.env` | Endpoints using `FeatureFlagPermission` return 404 |
| `FEATURE_ANALYTICS` | `/frontend/.env` | `/analytics` returns 404 |
| `FEATURE_MFA_SETUP` | `/frontend/.env` | `/mfa-setup` redirects to `/login` |

Backend values are `True`/`False`; frontend values must be exactly `true`. Changing a flag only needs a container restart.

### Running with Docker Compose

The backend and frontend Dockerfiles are both multi-stage, with separate `dev` and `production` build targets. Local development uses the `dev` target for both, which enables hot-reload (Django's `runserver` and Next.js's `next dev`) via bind-mounted source code.

```bash
docker compose up --build   # Initial run, or after dependency/Dockerfile changes
docker compose up           # Subsequent runs
```

This brings up seven services:

- `db` — PostgreSQL 17 with the pgvector extension
- `redis` — Redis (cache, sessions, Celery broker)
- `backend` — Django, served on `:8000`
- `celery-worker` — runs background tasks (BGG play imports, recommender training)
- `celery-beat` — schedules periodic tasks
- `flower` — Celery monitoring UI, served on `localhost:5555`
- `frontend` — Next.js, served on `:3000`

Code changes on your host are picked up automatically without rebuilding the image — dependency changes (`pyproject.toml`/`uv.lock` or `package.json`/`package-lock.json`) do require `docker compose up --build` to take effect, since installed packages live in named Docker volumes layered on top of the bind mounts.

### Accessing Services

**postgreSQL Shell:**

```bash
docker compose exec db psql -U "$DATABASE_USERNAME" -d "$DATABASE_NAME"
```

OR locally

```bash
psql -h localhost -p 5432 -U "$DATABASE_USERNAME" -d "$DATABASE_NAME"
```

**Redis CLI:**

```bash
docker compose exec redis redis-cli -a "$REDIS_PASSWORD"
```

OR locally

```bash
redis-cli -h localhost -p 6379 -a "$REDIS_PASSWORD"
```

**Django GUI:** `http://localhost:8000`

**Frontend app:** `http://localhost:3000`

### Running real frontend E2E tests

Playwright starts the Django, PostgreSQL, and Redis services with Docker Compose, applies migrations, and loads deterministic E2E data before running the browser tests. Start Docker Desktop first, then run:

```bash
npm ci --prefix frontend
npx --prefix frontend playwright install --with-deps chromium
npm run e2e --prefix frontend
```

The E2E tests use real HTTP calls; they do not stub frontend API requests. The Docker-backed setup uses an isolated seed command and stops the backend services when the run finishes.

For a visible browser run during local debugging:

```bash
npm run e2e:headed --prefix frontend
```

### Running E2E and Accessibility Checks

The CI `frontend-e2e` job runs the desktop and mobile Playwright journeys,
then runs the axe-core accessibility suite even when the E2E tests fail. To
reproduce both checks locally from the repository root:

```bash
npm ci --prefix frontend
npx --prefix frontend playwright install --with-deps chromium
npm run e2e --prefix frontend
npm run a11y --prefix frontend
```

The accessibility command runs
`frontend/e2e/accessibility.spec.ts` against desktop Chromium and the iPhone 13
Chromium emulation profile. It checks automated axe-core rules and selected
keyboard behavior; manual keyboard and screen-reader review is still required.

Playwright writes the HTML report to
[`frontend/playwright-report/`](frontend/playwright-report/). CI uploads the
report as `e2e-test-report`, the test output as `e2e-test-log`, and the
accessibility output as `accessibility-audit-log`. See
[`docs/QA_TEST_EXECUTION_LOG.md`](docs/QA_TEST_EXECUTION_LOG.md) and
[`docs/ACCESSIBILITY_AUDIT_LOG.md`](docs/ACCESSIBILITY_AUDIT_LOG.md) for the
covered journeys, audit criteria, and current results.

**Django management commands:**

```bash
docker compose exec backend python manage.py <command>
```

 OR

```bash
docker compose exec backend django-admin <command>
```

## Frontend environment variables

Frontend environment variables are documented in:

```text
frontend/.env.example
```

Copy the example file when configuring a local frontend environment. Do not commit real environment files or secrets.

The frontend Docker image is designed to integrate with the project's Docker Compose environment so that the frontend can run alongside the backend and database services.

## Health Checks

The backend exposes two operational endpoints, wired in `config/urls.py`:

- `GET /health/` — liveness probe
- `GET /ready/` — readiness probe (checks PostgreSQL and Redis connectivity)

The backend's production Docker image includes a `HEALTHCHECK` instruction that polls `/health/` automatically.

## Running Tests & Linting

Run backend checks inside the running container:

```bash
docker compose exec backend uv run ruff check
docker compose exec backend uv run ruff format --check
docker compose exec backend uv run complexipy . --max-complexity-allowed 10 --exclude migrations --exclude tests
docker compose exec backend uv run ruff check . --select C901 --exclude migrations
docker compose exec backend uv audit
docker compose exec backend uv run mypy
docker compose exec backend uv run pytest
```

Static analysis enforces a maximum cyclomatic complexity of 10 and a maximum cognitive complexity of 10.

Backend limits are checked with Ruff and Complexipy.

Frontend limits are checked by ESLint and SonarJS during the `backend-lint` and `frontend-lint` CI jobs.

Pull requests also run `uv audit` against the locked Python environment and `npm audit --audit-level=moderate` against the frontend lockfile. Either audit fails the `dependency-audit` CI job when known moderate, high, or critical vulnerabilities are found. The existing GitHub Dependency Review job adds a second changed-dependency CVE gate.

See [`backend/README.md`](backend/README.md) for the full backend command reference, including running these natively (outside Docker) via `uv`.

## Running Performance Benchmarks

The k6 benchmark exercises the public Django liveness and readiness endpoints
under concurrent load. Install [k6](https://grafana.com/docs/k6/latest/set-up/)
before running it.

From the repository root, start the services required by the benchmark:

```powershell
docker compose up -d db redis backend
```

Wait for the backend to finish starting, then verify that both endpoints
respond successfully:

```powershell
curl.exe http://localhost:8000/health/
curl.exe http://localhost:8000/ready/
```

Run the benchmark and export its summary:

```powershell
k6 run --summary-export=performance/k6/results.json performance/k6/health-load.js
```

The default workload uses 10 virtual users for 30 seconds and tests both
endpoints. To customize the target or workload:

```powershell
$env:BASE_URL="http://localhost:8000"
$env:VUS="25"
$env:DURATION="2m"
k6 run --summary-export=performance/k6/results.json performance/k6/health-load.js
```

Use `curl.exe` rather than `curl` in PowerShell because `curl` is an alias for
PowerShell's `Invoke-WebRequest`. The detailed workload, thresholds, and
recorded results are documented in
[`docs/PERFORMANCE_BENCHMARK_LOG.md`](docs/PERFORMANCE_BENCHMARK_LOG.md).

## Production Builds

Both Dockerfiles include a `production` build target in addition to `dev`:

- **Backend:** installs only production dependencies (`uv sync --no-default-groups --extra prod`, excluding `mypy`/`pytest`/`ruff`/etc.), runs as a non-root user, and serves via `gunicorn`.
- **Frontend:** builds with `output: 'standalone'` and serves via `node server.js` as a non-root user, producing a minimal, self-contained runtime image.

To build and run a production-target image standalone (outside Compose), e.g. for the frontend:

```bash
docker build -t questlog-frontend --target production ./frontend
docker run --rm -p 3000:3000 questlog-frontend
```

The same `--target production` pattern applies to `./backend`.

## Further Documentation

- [`backend/README.md`](backend/README.md) — backend setup, dependency management, app structure, and test commands
- [`frontend/README.md`](frontend/README.md) — frontend setup, dependency management, app structure, and test commands
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture, UML class diagrams, ERDs, sequence diagrams, and CI/CD pipeline
- [`docs/PERFORMANCE_BENCHMARK_LOG.md`](docs/PERFORMANCE_BENCHMARK_LOG.md) — k6 workload, thresholds, execution, and results
- [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md) — OWASP Top 10 audit, dependency scanning policy, and open security items
- [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — GitHub Actions lint, test, security, and E2E pipelines
- `AI_USAGE_LOG.md` — required log of all generative AI usage across this project
