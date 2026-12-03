# QuestLog Developer Onboarding Guide

Welcome to QuestLog! This guide takes a new contributor from a fresh clone to a running local stack, shows where code
lives and which design patterns it follows, and walks through the team workflow up to a merged pull request. It
satisfies the Prototype 1 requirement for a developer onboarding guide covering system folders and OOP design patterns.

For background such as architecture decisions, sprint history and meeting notes, see the team's
[Confluence space](https://cs598spring2026.atlassian.net/wiki/spaces/SD/overview). Confluence is the source of truth for
anything narrative or historical; this file is the source of truth for "how do I get running and where does code go."

## Contents

1. [Prerequisites](#1-prerequisites)
2. [Clone and First-Time Setup](#2-clone-and-first-time-setup)
3. [Repository Structure](#3-repository-structure)
4. [OOP Design Patterns and Code Conventions](#4-oop-design-patterns-and-code-conventions)
5. [Environment Variables](#5-environment-variables)
6. [Everyday Workflow](#6-everyday-workflow)
7. [CI/CD Pipeline at a Glance](#7-cicd-pipeline-at-a-glance)
8. [First-Week Checklist](#8-first-week-checklist)
9. [Where to Go Next](#9-where-to-go-next)
10. [Getting Help](#10-getting-help)

---

## 1. Prerequisites

| Tool | Version | Notes |
| --- | --- | --- |
| Docker Desktop (or Docker Engine + Compose) | Current stable | Runs the whole local stack and the E2E tests |
| Node.js | 24 | The version CI uses. Needed for the root commit hooks and for frontend tooling outside Docker |
| Python | 3.12 | Pinned in `backend/.python-version`; only needed to run backend tooling outside Docker |
| [`uv`](https://docs.astral.sh/uv/getting-started/installation/) | Current stable | Backend dependency manager |
| Git | Current stable | — |

You do **not** need PostgreSQL, Redis or a Node server installed natively: Docker Compose provides them. The one
exception is running the backend test suite outside Docker, which needs PostgreSQL with the pgvector extension (on
macOS: `brew install postgresql@17 pgvector`).

---

## 2. Clone and First-Time Setup

```bash
git clone https://github.com/CS598SeniorDesign/CS598-Project.git
cd CS598-Project

# Root tooling (commitlint + Husky git hooks): required once per clone
npm install

# Environment files
cp .env.example .env                    # Docker Compose and the backend containers
cp frontend/.env.example frontend/.env  # Next.js
```

Then edit the root `.env` for local development:

- `DEBUG=True` (needed to load demo data)
- `ADMIN_ENABLED=True` (turns on the Django admin)
- `DJANGO_SECRET_KEY=` any long random string
- Optionally `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD`, so loading demo data also creates your admin
  login

> **Important:** the root `npm install` is not optional. It installs the Husky `commit-msg` hook that checks every commit
> message against the Conventional Commits rules. Without it your commits aren't checked locally.

### Launching the stack

```bash
docker compose up --build
```

This starts seven containers: `db` (PostgreSQL 17 with pgvector), `redis`, `backend` (Django's development server),
`celery-worker`, `celery-beat`, `flower` (task monitoring UI) and `frontend` (Next.js development server). The backend
container applies migrations itself on start. Source code is bind-mounted, so edits reload without a rebuild.

### Loading demo data

```bash
docker compose exec backend python manage.py seed
```

This replaces all data with synthetic users, games, plays, groups and game nights. Sign in at
<http://localhost:3000/login> as `demo@questlog.local` / `password123`.

### Verifying it worked

| Check | Expected |
| --- | --- |
| `curl http://localhost:8000/health/` | `{"status": "ok"}`. Keep the trailing slash; without it Django redirects |
| `curl http://localhost:8000/ready/` | Database and Redis both `ok` |
| <http://localhost:3000/api/health> | Frontend health response |
| <http://localhost:3000> | The QuestLog landing page |
| <http://localhost:8000/admin/> | Django admin login (with `ADMIN_ENABLED=True`) |
| <http://localhost:5555> | Flower, showing one Celery worker |

If the backend container keeps restarting, run `docker compose logs backend`; the usual causes are a missing
`DJANGO_SECRET_KEY` or database settings that don't match between the `DATABASE_*` variables.

---

## 3. Repository Structure

```text
CS598-Project/
├── backend/                     # Django/DRF API (details: backend/README.md)
│   ├── config/                  # settings.py (single settings module), urls.py, celery.py, gunicorn.conf.py
│   ├── core/                    # Shared code: health checks, middleware, logging, metrics, feature flags,
│   │                            #   permissions, mixins, pagination, throttles, seed commands
│   ├── users/                   # Custom email-based User model, roles, allauth adapter
│   ├── catalog/                 # Board games cached from BoardGameGeek (bgg_client.py)
│   ├── tracking/                # Library/wishlist, ratings, play sessions, BGG imports
│   ├── profiles/                # Player profiles, avatars, privacy, player tags
│   ├── community/               # Friends, groups, game nights, feed, direct messages (chat_*.py)
│   ├── analytics/               # Player, head-to-head and group statistics
│   ├── recommendations/         # Recommendation engine (scikit-learn, Surprise, pgvector embeddings)
│   │   # Each app: models.py, serializers.py, services.py, views.py, urls.py, tasks.py,
│   │   #           migrations/, and tests as tests.py / test_*.py beside the code
│   ├── conftest.py              # Shared pytest fixtures
│   ├── entrypoint.sh            # Container start-up: wait for the database, migrate, run
│   ├── Dockerfile               # Stages: dev, builder, production
│   ├── pyproject.toml           # Dependencies + all tool config (Ruff, mypy, pytest, coverage)
│   └── uv.lock
├── frontend/                    # Next.js 16 app (details: frontend/README.md)
│   ├── app/                     # App Router: one folder per route (page.tsx, optional layout.tsx)
│   ├── components/              # Shared components by feature, with tests beside them
│   ├── lib/                     # API clients and helpers (api.ts, library.ts, featureFlags.ts, ...)
│   ├── e2e/                     # Playwright E2E and accessibility tests
│   ├── next.config.ts           # Security headers and the /api, /_allauth proxy to Django
│   └── Dockerfile               # Stages: dev, builder, runner (production)
├── docs/                        # Architecture, deployment, security, QA, accessibility, performance
├── deploy/                      # Production Compose file, Caddy config, server scripts
├── bruno/                       # Bruno API request collection
├── monitoring/                  # Prometheus config (docker compose --profile monitoring up)
├── performance/k6/              # Load tests
├── .github/workflows/           # ci.yml, deploy.yml, release-image.yml
├── docker-compose.yml           # Local stack
├── .env.example                 # Template for /.env and backend/.env
├── package.json, commitlint.config.js, .husky/   # Root commit tooling
└── AI_USAGE_LOG.md              # Required AI usage log
```

**Where does my change go?**

```mermaid
flowchart TD
    q{"What are you changing?"}
    q -- "Data shape" --> m["backend/APP/models.py<br/>+ makemigrations"]
    q -- "Business rule" --> s["backend/APP/services.py<br/>or a model method"]
    q -- "New endpoint" --> v["serializers.py + views.py + urls.py<br/>in the owning app"]
    q -- "Slow or scheduled work" --> t["backend/APP/tasks.py<br/>(Celery)"]
    q -- "Shared backend helper" --> c["backend/core/"]
    q -- "New page" --> p["frontend/app/ROUTE/page.tsx"]
    q -- "Reusable UI" --> comp["frontend/components/FEATURE/"]
    q -- "Calling the API" --> l["frontend/lib/"]
    q -- "Tool config" --> cfg["backend/pyproject.toml<br/>or frontend config files"]
```

**Rule of thumb:** configuration goes in `backend/pyproject.toml` or `config/settings.py`; we deliberately avoid
`mypy.ini`, `pytest.ini`, `setup.cfg` or split settings modules. A stray `pytest.ini` has silently overridden
`pyproject.toml` before; if your test config seems ignored, check for one.

---

## 4. OOP Design Patterns and Code Conventions

### Backend (Django/DRF)

| Pattern | Where you'll see it | Rule |
| --- | --- | --- |
| **Service layer** | `services.py` in each app (e.g. `analytics/group_statistics.py`, `community/chat_services.py`, `recommendations/services.py`) | Business logic lives in service classes or model methods, not in views. Views parse the request, call a service and serialize the result. |
| **Fat models / custom managers** | `tracking/models.py` (`LibraryItem.add_for_user`, `PlaySession.create_from_xml`), soft-delete managers | Behaviour that belongs to one model is a method on it; querysets that filter rows by default (e.g. hiding soft-deleted items) are custom managers. |
| **Serializers as the input boundary** | `serializers.py` | One serializer per shape of data; nested serializers for related data instead of hand-built dicts. Validate input here. |
| **Permission classes (strategy)** | `core/permissions.py`, `tracking/permissions.py`, `core/feature_flags.py` | Access rules subclass `BasePermission` and are listed in `permission_classes`, never written inline in a view. |
| **Mixins** | `core/mixins.py` (`OwnedQuerysetMixin`) | Shared view behaviour, such as limiting a queryset to the user's own rows, is a mixin. |
| **Strategy registry** | `recommendations/strategies.py` | Each recommendation strategy is a class registered by name, so a new one doesn't change the view. |
| **Adapter / client wrapper** | `catalog/bgg_client.py`, `users/adapter.py` | External systems (BoardGameGeek, allauth) are wrapped in one module so the rest of the code doesn't depend on their details. |
| **Observer (signals)** | `signals.py` in `core`, `users`, `profiles`, `recommendations` | Side effects such as security logging and cache invalidation react to events instead of being called from every view. |

Other backend rules:

- Type everything you reasonably can: mypy with `django-stubs` and `djangorestframework-stubs` runs in CI. If Ruff's
  `RUF012` (mutable class attribute) conflicts with DRF base classes, don't fight it with `ClassVar`; it's already
  suppressed for `**/views.py` in `pyproject.toml`.
- Never hard-delete user data: use the `deleted_at` soft-delete fields (Prototype 2 data privacy requirement).
- Keep functions under the complexity caps (10 for both cyclomatic and cognitive complexity).
- Docstrings use reStructuredText fields (`:param:`, `:returns:`, `:raises:`).

### Frontend (Next.js/TypeScript)

- One component per file, with its test beside it (`Component.test.tsx`).
- API calls live in `lib/`, not in components; send the CSRF header on requests that change data.
- Prefer composition over deep prop-drilling; lift state only as high as it needs to go.
- Gate unfinished pages with a feature flag in the route's `layout.tsx` (`requireFeature`).
- Next.js 16 has breaking changes from older versions; check `frontend/node_modules/next/dist/docs/` before copying
  older examples.

### Cross-cutting

- Docstrings or JSDoc on anything non-obvious, especially service classes and API clients.
- No secrets in code, ever. TruffleHog scans every push and pull request; if it flags a false positive, raise it in the
  pull request rather than working around it.

---

## 5. Environment Variables

There is one backend template, the root [`.env.example`](.env.example). Copy it to `/.env` for Docker Compose, and also
to `backend/.env` if you run Django outside Docker (then change `DATABASE_HOST` and the Redis URL hosts from
`db`/`redis` to `localhost`). The frontend has its own `frontend/.env.example`.

The backend uses **separate `DATABASE_*` variables** and `DJANGO_SECRET_KEY`, not a combined `DATABASE_URL` or a bare
`SECRET_KEY`.

| Variable | Used by |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django |
| `DEBUG`, `ADMIN_ENABLED`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Django runtime and security settings |
| `DATABASE_ENGINE`, `DATABASE_NAME`, `DATABASE_USERNAME`, `DATABASE_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT` | Django ORM and the `db` container |
| `REDIS_PASSWORD`, `REDIS_CACHE_URL`, `REDIS_SESSION_URL`, `REDIS_CELERY_URL` | Cache, sessions, Celery broker |
| `CELERY_TASK_ALWAYS_EAGER` | `True` runs tasks inline without a worker (development only) |
| `FLOWER_BASIC_AUTH` | `user:password` login for Flower |
| `BGG_API_TOKEN` | BoardGameGeek XML API |
| `FEATURE_ANALYTICS`, `FEATURE_BGG_SYNC`, `FEATURE_RECOMMENDATIONS` | Backend feature flags (off unless set) |
| `LOGLEVEL`, `LOG_FORMAT` | Log level; `json` (default) or `text` lines |
| `METRICS_TOKEN` | Bearer token for `GET /metrics/`; unset disables the endpoint |
| `RECOMMENDER_TRACKERS`, `MLFLOW_*`, `WANDB_*` | Where recommender runs are reported (`log`, `mlflow`, `wandb`) |
| `INTERNAL_API_URL` (`frontend/.env`) | Where Next.js forwards `/api` and `/_allauth`. The production image fixes it at **build time**, so changing it needs a rebuild |
| `FEATURE_ANALYTICS`, `FEATURE_MFA_SETUP` (`frontend/.env`) | Frontend page flags; must be exactly `true` |

In `docker-compose.yml`, services get the root `.env` through `env_file`. Some also have a small `environment:` block on
purpose: `db` maps `DATABASE_*` to the `POSTGRES_*` names its image expects, `backend` lets the E2E tests override
`DEBUG` and keeps installed packages in step with `uv.lock`, and the Celery containers set `RUN_MIGRATIONS=false` so
only `backend` migrates. Add new settings to `.env`, not to those blocks.

---

## 6. Everyday Workflow

```mermaid
flowchart LR
    issue["Pick or open<br/>a GitHub issue"] --> branch["git switch -c<br/>feature/short-name"]
    branch --> code["Code + tests"]
    code --> checks["Run lint, types,<br/>tests locally"]
    checks --> commit["Conventional<br/>commit"]
    commit --> pr["PR into main<br/>Closes #N"]
    pr --> review{"CI green +<br/>1 approval"}
    review -- "changes requested" --> code
    review -- "approved" --> merge["Merge to main"]
    merge --> qa["main → qa → production<br/>(by pull request)"]
```

**Issues:** Jira holds epics and stories; GitHub Issues track the individual tasks and bugs and are the graded evidence
trail. Every pull request links an issue with `Closes #N`. Reference the Jira key in the branch or pull request when
relevant so the GitHub-for-Jira integration links them.

**Branching:** branch from `main` with one of the prefixes CI runs on: `feature/`, `bugfix/`, `hotfix/`, `release/`,
`refactor/`, `docs/` or `chore/`, followed by a short lowercase name (e.g. `feature/group-stats`). Code then moves
`main` → `qa` → `production`, each step by pull request; the Promotion path check rejects any other order.

**Commits:** Conventional Commits, enforced by commitlint (`commitlint.config.js`):

```text
feat(frontend): show recovery code hint on the login page
fix(backend): stop seed tests failing when DEBUG is off
```

- Types: `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style`, `test`.
- Scopes (recommended): `backend`, `frontend`, `auth`, `db`, `ml`, `recs`, `weeple`, `infra`, `ci`, `docs`, `deps`.
- Header at most 100 characters; lowercase subject; no trailing period.

**Before opening a pull request**, run the checks for what you changed:

```bash
# Backend (from backend/, or prefix with: docker compose exec backend)
uv run ruff check . --exclude migrations
uv run ruff format --check . --exclude migrations
uv run complexipy . --max-complexity-allowed 10 --exclude migrations --exclude tests
uv run mypy
uv run pytest
uv run python manage.py makemigrations --check --dry-run

# Frontend (from frontend/)
npm run lint
npm run typecheck
npm run format:check
npm test
```

**Pull requests:** into `main`, with `Closes #N`, a summary and how you tested it. `main` is protected: CI must pass and a
teammate must approve.

**AI usage:** every AI-assisted change needs an entry in [`AI_USAGE_LOG.md`](AI_USAGE_LOG.md): the exact prompt, what
the AI produced, what you changed and how you verified it. This is graded, so don't skip it.

---

## 7. CI/CD Pipeline at a Glance

| Workflow | Trigger | What it does |
| --- | --- | --- |
| `ci.yml` | Pull requests into `main`, `testing`, `qa`, `production`; pushes to those and to `feature/**`, `bugfix/**`, `hotfix/**`, `release/**`, `refactor/**`, `docs/**`, `chore/**` | Ruff, complexity caps, mypy, migration checks (including undoing and reapplying every app's migrations), pytest with an 85% coverage gate, ESLint, TypeScript, Prettier, Jest, Playwright E2E and accessibility, Docker Compose smoke test, TruffleHog secret scan, `uv audit` / `npm audit`, dependency review |
| `deploy.yml` | Pushes to `production` | Re-runs CI, builds production images, waits for a reviewer's approval, deploys to <https://questlogstats.me>, and rolls back automatically if health checks fail |
| `release-image.yml` | `v*` tags | Builds versioned images and publishes a GitHub Release |

If the dependency-review or audit step fails, it's usually a newly disclosed vulnerability: read the advisory in the CI
log before overriding anything. Deployment details are in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

---

## 8. First-Week Checklist

- [ ] Root `npm install` done, and a test commit message is checked by commitlint
- [ ] Stack running with `docker compose up --build`, demo data loaded, signed in as the demo user
- [ ] Backend tests and frontend tests run locally
- [ ] Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and skimmed one app end to end (model → service → view → test)
- [ ] Opened a small first pull request (a docs fix counts), with an AI usage log entry if you used AI
- [ ] Access to Jira, Confluence and the GitHub organization

---

## 9. Where to Go Next

- [Project README](README.md) — architecture overview, running the stack, tests, workflow and contribution guide
- [Backend README](backend/README.md) — backend setup, commands, background tasks and API reference
- [Frontend README](frontend/README.md) — frontend setup, scripts, structure and testing
- [Architecture](docs/ARCHITECTURE.md) — UML class diagrams, ERDs, sequence diagrams and CI/CD
- [Deployment](docs/DEPLOYMENT.md) — production pipeline, server, backups and rollbacks
- [Security audit](docs/SECURITY_AUDIT.md) — OWASP Top 10 review and open items
- [Confluence](https://cs598spring2026.atlassian.net/wiki/spaces/SD/overview)
- [Jira](https://cs598spring2026.atlassian.net/jira/software/projects/KAN/list) — all issues in the KAN project

If something in this guide is out of date, that's a docs bug: open an issue and it'll be fixed like any other bug.

---

## 10. Getting Help

- Ask questions as GitHub Issues (with a suitable label) so the answers stay findable for the whole team.
- For a failing CI run, link the run in the issue or pull request and paste the failing step's log.
