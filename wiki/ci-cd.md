# CI/CD Pipeline (GitHub Actions → Firebase Hosting)

**Summary:** Git-driven deploys: PRs get temporary preview URLs for review, merging to `main` deploys production — so developers deploy via git alone, with no GCP credentials.

## Why

Owner directive (2026-07-22): all site changes are reviewed on preprod before
production, and other developers must be able to work on the site (and manage
the agent through this repo) without the owner's GCP credentials. GitHub
Actions holds the only deploy credential; developers only need write access to
the GitHub repo.

## Flow

1. **Feature branch → PR** against `main`. Any PR touching `site/` or
   `firebase.json` triggers `.github/workflows/preview-deploy.yml`, which
   deploys a **temporary preview channel** on the preprod site
   (`gw-church-preprod`) with a unique URL
   (e.g. `gw-church-preprod--pr7-<hash>.web.app`). Channels expire after
   7 days; parallel PRs get separate URLs and never collide. The URL is
   surfaced in two places on the PR (owner directive 2026-08-06 — the link
   must be apparent to all collaborators): **pinned at the top of the PR
   description** in a marker-delimited block the workflow updates on every
   push, and in the Firebase bot's comment in the conversation thread.
   Note: the live preprod URL (gw-church-preprod.web.app) does NOT change
   on PR pushes — it only re-syncs to `main` on merge.
2. **Owner reviews the preview URL.** Merging the PR is the acceptance.
3. **Merge to `main`** triggers `.github/workflows/prod-deploy.yml`, which
   deploys the `live` channel of **prod** (gw-church.org) and then re-deploys
   the `live` channel of **preprod**, keeping gw-church-preprod.web.app a
   mirror of `main`.

4. **Firestore rules** (added 2026-09-05 for the
   [Wednesday Dinner Poll](wednesday-dinner-poll.md)): a third workflow,
   `.github/workflows/rules-deploy.yml`, runs `firebase deploy --only
   firestore` when `firestore.rules` or `firestore.indexes.json` change on
   `main`. Rules are project-wide (one database behind prod, preprod and
   every preview channel), so they never deploy from a PR. The service
   account has `roles/firebaserules.admin` and `roles/datastore.viewer`
   for this step, but the first run (2026-09-05) failed: it also needs
   `roles/serviceusage.serviceUsageViewer` so the CLI can check the
   Firestore API is enabled. See the poll page § Deploying the rules.

Wiki/log/CLAUDE.md-only commits deploy nothing (the hosting workflows
path-filter on `site/**` and `firebase.json`; the rules workflow on the two
Firestore files). PRs from forks are skipped (no secret access);
developers should push branches to this repo.

## Caching after a deploy

Firebase Hosting's default is `Cache-Control: max-age=3600`, so a browser
that loaded a page or the stylesheet within the hour before a deploy keeps
the old copy until then — on 2026-09-05 the owner saw the new nav with the
old stylesheet (the poll page unstyled) right after the poll merge. Two
mitigations, both in the 2026-09-05 cache PR: `firebase.json` sets
`Cache-Control: max-age=300` for every path on both targets, and every
page links the stylesheet as `/css/style.css?v=YYYYMMDD` — **bump that
query string whenever `style.css` changes** so browsers fetch it at once.

## Credentials

- Service account: `github-action-hosting@gw-church.iam.gserviceaccount.com`
  (created 2026-07-22 via gcloud, key `bef7a02e...`).
- Roles (minimal): `roles/firebasehosting.admin`,
  `roles/serviceusage.apiKeysViewer` on project `gw-church`; plus
  `roles/firebaserules.admin` and `roles/datastore.viewer` (added
  2026-09-05) for the Firestore rules workflow.
- Key stored ONLY as GitHub Actions secret
  `FIREBASE_SERVICE_ACCOUNT_GW_CHURCH` on mabryp/gw-church; the local key file
  was deleted after upload. Rotate: create a new key with
  `gcloud iam service-accounts keys create`, re-run `gh secret set`, delete
  the old key with `gcloud iam service-accounts keys delete`.
- Anyone with repo write access can trigger preprod preview deploys (intended)
  and could modify workflows — grant write access deliberately.

## Enforcement

**Branch protection on `main` is enabled** (2026-07-24, after the repo went
public — the free plan blocks protection on private repos): merging a PR
requires 1 approving review. `enforce_admins` is off, so the owner (admin) can
still push wiki/log commits directly to `main`; collaborators cannot, which is
what technically enforces the preprod-first rule for site changes.

## Targets reference

Deploy targets are committed in `.firebaserc` (`prod` → site `gw-church`,
`preprod` → site `gw-church-preprod`); per-target hosting config is the
two-entry array in `firebase.json`. See [Migration](migration.md) § Hosting
environments for URLs and the manual CLI commands.

## Sources

- Owner directives in working session, 2026-07-22.
- `.github/workflows/preview-deploy.yml`, `.github/workflows/prod-deploy.yml`,
  `.github/workflows/rules-deploy.yml`, `.firebaserc`, `firebase.json`.

## Firebase preview browsers (KAN-304)

This PR check runs on a separate read-only runner after deployment. A successful
privacy check and no hosting changes produce an explicit no-preview result.
Suite or workflow edits still exercise the checkout. A missing deployment for
a site change, including a fork, cannot pass. Phillip reviews and merges manually.

From the repository root run the fixture step in `.github/workflows/preview-deploy.yml`.
For a deployed channel set `PREVIEW_URL` to its HTTPS preprod preview root and
run `node tests/preview/run.mjs`. Chromium exercises desktop and touch navigation
and print CSS. Only known static GETs go to Hosting. External resources are
stubbed and link destinations checked without following them. No screenshots,
traces, raw browser messages or page contents are collected.

After reviewing intentional edits to dates, day labels, readings or destinations,
compare `python3 tests/preview/baseline.py` with `tests/preview/plans.json`.
Review the affected weeks and links before updating the counts and hashes.
CI never regenerates expectations. For failures reproduce the reported plan
and viewport locally, correct the site or expectations, then rerun the check.
