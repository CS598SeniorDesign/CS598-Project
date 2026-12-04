# QuestLog Validation Report — v1.0.0-RELEASE

This is the master test report for the final release. It compiles the unit, integration, end-to-end, performance,
security and accessibility results that show QuestLog works reliably, and links to the detailed log for each.

| | |
| :--- | :--- |
| **Release** | `v1.0.0-RELEASE` |
| **Code baseline** | `main` at `97b03fe` (December 3, 2026) |
| **Production** | <https://questlogstats.me> |
| **Final CI run** | _Fill in: link to the `ci.yml` run on the tagged commit_ |
| **Final deploy run** | _Fill in: link to the `deploy.yml` run that deployed this release_ |

> **How to complete this report:** the sections marked _Fill in_ need values from GitHub Actions after the release
> is tagged and deployed. Everything else was measured or verified on December 3, 2026 as described in each section.

---

## Summary

| Area | Tooling | Result | Gate | Detail |
| :--- | :--- | :--- | :--- | :--- |
| Backend unit and integration tests | pytest, pytest-django, real PostgreSQL + pgvector and Redis in CI | 623 tests | 85% line coverage, enforced in CI | [Backend tests](#backend-unit-and-integration-tests) |
| Frontend unit tests | Jest, Testing Library | **124 / 124 passed**, 88.0% statements, 89.3% lines | Must pass in CI | [Frontend tests](#frontend-unit-tests) |
| End-to-end journeys | Playwright, desktop Chromium + iPhone 13 | **8 / 8 cases passed** on both profiles | Must pass in CI | [QA log](QA_TEST_EXECUTION_LOG.md) |
| Accessibility (WCAG 2.1 AA) | axe-core via Playwright, manual review | **12 / 12 automated checks passed**; manual review partly pending | No serious/critical violations | [Accessibility log](ACCESSIBILITY_AUDIT_LOG.md) |
| Performance | k6 | **0.00% errors**, p95 45.08 ms at 10 VUs | p95 < 500 ms, errors < 1% | [Performance log](PERFORMANCE_BENCHMARK_LOG.md) |
| Security | OWASP Top 10 review, TruffleHog, Dependency Review, `uv audit`, `npm audit` | No secrets; no runtime CVEs at audit time | Secret scan and dependency checks block PRs | [Security audit](SECURITY_AUDIT.md) |
| Static analysis | Ruff, mypy, complexipy, ESLint + SonarJS, `tsc` | **All clean** | Complexity ≤ 10; lint and types must pass | [Static analysis](#static-analysis) |
| Migrations | `makemigrations --check`, `lintmigrations`, migrate-to-zero rollback | Pass in CI | Every migration reversible | [Migrations](#database-migrations) |
| Production smoke test | `deploy.sh` health gate, manual checks | _Fill in after deploy_ | Auto-rollback if unhealthy | [Production](#production-verification) |

---

## Backend unit and integration tests

- **Suite:** 623 tests across the Django apps (counted with `pytest --collect-only`):

  | App | Tests | App | Tests |
  | :--- | ---: | :--- | ---: |
  | tracking | 161 | core | 70 |
  | catalog | 91 | users | 42 |
  | analytics | 83 | profiles | 33 |
  | community | 72 | | |
  | recommendations | 71 | **Total** | **623** |

- **Integration coverage:** the API tests call the real URL routing, serializers, permissions and database through the
  DRF test client, so they verify the API response contracts and database transactions end to end. In CI they run
  against PostgreSQL 17 with pgvector and Redis service containers (`backend-tests` job). This includes 16 tests named
  as integration tests (for example `tracking/test_integration.py`), plus the account email flow
  (`users/test_email.py`: sign-up queues a verification email on the email queue) and the Sentry setup
  (`core/test_error_tracking.py`: production options accepted, email data scrubbed from error reports).
- **Coverage gate:** `pytest --cov --cov-fail-under=85` in CI. The build fails below 85% line coverage.
- **Result on the release commit:** _Fill in from the `Backend unit tests` job: passed/failed counts and total coverage
  (the job uploads `backend-test-output.txt` and `coverage.xml`)._

Run locally: `docker compose exec backend uv run pytest` (see [README](../README.md#tests-linting-and-audits)).

## Frontend unit tests

Measured on December 3, 2026 at the baseline commit with `npx jest --coverage`:

| Metric | Result |
| :--- | :--- |
| Test suites | 19 / 19 passed |
| Tests | 124 / 124 passed |
| Statements | 87.97% (885 / 1006) |
| Branches | 76.68% (559 / 729) |
| Functions | 88.55% (294 / 332) |
| Lines | 89.27% (816 / 914) |

Run locally: `npm run test:coverage --prefix frontend`.

## End-to-end tests

Playwright runs the primary user journeys against a real backend started with Docker Compose, on desktop Chromium and
iPhone 13 emulation. All 8 cases (QA-001 to QA-008: navigation, sign-up validation and errors, login failures, catalog
search, library filtering, mobile viewport) pass on both profiles, with no open defects. Full case list, severities and
status: [QA_TEST_EXECUTION_LOG.md](QA_TEST_EXECUTION_LOG.md). CI uploads the HTML report as `e2e-test-report`.

**Result on the release commit:** _Fill in from the `Frontend E2E` job._

## Accessibility

- **Automated:** 12 / 12 axe-core and keyboard checks pass across desktop and mobile, with no serious or critical
  violations (color contrast, labels and accessible names).
- **Manual:** focus visibility (A11Y-003), screen-reader structure (A11Y-005) and error announcements (A11Y-006) are
  recorded as pending manual review in [ACCESSIBILITY_AUDIT_LOG.md](ACCESSIBILITY_AUDIT_LOG.md). Record the results
  there before the release is signed off.

## Performance

k6 load test (`performance/k6/health-load.js`) against the backend's liveness and readiness endpoints, 10 virtual users
for 30 seconds, on the local Docker stack:

| Requests | Throughput | p95 | Max | Errors | Thresholds |
| ---: | ---: | ---: | ---: | ---: | :--- |
| 600 | 19.38 req/s | 45.08 ms | 113.35 ms | 0.00% | Passed (p95 < 500 ms, p99 < 1 s, errors < 1%) |

These are local baseline numbers, not a production capacity guarantee. Details:
[PERFORMANCE_BENCHMARK_LOG.md](PERFORMANCE_BENCHMARK_LOG.md).

## Security

- **Every pull request:** TruffleHog secret scan (pinned to v3.99.7), GitHub Dependency Review (blocks new CVEs),
  `uv audit`, `npm audit` on runtime dependencies, and Dependabot updates.
- **OWASP Top 10 audit:** [SECURITY_AUDIT.md](SECURITY_AUDIT.md) (October 8, 2026). Items from that audit's open list
  that have been fixed since, verified on December 3, 2026:
  - Feature flags are enforced on the API and pages, with tests that switch each one off
    (`core/test_feature_flag_endpoints.py`).
  - The `seed` command refuses to run unless `DEBUG` is on (`core/tests.py::SeedCommandSafetyTest`).
  - The TruffleHog install is pinned to a release version.
  - The login page completes the MFA challenge (`frontend/app/login/page.tsx`).
  - Authentication and account events are logged and counted (`core/signals.py`, `questlog_security_events_total`).
  - Library items and users are soft-deleted (`deleted_at`) rather than hard-deleted.
- **Production hardening:** HTTPS only through Caddy (Let's Encrypt), HSTS, `/admin`, `/ready/` and `/metrics/`
  blocked publicly, secrets only in the server's `.env`, non-root containers, and Sentry configured without personal
  data (`send_default_pii=False`, email fields scrubbed, covered by `core/test_error_tracking.py`).
- **Still open:** no Content-Security-Policy header yet, and GitHub Actions are pinned by version rather than commit
  SHA. Both are tracked in [SECURITY_AUDIT.md](SECURITY_AUDIT.md#issues-to-file).

## Static analysis

Verified on December 3, 2026 at the baseline commit:

| Check | Result |
| :--- | :--- |
| Ruff lint and format (backend) | Clean |
| mypy (backend) | No issues in 158 source files |
| complexipy and Ruff C901 (complexity ≤ 10) | Enforced in CI |
| ESLint, including `complexity` and `sonarjs/cognitive-complexity` ≤ 10 | Clean |
| TypeScript (`tsc --noEmit`) | Clean |
| Prettier | Enforced in CI |

## Database migrations

CI checks that every model change has a migration (`makemigrations --check`), lints migrations for unsafe operations
(`lintmigrations`), and migrates each app to zero and back to prove every migration can be rolled back.

## Production verification

After `v1.0.0-RELEASE` is deployed, record these results:

| Check | How | Result |
| :--- | :--- | :--- |
| Release healthy on the server | The Deploy run's last step prints `Deployed sha-…` (`deploy.sh` waits for backend, workers and frontend to be healthy and `/ready/` to pass) | _Fill in_ |
| Public site and certificate | `https://questlogstats.me` loads with a valid Let's Encrypt certificate; `http://` redirects to `https://` | _Fill in_ |
| Liveness probe | `https://questlogstats.me/health/` returns 200 | _Fill in_ |
| Sign-up and email verification | A new account receives the verification email and can log in after verifying | _Fill in_ |
| Error monitoring | A test event reaches Sentry (see [DEPLOYMENT.md](DEPLOYMENT.md#monitoring)) | _Fill in_ |
| Uptime monitoring | UptimeRobot monitor on `/health/` is up | _Fill in_ |
| Backups | `scripts/backup-db.sh` uploads the database dump and uploaded files | _Fill in_ |
| Runnable artifact | The GitHub Release for `v1.0.0-RELEASE` has the images and `questlog-v1.0.0-RELEASE-deploy.tar.gz` | _Fill in_ |

## Known limitations

- Manual accessibility review (keyboard focus and screen reader) is pending, as noted above.
- Performance was measured on a local Docker stack, not on the production server.
- Password-reset emails link to a frontend page that doesn't exist yet (see [DEPLOYMENT.md](DEPLOYMENT.md#known-gaps)).
