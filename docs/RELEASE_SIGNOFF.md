# Release Sign-Off — v1.0.0-RELEASE

The Team Lead's final certification for Prototype 4. Work through each section, tick the boxes, then sign at the
bottom. Items marked _verified_ were checked against the repository on December 3, 2026; recheck anything that changed
after that.

## 1. Release tag and artifact

- [ ] `main` contains everything in this release, and CI on `main` is green.
- [ ] `CHANGELOG.md` is regenerated just before tagging (`.github/scripts/changelog.sh --next v1.0.0-RELEASE >
  CHANGELOG.md`) and merged to `main`.
- [ ] Tag the release on `main` and push it:
  ```bash
  git fetch origin && git checkout main && git pull
  git tag -a v1.0.0-RELEASE -m "QuestLog v1.0.0-RELEASE"
  git push origin v1.0.0-RELEASE
  ```
- [ ] The **Release images** workflow succeeds. It takes 20–40 minutes because it builds x86 and ARM images.
- [ ] The GitHub Release `v1.0.0-RELEASE` lists both images, has `questlog-v1.0.0-RELEASE-deploy.tar.gz` attached, and
  includes the generated changelog.

## 2. Production

- [ ] `production` was promoted from `qa`, which was promoted from `main` (_verified:_ `production` and `qa` hold the
  same code as `main` at `97b03fe`; they differ only by promotion merge commits).
- [ ] The Deploy run for the release finished with `Deployed sha-…`.
- [ ] <https://questlogstats.me> loads over HTTPS with a valid certificate, and `/health/` returns 200.
- [ ] Sentry receives events, and UptimeRobot monitors `/health/`.
- [ ] The production results in [VALIDATION_REPORT.md](VALIDATION_REPORT.md#production-verification) are filled in.

## 3. Git Issues

- [ ] Every open issue is either closed or triaged: labelled, given an owner, and marked as post-release work.
- [ ] Security items from [SECURITY_AUDIT.md](SECURITY_AUDIT.md#issues-to-file) that are still open (CSP header,
  Actions pinned to commit SHAs) have issues.
- [ ] Known gaps have issues: the password-reset page ([DEPLOYMENT.md](DEPLOYMENT.md#known-gaps)) and the pending
  manual accessibility review ([ACCESSIBILITY_AUDIT_LOG.md](ACCESSIBILITY_AUDIT_LOG.md)).

## 4. Branches

Keep `main`, `qa`, `production` and `testing`. Every other branch should be merged and deleted, or deleted as
abandoned.

**Merged into `main`, safe to delete** (_verified:_ `git branch -r --merged origin/main`, 46 branches):

```bash
git push origin --delete \
  bugfix/frontend-auth-sessionfor-mfa bugfix/frontend-lint-errors bugfix/frontend-login-session \
  bugfix/navbar-improvements bugfix/restore-frontend-homepage bugfix/restore-signup-flow \
  chore/automated_testing chore/enforcing_85_percent_coveraage chore/fix_e2e_and_accessibility_errors \
  chore/fixing_prototype_1_comments chore/frontend-dependency-security chore/frontend-documentation \
  chore/frontend-unit-tests \
  dependabot/github_actions/docker/setup-buildx-action-4 dependabot/github_actions/docker/setup-qemu-action-4 \
  dependabot/npm_and_yarn/frontend/testing-library/jest-dom-8.0.0 \
  dependabot/uv/backend/backend-minor-and-patch-549ebdd901 \
  dependabot/uv/backend/django-allauth-headlessheadless-spec--gte-65.22.1 \
  dependabot/uv/backend/django-allauth-headlessheadless-spec--gte-65.23.0 dependabot/uv/backend/tornado-6.6.1 \
  docs/documenting_ci_pipeline docs/e2e_benchmarking_accessibility_audit_docs \
  feat/bgg-catalog feat/bgg-refresh feat/group-stats feat/initial-mock-database-seeding \
  feature/adding_validation_logs feature/address-feedback feature/community-improvements feature/deployment-config \
  feature/e2e_testing feature/frontend-auth-integration feature/frontend-docker-integration \
  feature/frontend-game-integration feature/frontend-library-integration feature/frontend-mfa-integration \
  feature/frontend-play-logging feature/frontend-prototype2-integration feature/frontend-signup-integration \
  feature/frontend/ui-restoration feature/performance_benchmark feature/profile-cover-upload \
  feature/sepke_backend_implement_automated_testing feature/settings-improvements fix/backend-lint fix/ci-fix
```

**Not merged, decide before deleting:**

| Branch | Last commit | Commits not on `main` | Contents |
| :--- | :--- | ---: | :--- |
| `chore/fix_env_reference_issues` | 2026-11-05 | 2 | Env file references and a frontend lint fix. Likely superseded by later env changes |
| `chore/frontend-dependency-security-v2` | 2026-10-06 | 1 | Frontend dependency security updates. Likely superseded by Dependabot updates |
| `chore/updating_node_version` | 2026-09-10 | 1 | Node 20 → 24. `main` already uses Node 24 |
| `sgurung_front_ui-improvements` | 2026-04-28 | 64 | Early UI work from before the current naming convention |

For each one, either merge it through a pull request or confirm with its author that it's no longer needed and delete
it. Then tidy local clones with `git fetch --prune`.

- [ ] Merged branches deleted.
- [ ] Unmerged branches merged or deleted.

## 5. Documentation

- [ ] [README.md](../README.md): badges, live URL, user guide, artifact download and run steps, build/run steps.
- [ ] Developer maintenance manual:
  - [ONBOARDING.md](../ONBOARDING.md): setup, folders and design patterns.
  - [ARCHITECTURE.md](ARCHITECTURE.md): architecture, UML class diagrams and ERDs.
  - [backend/README.md](../backend/README.md#api-reference): API reference.
  - [README.md](../README.md#contributing): contributor guidelines.
  - [DEPLOYMENT.md](DEPLOYMENT.md): pipeline and operations.
- [ ] [VALIDATION_REPORT.md](VALIDATION_REPORT.md) complete, with the final CI run linked.
- [ ] [CHANGELOG.md](../CHANGELOG.md) current.
- [ ] [AI_USAGE_LOG.md](../AI_USAGE_LOG.md) includes every Prototype 4 entry and is certified by every lead.

## Certification

I certify that all Git Issues have been closed or triaged, all feature branches have been merged or pruned, repository
integrity has been maintained, and all documentation is complete for `v1.0.0-RELEASE`.

**Team Lead:** ____________________ — **Date:** ____________
