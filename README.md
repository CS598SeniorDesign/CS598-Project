# QuestLog

QuestLog is a web platform for board game players to manage their game collections, log play sessions, rate games,
see their gameplay statistics, get game recommendations, and plan game nights with friends. It runs in production at
<https://questlogstats.me>.

New to the project? Start with the [developer onboarding guide](ONBOARDING.md), which walks you from a fresh clone to a
running stack and explains where code goes.

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Repository Layout](#repository-layout)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [First-Time Setup](#first-time-setup)
  - [Environment Variables](#environment-variables)
  - [Feature Flags](#feature-flags)
- [Usage](#usage)
  - [Running the Stack](#running-the-stack)
  - [Demo Data and Admin Access](#demo-data-and-admin-access)
  - [Accessing Services](#accessing-services)
  - [Health Checks](#health-checks)
  - [Tests, Linting and Audits](#tests-linting-and-audits)
  - [E2E and Accessibility Tests](#e2e-and-accessibility-tests)
  - [Performance Benchmarks](#performance-benchmarks)
  - [Production Builds](#production-builds)
- [Development Workflow](#development-workflow)
- [Contributing](#contributing)
- [Further Documentation](#further-documentation)

## Architecture Overview

QuestLog is a monorepo with two applications, run together with Docker Compose:

| Layer | Stack |
| :--- | :--- |
| **Backend** | Django and Django REST Framework, Python 3.12, PostgreSQL 17 with pgvector, Redis (cache, sessions, Celery broker), Celery workers, `uv` for dependencies |
| **Frontend** | Next.js 16 (App Router, TypeScript), React 19, Tailwind CSS, `output: "standalone"` production build |
| **Orchestration** | Docker Compose for local development; multi-stage Dockerfiles with separate development and production stages |
| **CI/CD** | GitHub Actions: `ci.yml` (lint, type checks, tests, secret scan, audits, Docker smoke test), `deploy.yml` (deploys the `production` branch), `release-image.yml` (publishes images for `v*` tags) |

```mermaid
flowchart LR
    browser(["Browser"]) -- ":3000" --> next["Next.js frontend"]
    next -- "proxies /api/* and /_allauth/*" --> django["Django + DRF backend :8000"]
    django --> pg[("PostgreSQL + pgvector")]
    django --> redis[("Redis")]
    django -- "queues tasks" --> redis
    worker["Celery worker"] -- "reads tasks" --> redis
    beat["Celery beat"] -- "schedules tasks" --> redis
    worker --> pg
    django -- "XML API2" --> bgg["BoardGameGeek"]
    worker -- "XML API2" --> bgg
```

The browser only talks to the Next.js server. Next.js forwards `/api/*`, `/_allauth/*` and `/csrf/` to Django (see
[`frontend/next.config.ts`](frontend/next.config.ts)), so the session cookie stays on one origin. Full architecture and
UML diagrams (containers, modules, class diagrams, ERDs, sequence flows and CI/CD) are in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Repository Layout

```text
CS598-Project/
├── backend/                  # Django/DRF API, Celery tasks, recommendation engine (see backend/README.md)
├── frontend/                 # Next.js app (see frontend/README.md)
├── docs/                     # Architecture, deployment, security, QA, accessibility and performance documents
├── deploy/                   # Production Compose file, Caddy config and server scripts (see docs/DEPLOYMENT.md)
├── bruno/                    # Bruno API collection for manual endpoint testing (open the folder in Bruno)
├── monitoring/               # Prometheus configuration for the optional monitoring profile
├── performance/k6/           # k6 load test scripts and exported results
├── .github/
│   ├── workflows/            # ci.yml, deploy.yml, release-image.yml
│   └── dependabot.yml        # Weekly backend/frontend and monthly tooling dependency updates
├── .husky/                   # Git hooks (commit-msg runs commitlint)
├── docker-compose.yml        # Local stack: db, redis, backend, celery-worker, celery-beat, flower, frontend (+ prometheus)
├── .env.example              # Template for the root .env (Docker Compose) and backend/.env (Django outside Docker)
├── commitlint.config.js      # Conventional Commits rules
├── package.json              # Root tooling only: Husky + commitlint
├── trufflehog-exclude.txt    # Paths the secret scan skips (lockfiles)
├── ONBOARDING.md             # Developer onboarding guide
├── AI_USAGE_LOG.md           # Required log of all generative AI use
└── INSTRUCTIONS.md           # Course deliverable instructions and requirements
```

All backend tool configuration (dependencies, Ruff, mypy, pytest, coverage) lives in
[`backend/pyproject.toml`](backend/pyproject.toml). There are no separate `requirements.txt`, `mypy.ini` or
`pytest.ini` files.

## Getting Started

### Prerequisites

| Tool | Version | Needed for |
| :--- | :--- | :--- |
| Docker Desktop (or Docker Engine + Compose) | Current stable | Running the local stack and the E2E tests |
| Node.js | 24 (the version CI uses) | Root commit hooks; running frontend tooling outside Docker |
| Python | 3.12 (pinned in `backend/.python-version`) | Running backend tooling outside Docker |
| [`uv`](https://docs.astral.sh/uv/getting-started/installation/) | Current stable | Backend dependency management |
| Git | Current stable | — |

PostgreSQL and Redis are provided by Docker Compose. You only need them installed natively to run the backend test
suite outside Docker; it needs PostgreSQL with the pgvector extension (on macOS: `brew install postgresql@17 pgvector`).

### First-Time Setup

```bash
git clone https://github.com/CS598SeniorDesign/CS598-Project.git
cd CS598-Project

# Root tooling: installs the Husky hook that checks commit messages. Required once per clone.
npm install

# Environment files (see Environment Variables below)
cp .env.example .env
cp frontend/.env.example frontend/.env

# Build and start everything
docker compose up --build
```

The backend container waits for PostgreSQL and applies migrations on start (`backend/entrypoint.sh`), so there is no
separate migrate step. Open <http://localhost:3000> once `docker compose ps` shows the services as healthy.

> **Note:** Husky and commitlint are installed at the **repository root**, not inside `frontend/`. Skipping the root
> `npm install` means your commit messages are not checked locally.

### Environment Variables

QuestLog uses three env files, each with its own scope. Keep them separate: this keeps backend secrets out of the
frontend container.

| File | Created from | Used by |
| :--- | :--- | :--- |
| `/.env` | `cp .env.example .env` | Docker Compose: variable interpolation in `docker-compose.yml`, and the variables passed to the `db`, `redis`, `backend` and Celery containers |
| `/backend/.env` | `cp .env.example backend/.env` | Django when run **outside** Docker (`uv run python manage.py ...`). Change `DATABASE_HOST` to `localhost` and the `REDIS_*_URL` hosts to `localhost`, since `db` and `redis` only resolve inside the Docker network. |
| `/frontend/.env` | `cp frontend/.env.example frontend/.env` | The Next.js server. `INTERNAL_API_URL` is where it forwards API requests (`http://backend:8000` inside Docker). |

For local development, set these in the root `.env`:

- `DEBUG=True` — required by `manage.py seed`, and turns off production-only security settings.
- `ADMIN_ENABLED=True` — the Django admin at `/admin/` only exists when this is on.
- `DJANGO_SECRET_KEY` — any long random string.

Real `.env` files are git-ignored. Never commit real secret values: TruffleHog scans every push and pull request.

### Feature Flags

Features can be hidden per environment with `FEATURE_<NAME>` variables, which are **off unless set**. The
`.env.example` templates and the production template (`deploy/.env.production.example`) turn every flag on.

| Variable | File | Effect when off |
| :--- | :--- | :--- |
| `FEATURE_ANALYTICS` | `/.env` | `/api/v1/analytics/...` endpoints return 404 |
| `FEATURE_BGG_SYNC` | `/.env` | `/api/v1/library/sync/` and `/api/v1/plays/sync/` (and their status URLs) return 404; the rest of the library and plays APIs keep working |
| `FEATURE_RECOMMENDATIONS` | `/.env` | `/api/v1/recommendations/...` endpoints return 404 |
| `FEATURE_ANALYTICS` | `/frontend/.env` | `/analytics` returns 404 |
| `FEATURE_MFA_SETUP` | `/frontend/.env` | `/mfa-setup` redirects to `/login` |

Backend values are `True`/`False`; frontend values must be exactly `true`. Changing a flag only needs a container
restart.

Backend tests run with every flag on (see `backend/conftest.py`); `backend/core/test_feature_flag_endpoints.py` switches
each one off and checks that its endpoints return 404. To gate a new view, set `feature_flag = "<NAME>"` and list
`FeatureFlagPermission` first in `permission_classes`; to gate one viewset action, use
`feature_flag_permission("<NAME>")` in the action's `permission_classes`.

## Usage

### Running the Stack

```bash
docker compose up --build   # First run, or after dependency or Dockerfile changes
docker compose up           # Later runs
docker compose down         # Stop (add -v to also delete the database and other volumes)
```

This starts seven services, all using the development (hot-reload) stages of the Dockerfiles:

| Service | Purpose | Address |
| :--- | :--- | :--- |
| `db` | PostgreSQL 17 with pgvector | `localhost:5432` |
| `redis` | Cache, sessions and Celery broker | `localhost:6379` |
| `backend` | Django `runserver` | <http://localhost:8000> |
| `celery-worker` | Runs background tasks (BGG imports, recommender training) | — |
| `celery-beat` | Schedules periodic tasks | — |
| `flower` | Celery monitoring UI | <http://localhost:5555> |
| `frontend` | Next.js `next dev` | <http://localhost:3000> |

`docker compose --profile monitoring up` also starts Prometheus on <http://localhost:9090> (set `METRICS_TOKEN` in
`.env` first).

Source code is bind-mounted, so code changes are picked up without rebuilding. Dependency changes
(`pyproject.toml`/`uv.lock` or `package.json`/`package-lock.json`) need `docker compose up --build`. Celery does not
reload on code changes: run `docker compose restart celery-worker celery-beat` after editing tasks.

### Demo Data and Admin Access

With `DEBUG=True` in `.env`:

```bash
docker compose exec backend python manage.py seed
```

`seed` **deletes every user and game** and creates synthetic data: users, games, libraries, ratings, plays, groups,
game nights and friend requests. Sign in as `demo@questlog.local` / `password123`. If `DJANGO_SUPERUSER_EMAIL` and
`DJANGO_SUPERUSER_PASSWORD` are set, it also creates that superuser; otherwise run
`docker compose exec backend python manage.py createsuperuser`. The admin is at <http://localhost:8000/admin/> when
`ADMIN_ENABLED=True`.

### Accessing Services

```bash
# PostgreSQL shell
docker compose exec db psql -U "$DATABASE_USERNAME" -d "$DATABASE_NAME"

# Redis CLI
docker compose exec redis redis-cli -a "$REDIS_PASSWORD"

# Any Django management command
docker compose exec backend python manage.py <command>
```

The API can also be exercised with the [Bruno](https://www.usebruno.com/) collection in `bruno/`: open the folder in
Bruno and select the `Local` environment.

### Health Checks

| Endpoint | Meaning |
| :--- | :--- |
| `GET http://localhost:8000/health/` | Backend liveness (the process is up) |
| `GET http://localhost:8000/ready/` | Backend readiness (PostgreSQL and Redis are reachable) |
| `GET http://localhost:3000/api/health` | Frontend liveness |

Both production images include a Docker `HEALTHCHECK` that polls these endpoints. Keep the trailing slash on the
backend URLs: without it Django redirects, which makes health checks look flaky.

### Tests, Linting and Audits

These are the checks CI runs. Backend, inside the running container:

```bash
docker compose exec backend uv run ruff check . --exclude migrations
docker compose exec backend uv run ruff format --check . --exclude migrations
docker compose exec backend uv run complexipy . --max-complexity-allowed 10 --exclude migrations --exclude tests
docker compose exec backend uv run mypy
docker compose exec backend uv run pytest
docker compose exec backend uv audit
```

Frontend, from the repository root:

```bash
npm ci --prefix frontend
npm run lint --prefix frontend
npm run typecheck --prefix frontend
npm run format:check --prefix frontend
npm run test:coverage --prefix frontend
npm audit --omit=dev --audit-level=moderate --prefix frontend
```

Both apps cap cyclomatic and cognitive complexity at 10: Ruff and complexipy on the backend, ESLint with SonarJS on the
frontend. Backend tests must keep at least 85% coverage. See [`backend/README.md`](backend/README.md) and
[`frontend/README.md`](frontend/README.md) for running these without Docker.

### E2E and Accessibility Tests

The Playwright tests run against a real backend: global setup starts PostgreSQL, Redis and Django with Docker Compose,
applies migrations, loads deterministic data (`manage.py seed_e2e`) and starts Next.js on port 3100. Start Docker
first, then from the repository root:

```bash
npm ci --prefix frontend
npx --prefix frontend playwright install --with-deps chromium
npm run e2e --prefix frontend        # Desktop and mobile user journeys
npm run a11y --prefix frontend       # axe-core accessibility checks only
npm run e2e:headed --prefix frontend # Watch the browser while debugging
```

The accessibility suite (`frontend/e2e/accessibility.spec.ts`) runs on desktop Chromium and the iPhone 13 emulation
profile. It checks automated axe-core rules and selected keyboard behaviour; manual keyboard and screen-reader review is
still required.

Playwright writes its HTML report to `frontend/playwright-report/` (created on the first run and not committed). Open it
with `npx --prefix frontend playwright show-report frontend/playwright-report`. In CI the `frontend-e2e` job uploads the
report as `e2e-test-report`, the output as `e2e-test-log`, and the accessibility output as `accessibility-audit-log`.
See [`docs/QA_TEST_EXECUTION_LOG.md`](docs/QA_TEST_EXECUTION_LOG.md) and
[`docs/ACCESSIBILITY_AUDIT_LOG.md`](docs/ACCESSIBILITY_AUDIT_LOG.md) for the covered journeys and results.

### Performance Benchmarks

The [k6](https://grafana.com/docs/k6/latest/set-up/) benchmark loads the backend's `/health/` and `/ready/` endpoints.
Start the services it needs and check they respond:

```bash
docker compose up -d db redis backend
curl http://localhost:8000/health/
curl http://localhost:8000/ready/
```

Run it (10 virtual users for 30 seconds by default) and export the summary:

```bash
k6 run --summary-export=performance/k6/results.json performance/k6/health-load.js

# Custom target or load (macOS/Linux)
BASE_URL=http://localhost:8000 VUS=25 DURATION=2m \
  k6 run --summary-export=performance/k6/results.json performance/k6/health-load.js
```

In Windows PowerShell, set the variables with `$env:VUS="25"` (and so on) and use `curl.exe`, because `curl` is an alias
for `Invoke-WebRequest`. Thresholds and recorded results are in
[`docs/PERFORMANCE_BENCHMARK_LOG.md`](docs/PERFORMANCE_BENCHMARK_LOG.md).

### Production Builds

Both Dockerfiles have a production stage:

- **Backend** (`--target production`): installs only runtime dependencies (`uv sync --no-default-groups --extra prod`),
  runs as a non-root user, and serves with Gunicorn.
- **Frontend** (`--target runner`, the final stage): builds with `next build --webpack` and `output: "standalone"`, and
  runs `node server.js` as a non-root user.

```bash
docker build -t questlog-backend --target production ./backend
docker build -t questlog-frontend --target runner ./frontend
docker run --rm -p 3000:3000 questlog-frontend
```

`next build` fixes the API proxy target into the frontend image, so set it with a build argument rather than at run
time, for example `--build-arg INTERNAL_API_URL=http://host.docker.internal:8000`. The default is
`http://backend:8000`, the backend's Compose service name.

Production deployment is automated; see [Development Workflow](#development-workflow) and
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## Development Workflow

```mermaid
flowchart LR
    issue["GitHub issue<br/>(Jira story)"] --> branch["Branch from main<br/>feature/..."]
    branch --> commits["Conventional commits<br/>(checked by commitlint)"]
    commits --> pr["Pull request into main<br/>Closes #N"]
    pr --> ci{"CI green and<br/>peer approved?"}
    ci -- "no" --> commits
    ci -- "yes" --> main["main"]
    main -- "PR" --> qa["qa<br/>(QA validation)"]
    qa -- "PR" --> prod["production"]
    prod --> deploy["Deploy workflow<br/>CI, build images,<br/>reviewer approval"]
    deploy --> live(["questlogstats.me"])
```

- **CI** (`ci.yml`) runs on every pull request into `main`, `testing`, `qa` and `production`, and on pushes to those
  branches and to `feature/**`, `bugfix/**`, `hotfix/**`, `release/**`, `refactor/**`, `docs/**` and `chore/**`.
- **Promotion** follows `main` → `qa` → `production`, each by pull request. The **Promotion path** check fails a pull
  request into `qa` that doesn't come from `main`, or into `production` that doesn't come from `qa`.
- **Deployment** happens only from `production`, after a reviewer approves the run. A failed health check rolls the
  server back to the last healthy release automatically. Details: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
- **Releases**: pushing a `v*` tag runs `release-image.yml`, which publishes versioned images and a GitHub Release.

## Contributing

1. **Start from an issue.** Every change links to a GitHub issue (Jira holds epics and stories). Create one if it
   doesn't exist.
2. **Branch from `main`** using one of the prefixes CI runs on: `feature/`, `bugfix/`, `hotfix/`, `release/`,
   `refactor/`, `docs/` or `chore/`, followed by a short lowercase name (for example `feature/group-stats`). Pushes to
   other prefixes, such as `fix/`, don't run CI until a pull request is opened.
3. **Write Conventional Commits.** The `commit-msg` hook runs commitlint:
   - Format: `type(scope): subject`, for example `fix(backend): reject expired verification links`.
   - Types: `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style`, `test`.
   - Scopes (recommended): `backend`, `frontend`, `auth`, `db`, `ml`, `recs`, `weeple`, `infra`, `ci`, `docs`, `deps`.
   - The header must be 100 characters or less, and the subject lowercase with no trailing period.
4. **Keep the checks green.** Run the [tests and linters](#tests-linting-and-audits) for the side you changed before
   pushing. New code needs tests: backend coverage must stay at or above 85%. Model changes need a committed migration
   that can be reversed (`makemigrations --check` and `lintmigrations` run in CI).
5. **Open a pull request into `main`** with `Closes #N` in the description, a summary of the change and how you tested
   it. It needs a passing CI run and at least one approval from a teammate.
6. **Log AI use.** If generative AI helped with the change, add an entry to [`AI_USAGE_LOG.md`](AI_USAGE_LOG.md) with
   the exact prompt, what it produced, what you changed and how you verified it.
7. **Never commit secrets.** Only `*.example` env templates belong in git. If TruffleHog flags a false positive, raise
   it in the pull request rather than working around it.

Backend- and frontend-specific conventions are in [`backend/README.md`](backend/README.md#contributing-to-the-backend)
and [`frontend/README.md`](frontend/README.md#contributing-to-the-frontend).

## Further Documentation

- [`ONBOARDING.md`](ONBOARDING.md) — first-day setup, code conventions and design patterns
- [`backend/README.md`](backend/README.md) — backend setup, commands, background tasks and API reference
- [`frontend/README.md`](frontend/README.md) — frontend setup, scripts, structure and testing
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture, UML class diagrams, ERDs, sequence diagrams and CI/CD
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — production pipeline, server layout, backups, rollbacks and troubleshooting
- [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md) — OWASP Top 10 audit, dependency scanning and open security items
- [`docs/QA_TEST_EXECUTION_LOG.md`](docs/QA_TEST_EXECUTION_LOG.md) — E2E journeys and test results
- [`docs/ACCESSIBILITY_AUDIT_LOG.md`](docs/ACCESSIBILITY_AUDIT_LOG.md) — accessibility criteria and results
- [`docs/PERFORMANCE_BENCHMARK_LOG.md`](docs/PERFORMANCE_BENCHMARK_LOG.md) — k6 workload, thresholds and results
- [`AI_USAGE_LOG.md`](AI_USAGE_LOG.md) — required log of all generative AI use
- [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — the CI pipeline
