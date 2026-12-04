# Deploying QuestLog

QuestLog runs at **<https://questlogstats.me>** on a single Docker server, live since December 4, 2026. This page
explains how code gets there and how to keep the deployment healthy. It assumes the accounts and the server are already
set up. The results of the first production deployment are recorded in
[VALIDATION_REPORT.md](VALIDATION_REPORT.md#production-verification).

- [The pipeline](#the-pipeline)
- [What runs on the server](#what-runs-on-the-server)
- [Where configuration lives](#where-configuration-lives)
- [Services outside the repository](#services-outside-the-repository)
- [Maintenance](#maintenance)
  - [Running a release on one machine](#running-a-release-on-one-machine)
- [Troubleshooting](#troubleshooting)
- [Known gaps](#known-gaps)

## The pipeline

```text
 feature/* ──PR──▶ main ──PR──▶ qa ──PR──▶ production ──push──▶ Deploy workflow
                    │            │              │                    │
                   CI           CI         CI + promotion check      ├─ CI (full suite)
                                                                     ├─ build images ──▶ GitHub Container Registry
                                                                     ├─ wait for a reviewer's approval
                                                                     └─ SSH ──▶ server: scripts/deploy.sh
                                                                                  └─ health checks, auto-rollback
```

**Only the `production` branch deploys**, and only after a reviewer approves. There is no staging environment: `qa` is
where changes are checked before they're promoted.

1. **Promotion.** Code moves `main` → `qa` → `production`, each step through a pull request. The **Promotion path**
   check (in `ci.yml`) fails a pull request into `qa` that doesn't come from `main`, or into `production` that doesn't
   come from `qa`. Branch rules block direct pushes to all three.
2. **Deploy starts.** Merging into `production` starts `.github/workflows/deploy.yml`, which runs these jobs:

   | Job | What it does |
   | :--- | :--- |
   | `plan` | Refuses to run on any branch other than `production`. Works out the commit and the image tag (`sha-<12 chars>`). |
   | `promotion` | Checks that the production commit's code (its git tree) is identical to a commit on `qa` and a commit on `main` that both passed CI. Code that skipped a branch or was changed along the way is refused. |
   | `ci` | Runs the whole of `ci.yml` again on the production commit, including the **Production gate**. |
   | `build` | Builds the backend and frontend production images (ARM by default) and pushes them to GHCR. |
   | `deploy` | Pauses until a reviewer approves the `production` environment (you can't approve your own run). It then copies `deploy/` to the server and runs `scripts/deploy.sh <tag>`. If `SENTRY_AUTH_TOKEN` is set, it also records the release in Sentry. |

3. **On the server**, `scripts/deploy.sh` pulls the new images and restarts the stack. It then waits until the
   backend, both Celery workers and the frontend report healthy and Django's `/ready/` check passes. If they don't
   within 5 minutes, it switches back to the last healthy tag (saved in `.last-good-tag`), and the workflow run fails.
4. **Releases.** Pushing a `v*` tag (e.g. `v1.0.0-RELEASE`) runs `release-image.yml`. It builds x86 and ARM images
   tagged with the version and publishes a GitHub Release with the deployment files attached. It doesn't deploy
   anything.

### Files involved

| Path | Purpose |
| :--- | :--- |
| `.github/workflows/ci.yml` | Lint, tests, e2e, image builds, promotion-path and production gate. Also called by `deploy.yml`. |
| `.github/workflows/deploy.yml` | The production deployment described above. |
| `.github/workflows/release-image.yml` | Versioned release images and the GitHub Release. |
| `deploy/docker-compose.prod.yml` | The production stack. Runs prebuilt images; nothing is built on the server. |
| `deploy/Caddyfile` | HTTPS and routing: `/api/*`, `/_allauth/*`, `/health/`, `/static/*` go to Django; everything else goes to Next.js. `/admin`, `/ready/` and `/metrics/` return 404 to the public. |
| `deploy/.env.production.example` | Template for the server's `.env`. |
| `deploy/scripts/deploy.sh` | Deploys a tag, with health checks and automatic rollback. |
| `deploy/scripts/backup-db.sh` | Nightly backup of the database and uploaded files. |
| `deploy/scripts/restore-db.sh`, `restore-media.sh` | Restore from those backups. |
| `backend/entrypoint.sh` | On backend start: waits for the database, runs migrations and `sync_site`. |

## What runs on the server

The server is an Oracle Cloud Always Free ARM instance (Ubuntu 24.04). Everything lives in `/opt/questlog` and runs as
the `deploy` user.

| Service | Role |
| :--- | :--- |
| `caddy` | The only service with public ports (80/443). Gets and renews Let's Encrypt certificates automatically. |
| `frontend` | Next.js. |
| `backend` | Django and gunicorn. Runs migrations on start. |
| `celery-worker` | Background jobs: BGG imports, recommender training, cleanup. |
| `email-worker` | Sends verification and password-reset emails through Brevo SMTP, with retries. It's separate so emails aren't stuck behind long jobs. |
| `celery-beat` | Scheduler for nightly and weekly jobs. Exactly one must run. |
| `db` | PostgreSQL 17 with pgvector. |
| `redis` | Cache, sessions and the Celery broker. |
| `flower` | Optional Celery dashboard (`--profile tools`), reached only through an SSH tunnel. |

**Data lives in Docker volumes:**

- `postgres_data`: the database.
- `redis_data`: the cache, sessions and Celery queues.
- `media_data`: uploaded profile covers.
- `caddy_data`: the HTTPS certificates.

Volumes survive deploys and restarts. Never run `docker compose down -v`, which deletes them.

## Where configuration lives

| Where | What |
| :--- | :--- |
| GitHub → Settings → Environments → **`production`** | Required reviewers and "prevent self-review". Deploys allowed only from the `production` branch. Secrets: `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `SENTRY_AUTH_TOKEN`. Variables: `APP_DOMAIN`, `DEPLOY_PATH`, `SENTRY_ORG`, `SENTRY_PROJECT`. |
| GitHub → Settings → Secrets and variables → Actions → **Variables** | Optional `IMAGE_PLATFORMS` (default `linux/arm64`; use `linux/amd64` for an x86 server) and `BUILD_RUNNER`. |
| GitHub → Settings → **Rules** | Rulesets for `main`, `qa` and `production`: pull requests with approval, required checks (**CI summary**, test jobs, **Production images build**, and **Promotion path** on `qa`/`production`), and no force pushes. |
| Server: **`/opt/questlog/.env`** | Every runtime setting and secret: Django, database, Redis, SMTP, BGG, Sentry and backups. Readable only by `deploy` (`chmod 600`). Never committed. `.env.production.example` lists every key. |
| Server: `.image.env`, `.last-good-tag` | Written by `deploy.sh`. Don't edit them by hand. |

## Services outside the repository

| Service | Used for | Free-tier notes |
| :--- | :--- | :--- |
| Namecheap | The `questlogstats.me` domain | Free for the first year only. **Renew before it expires.** |
| Cloudflare | DNS: an `A` record pointing at the server, **DNS only** (grey cloud), so Caddy can get its own certificates | |
| Oracle Cloud | The server, plus Object Storage for backups | Always Free: 4 OCPUs / 24 GB RAM, 200 GB disk, 20 GB storage. Idle Free Tier instances can be reclaimed. |
| Brevo | SMTP relay on port 587 (Oracle blocks port 25) | 300 emails/day. The domain must stay authenticated (DKIM/DMARC records in Cloudflare). |
| GitHub | CI/CD and the image registry (GHCR) | Actions minutes are limited for private repositories. |
| Sentry | Backend errors, Celery failures and missed scheduled jobs | |
| UptimeRobot | Checks `https://questlogstats.me/health/` every 5 minutes | |
| BoardGameGeek | XML API token (`BGG_API_TOKEN`) | |

## Maintenance

All server commands below are run as the `deploy` user in `/opt/questlog`, using this shorthand:

```bash
C="docker compose -f docker-compose.prod.yml --env-file .env --env-file .image.env"
```

### Deploying and rolling back

- **Normal deploy:** merge `main` → `qa`, then `qa` → `production`, and approve the run under **Actions → Deploy**.
- **Redeploy the current production commit:** Actions → Deploy → Run workflow, branch `production`, image tag empty.
- **Roll back:** Actions → Deploy → Run workflow, branch `production`, with an earlier tag (`sha-…` or `v…`) from
  production's history. It still needs approval. In an emergency on the server, `scripts/deploy.sh --rollback`
  redeploys the last healthy tag without GitHub.
- **Hotfixes** follow the same path (`main` → `qa` → `production`). A commit made directly on `production` fails the
  promotion check.
- **Migrations** run while the old release may still be serving. Keep them backward compatible: add columns or tables
  in one release, and remove old ones in a later release.

### Changing settings

1. Edit `/opt/questlog/.env` on the server.
2. Apply the change with `$C up -d`, which recreates only the containers whose settings changed.
3. If you add a new setting, also add it to `deploy/.env.production.example` (and `.env.example` for development) in
   the same pull request.

Settings in `.env` aren't baked into the images, so changing one doesn't need a deploy.

Two rules for values in `.env`:

- **Image names are lowercase:** `BACKEND_IMAGE=ghcr.io/cs598seniordesign/questlog-backend`. Docker rejects capitals in
  image names, so the organization name can't be copied as GitHub shows it.
- **No `$` in values.** Docker Compose reads `$NAME` as a variable reference, warns `The "NAME" variable is not set`
  and drops that part of the value. Generate secrets with `openssl rand -base64 48 | tr -d '\n/+='`, which never
  produces `$`. For a third-party key that contains `$`, write it as `$$`, except in `DATABASE_*` and `BACKUP_*`
  values, which `backup-db.sh` reads directly: regenerate those instead.

Check the file after editing:
`$C config --quiet && echo OK` should print only `OK`, and `grep -n '=<' .env` should print nothing.

### Creating an admin account

Sign-in requires a verified email address, and `createsuperuser` doesn't create one, so mark it verified after
creating the account (replace the address):

```bash
$C exec backend python manage.py createsuperuser
$C exec backend python manage.py shell -c "
from allauth.account.models import EmailAddress
from users.models import User
u = User.objects.get(email__iexact='you@example.com')
EmailAddress.objects.update_or_create(user=u, email=u.email.lower(), defaults={'verified': True, 'primary': True})
"
```

The Django admin is off in production (`ADMIN_ENABLED=False`), so this account is only an elevated login on the site.
Use a normal account, created through **Sign Up**, for everyday use and demos.

### Rotating secrets

| Secret | How |
| :--- | :--- |
| Deploy SSH key | Generate a new key, add its public half to `/home/deploy/.ssh/authorized_keys`, update `DEPLOY_SSH_KEY`, then remove the old key from the server. |
| `DJANGO_SECRET_KEY` | Change it in `.env` and run `$C up -d`. Everyone is logged out. |
| Database or Redis password | The database password is set when the volume is created. Change it inside Postgres first (`ALTER USER … PASSWORD …`), then in `.env`. |
| Brevo, BGG, Sentry and backup keys | Create a new key in the service, update `.env` and run `$C up -d`, then revoke the old key. |
| Server replaced, or its IP changed | Update the Cloudflare `A` record, `DEPLOY_HOST` and `DEPLOY_KNOWN_HOSTS` (`ssh-keyscan -t ed25519 <ip>`). |

### Backups

`scripts/backup-db.sh` runs nightly from the `deploy` user's crontab:

```text
15 3 * * * /opt/questlog/scripts/backup-db.sh >> /opt/questlog/backups/backup.log 2>&1
```

Each run puts these in the backup bucket:

| Bucket path | Contents | Kept |
| :--- | :--- | :--- |
| `database/` | One compressed `pg_dump` per night. The newest 7 are also kept in `./backups` on the server. | `BACKUP_RETENTION_DAYS` (30) |
| `media/` | A mirror of uploaded profile covers. Only new or changed files are uploaded. | Always current |
| `media-deleted/<timestamp>/` | Covers deleted or replaced since the previous night's run | `BACKUP_RETENTION_DAYS` |

**Restoring:**

- **Database** (replaces all data): `sh scripts/restore-db.sh backups/<file>.dump`. For an older dump, first
  download it from the bucket into `./backups`; the command is in the script's header comment.
- **Uploaded covers:**
  - All of them: `sh scripts/restore-media.sh`.
  - Ones deleted or replaced before a given night's run: `sh scripts/restore-media.sh <timestamp>`, using a folder
    name from `media-deleted/`.
  - This only adds and overwrites files, so it's safe to run while the site is up.
- After restoring the database from an older dump, also run `restore-media.sh`. Then the covers that dump refers to
  are back, including ones deleted since.

**Checks:**

- Look at `backups/backup.log` now and then. Each night should end with "Uploaded files mirrored".
- Once per term, test a database restore into a scratch database, so production data isn't touched:

  ```bash
  $C exec -T db sh -c 'createdb -U $POSTGRES_USER restore_check'
  $C exec -T db sh -c 'pg_restore -U $POSTGRES_USER -d restore_check --no-owner' < "$(ls -1t backups/*.dump | head -1)"
  $C exec -T db sh -c 'psql -U $POSTGRES_USER -d restore_check -c "select count(*) from users_user"'
  $C exec -T db sh -c 'dropdb -U $POSTGRES_USER restore_check'
  ```

### Keeping the server healthy

| Task | When | How |
| :--- | :--- | :--- |
| OS security updates | Automatic | `unattended-upgrades`. Reboot when `/var/run/reboot-required` exists (`sudo reboot`); the stack restarts on its own. |
| Disk space | Monthly | `df -h /` and `docker system df`. `deploy.sh` removes images older than two weeks, and container logs are capped at 100 MB per service. |
| Certificates | Automatic | Caddy renews them about a month before expiry (the first certificate, issued December 4, 2026, expires March 4, 2027). If renewal fails, check that the DNS record is still grey-cloud and that ports 80 and 443 are open. |
| Dependency updates | As PRs arrive | Merge them through the normal promotion path; the images pick them up on the next deploy. |
| Domain renewal | Yearly | Namecheap. The free year ends one year after registration. |
| Oracle idle reclamation | Ongoing | An idle Free Tier instance can be reclaimed. Upgrading the account to Pay As You Go prevents this (keep a $1 budget alert). |
| Recommender model | Nightly (Celery beat) | `$C exec backend python manage.py train_recommender` rebuilds it by hand. |

### Monitoring

- **UptimeRobot** alerts when `/health/` stops responding.
- **Sentry** reports backend errors and failed Celery tasks. Its **Crons** page alerts when a scheduled job misses a
  run. Each deploy is recorded as a release, so you can see which deploy introduced an error.
- **Logs:**
  - `$C logs --tail 100 -f <service>`
  - `$C ps` for health status
  - Logs are JSON, and each line carries a `request_id` that matches the Sentry event.
- **Flower** (Celery dashboard):
  1. Run `$C --profile tools up -d flower`.
  2. From your machine, run `ssh -L 5555:localhost:5555 deploy@<server>` and open <http://localhost:5555>.
  3. Stop it again when you're done.

### Running a release on one machine

Each GitHub Release (from a `v*` tag) has `questlog-<tag>-deploy.tar.gz` attached, with the compose file, Caddyfile,
scripts and `.env` template. Images are published for x86 and ARM.

1. Unpack it and copy `.env.production.example` to `.env`.
2. Fill `.env` in. To try it locally, set `APP_DOMAIN=localhost`; Caddy then uses a locally trusted certificate.
3. Run `sh scripts/deploy.sh <tag>`.

## Troubleshooting

| Symptom | Where to look |
| :--- | :--- |
| Deploy run fails in `promotion` | The code on `production` doesn't match commits that passed CI on `qa` and `main`. Promote through pull requests and wait for CI on each branch to pass. |
| Deploy run fails in `deploy` with "missing DEPLOY_HOST…" | The `production` environment's secrets or variables. |
| Deploy fails with SSH "Permission denied" | The `DEPLOY_SSH_KEY` doesn't match `/home/deploy/.ssh/authorized_keys`, or `DEPLOY_KNOWN_HOSTS` is out of date. On the server, `sudo journalctl -u ssh -n 20` shows why. |
| `deploy.sh` rolled back | The run log shows the last 50 backend log lines. Usually a missing `.env` value or a failed migration. |
| `deploy.sh` waits 5 minutes with every service `missing`, after `invalid reference format: repository name … must be lowercase` | `BACKEND_IMAGE`/`FRONTEND_IMAGE` in `.env` contain capitals. See [Changing settings](#changing-settings). |
| `The "…" variable is not set. Defaulting to a blank string.` | A value in `.env` contains `$`. Find it with `grep -n '\$' .env` (only the `REDIS_*_URL` lines should use `${REDIS_PASSWORD}`). If the database started with a truncated password on a brand-new server, remove its empty volume before redeploying. |
| Public site shows "Site not found · GitHub Pages", or `server: cloudflare` | DNS isn't pointing at the server. In Cloudflare, the bare domain must have only the `A` record for the server, set to **DNS only**: delete any `CNAME` to `*.github.io` and any `185.199.x.153` records, and remove the custom domain in GitHub → Settings → Pages. `dig +short questlogstats.me` must print only the server's IP. |
| HTTPS fails with a TLS "internal error" while port 80 redirects | Caddy has no certificate, usually because DNS pointed elsewhere when it tried to get one. Fix DNS, then `$C restart caddy` and watch `$C logs -f caddy` for "certificate obtained". Let's Encrypt allows 5 failed attempts per hour; Caddy then falls back to ZeroSSL. |
| Site down but containers healthy | `$C logs caddy`, then the Cloudflare DNS record, then Oracle's security list and the server's iptables rules for 80/443. |
| Login says the password is wrong or the email isn't verified | The account's email isn't verified, e.g. one made with `createsuperuser`. See [Creating an admin account](#creating-an-admin-account). Signing up again with the same address only sends an "account already exists" email. |
| Verification emails not arriving | Look for `email_sent`, `email_retry`, `email_failed` or `email_rejected` in `$C logs email-worker`. Then check Brevo's **Transactional → Logs**. Test SMTP directly with `$C exec backend python manage.py sendtestemail <address>`. |
| Emails link to the wrong site | `FRONTEND_URL` in `.env`. The domain is applied by `sync_site` on every backend start. |
| Profile covers missing after a deploy | Check that the `media_data` volume exists (`docker volume ls`) and is mounted. Restore with `restore-media.sh`. |

## Known gaps

- **Password reset links 404.** Emails link to `/account/password/reset/key/<key>`, but the frontend has no page there
  yet. Verification emails work.
- **One server, no failover.** A server outage takes the site down until it's fixed or rebuilt from backups. The
  database and covers are in the backup bucket; `.env` isn't, so keep a copy of its values somewhere safe (e.g. a
  team password manager).
