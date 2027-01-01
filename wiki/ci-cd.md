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
   every preview channel). This workflow runs only on pushes to main.
   Its first run on 2026-09-05 failed during the Firestore API status
   check. That failure does not establish whether a rules release or an
   index change would be authorized today.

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

## Recover a previous production Hosting release

For Phillip or an authorized operator with Phillip's approval. Use the
[Firebase Hosting rollback procedure](https://firebase.google.com/docs/hosting/manage-hosting-resources)
when a production release must be replaced by a retained version.

1. Coordinate a pause on site merges and check for pending Hosting deploys.
   In Firebase Console, open project `gw-church` → Hosting. Select site
   **gw-church** and verify the domain **gw-church.org** and **live** channel.
   Do not select the preprod mirror or a PR channel.
2. In **Release history**, record the current release time and version ID
   privately. Match a retained, known-good release to the last verified
   production deployment by time and version. If the version is missing
   or uncertain, stop and ask Phillip to review recovery options.
3. Hover over that earlier release, open its three-dot menu, choose
   **Roll back** and confirm the selected site and release. Firebase creates
   a new release pointing to the earlier version.
4. Check that the new live entry has the chosen version ID. Verify the
   affected page, homepage and assets on the production domain with a fresh
   browser session. Allow for the cache lifetime above. Record the result
   privately and escalate any mismatch before resuming releases.
5. Reconcile `main` through a reviewed fix or revert before the next site
   deployment can reintroduce the issue. The mirror has its own history.
   Hosting rollback leaves Git, Firestore data, rules, indexes and IAM unchanged.

## Deployment access

Workflow targets describe intended destinations. GitHub job permissions
govern the GitHub token. Neither proves the effective permissions of the
Firebase deployment identity. Treat historical setup notes as dated evidence.
Keep current principal mappings, policy exports and access reviews private.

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

## Production smoke tests (KAN-305)

After the production deploy finishes, a `smoke` job in `prod-deploy.yml` runs
a Playwright check against the live `gw-church.org` site in parallel with the
preprod mirror sync. The smoke job depends only on the production deploy; a
mirror failure cannot suppress verification of a successful production release.

The job:
1. Runs `tests/smoke/test.mjs` — verifies the plans fixture is intact and that
   `ORIGIN` in the runner is the canonical production URL, never preprod or web.app.
2. Runs `tests/smoke/failure-test.mjs` — creates a broken offline fixture, runs
   the smoke runner against it via a subprocess, and asserts the runner exits with
   code 1, reports a specific reason code, and contains no raw page content.
3. Runs `tests/smoke/run.mjs --fixtures` — exercises the full browser logic against
   the real site files to confirm the happy path before hitting production.
4. Runs `tests/smoke/run.mjs` — hits the live site with up to three attempts (30 s
   between retries) to allow CDN propagation after the Firebase Hosting deploy.

The smoke runner (`tests/smoke/run.mjs`) reuses `tests/preview/check.mjs` and
`tests/preview/plans.json`. It exercises the same desktop and mobile viewports,
navigation menu, reading-plan embeds, schedule content and print layout as the PR
preview check, but targets `https://gw-church.org` directly and adds bounded retries.
Only known static GETs are forwarded to Hosting; external resources are stubbed and
link destinations validated without following them. No screenshots, traces or page
text are collected.

Run the fixture check locally from the repo root (Playwright must be installed):
```
node tests/smoke/test.mjs
node tests/smoke/run.mjs --fixtures
```

For a live check: `node tests/smoke/run.mjs` (fetches gw-church.org; no credentials needed).

If the smoke job fails after a real deploy, check the GitHub Actions log for the
failing stage and reason (e.g. `desktop / john-reading-plan / schedule or destination`).

### When smoke tests fail

A smoke job failure means the live site did not pass the same checks that pass
on every merged PR. Before acting, decide whether the change was intentional:

- **Intentional content change** (dates, readings, destinations, plan count):
  Update the test baselines — see the KAN-304 section for baseline regeneration
  instructions. Do **not** roll back the Hosting release.
- **Unintended regression or unreachable site**: Roll back the production Hosting
  release to restore the last known-good version, then fix the root cause before
  the next merge.

**To roll back production** (Phillip, or an authorized operator acting under
Phillip's approval):

1. **Identify the failing release.** Open Firebase Console → project `gw-church` →
   Hosting → site **gw-church** → **Release history**. Find the release whose
   timestamp matches the failing `prod-deploy.yml` run. Note the release time and
   the commit SHA from the GitHub Actions log so the two records align.
2. **Identify a known-good predecessor.** In the same Release history, select the
   release immediately before the failing one. Confirm its timestamp corresponds
   to a prior `prod-deploy.yml` run that produced a passing smoke job (or was
   manually verified). If no such run exists, stop and ask Phillip before acting.
3. **Roll back.** Hover over the known-good release, open its three-dot menu,
   choose **Roll back**, and confirm the target site and release. Firebase creates
   a new live release pointing to the earlier files — it does not modify Git, the
   preprod mirror, Firestore data, rules, indexes, or IAM.
4. **Verify recovery.** From a fresh terminal (no credentials required) run
   `node tests/smoke/run.mjs` against the live site. All plans must pass on both
   desktop and mobile before resuming merges. Allow for the cache lifetime
   (max-age=300) described above.
5. **Reconcile.** Fix the regression in a new PR (preprod-first, reviewed by
   Phillip), then merge when smoke passes on the preview. The mirror has its own
   release history and may need a separate rollback if it drifted.

Only Phillip, or an operator acting under Phillip's explicit approval, may roll
back or deploy to the production site. See
[Recover a previous production Hosting release](#recover-a-previous-production-hosting-release)
for the full Firebase Console procedure.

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
