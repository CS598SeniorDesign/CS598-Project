# QuestLog Frontend

The QuestLog web app, built with **Next.js 16 (App Router), React 19, TypeScript and Tailwind CSS**. It renders every
page, and its server forwards API calls to the Django backend so the browser only ever talks to one origin.

> **Next.js 16 note:** this version has breaking changes from older Next.js releases. Check the guides in
> `node_modules/next/dist/docs/` before relying on older examples (see [`AGENTS.md`](AGENTS.md)).

## Table of Contents

- [How the Frontend Fits Together](#how-the-frontend-fits-together)
- [File Structure](#file-structure)
- [Getting Started](#getting-started)
  - [Running with Docker Compose](#running-with-docker-compose)
  - [Running Without Docker](#running-without-docker)
  - [Environment Variables](#environment-variables)
- [Usage](#usage)
  - [npm Scripts](#npm-scripts)
  - [Pages](#pages)
  - [Unit Tests](#unit-tests)
  - [E2E and Accessibility Tests](#e2e-and-accessibility-tests)
  - [Docker Images](#docker-images)
- [Contributing to the Frontend](#contributing-to-the-frontend)

## How the Frontend Fits Together

```mermaid
sequenceDiagram
    participant B as Browser
    participant N as Next.js server (:3000)
    participant D as Django backend (INTERNAL_API_URL)
    B->>N: GET /library (page)
    N-->>B: HTML + client components
    B->>N: GET /csrf/ and /_allauth/browser/v1/auth/session
    N->>D: forwarded (rewrites in next.config.ts)
    D-->>B: session + csrf_token cookies
    B->>N: GET /api/v1/library/ (cookies sent automatically)
    N->>D: forwarded
    D-->>N: JSON
    N-->>B: JSON, rendered by the page
```

- Pages call **relative** URLs (`/api/v1/...`, `/_allauth/...`, `/csrf/`). [`next.config.ts`](next.config.ts) rewrites
  them to `INTERNAL_API_URL`, so session and CSRF cookies stay on the frontend's origin.
- Sign-in, sign-up, email verification and MFA use django-allauth's headless browser API (`/_allauth/browser/v1/...`).
- Requests that change data send the `csrf_token` cookie's value in the `X-CSRFToken` header.
- `/analytics` and `/mfa-setup` are behind feature flags read on the server
  ([`lib/requireFeature.ts`](lib/requireFeature.ts)).

## File Structure

```text
frontend/
├── app/                      # App Router: one folder per route (page.tsx), plus layout.tsx, globals.css
│   ├── api/health/route.ts   # GET /api/health, used by the Docker healthcheck
│   ├── analytics/            # Player statistics (layout.tsx gates it behind FEATURE_ANALYTICS)
│   ├── community/            # Friends, groups, game nights, feed (route-specific components/ inside)
│   ├── login/, signup/, account/verify-email/, mfa-setup/, settings/   # Accounts and security
│   └── ...                   # about, avatar-selection, chat, games, library, profile, recommendations
├── components/               # Shared React components, grouped by feature, with their tests alongside
│   ├── chat/  games/  layout/  library/  ratings/  recommendations/  stats/  theme/  ui/
├── lib/                      # API clients and helpers (api.ts, library.ts, ratings.ts, analytics.ts,
│                             # recommendations.ts, decisionChart.ts, featureFlags.ts, requireFeature.ts) + tests
├── types/                    # Shared TypeScript declarations
├── public/                   # Static assets: avatars, group images, illustrations
├── style/                    # Extra stylesheets (auth.css)
├── e2e/                      # Playwright specs, global setup/teardown, Docker helpers
├── Dockerfile                # Stages: base, deps, dev (next dev), builder (next build --webpack), runner (production)
├── next.config.ts            # Security headers, standalone output, API rewrites to INTERNAL_API_URL
├── eslint.config.mjs         # ESLint (Next.js rules + SonarJS cognitive complexity cap of 10)
├── jest.config.ts            # Jest (jsdom) via next/jest
├── jest.setup.ts             # Loads @testing-library/jest-dom matchers
├── playwright.config.ts      # Desktop and mobile Chromium projects, dev server on port 3100
├── tailwind.config.js, postcss.config.js, tsconfig.json
├── .env.example              # Template for frontend/.env
└── package.json              # Dependencies and npm scripts
```

## Getting Started

### Running with Docker Compose

The usual way to work on the frontend is the full stack from the repository root (see the
[root README](../README.md#getting-started)):

```bash
cp frontend/.env.example frontend/.env
docker compose up --build
```

The `frontend` service runs `next dev` on <http://localhost:3000> with `frontend/` bind-mounted, so edits reload
immediately. `node_modules` and `.next` live in Docker volumes; after changing `package.json`, run
`docker compose up --build`.

### Running Without Docker

You need Node.js 24 (the version CI uses) and a backend running on <http://localhost:8000> (for example
`docker compose up -d db redis backend` from the repository root).

```bash
cd frontend
npm ci
cp .env.example .env
# Point the proxy at the backend on your machine instead of the Compose service name:
#   INTERNAL_API_URL=http://localhost:8000
npm run dev
```

Open <http://localhost:3000>.

### Environment Variables

The frontend reads these from `frontend/.env`:

| Variable | Used for | Notes |
| :--- | :--- | :--- |
| `INTERNAL_API_URL` | Where `next.config.ts` forwards `/api/*`, `/_allauth/*` and `/csrf/` | `http://backend:8000` in Docker Compose, `http://localhost:8000` outside Docker (also the default when unset). Production images fix it at build time (`--build-arg INTERNAL_API_URL=...`). |
| `FEATURE_ANALYTICS` | Shows `/analytics` | Must be exactly `true`; otherwise the page returns 404 |
| `FEATURE_MFA_SETUP` | Shows `/mfa-setup` | Must be exactly `true`; otherwise it redirects to `/login` |

Feature flags are read on the server for each request, so changing one only needs a restart. `.env.example` also lists
`NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_APP_NAME`, `SECURE_COOKIES`, `ACCESS_TOKEN_MAX_AGE` and
`REFRESH_TOKEN_MAX_AGE`; the app does not currently read them. Never commit a real `.env` or `.env.local`.

## Usage

### npm Scripts

Run from `frontend/` (or add `--prefix frontend` from the repository root):

| Command | What it does |
| :--- | :--- |
| `npm run dev` | Development server with hot reload on port 3000 |
| `npm run build` / `npm start` | Production build and server (the Docker image builds with `next build --webpack`) |
| `npm run lint` | ESLint, including the SonarJS cognitive-complexity cap of 10 |
| `npm run typecheck` | TypeScript check (`tsc --noEmit`) |
| `npm run format` / `npm run format:check` | Format with Prettier / check formatting |
| `npm test` / `npm run test:watch` | Jest unit tests / watch mode |
| `npm run test:coverage` | Jest with a coverage report in `coverage/` (what CI runs) |
| `npm run e2e` / `npm run e2e:headed` | Playwright E2E tests / with a visible browser |
| `npm run a11y` | Playwright axe-core accessibility suite only |

### Pages

| Route | Page |
| :--- | :--- |
| `/` | Landing page |
| `/dashboardPpt` | Signed-in dashboard: recently played, calendar, recent plays, community feed (reached after sign-in and avatar selection) |
| `/login`, `/signup`, `/account/verify-email/[key]` | Sign-in (including the MFA code step), registration, email verification |
| `/mfa-setup`, `/settings` | Authenticator setup, account and security settings |
| `/avatar-selection`, `/profile`, `/profile/edit`, `/profile/[userId]` | Profiles |
| `/games/search`, `/games/[id]` | Search the BoardGameGeek catalog, game details |
| `/library` | Owned games and wishlist, BGG collection import |
| `/recommendations` | Game recommendations and decision chart |
| `/analytics` | Play statistics (feature-flagged) |
| `/community`, `/chat` | Friends, groups, game nights, activity feed; direct messages |
| `/about` | About page |

### Unit Tests

Unit tests use **Jest** and **React Testing Library** and sit next to the code they test as `*.test.ts(x)`, in `app/`,
`components/` and `lib/`. They mock `fetch` and `next/navigation`, so no backend is needed:

```bash
npm test                   # all tests
npx jest app/login         # one folder or file
npm run test:coverage      # with coverage, as CI runs it
```

### E2E and Accessibility Tests

Playwright tests in `e2e/` run against a real backend. Global setup starts PostgreSQL, Redis and Django with Docker
Compose, loads deterministic data (`manage.py seed_e2e`) and starts `next dev` on port 3100. Docker must be running.

```bash
npx playwright install --with-deps chromium   # once
npm run e2e
npm run a11y
```

The HTML report is written to `playwright-report/` (created on the first run, not committed); open it with
`npx playwright show-report`. See the [root README](../README.md#e2e-and-accessibility-tests) for how CI runs these.

### Docker Images

The [`Dockerfile`](Dockerfile) has a `dev` stage (used by Docker Compose) and a `runner` stage (the production image,
built with `next build --webpack` and run as a non-root user with `node server.js`). To build and run the production
image from the repository root:

```bash
docker build -t questlog-frontend --target runner ./frontend
docker run --rm -p 3000:3000 questlog-frontend
```

`.dockerignore` keeps `node_modules`, `.next`, local `.env` files and coverage output out of the build context.

## Contributing to the Frontend

Follow the project-wide [contribution guide](../README.md#contributing) (issues, branch names, Conventional Commits,
pull requests, AI usage log). For frontend changes:

- **Before pushing**, run what CI runs: `npm run lint`, `npm run typecheck`, `npm run format:check` and
  `npm run test:coverage`. Run `npm run e2e` when you change a user journey covered in `e2e/`.
- **Add tests with new behaviour**, next to the component or helper (`Component.test.tsx`). Mock network calls; don't
  call a real backend from unit tests.
- **Put API calls in `lib/`**, not in components, and send the CSRF header on requests that change data.
- **Keep components small.** ESLint fails any function over a cognitive complexity of 10; split it rather than
  disabling the rule.
- **Gate unfinished pages** behind a flag: add it to `FEATURE_FLAGS` in `lib/featureFlags.ts` and call
  `await requireFeature("<name>")` from the route's `layout.tsx`.
- **Accessibility:** use real labels (`aria-label` or `<label>`) and roles, which the tests query by; the axe-core suite
  runs in CI.
- **Dependencies:** commit `package-lock.json` with any `package.json` change, and check
  `npm audit --omit=dev --audit-level=moderate`, which fails CI.
