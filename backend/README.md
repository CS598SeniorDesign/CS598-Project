# QuestLog Backend

The QuestLog API: **Django 6 and Django REST Framework** on Python 3.12, with PostgreSQL (pgvector), Redis, Celery
background workers, django-allauth (headless) for accounts and MFA, and a recommendation engine. Dependencies are
managed with [`uv`](https://docs.astral.sh/uv/).

## Table of Contents

- [QuestLog Backend](#questlog-backend)
  - [Table of Contents](#table-of-contents)
  - [How a Request Flows](#how-a-request-flows)
  - [File Structure](#file-structure)
  - [Getting Started](#getting-started)
    - [Running with Docker (Recommended)](#running-with-docker-recommended)
    - [Running Without Docker](#running-without-docker)
    - [Environment Variables](#environment-variables)
  - [Dependencies](#dependencies)
    - [Adding Dependencies](#adding-dependencies)
    - [The `psycopg2` / `psycopg2-binary` Split](#the-psycopg2--psycopg2-binary-split)
    - [Updating `uv.lock`](#updating-uvlock)
  - [Usage](#usage)
    - [Management Commands](#management-commands)
    - [Database Migrations and Rollbacks](#database-migrations-and-rollbacks)
    - [Demo Data and Admin Access](#demo-data-and-admin-access)
    - [Tests, Linting and Type Checks](#tests-linting-and-type-checks)
    - [Health Endpoints](#health-endpoints)
    - [Feature Flags](#feature-flags)
    - [Logging and Monitoring](#logging-and-monitoring)
    - [Background Tasks (Celery)](#background-tasks-celery)
  - [API Reference](#api-reference)
    - [Library and Wishlist API](#library-and-wishlist-api)
    - [Community API](#community-api)
    - [Chat API](#chat-api)
    - [Analytics API](#analytics-api)
    - [Recommendation Engine](#recommendation-engine)
  - [Contributing to the Backend](#contributing-to-the-backend)

## How a Request Flows

```mermaid
flowchart TD
    req(["HTTP request from the Next.js proxy"]) --> mw["Middleware<br/>security headers, sessions, CSRF,<br/>RequestContextMiddleware (request ID, access log)"]
    mw --> urls["config/urls.py<br/>/api/v1/... · /_allauth/... · /health/ · /ready/"]
    urls --> view["DRF view or viewset (app/views.py)"]
    view --> perms{"Permissions and throttles<br/>FeatureFlagPermission → IsAuthenticated → object checks"}
    perms -- "denied" --> err(["404 / 401 / 403 / 429"])
    perms -- "allowed" --> ser["Serializer validates input"]
    ser --> svc["Service / model methods (app/services.py, models.py)"]
    svc --> db[("PostgreSQL + pgvector")]
    svc --> cache[("Redis cache")]
    svc -- "slow work: apply_async" --> broker[("Redis broker")]
    broker --> worker["Celery worker (app/tasks.py)"]
    worker --> bgg["BoardGameGeek XML API"]
    worker --> db
    svc --> resp(["JSON response"])
```

Views stay thin: they check permissions, validate input with a serializer, and call a service class or model method
where the business logic lives. Anything slow or scheduled (BGG imports, recommender training) runs in Celery.

## File Structure

```text
backend/
├── config/            # Project configuration
│   ├── settings.py    #   Single settings module, configured from environment variables (django-environ)
│   ├── urls.py        #   Root URLs: /api/v1/ (each app), /_allauth/, /csrf/, /health/, /ready/, /metrics/, /admin/
│   ├── celery.py      #   Celery app
│   └── gunicorn.conf.py, asgi.py, wsgi.py
├── core/              # Shared code: health and readiness views, middleware, structured logging, metrics,
│                      #   feature flags, permissions, pagination, throttles, error tracking (Sentry), seed commands
├── users/             # Custom email-based User model, roles, allauth adapter, account/security signals
├── catalog/           # Board game catalog cached from BoardGameGeek (bgg_client.py), search, refresh tasks
├── tracking/          # Library and wishlist, ratings, play sessions; BGG play and collection imports (tasks.py)
├── profiles/          # Player profiles, avatars and cover images, privacy settings, player tags
├── community/         # Friends, friend requests, groups, game nights (events), RSVPs, feed, trending;
│                      #   direct messages ("Weeple chat": chat_*.py)
├── analytics/         # Player summaries, head-to-head records, group statistics, relationship tags
├── recommendations/   # Content-based, collaborative and embedding recommenders, evaluation, experiment tracking
├── conftest.py        # Pytest fixtures shared by every app (e.g. all feature flags on)
├── entrypoint.sh      # Container start: sync deps (dev), wait for the database, migrate, then run the command
├── Dockerfile         # Stages: base, dev (runserver), builder, production (Gunicorn, non-root)
├── manage.py
├── pyproject.toml     # Dependencies and all tool configuration (Ruff, mypy, pytest, coverage)
├── uv.lock            # Locked dependency versions
└── .python-version    # Python 3.12
```

Most apps follow the same layout: `models.py`, `serializers.py`, `services.py` (business logic), `views.py`, `urls.py`,
`tasks.py` (Celery), `admin.py`, `migrations/`, and tests as `tests.py` or `test_*.py` files next to the code.

## Getting Started

### Running with Docker (Recommended)

The backend normally runs as part of the Docker Compose stack in the repository root (see the
[root README](../README.md#getting-started)):

```bash
cp .env.example .env        # from the repository root; set DEBUG=True and ADMIN_ENABLED=True for local work
docker compose up --build
```

The `backend` container runs Django's `runserver` on <http://localhost:8000> with `./backend` bind-mounted, so code
changes reload immediately. On start, `entrypoint.sh` installs any dependencies added to `uv.lock`, waits for
PostgreSQL and applies migrations. Run commands inside it with:

```bash
docker compose exec backend python manage.py <command>
docker compose exec backend uv run pytest
```

### Running Without Docker

You need Python 3.12, `uv`, PostgreSQL 17 with the pgvector extension, and Redis. On macOS:
`brew install postgresql@17 pgvector redis`. Alternatively, start only those services from Docker:
`docker compose up -d db redis` (from the repository root).

```bash
cd backend
uv sync                          # creates .venv with the dev dependencies
cp ../.env.example .env          # then edit it (see Environment Variables)
uv run python manage.py check
uv run python manage.py migrate
uv run python manage.py runserver
```

In VS Code, select the interpreter at `backend/.venv/bin/python`; the workspace settings point Pylance at it.

To run background tasks without Docker, start a worker in another terminal:
`uv run celery -A config worker --loglevel=INFO` (add `--pool=solo` on macOS), or set `CELERY_TASK_ALWAYS_EAGER=True`
to run tasks inline (development only).

### Environment Variables

The backend reads its settings from environment variables. There is one template, the repository root's
[`.env.example`](../.env.example):

- **In Docker Compose**, the root `.env` is passed to the containers.
- **Outside Docker**, copy it to `backend/.env` and change `DATABASE_HOST` and the host part of the `REDIS_*_URL`
  values from `db`/`redis` to `localhost`.

Values worth knowing:

| Variable | Notes |
| :--- | :--- |
| `DJANGO_SECRET_KEY` | Required; any long random string locally |
| `DEBUG` | `True` for local development. `manage.py seed` refuses to run without it |
| `ADMIN_ENABLED` | `/admin/` only exists when `True` (defaults to the value of `DEBUG`) |
| `DATABASE_ENGINE`, `DATABASE_NAME`, `DATABASE_USERNAME`, `DATABASE_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT` | Separate variables, not a `DATABASE_URL` |
| `REDIS_CACHE_URL`, `REDIS_SESSION_URL`, `REDIS_CELERY_URL` | Redis databases 0, 1 and 2 |
| `BGG_API_TOKEN` | BoardGameGeek XML API token |
| `FEATURE_ANALYTICS`, `FEATURE_BGG_SYNC`, `FEATURE_RECOMMENDATIONS` | See [Feature Flags](#feature-flags) |
| `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_PASSWORD` | Optional admin login recreated by `seed` |
| `LOGLEVEL`, `LOG_FORMAT`, `METRICS_TOKEN`, `RECOMMENDER_TRACKERS` | See [Logging and Monitoring](#logging-and-monitoring) |

Never commit a real `.env` file.

## Dependencies

`pyproject.toml` lists the dependencies and `uv.lock` pins the exact versions used by developers, Docker and CI. There
are no `requirements.txt` files.

| Group | Contents | Installed by |
| :--- | :--- | :--- |
| `dependencies` (base) | Everything Django needs at runtime | Every environment |
| `dev` dependency group | Ruff, mypy and stubs, pytest, complexipy, `psycopg2-binary`, … | `uv sync` (default), CI (`uv sync --group dev --locked`) |
| `prod` extra | `psycopg2` compiled from source | The production image (`uv sync --no-default-groups --extra prod`) |
| `monitoring` extra | MLflow and Weights & Biases | `uv sync --extra monitoring`, when needed |

```bash
uv sync            # base + dev
uv sync --no-dev   # base only
uv sync --locked   # fail instead of updating uv.lock if it is out of date
```

### Adding Dependencies

```bash
uv add <package>          # runtime dependency, e.g. uv add django-filter
uv add --dev <package>    # development-only, e.g. uv add --dev pytest-mock
```

Anything Django imports at runtime must be a base dependency: the production image doesn't install the `dev` group.

### The `psycopg2` / `psycopg2-binary` Split

The project uses two PostgreSQL drivers, and they must never be installed together:

- **`psycopg2-binary`** (`dev` group): a prebuilt wheel for local development and CI.
- **`psycopg2`** (`prod` extra): compiled from source in the production image. The Dockerfile's `builder` stage installs
  the compiler and PostgreSQL headers; the final image only gets the runtime library (`libpq5`).

Don't add `psycopg2-binary` to the base dependencies.

### Updating `uv.lock`

`uv add` and `uv remove` update `uv.lock` automatically; `uv lock` regenerates it by hand. Commit `pyproject.toml` and
`uv.lock` together: a stale lockfile fails `uv sync --locked` in CI and Docker builds. Dependabot opens weekly update
pull requests for the backend.

## Usage

Commands below are written for running outside Docker. Inside Docker, prefix them with `docker compose exec backend`
(for example `docker compose exec backend python manage.py seed`).

### Management Commands

| Command | What it does |
| :--- | :--- |
| `uv run python manage.py migrate` | Apply migrations |
| `uv run python manage.py seed` | Replace all data with synthetic demo data (needs `DEBUG=True`) |
| `uv run python manage.py seed_e2e` | Load the deterministic data the Playwright E2E tests use |
| `uv run python manage.py createsuperuser` | Create an admin login |
| `uv run python manage.py sync_site` | Set the Django `Site` domain used in account emails |
| `uv run python manage.py train_recommender` | Rebuild recommender models and game embeddings |
| `uv run python manage.py recommendation_report --days 7` | Like/dislike rates per recommendation strategy |

### Database Migrations and Rollbacks

Committed migration files are the schema history. After changing a model:

```bash
uv run python manage.py makemigrations
uv run python manage.py showmigrations --plan
```

Before opening a pull request, run the checks CI runs:

```bash
# Fails if a model change has no migration
uv run python manage.py makemigrations --check --dry-run

# Fails for unsafe or non-reversible migration operations
uv run python manage.py lintmigrations --include-apps catalog community profiles recommendations tracking users

# Fails if the database has unapplied migrations
uv run python manage.py migrate --check
```

Every migration must be reversible. To undo an app's migrations and reapply them:

```bash
uv run python manage.py migrate tracking zero   # also undoes migrations in other apps that depend on it
uv run python manage.py migrate
```

`core/test_migrations.py` undoes and reapplies each app's latest migration in the test suite, and CI's `backend-lint`
job rolls every app back to zero and reapplies it on a fully migrated database. To reset a Docker database completely,
run `docker compose down -v` from the repository root.

### Demo Data and Admin Access

```bash
uv run python manage.py seed
```

`seed` **deletes every user and game**, so it only runs with `DEBUG=True`. It creates users, games, libraries, ratings,
plays, recommendation settings, groups, game nights and friend requests. Sign in as `demo@questlog.local` /
`password123`. If `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD` are set, it also recreates that superuser;
otherwise run `uv run python manage.py createsuperuser`.

The Django admin is at <http://localhost:8000/admin/> when `ADMIN_ENABLED=True`.

### Tests, Linting and Type Checks

These are the checks the `backend-lint` and `backend-tests` CI jobs run:

```bash
uv run ruff check . --exclude migrations           # lint
uv run ruff format --check . --exclude migrations  # formatting (drop --check to fix)
uv run complexipy . --max-complexity-allowed 10 --exclude migrations --exclude tests  # cognitive complexity
uv run ruff check . --select C901 --exclude migrations                               # cyclomatic complexity
uv run mypy                                         # type check
uv run pytest                                       # tests
uv run pytest --cov=. --cov-report=term-missing     # tests with coverage (CI requires 85%)
uv audit                                            # known vulnerabilities in locked dependencies
```

- **mypy and pytest load Django settings**, so they need `backend/.env` (or the same variables in your shell). Without
  it, mypy stops with "Error constructing plugin instance of NewSemanalDjangoPlugin".
- **Tests need PostgreSQL with pgvector** at the configured `DATABASE_*` address. pytest creates a separate test
  database and reuses it between runs (`--reuse-db`); add `--create-db` after changing models.
- **Tests never need Redis or a Celery worker**: tests use local-memory caches, mock `apply_async`, or run tasks with
  `.apply()`.
- **mypy** runs in CI with `continue-on-error: true` for now; keep it at zero errors.

CI also uploads test logs and coverage reports as workflow artifacts, and posts a combined validation report to the
issues a pull request closes.

### Health Endpoints

Implemented in `core/views.py`:

- `GET /health/` — liveness: the process is up.
- `GET /ready/` — readiness: PostgreSQL and Redis are reachable. Returns 503 with `"error"` for a failing dependency
  (details go to the server log).

Both keep their trailing slash so Docker healthchecks and uptime monitors don't get redirected.

### Feature Flags

`FEATURE_ANALYTICS`, `FEATURE_BGG_SYNC` and `FEATURE_RECOMMENDATIONS` (in `settings.FEATURE_FLAGS`, off unless set)
hide the analytics endpoints, the BGG sync endpoints and the recommendation endpoints. A disabled feature returns 404,
even to anonymous users. To gate a view:

```python
from core.feature_flags import FeatureFlagPermission, feature_flag_permission


class RecommendationListView(APIView):
    feature_flag = "RECOMMENDATIONS"
    permission_classes = [FeatureFlagPermission, IsAuthenticated]  # flag first


# One action of a viewset:
@action(detail=False, methods=["post"], permission_classes=[feature_flag_permission("BGG_SYNC"), IsAuthenticated])
def sync(self, request): ...
```

Tests run with every flag on (`conftest.py`); `core/test_feature_flag_endpoints.py` checks each flag blocks its
endpoints.

### Logging and Monitoring

**Structured logs** (`core/structured_logging.py`, `core/middleware.py`). Every log line is one JSON object with
`timestamp` (UTC), `level`, `logger`, `message`, `request_id` and `user_id`, plus any fields passed with `extra=`:

```json
{"timestamp": "2026-11-01T20:24:52.272+00:00", "level": "WARNING", "logger": "questlog.request", "message": "GET /api/v1/recommendations/ 403", "request_id": "974fbe35...", "user_id": null, "method": "GET", "route": "api/v1/recommendations/", "status": 403, "duration_ms": 0.77}
```

- `RequestContextMiddleware` gives each request an ID, reusing a well-formed incoming `X-Request-ID` header and
  returning it in the response's `X-Request-ID` header. The request ID and the signed-in user's ID are attached to
  every log line written during the request. Both are `null` outside requests (management commands).
- The `questlog.request` logger writes one access line per request (INFO for 2xx/3xx, WARNING for 4xx, ERROR for 5xx).
  `/health/`, `/ready/` and `/metrics/` are not logged unless they fail.
- The `questlog.security` logger records sign-ins, failed sign-ins, sign-outs, sign-ups, password changes and resets,
  and MFA authenticators added, removed or failed (`core/signals.py`). Events identify users by ID only; failed
  sign-ins never log the email address that was tried.
- `LOGLEVEL` sets the level (default `info`). `LOG_FORMAT=text` switches to human-readable lines for local debugging.
- Never log emails, passwords, tokens or other personal data. Use `user_id` to identify users.

**Metrics** (`core/metrics.py`). `GET /metrics/` serves Prometheus metrics to callers sending
`Authorization: Bearer <METRICS_TOKEN>`; it returns 404 when `METRICS_TOKEN` is unset.

| Metric | What it measures |
| :--- | :--- |
| `questlog_http_requests_total`, `questlog_http_request_duration_seconds` | Requests and latency by method, URL pattern and status |
| `questlog_dependency_up` | Whether PostgreSQL and Redis passed the last `/ready/` check |
| `questlog_external_api_requests_total`, `questlog_external_api_request_duration_seconds` | BoardGameGeek API calls by endpoint and outcome |
| `questlog_security_events_total` | Security events by type (e.g. alert on a spike in `login_failed`) |
| `questlog_recommendation_requests_total` | Recommendation requests by requested and served strategy, fallback reason, and result cache hit/miss |
| `questlog_recommendation_compute_seconds` | Time to compute recommendations on a cache miss |
| `questlog_recommender_model_build_seconds` | Time to build the content model, collaborative model and embeddings |

The production image runs Gunicorn with `config/gunicorn.conf.py` and sets `PROMETHEUS_MULTIPROC_DIR`, so `/metrics/`
reports totals across all workers. To collect metrics locally, set `METRICS_TOKEN` in `.env` and start the optional
Prometheus container (configured in `monitoring/prometheus.yml`), then open <http://localhost:9090>:

```bash
docker compose --profile monitoring up
```

### Background Tasks (Celery)

Slow and scheduled work runs in [Celery](https://docs.celeryq.dev/) workers instead of web requests, with Redis
database 2 as the broker and result store. The app is defined in `config/celery.py`, and each Django app keeps its tasks
in `tasks.py`.

| Task | Runs | What it does |
| :--- | :--- | :--- |
| `tracking.tasks.sync_bgg_plays` | When a user calls `POST /api/v1/plays/sync/` | Imports the user's BGG plays. Retries up to 3 times (1, 2, 4 minutes apart) when BGG is down or rate limiting; client errors are not retried. |
| `tracking.tasks.sync_bgg_collection` | When a user calls `POST /api/v1/library/sync/` | Imports the games the user owns or wishlists on BGG. Retries every 15–120 seconds (about 9 minutes in all) while BGG prepares the collection, and on outages. |
| `tracking.tasks.purge_removed_library_items` | Daily, 02:30 UTC | Permanently deletes library and wishlist entries removed more than `LIBRARY_ITEM_RETENTION_DAYS` (default 90) ago |
| `recommendations.tasks.refresh_recommender_caches` | Every 30 minutes | Rebuilds the cached content and collaborative models before they expire, so requests rarely build them |
| `recommendations.tasks.train_recommender` | Daily, 03:00 UTC | `manage.py train_recommender`: models, pgvector embeddings, offline evaluation, experiment tracking |
| `recommendations.tasks.recommendation_report` | Mondays, 04:00 UTC | `manage.py recommendation_report --days 7` |

The schedule is `CELERY_BEAT_SCHEDULE` in `config/settings.py`. Scheduled tasks hold a lock while they run, so a slow
run is skipped by the next one rather than overlapped.

**Play sync API.** `POST /api/v1/plays/sync/` returns `202 Accepted` with a `task_id` and `status_url` (also in the
`Location` header) instead of waiting for the import. Poll `GET /api/v1/plays/sync/<task_id>/` for its `status`
(`queued`, `running`, `retrying`, `succeeded`, `failed`), `detail` message and number of plays `imported`. Each user has
at most one import queued or running; syncing again returns the same task. Only the user who started an import can see
its status, which is kept for 24 hours.

**Running it.** `docker compose up` starts three extra containers from the backend image:

- `celery-worker` runs tasks (2 processes). Celery does not reload on code changes, so run
  `docker compose restart celery-worker celery-beat` after editing tasks.
- `celery-beat` queues the scheduled tasks. Run exactly one beat, or every scheduled task is queued twice.
- `flower` is a web UI for workers, tasks, retries and failures at <http://localhost:5555> (bound to localhost only).
  Set `FLOWER_BASIC_AUTH=user:password` in `.env` to require a login. Flower also serves Prometheus metrics for tasks at
  `/metrics`.

These containers set `RUN_MIGRATIONS=false` so only the web container runs migrations. In production, the worker and
beat run from the production image with their command overridden:

```bash
celery -A config worker --loglevel=INFO
celery -A config beat --loglevel=INFO --schedule=/tmp/celerybeat-schedule
```

**Logs.** Workers write the same JSON log lines as the web app. A task queued during an API request keeps that
request's `request_id` and `user_id` and adds `task_id` and `task_name`, so you can follow an import from the request
that started it. The `questlog.tasks` logger records each task's start, finish (state and `duration_ms`) and failures
with stack traces.

## API Reference

Every endpoint is under `/api/v1/` and, unless noted, requires a signed-in session. Account endpoints (sign-up, sign-in,
email verification, password reset, MFA) are django-allauth's headless browser API under `/_allauth/browser/v1/`; its
OpenAPI specification is served at `/_allauth/openapi.html`. The [Bruno](https://www.usebruno.com/) collection in
`../bruno/` has a request for each endpoint.

### Library and Wishlist API

`/api/v1/library/` holds each user's owned games (`ownership=OWNED`) and wishlist (`WISHLISTED`), looked up by BGG ID.
Every user only sees their own entries.

| Endpoint | Purpose |
| :--- | :--- |
| `GET /library/` | List entries. Filters: `ownership`, `is_played`, `has_played`, `search`. Sort: `ordering=added_at\|name\|rating\|rank\|play_count\|last_played\|priority` (prefix `-` for descending; default `-added_at`; missing values sort last). |
| `POST /library/` | Add a game (`game_id`, optional `ownership`, `is_played`, `wishlist_priority`, `house_rules`). The game must already be in the catalog (`GET /games/{bgg_id}/` caches it). 409 if already added. |
| `GET/PATCH/DELETE /library/{bgg_id}/` | Read, change, or remove an entry. Removing soft-deletes it; re-adding within the retention period restores it. |
| `GET /library/summary/` | `owned`, `wishlisted`, `owned_unplayed`, `wishlisted_unplayed`, `total`. |
| `POST /library/sync/` → `GET /library/sync/{task_id}/` | Import the BGG collection in the background (202 + task ID, then poll), like `POST /plays/sync/`. Returns 404 when `FEATURE_BGG_SYNC` is off. |

**Played status.** Each entry reports `is_played` (the user's own flag, e.g. for games played before using QuestLog),
`play_count` and `last_played` (from the user's logged and imported plays), and `has_played` (either). Clients should
display `has_played`, so a logged play counts even if the user never set `is_played`.

**Wishlist priority.** `wishlist_priority` uses BoardGameGeek's scale: 1 must have, 2 love to have, 3 like to have,
4 thinking about it, 5 don't buy this. It can only be set on wishlisted entries and is cleared when a game moves to the
library.

**Pagination** is opt-in: pass `?page=` and/or `?page_size=` (default 50, max 200) to get
`{count, next, previous, results}`.

**BGG collection import** only adds information. Games owned or wishlisted on BGG are added, owned wins over
wishlisted, and BGG plays mark a game played. Existing entries can move from wishlist to library, become played, or gain
a priority, but nothing is ever downgraded, and house rules are untouched. Games the user removed in QuestLog are not
re-added. Games marked only as previously owned or for trade are skipped. Expansions are excluded. Games missing from
the catalog are fetched from BGG one at a time, so a large first import takes a while. Play and collection syncs share
the 3-per-minute BGG sync throttle.

`house_rules` is limited to 5,000 characters.

### Community API

The `community` app powers the community page. Users are always shown as `user_id` (a UUID string) and `display_name`,
never with their email address. Groups, events and players a user may not see answer **404**, the same as ones that
don't exist.

| Endpoint | Purpose |
| :--- | :--- |
| `GET /api/v1/friends/` | The user's friends (from `profiles`; Private-profile friends are left out) |
| `DELETE /api/v1/friends/{user_id}/` | End a friendship, for both users |
| `GET /api/v1/friend-requests/` | Pending requests: `incoming` and `outgoing` |
| `POST /api/v1/friend-requests/` | Send one (`user_id`). 201 when created, 200 if already pending, 200 `ACCEPTED` if that player had already asked you. Limited to 30 per hour |
| `POST /api/v1/friend-requests/{id}/accept/`, `/decline/` | Answer a request sent to you |
| `DELETE /api/v1/friend-requests/{id}/` | Withdraw a request you sent |
| `GET/POST /api/v1/groups/` | Your game groups; create one (`name`, `description`, optional friends in `member_ids`) |
| `GET/PATCH/DELETE /api/v1/groups/{id}/` | A group with its `members`; owner-only changes. Deleting a group also deletes its events and the plays logged for it |
| `POST /api/v1/groups/{id}/members/`, `DELETE .../members/{user_id}/`, `POST .../leave/` | Owner adds a friend or removes a member; members leave (the owner deletes instead) |
| `GET/POST /api/v1/events/` | Upcoming game nights (`?scope=past`, `?days=`, `?group_id=`); plan one (`title`, `starts_at` in the future, optional `description`, `location`, `game_id`, `group_id`) |
| `GET/PATCH/DELETE /api/v1/events/{id}/` | An event with everyone's `rsvps`; host-only changes |
| `POST /api/v1/events/{id}/rsvp/` | Answer `GOING`, `MAYBE` or `NOT_GOING` (replaces an earlier answer) |
| `GET /api/v1/community/feed/` | Plays and library/wishlist additions by you and your friends, newest first (`?limit=`, max 50) |
| `GET /api/v1/community/trending/` | Most played on QuestLog in the last `?days=` (default 7), topped up with BGG's top-ranked games |
| `GET /api/v1/community/summary/` | For notifications: pending friend requests, events in the next 7 days, and the next event |

**Who can see what.**

- Friend requests can be sent to anyone the player search shows: Public profiles, and Friends profiles of existing
  friends. Private profiles can't be asked.
- Groups are visible only to their members. Only the creator (owner) can change one, and members can only be added from
  the owner's friends. Friends with a Private profile can be added too: other members then see their display name.
- An event in a group is visible to the group's members. An event without a group is visible to its host and the host's
  friends.
- The feed leaves out friends with a Private profile.
- Trending uses everyone's plays in aggregate, so it reveals nothing about individual players.
- Inactive and deleted accounts are left out everywhere: group member lists and counts (a group whose owner left shows
  `owner: null`), RSVP lists and `going_count`, friend requests in both directions, and the events they host.

`manage.py seed` gives the demo login a group, two upcoming game nights and a pending friend request. The
`bruno/Community` folder exercises every endpoint.

### Chat API

Direct messages between players ("Weeple chat") live in `community/chat_*.py`. Who can message whom follows each
player's chat preferences, friendships and blocks.

| Endpoint | Purpose |
| :--- | :--- |
| `GET/PATCH /api/v1/chat/preferences/` | The user's chat settings, such as who can message them (`EVERYONE`, `FRIENDS` (default) or `NOBODY`) and the mature-language filter |
| `GET/POST /api/v1/chat/blocks/`, `DELETE /api/v1/chat/blocks/{user_id}/` | List, block (`user_id`) and unblock players. Existing conversation history stays visible |
| `GET /api/v1/chat/contacts/` | Search for players to message (`?search=`) |
| `GET/POST /api/v1/chat/conversations/` | The user's conversations, most recently active first (`?offset=`); open one with another player (`user_id`) |
| `GET /api/v1/chat/conversations/{id}/` | One conversation |
| `GET/POST /api/v1/chat/conversations/{id}/messages/` | Read messages (`?after=` for newer ones); send one (`body`, plus a `client_id` so a retried send isn't duplicated) |
| `POST /api/v1/chat/conversations/{id}/read/` | Mark messages read up to `message_id` |
| `POST /api/v1/chat/presence/` | Heartbeat showing the user is online |
| `GET /api/v1/chat/summary/` | `unread_count` and whether message notifications are on |

Conversations the user isn't part of answer 404. Read and write requests have their own rate limits.

### Analytics API

The `analytics` app computes statistics from logged plays. All endpoints return 404 when `FEATURE_ANALYTICS` is off.

| Endpoint | Purpose |
| :--- | :--- |
| `GET /api/v1/analytics/summary/` | The user's totals, win rate, most played games, top categories and plays per month for the last year |
| `GET /api/v1/analytics/head-to-head/{user_id}/` | The user's record against another player from sessions both played in, overall and per game |
| `GET /api/v1/analytics/groups/{group_id}/` | Statistics for one of the user's groups: totals, most played games, member leaderboard, sessions per month |
| `GET /api/v1/analytics/tags/` | Relationship tags (such as "Mortal Enemy" or "Sidekick") the user holds about friends, assigned automatically from games played together |

### Recommendation Engine

The `recommendations` app serves game recommendations at `GET /api/v1/recommendations/?strategy=<strategy>`.
`GET /api/v1/recommendations/options/` lists every strategy with its parameters, plus the choices for the decision
chart and onboarding form. All recommendation endpoints return 404 when `FEATURE_RECOMMENDATIONS` is off.

**Phase I: content-based filtering** (`recommendations/content.py`, pandas + scikit-learn). Each game becomes a TF-IDF
weighted vector of its categories, mechanics, and designers, plus scaled player counts, play time, and complexity (BGG
`averageweight`). A user's taste is built in the same space from games they rated, played, own, or reacted to, and from
their optional onboarding answers. Games are ranked by cosine similarity to that taste.

**Phase II: collaborative filtering** (`recommendations/collaborative.py`, Surprise SVD). A biased matrix factorization
learns user and game factors from every opted-in user's interaction scores (ratings, likes/dislikes, plays, ownership),
so a game can be recommended because players with similar histories enjoyed it even when it shares no tags with
anything the user played. Personalized rankings blend content and collaborative scores, trusting the collaborative
model more as it sees more of the user's activity (up to 60%). `players_like_you` uses the collaborative model alone.
It trains once there are at least 3 opted-in users and 10 interactions; until then, and for users it has not seen yet,
recommendations use Phase I alone.

**Phase III: advanced recommenders** (`recommendations/embeddings.py`, pgvector). Each game gets a 64-dimension hybrid
embedding: its content features and collaborative factors, reduced with truncated SVD. Embeddings are stored in the
`GameEmbedding` table behind an HNSW cosine index. `for_you` works in two stages: it retrieves the 200 unseen games
nearest the user's embedding (the like-weighted average of games they know, computed per request and never stored),
then ranks them by hybrid taste score plus embedding similarity. `similar_games?game_id=<bgg id>` returns a game's
nearest neighbors and uses no personal data. Embeddings are only built by `train_recommender`; until then both
strategies fall back to Phases I and II.

The database needs the pgvector extension. `docker-compose.yml` and CI use the `pgvector/pgvector:pg17` image, and
migration `recommendations/0002` runs `CREATE EXTENSION vector`. If your test database predates this change, run
pytest once with `--create-db`.

**Privacy.** Users start opted out (`PATCH /api/v1/recommendations/profile/` with `use_personal_data`). Strategies that
read a user's own data fall back to basic strategies (`popular`, then `top_rated`) until they opt in, and the response
explains why in `fallback_reason`.

**Feedback.** `POST /api/v1/recommendations/feedback/` with `game_id` and `sentiment` (`LIKE`/`DISLIKE`). Disliked
games are never recommended again, and both reactions feed the user's taste.

**Caching.** Results are cached in Redis per user for 10 minutes. Saving a library item, rating, play, feedback, or
setting clears that user's cache. The content model is cached for an hour, or until the catalog grows. The
collaborative model is cached for an hour, or until a user opts in or out, so an opted-out user's data stops shaping
other users' recommendations on the next request. Both are built on demand. Celery beat refreshes both every 30
minutes and runs the full `train_recommender` (models and stored game embeddings) nightly; see
[Background Tasks](#background-tasks-celery). An opted-out user's activity stays in the stored embeddings until the
next nightly run. To rebuild by hand (`--skip-embeddings` rebuilds only the cached models):

```bash
uv run python manage.py train_recommender
```

**Phase IV: monitoring** (`recommendations/evaluation.py`, `recommendations/experiments.py`, MLflow + Weights &
Biases).

- *Offline evaluation.* Each `train_recommender` run holds out 20% of opted-in users' interactions, trains the
  collaborative model on the rest, and measures RMSE, MAE, precision@10 and recall@10 on the held-out part (a game
  counts as liked at a score of 4 or more). The split is fixed, so a drop between runs means the model or data got
  worse, not that the split changed. `--skip-evaluation` skips it.
- *Online feedback.* `recommendation_report` counts likes and dislikes per strategy (each reaction records the strategy
  that produced it) and reports the like rate for each:

  ```bash
  uv run python manage.py recommendation_report --days 30
  ```

- *Experiment tracking.* Both commands send their run (model parameters, data sizes, build times, evaluation metrics or
  like rates) to every tracker in `RECOMMENDER_TRACKERS`: `log` (a JSON log line; the default), `mlflow` and `wandb`.
  MLflow and W&B are optional so the backend image stays small; install them with `uv sync --extra monitoring`. MLflow
  writes to `MLFLOW_TRACKING_URI` (for example `sqlite:///mlflow.db` locally, or an MLflow server's URL), under the
  `MLFLOW_EXPERIMENT_NAME` experiment. W&B defaults to `WANDB_MODE=offline`, which saves runs to disk without
  contacting W&B (upload later with `wandb sync`). Set `online` and `WANDB_API_KEY` to send them straight away. A
  tracker that is missing or fails is logged and skipped, so tracking problems never stop the models from being
  rebuilt. Runs contain only configuration and aggregate numbers, never personal data.

Serving health (request volume, fallbacks, cache hit rate, latency, model build times) is in the Prometheus metrics
above.

## Contributing to the Backend

Follow the project-wide [contribution guide](../README.md#contributing) (issues, branch names, Conventional Commits,
pull requests, AI usage log). For backend changes:

- **Before pushing**, run the [checks CI runs](#tests-linting-and-type-checks) and the
  [migration checks](#database-migrations-and-rollbacks).
- **Adding an app:** `uv run python manage.py startapp <name>`, add it to `INSTALLED_APPS` in `config/settings.py`, give
  it a `urls.py`, and include that in `config/urls.py` under `API_PREFIX`. Add it to the `lintmigrations` app list in
  `.github/workflows/ci.yml` and to `testpaths` in `pyproject.toml`.
- **Keep views thin.** Put business logic in `services.py` or model methods; views check permissions, validate with a
  serializer and return the result.
- **Permissions:** use the shared classes in `core/permissions.py` (`IsOwnerOrModerator`) and `core/mixins.py`
  (`OwnedQuerysetMixin`) so users only see their own data. List `FeatureFlagPermission` first on flagged views.
- **Never hard-delete user data**: use the existing soft-delete fields (`deleted_at`) and managers.
- **Tests:** add tests next to the code (`test_*.py`) for new endpoints and services, including rejected input and
  permission checks. Coverage must stay at or above 85%. Mock BoardGameGeek (see `catalog/bgg_test_responses.py`); tests
  must not call the network.
- **Migrations:** commit one with every model change, make it reversible (give `RunPython`/`RunSQL` a reverse), and
  don't edit migrations that are already on `main`.
- **Types and complexity:** add type hints to new code; Ruff's cyclomatic and complexipy's cognitive complexity caps are
  10 per function, so split long functions rather than ignoring the rule.
- **Logging:** use the structured loggers and identify users by `user_id` only, never by email.
- **Docstrings:** follow the existing reStructuredText style (`:param:`, `:returns:`, `:raises:`).
