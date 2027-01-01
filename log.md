# Log

Append-only. Newest entries at the bottom.

## [2026-07-20] init | Repository scaffolded
Created the LLM Wiki structure per Karpathy's pattern: `raw/`, `wiki/` with
`index.md`, `CLAUDE.md` schema, and this log. Git initialized. Awaiting the
Google Sites download in `raw/` to begin ingest and migration.

## [2026-07-20] ingest | gw-church.org full crawl
Crawled all 12 pages of the live Google Site into `raw/*.html`. Discovered the
content-bearing pages hide their real content in Google Sites "custom embeds"
stored HTML-escaped in the page source; extracted 4 embed documents to
`raw/embeds/` (Matthew and Mark reading plans; Search Sermons and Charley's
Notes — both Searchkit/InstantSearch apps against Elastic Cloud, indexes
`gateway_sermons_v3` and `sermon_notes_v3`). Verified in browser that Luke and
John reading-plan pages are empty placeholders. Created 9 wiki pages
(gateway-church, charley, what-we-believe, gateway-christian-school,
connect-channels, site-structure, sermon-search-system, reading-plans,
migration) and populated the index. Lint findings recorded in site-structure:
broken /social_media homepage link, two empty pages, publicly-visible
Elasticsearch API key needing a read-only-scope check.

## [2026-07-20] site | Built site/ for Firebase Hosting
Owner chose Firebase Hosting and a light design refresh. Generated all 12 pages
as static HTML under `site/` with original URL paths preserved; navy/lime
palette from the church logo; embeds (2 reading plans, 2 search apps) copied
verbatim to `site/embeds/` and iframed. Captured logo, pastor, and school
images to `site/assets/` (source URLs are short-lived signed links). Added
`firebase.json` with redirects fixing the broken /social_media link. Verified
in local preview including live Elasticsearch search. Wiki updated:
migration.md (decisions, open items, status). Awaiting owner's Firebase
project + deploy, then DNS cutover.

## [2026-07-20] site | Deployed to Firebase Hosting
Owner had already created Firebase project `gw-church` and logged in the CLI.
Linked the repo via `.firebaserc` (no `firebase init` needed — firebase.json
already present) and deployed 20 files. Live at https://gw-church.web.app.
Verified redirects (/home → /, /social_media → /connect) and 200s on content
pages and embeds. Remaining for owner: add gw-church.org as custom domain in
Firebase console, update DNS, disconnect Google Sites from the domain; verify
Elasticsearch API key is read-only.

## [2026-07-20] site | Standardized reading plan design
Rebuilt the Matthew and Mark plan documents on a single shared template
(shared `reading-plan.css`, identical markup): brand hero, print button,
intro, uniform week cards, OT-connections box, Three C's section. Matthew
keeps quiz buttons and "why these matter" notes; Mark keeps weekly summaries.
Content preserved verbatim; fixed Matthew's footer (Mark is weeks 15–21, not
15–20). Verified in preview (14+7 weeks, 8 active quizzes) and deployed.
Originals untouched in raw/embeds/. Wiki: reading-plans.md updated.

## [2026-07-21] site | Built and linked Week 11 & 12 quizzes
Discovered the owner's existing quiz system in Google Drive (gospel_quiz sheet
with bound "Quiz Builder" Apps Script; questions existed for W11/W12 but no
forms). Drove the owner's Chrome (with permission) to run Validate + "Build
quiz by ID" for W11 and W12, producing two auto-graded Google Forms. Captured
their published /viewform URLs, wired them into the Matthew plan's
data-quiz-url slots, verified 10 active quiz buttons in preview, deployed.
Weeks 9/10/13/14 await questions from the owner. Wiki: reading-plans.md
documents the quiz system and repeat procedure.

## [2026-07-21] query | Sermon PDF ownership
Owner asked whose account holds the study-section PDFs. Queried
sermon_notes_v3 (213 docs with file_url) and sampled Drive metadata: all PDFs
are owned by [owner school-domain account] (school Workspace domain), not the
personal gmail that owns everything else. Filed as a dependency/risk note in
sermon-search-system.md.

## [2026-07-21] site | Pushed repo to GitHub
Created private repo https://github.com/mabryp/gw-church (owner's mabryp
account) and pushed main. The wiki, raw sources, and site now have an offsite
backup; future commits should be pushed. Also mapped current DNS for the
cutover: apex A 198.185.159.145 (Squarespace forwarding, apex → www),
www CNAME ghs.googlehosted.com (Google Sites), nameservers
ns-cloud-c*.googledomains.com (Google Cloud DNS / legacy Google Domains,
now managed via Squarespace).

## [2026-07-22] site | DNS cutover complete — gw-church.org live on Firebase
Walked the owner through the cutover: diagnosed the initial ACME 403 (old
Squarespace A records still in place), then a Host-field typo that put the
TXT/A records at gw-church.org.gw-church.org, then a 4-hour TTL wait on the
old records. Set a monitor on Firebase's edge; cert for gw-church.org issued
and verified: all pages 200 over HTTPS on the custom domain, correct content,
redirects working. Remaining: www cert (needs its own console entry),
unassigning the domain from the old Google Site. migration.md updated with a
DNS reference section.

## [2026-07-22] site | www live — DNS migration finished
Owner added the www custom-domain entry in the Firebase console and swapped
the www record to the desired CNAME (gw-church.web.app). Confirmed via the
Hosting REST API that validation was already passing (the interim A record
also pointed at Firebase, so no TTL exposure), monitored the edge, and the
cert issued (CN=www.gw-church.org). Verified both hostnames serve the site
with correct titles and redirects. Only the Google Sites domain unassignment
remains. Next up: ingest raw/Mark_Quiz_Bank_Template.xlsx and build the Mark
quizzes.

## [2026-07-22] site | Embeds now auto-size — whole page scrolls
Owner flagged that reading plans scrolled inside their frame (a Google Sites
leftover feel). Added a same-origin auto-height script to the four embed
wrapper pages (both reading plans, Charley's Notes, Search Sermons): the
iframe now sizes to its content (ResizeObserver keeps it in sync as search
results change), and .embed-frame.tall lost its border/box so content flows
as part of the page. Verified in preview (Matthew 7198px tall, no inner
scroll; search page resizes with results) and deployed. Fixed-height frames
remain only for the cross-origin calendar/map embeds on Home.

## [2026-07-22] site | All 7 Mark quizzes built and live
Owner approved the drafted 84-question bank and asked for same-day go-live.
Loaded the questions into gospel_quiz via a temp Firebase-hosted CSV +
IMPORTDATA + paste-as-values (checksum-verified byte-exact; the import picker
iframe is unreachable to automation). Sheet validation passed (190 rows).
Drove Quiz Builder for W15–W21: two menu misfires typed into cells (caught,
reverted via undo/Escape with zero damage) and W21 hit an Apps Script
execution-time limit (clean retry succeeded). Validated all 7 forms — correct
titles, 12 questions each with passages, anonymously reachable — captured
published URLs, wired them into tools/build_plans.py, rebuilt both plans,
removed the temp CSV, deployed, and confirmed 7 active quiz buttons on the
live Mark plan. Renamed mark_quiz_bank_DRAFT.csv → mark_quiz_bank.csv.

## [2026-07-22] site | Quiz takers now see their results
Owner reported quiz submitters saw nothing after submitting. Root cause: the
Quiz Builder script creates forms set to "Release grades: Later, after manual
review" with all respondent-visibility toggles off; these settings have no
API, so all 17 live quiz forms (Matthew W1-W8/W11-W12, Mark W15-W21) were
fixed by hand in the Forms editor via Chrome: release grades → immediately,
missed questions/correct answers/point values → visible. W1-W8 were already
half-configured (immediately + missed questions) and needed only the last two
toggles. Each form's final state screenshot-verified. Repeat-procedure note
added to reading-plans.md for future builds.

## [2026-07-22] site | Our Pastor page: Chris Dumont placeholder
Owner reported Charley has retired and Chris Dumont is now lead pastor; no
photo of Chris yet. Rewrote site/about/our-pastor/index.html as honest
placeholder content: Chris Dumont named as lead pastor with a "photo coming
soon" block (new .photo-placeholder CSS rule) and TODO markers for photo/bio,
plus a Pastor Emeritus section preserving Charley's story and linking his
notes/sermon search. Updated About hub card ("Meet Pastor Chris Dumont").
Wiki synced: created chris-dumont.md; updated charley.md, gateway-church.md,
site-structure.md, index.md. Not yet deployed.

## [2026-07-22] site | Deployed Chris Dumont placeholder
Owner approved deploying the pastor-transition placeholder as-is. Ran
`firebase deploy --only hosting` (21 files, release complete); verified live
at gw-church.web.app/about/our-pastor — page shows Chris Dumont, the
photo-coming-soon block, and the Pastor Emeritus section; no Charley-as-
current-pastor copy remains.

## [2026-07-22] site | Preprod hosting environment stood up
Owner requested a test site for reviewing changes before production. Created
second Firebase Hosting site gw-church-preprod in project gw-church, mapped
deploy targets (prod → gw-church, preprod → gw-church-preprod) in .firebaserc,
converted firebase.json hosting config to a two-target array (identical
settings), and deployed → https://gw-church-preprod.web.app (verified 200,
pastor page shows Chris Dumont content). Documented environments and deploy
commands in migration.md. Also committed the earlier pastor-transition
changes (bfa4eb9).

## [2026-07-22] site | Deploy rule: preprod-first, prod only after acceptance
Owner directive: all site changes go to preprod (gw-church-preprod.web.app)
for review first; production is deployed only after explicit acceptance.
Codified as CLAUDE.md § Deploy (binding workflow) and noted in migration.md
Hosting environments section.

## [2026-07-22] site | CI/CD pipeline: PR previews + prod-on-merge
Owner approved git-driven deploys so other developers can ship without GCP
credentials. Created service account github-action-hosting@gw-church (roles:
firebasehosting.admin, serviceusage.apiKeysViewer), stored its key as GitHub
secret FIREBASE_SERVICE_ACCOUNT_GW_CHURCH (local key deleted). Added
.github/workflows/preview-deploy.yml (PRs touching site/ or firebase.json →
preview channel on preprod site, URL commented on PR, 7-day expiry) and
prod-deploy.yml (push to main → prod live + preprod live mirror). Branch
protection on main NOT enabled — GitHub free plan blocks it on private repos
(403); rule enforced via CLAUDE.md instead. CLAUDE.md § Deploy rewritten for
the PR path + new § Collaboration (multi-developer, agent-through-repo
conventions). New wiki page ci-cd.md; migration.md and index.md updated.

## [2026-07-22] site | CI/CD pipeline verified end-to-end
Prod path: push to main (pastor-transition site changes) triggered the
Deploy-to-production run — prod + preprod mirror deploys succeeded via the
service account. Preview path: test PR #1 triggered Deploy-PR-preview, which
commented and served a working preview URL (gw-church-preprod--pr1-...,
HTTP 200); PR closed unmerged, branch deleted. Pipeline live.

## [2026-07-24] site | Privacy scan, history scrub, repo made public
Owner authorized making the repo public after a personal-data scan. Findings
and actions: (1) owner's work email was author/committer on all commits →
history rewritten with git-filter-repo, all commits now use the GitHub
noreply address, repo-local git config set to match (NOTE: commit SHAs
changed; SHAs cited in earlier log entries no longer resolve); (2) personal
gmail + school-account emails and their account-ownership mapping in
sermon-search-system.md and log.md → replaced with neutral placeholders in
files AND all history; (3) Elasticsearch API key in the embeds (already
public on the live site) verified read-only via _has_privileges — no
write/cluster privileges, cannot enumerate indices; re-scope recommendation
recorded in sermon-search-system.md § Security. Pre-rewrite backup bundle
saved locally. Repo flipped public, then branch protection enabled on main
(1 approving review; admin exempt for wiki commits). CLAUDE.md and ci-cd.md
updated. Residual public-by-design: church contact info, mark_quiz_bank.csv
(quiz answer key), raw/ site crawl.

## [2026-08-02] query | Collaborator onboarding: Alex
Owner added a second collaborator, Alex (GitHub: adcast1016-cpu, write
access), who is new to git and the LLM-wiki workflow. CLAUDE.md § Collaboration
gained a "Who's who" list mapping first names to GitHub logins and a standing
teaching-mode instruction: in Alex's sessions, explain git/deploy operations
before running them, define jargon, and narrate state after each step. No
site/ changes.

## [2026-08-02] ingest | wiki/git-basics.md (collaborator onboarding)
Authored wiki/git-basics.md at the owner's request: a deliberately short git
primer for Alex — core terms, this repo's branch/PR/preview workflow, a
command cheat sheet, and how to learn alongside the AI. Indexed under "The
project". CLAUDE.md teaching-mode note now points to it and caps lesson
length so teaching doesn't crowd out website work.

## [2026-08-06] site | preview URL pinned to PR description (preview-deploy.yml)
Owner reported the PR #4 preview "didn't work" — the deploy had in fact
succeeded, but the preview URL lived only in a bot comment in the PR
conversation tab and was easy to miss. Per owner directive (link must be
apparent to Phillip and Alex after each preview deploy), preview-deploy.yml
gained a github-script step that pins the preview URL and expiry to the TOP
of the PR description in a marker-delimited block, updated in place on every
push. Deploy-affecting change (workflow only; no site/ content touched).
wiki/ci-cd.md and wiki/git-basics.md updated to say where the link appears
and to clarify that gw-church-preprod.web.app itself only re-syncs on merge.

## [2026-08-30] query | Luke reading plan schedule located
Owner asked whether the Luke reading plan is accessible. The repo has only
placeholders, but Joy Dumont published the full Luke schedule as "Reading
Plan Luke ..." all-day events on the Gateway Public Calendar (most entered
the night of Aug 29-30). Retrieved the complete run — weekdays Aug 31 to
Oct 30, 2026, Luke 1:1-38 through 24:36-53, with two Friday OT supplement
sets and review/reflection days; a few weekday slots still empty. Filed the
schedule into wiki/reading-plans.md (new "Luke schedule" section, table row,
summary) and updated the index line. Site page can now be built from it.

## [2026-08-30] site | Luke reading plan page built on shared template (preprod PR)
Owner asked for the Luke plan on the site matching Matthew/Mark. Added LUKE
(weeks 22-30, Aug 31 - Oct 30) to tools/build_plans.py from the Gateway
Public Calendar schedule and generated site/embeds/luke-reading-plan.html
(no quiz buttons yet); rewrote site/reading-plan/luke-reading-plan/index.html
as an iframe wrapper cloned from Matthew's. build_plans.py now derives its
repo root from the script path (was a hardcoded local path) and emits all
three plans; Matthew/Mark output verified byte-identical. Week titles and
summaries are LLM-written pending owner review; open calendar slots render
as "Catch-Up / Reflection". Target: preprod preview via PR to main —
supersedes PR #4's coming-soon hero. Wiki reading-plans.md/index updated.

## [2026-08-30] site | fix inner scrollbar on embed wrapper pages (PR #5)
Owner reported an inner scrollbar on the Luke plan preview. Cause: the
wrapper pages' iframe auto-size script observed the embed's inner document
with a parent-window ResizeObserver, which silently never fires in some
browsers (WebKit/Firefox) — so after web fonts reflowed the content taller,
the frame stayed at its load-time height and the overflow scrolled inside
the iframe (Chromium unaffected; reproduced/verified headlessly). Fixed on
all five wrapper pages (three reading plans, Charley's Notes, Search
Sermons): arm() now always polls fit() every 800ms and re-fits on
doc.fonts.ready, keeping ResizeObserver as a fast path. Verified in
Chromium desktop+mobile with ResizeObserver deleted: frames size to
content, no inner scroll. Pushed to PR #5 (preprod preview).

## [2026-09-01] site | Drafted Luke quiz bank and wired the Luke plan for quizzes
Asked whether the Luke quiz was accessible. It is not: the `gospel_quiz` sheet
(id 1IHJE85Y…) is invisible to the Drive account agent sessions connect through
(phillip.mabry@gw-school.org) — the id returns "not found" and no quiz/gospel
files are searchable — and no Luke bank existed in the repo. Drafted one
instead: `luke_quiz_bank.csv`, 108 questions for W22–W30, byte-schema-identical
to `mark_quiz_bank.csv` (12 per week, 4 easy / 4 medium / 4 hard, points 1/2/3,
CRLF, UTF-8), keyed to each week's readings in `tools/build_plans.py` and
validated (header match, no blanks, unique ids, every correct_answer present
among its choices). Flipped LUKE to `has_quizzes=True` and rebuilt; the only
rendered change is the quiz-activation script, since the template hides buttons
until a `data-quiz-url` is set, so readers see no difference yet. Updated
wiki/reading-plans.md (new "Luke quiz bank" section with the owner-side steps)
and wiki/index.md. Not done, and not doable from an agent session: loading the
bank into the sheet, running Quiz Builder for W22–W30, the UI-only results
settings, and pasting the nine URLs back into build_plans.py.

## [2026-09-01] ingest | Luke quiz questions (owner-supplied)
Owner uploaded the real Luke bank: 90 questions, 10 per week for W22–W30, in a
simple 9-column format. Archived verbatim as
`raw/luke_quizzes_weeks_22-30.csv`. Its week/passage groupings match the LUKE
weeks in build_plans.py exactly. Discarded the 108-question LLM draft from
earlier today rather than merging it, and rewrote `luke_quiz_bank.csv` as a
machine conversion of the owner's file into the 23-column gospel_quiz schema —
question text, all four options, and the answer key carried over verbatim
(verified row by row against the source). Derived mechanically: quiz_id,
quiz_title, reference_id, topic, passages, tags. Left blank rather than
invented: learning_objective, explanation, common_misconception — note that
`explanation` is the post-answer feedback in the Matthew/Mark forms, so as
loaded Luke will grade but explain nothing. Given uniform values for want of a
source: difficulty medium / points 2, question_type recall. Updated
wiki/reading-plans.md and wiki/index.md. Still blocked on the owner's personal
Google account: loading the sheet, Quiz Builder for W22–W30, the UI-only
results settings, and the nine URLs.

## [2026-09-01] lint | Answer-position bias in the Mark quiz bank
While comparing answer distributions, found that 77 of 84 correct answers in
`mark_quiz_bank.csv` sit in position B (A: 1, C: 6, D: 0) with
`shuffle_answers` FALSE on every row — so a taker who always picks B scores
~92% on the seven live Mark quizzes without reading. Flagged, not repaired:
the forms are built and live, and re-keying them is the owner's call.
Matthew's bank is not in the repo and could not be checked. The owner's Luke
questions are well distributed (A 27 / B 24 / C 20 / D 19) and were loaded
with shuffle_answers TRUE.

## [2026-09-01] site | Linked the Week 22 Luke quiz
Owner supplied the first Luke form URL (W22). Wired it into the LUKE week 22
tuple in tools/build_plans.py and rebuilt; the Week 22 card now carries
data-quiz-url and renders an active "Take the Week 22 Quiz" button. Matthew and
Mark output unchanged. W23–W30 slots remain None, so those weeks still render
no button. NOT verified from this session: docs.google.com is blocked by the
network egress proxy here, so the form's title, question count, and anonymous
accessibility could not be checked the way the Mark forms were — the owner
should confirm on the PR preview, particularly that the form opens without a
Google sign-in for congregation members.

## [2026-09-01] site | Linked the Week 23 Luke quiz
Wired the owner-supplied W23 form URL into tools/build_plans.py and rebuilt.
Weeks 22 and 23 now render active quiz buttons on the Luke plan; W24–W30 slots
remain None. Confirmed no duplicate form ids across the file and no change to
the Matthew or Mark output. Same caveat as W22: docs.google.com is blocked by
the egress proxy here, so the form's title, question count, and anonymous
accessibility were not verified from this session.

## [2026-09-04] query | Weekly Wednesday dinner theme poll
Owner asked how best to add a weekly poll for the Wednesday dinner theme, with
a fresh vote each week, readable results, one vote per person, and low
management overhead. Surveyed the current stack (static Firebase Hosting, no
database or functions; workflows deploy hosting only, path-filtered to
`site/**` and `firebase.json`; existing interactive pieces are Google
Forms/Sheets/Apps Script) and filed the analysis as
[wiki/wednesday-dinner-poll.md](wiki/wednesday-dinner-poll.md), linked from the
index under "The website". Key findings recorded there: real one-vote-per-person
requires identifying voters, which conflicts with this repo's standing practice
of keeping congregation-facing forms sign-in-free (see the 2026-09-01 entries),
so a device-bound anonymous uid plus a required name is the right tier; and
keying the poll by the ISO week of the upcoming Wednesday removes the weekly
reset entirely. Recommended a Firestore-backed page on the existing Firebase
project over a prefilled Google Form, noting that Firestore rules would be a new
deploy surface the workflows do not currently cover. Nothing built — design only,
pending the owner's decision.

## [2026-09-04] query | Firebase setup path for the dinner poll
Owner asked how to turn on Firestore, Anonymous auth, and App Check for the
poll design in [wiki/wednesday-dinner-poll.md](wiki/wednesday-dinner-poll.md).
Walked the console steps in session; corrected the design page's App Check
provider from reCAPTCHA v3 to **reCAPTCHA Enterprise** (Google now steers new
integrations to Enterprise and recommends v3 users upgrade; both invisible,
10k assessments/month free), and recorded two caveats found while working it
through: reCAPTCHA Enterprise may require the project on the Blaze plan even
inside its free tier, and reCAPTCHA site keys are domain-scoped, so Firebase
Hosting PR preview channels get a fresh subdomain per PR that the key will not
cover — App Check should stay unenforced until the page is on a stable domain.
Also noted the missing prerequisite: no Web App is registered on the project
yet (the site loads no Firebase SDK today), and that registration must come
before App Check. NOT verified from this session: firebase.google.com is
blocked by the network egress proxy here, so the console click-paths are from
knowledge, not checked against the live UI. Nothing enabled or built — the
owner drives the console.

## [2026-09-05] query | Dinner poll handoff to a local machine
The owner is Firebase-authenticated on his Mac and asked for the whole design
written up so work can continue there. Rewrote
[wiki/wednesday-dinner-poll.md](wiki/wednesday-dinner-poll.md) as a handoff
document: status table (nothing built, nothing enabled), the one-vote tier
decision, the date-keyed week id that removes the weekly reset, a draft data
model and Firestore security rules, the full console setup for Web App
registration / Firestore / Anonymous auth / App Check, verification commands
for an authenticated machine, and the repo changes the build still needs.
Index line updated.

Verified in session: `firebase.json` and `.firebaserc` are valid and mutually
consistent; and the week-id implementation, cross-checked against Python's
`date.isocalendar()` over 1200 samples (400 days x 3 times of day) with zero
mismatches, covering both 2026 DST transitions and the 53-week year boundary.

NOT verified: the security rules were written without an emulator and have
never been run; the console click-paths and `firebase`/admin-API command names
are from knowledge, because the web session's egress proxy returns 403 at
CONNECT for firebase.google.com, console.firebase.google.com, gw-church.org and
gw-church.web.app (`*.googleapis.com` is reachable — a Firestore admin call
returned a real 401 CREDENTIALS_MISSING). Declined to have the owner paste a
CI token or service-account key to work around that: long-lived full-access
credentials in a chat transcript are a poor trade for state the console shows
directly.

Two design problems surfaced while writing it up and are recorded as open
items, not solved: a server-enforced vote deadline requires a per-week document,
which reintroduces the weekly chore the design exists to avoid (resolved by
making the deadline optional per week, UI-only by default); and Firestore rules
are project-wide, so a rules deploy from a PR preview would affect production
poll data — no answer yet for keeping preprod writes off prod.

## [2026-09-05] site | Built the Wednesday dinner poll (feature branch, not deployed)
Owner asked to continue the poll from his Mac. Verified project state with
the Firebase CLI (logged in as the owner): no Web App registered and the
Cloud Firestore API not enabled, so every console step is still ahead. Built
the whole repo side on `claude/weekly-dinner-poll-d8ftg6` under the design's
recommended Option A: `site/wednesday-dinner/index.html` on the shared
template (anonymous sign-in, date-keyed ballot, live tally, change-your-mind
re-vote), `site/wednesday-dinner/firebase-config.js` (placeholders until a
Web App exists), `firestore.rules`, `firestore.indexes.json`, `firestore` and
`emulators` blocks in `firebase.json`, a new `.github/workflows/rules-deploy.yml`
that deploys rules from `main` only, a poll section in `site/css/style.css`,
`tests/firestore-rules/` (28 allow/deny cases), and a `.gitignore` for
emulator logs. Resolved the open preprod-vs-prod data problem: the page writes
to `polls` only on production hostnames and to `polls-preview` everywhere
else, with a visible banner; the rules cover both. Verified: all 28 rules
cases pass in the Firestore emulator; the page runs end to end in Chromium
against the auth + firestore + hosting emulators (vote lands with name,
re-vote moves rather than doubles, a second voter appears live, a returning
voter sees their choice preselected). NOT verified: anything against the real
project — no Web App, database, or Anonymous auth exists yet; the rules-deploy
workflow has never run and the service account still needs two roles; the
first rules deploy has to be manual from the Mac (bootstrap, documented).
Rewrote [wiki/wednesday-dinner-poll.md](wiki/wednesday-dinner-poll.md) to
match (status, what is built, tested rules, console steps incl. seeding and
IAM, local development, five owner decisions); index line updated. Deploy
target: none — PR opened for a preprod preview only.

## [2026-09-05] site | Dinner poll: owner's theme list recorded, seed script added
Owner supplied the 13 default dinner themes. Normalised capitalisation and
separators (e.g. "soups/chili/stew" → "Soups / Chili / Stew", "suprise" →
"Surprise") and recorded them as `scripts/poll-defaults.json`, with
`scripts/seed-poll-defaults.sh emulator|prod` to write them to both
`polls/defaults` and `polls-preview/defaults` — replacing the console
click-path and the ad-hoc curl in the local-dev notes. Verified the script
against the Firestore emulator (both docs written, 13 themes read back) and
the page rendering the 13-item ballot. Updated
[wiki/wednesday-dinner-poll.md](wiki/wednesday-dinner-poll.md) (status,
files, seeding step, open decisions — theme list closed, `closesNote` still
open) and the index line. Pushed to PR #7; no deploy target.

## [2026-09-05] site | Dinner poll: example dishes under each theme
Owner asked for example dishes on each theme (gave Backyard BBQ and Southern
Comfort, and asked that International Night reflect the congregation's
Nigerian, Guamanian/Chamorro, Filipino and Turkish food). Added an
`examples` map to `scripts/poll-defaults.json` (owner's two lines verbatim
with minor tidying; the other eleven are agent drafts flagged in the wiki),
taught `scripts/seed-poll-defaults.sh` to write it as a Firestore map, and
made the page render it in small muted text under each radio choice
(`site/wednesday-dinner/index.html`, `site/css/style.css`). Rules unchanged:
`themes` is still the validated string list; `examples` is display-only on
the read-only config doc. Verified the seed round-trips through the
emulator and the page renders all 13 choices with their examples. Wiki data
model, files table and open-decisions note updated. Pushed to PR #7.

## [2026-09-05] site | Dinner poll: vote a week ahead, close Saturday, countdown
Owner corrected the schedule: voting is never for the current week's
Wednesday; the Sunday–Saturday ballot is for the following week's Wednesday,
closes Saturday so the winner is announced Sunday, and should show a
countdown. Reworked the ballot key from ISO week to the target Wednesday's
date (`YYYY-MM-DD`, Sunday +10 … Saturday +4 in Chicago time), which let the
security rules compute the voting window from the key itself — so the
deadline is now server-enforced every week with no per-week document
(previous open decision closed). Rules reject keys that are not a Wednesday,
last week's Wednesday, the week after next, malformed or impossible dates;
UTC bounds carry ~6h slack, the page's countdown is exact. Page: Saturday
11:59 pm Chicago close (`CLOSE_HOUR` constant, DST-aware), live countdown
that locks the form at zero, a per-week `closesAt` can only close earlier,
`closesNote` no longer shown. Tests rewritten to compute the live ballot key
with the page's logic plus five window cases: 32/32 pass in the emulator.
Verified in Chromium against the emulators on Sat 2026-09-05: key
`2026-09-09`, countdown to Saturday 11:59 PM, a vote landing under the date
key. Wiki page updated throughout (summary, schedule, data model, rules,
key/close section, open decisions). Pushed to PR #7; no deploy target.

## [2026-09-05] site | Dinner poll: names off the page and out of reach
Owner decided not to display voters' names. Removed the name list from the
results (counts and bars only). Because `votes` must stay publicly readable
for the live tally, a name stored there would still be fetchable through the
API even when not shown, so the vote is now written as two documents in one
atomic batch: public `votes/{uid}` {theme, at} and `voters/{uid}` {name,
theme, at} which no client can read (rules `allow read: if false`) — names
are visible only in the Firebase console. Rules refactored into shared
`validTheme` / `ownVoteWrite` helpers; tests extended to 43 cases (voter
record allow/deny, own-record read denied, name rejected on the public
doc): all pass. Verified in Chromium against the emulators that a vote
writes both docs and the tally shows counts without names. Wiki updated
(page behaviour, data model, rules, tier rationale, open decision 5 closed).
Pushed to PR #7; no deploy target.

## [2026-09-05] site | Dinner poll: Web App registered on gw-church (setup step 1)
Owner asked for setup step 1 to be run. Registered the Web App "gw-church
site" on project `gw-church` with `firebase apps:create WEB` (app id
`1:158831221425:web:73add5b1d866dca7c7a090`) and committed its public
config — apiKey, authDomain, projectId, appId — into
`site/wednesday-dinner/firebase-config.js`, replacing the placeholders.
Not a secret by design; the rules and (later) App Check protect the data.
Wiki status table and setup step updated. Remaining owner steps: create
Firestore, enable Anonymous auth, grant the deploy account two IAM roles,
first manual rules deploy, seed defaults. Pushed to PR #7; no deploy target.

## [2026-09-05] site | Dinner poll: Firestore live, rules deployed, defaults seeded
Owner created the Firestore database (step 2), ran the first manual rules
deploy from the Mac (step 5, `firebase deploy --only firestore` — deploy
complete, rules released), and hit `PERMISSION_DENIED` on the seed (step
6). Cause: gcloud's active account is the school account, which has no
access to gw-church; the Gmail account was already authenticated in gcloud,
just not active. Added a `GCLOUD_ACCOUNT` override to
`scripts/seed-poll-defaults.sh` and seeded both `polls/defaults` and
`polls-preview/defaults` on the real project (13 themes + examples read
back unauthenticated — also confirming the deployed rules' public read).
Wiki status table and seeding notes updated. Pushed to PR #7; no hosting
deploy target (the rules deploy was the owner's, manual, bootstrap).

## [2026-09-05] site | Dinner poll verified end to end on the PR preview (real project)
With the Web App registered, Firestore created, rules deployed and defaults
seeded, opened PR #7's preview channel in Chromium: anonymous sign-in
succeeded (so the owner's step 3 is done), the 13 seeded themes and
examples loaded, the countdown showed the Saturday close, and a test vote
("Test vote (Claude)", Backyard BBQ) was accepted by the live rules and
appeared in the tally — written to `polls-preview/2026-09-09`, not the
production collection. No console errors. Remaining before merge: confirm
the deploy service account's two IAM roles (only testable by the rules
workflow's first run on main) and the owner's review. Nothing deployed.

## [2026-09-05] site | Dinner poll: deploy service account granted rules roles
Owner granted `roles/firebaserules.admin` and `roles/datastore.viewer` to
`github-action-hosting@gw-church.iam.gserviceaccount.com`; verified with
`gcloud projects get-iam-policy gw-church` (four roles total now). Every
owner-side setup step for the poll is complete. Wiki status table,
§ Console setup step 4, and [wiki/ci-cd.md](wiki/ci-cd.md) credentials
updated. Still unverified: the rules workflow itself, which first runs on
merge of PR #7. Pushed to PR #7; no deploy target.

## [2026-09-05] site | Wednesday Dinner added to the top bar on every page
Owner asked for a top-bar link so people can find the poll. Added a
top-level "Wednesday Dinner" nav item between About and Connect to all 13
`site/**/index.html` pages (the poll page's own item carries
`class="current"`). Verified in Chromium that the six-item bar fits on
desktop and collapses into the existing mobile menu. Wiki poll page: page
behaviour note and open decision 4 closed. Pushed to PR #7 (preview
channel); prod on merge.

## [2026-09-05] site | Wednesday dinner poll LIVE on prod (PR #7 merged)
Owner merged PR #7. `Deploy to production` succeeded: gw-church.org serves
`/wednesday-dinner` with the real Firebase config, the "Wednesday Dinner"
top-bar item is on every page, and gw-church-preprod.web.app mirrors main
(all confirmed by fetching the live pages; browsing the live domain from
the agent was blocked by policy). The new `Deploy Firestore rules`
workflow FAILED on its first run: the service account got a 403 from
serviceusage.googleapis.com checking that the Firestore API is enabled —
it needs `roles/serviceusage.serviceUsageViewer` in addition to the two
roles granted earlier. No impact: the live rules are the ones the owner
deployed manually. Attempted to grant the role from the session and was
blocked by the permission classifier, so it is recorded as an owner
action with the exact command; re-run the workflow after granting.
Updated the poll page (status, § Deploying the rules), the index line and
[wiki/ci-cd.md](wiki/ci-cd.md). Committed directly to main (wiki/log
only). Deploy target: prod (via merge).

## [2026-09-05] site | Stylesheet cache-busting and a 5-minute cache lifetime
Owner reported the live poll page rendering unstyled (default fieldset
border, inline radios) though the new nav was present: the browser had the
fresh HTML but the pre-merge `style.css` from Firebase Hosting's default
one-hour cache — the live stylesheet itself was verified correct. Fix on
branch `fix/stylesheet-cache-busting`: every page now links
`/css/style.css?v=20260905` (bump the query string on future stylesheet
changes), and `firebase.json` adds `Cache-Control: max-age=300` for all
paths on both hosting targets so future deploys propagate within minutes.
Noted in [wiki/ci-cd.md](wiki/ci-cd.md) § Caching after a deploy. PR
opened for the preprod preview; prod on the owner's merge.

## [2026-09-05] site | Wednesday Dinner moved to second in the nav (phone menu)
Owner reported not seeing the link on mobile. Checked the PR #8 preview at
375px: the item was present in the ☰ menu but sixth in the list, under
nine sub-items, at ~674px on an 812px screen — easy to miss and off-screen
on shorter phones (the owner's phone also still had the cached pre-merge
homepage). Moved "Wednesday Dinner" to directly after Home on all 13 pages
so it is the second line of the phone menu and second item on the desktop
bar. First pushed to the PR #8 branch, which turned out to be already
merged, so re-raised as PR #9 on a fresh branch (the stray branch was
deleted). Wiki poll page updated. Prod on the owner's merge.

## [2026-09-06] site | Dinner poll: "This Wednesday" winner banner
Owner (Sunday morning, first ballot just closed) reported no way to see
which theme won for the coming Wednesday, and asked for a section naming
it, annotated as open or closed. Added a banner at the top of
`site/wednesday-dinner/index.html`: computes the upcoming Wednesday
(today if Wednesday); Sun–Wed that ballot closed the previous Saturday, so
its votes are read once (`getDocs`, public read — no rules change) and the
top theme shown as final with its vote share and example dishes; Thu–Sat
the upcoming Wednesday is the open ballot, so the banner renders live from
the existing snapshot as "leading … voting still open until Saturday".
Ties name every tied theme; zero votes is stated. Ballot section now
headed "Vote for the following week". Styles added to `style.css` and the
stylesheet version bumped to `?v=20260906` on all 13 pages per the new
convention. Verified the schedule logic for all seven weekdays in node and
the closed and tie cases in Chromium against the emulator with seeded
votes for 2026-09-09. Wiki page updated. PR opened for preprod preview.

## [2026-11-05] site | John reading plan

Added `site/embeds/john-reading-plan.html` with Weeks 32–36 from the owner-provided Gospel reading schedule, including weekday passages and Old Testament connections. Replaced the placeholder at `site/reading-plan/john-reading-plan/index.html` with the same embedded layout used by the Matthew, Mark, and Luke plans. Submitted on a feature branch for preprod PR review; production awaits owner merge.

## [2026-11-09] ingest | sample_landing_page.txt
Owner added `raw/sample_landing_page.txt`, a visitor-first landing-page
template with bracketed placeholders (church name, service time, address,
worship description, children's note, two CTAs). Created
[wiki/homepage.md](wiki/homepage.md) describing the new page structure and
the facts the sources cannot fill; linked it from
[wiki/gateway-church.md](wiki/gateway-church.md) § Mission and voice and from
the index.

## [2026-11-09] site | Homepage rewritten to visitor-first template
Rewrote `site/index.html` `<main>` to follow the sample section for section:
hero with h1, tagline, two welcome paragraphs, a "Join us this Sunday" box,
Plan Your Visit (→ `#visit`) and Watch a Sermon (→ YouTube) buttons; "What to
expect"; "Life together" (links Wednesday Dinner and the reading plan, keeps
the "place to be known" line); Calendar; "Plan your visit" (former Find Us,
now with phone/email/connect) with the map; closing CTA. Service time,
worship description, and children's sentence are unknown to the wiki and raw
sources, so they ship in the preview as yellow `mark.todo` placeholders for
the owner to fill before merge. Added `.btn`/`.visit`/`.tagline`/`.closing`/
`mark.todo` styles to `style.css` and bumped the stylesheet query string to
`?v=20261109` on all 13 pages. Meta description updated. Branch
`feat/visitor-first-landing`, PR for preprod preview; prod on the owner's
merge. Wiki: homepage.md (new), gateway-church.md, migration.md, index.md.

## [2026-11-09] site | Homepage: owner's facts filled in (PR #13)
Owner answered the three placeholders and added direction: service Sundays
at 10:00 a.m.; worship "mostly contemporary with traditional influences";
state that Gateway is a Bible-believing church; children's church and
nursery care offered; describe the congregation as young and vibrant; drop
the "multi-cultural" paragraph. Applied to `site/index.html` (visit box,
What to expect, Life together), removed the `mark.todo` placeholder style
from `style.css`. Recorded the new facts in
[wiki/gateway-church.md](wiki/gateway-church.md) § Sunday service, updated
[wiki/homepage.md](wiki/homepage.md), migration.md, index.md. Pushed to the
PR branch; preview redeploys; prod on the owner's merge.

## [2026-11-09] site | Homepage tagline changed (PR #13)
Owner: "There's a place for you here" isn't the message; lead with a high
view of Scripture and family orientation to attract believing families
looking for a biblically grounded church. Hero tagline is now "Rooted in
God's Word. A home for your family."; meta description reworded to
"Bible-believing, family-oriented church … Sundays at 10:00 a.m." Updated
[wiki/homepage.md](wiki/homepage.md) and
[wiki/gateway-church.md](wiki/gateway-church.md). Pushed to the PR branch.

## [2026-11-09] site | "Watch a Sermon" → YouTube streams tab (PR #13)
Owner asked for the homepage button to go to the live-streams tab
(https://www.youtube.com/@gatewaychurchsa9289/streams) rather than the
channel root. Changed the button href only; footer and Connect-page YouTube
links still point at the channel. Recorded the handle/streams URL in
[wiki/connect-channels.md](wiki/connect-channels.md) and updated
[wiki/homepage.md](wiki/homepage.md).

## [2026-11-09] query | Homepage design critique (PR #13 preview)
Owner asked for UI/design recommendations. Screenshotted the preview at
1280px and 390px (the latter via same-origin 390px iframes, since the
browser window would not shrink) and ran a hierarchy/usability pass.
Six findings recorded in [wiki/homepage.md](wiki/homepage.md) § Design
review: CTA below the fold on phones, no photo, calendar unusable at phone
width, calendar's 10:15 Sunday entries vs the stated 10:00, logo's opaque
white box, long centered hero paragraphs. Nothing changed on the site.

## [2026-11-09] site | Homepage design-review fixes (PR #13)
Owner: "implement what you can." Applied review items 1, 3, 5, 6: hero
reordered so the Sunday box and buttons sit directly under the tagline,
welcome paragraphs moved below it and left-aligned on phones, logo capped at
200px under 860px; calendar now has a second agenda-mode embed shown only
on phones while the month grid shows on wide screens; logo's opaque white
box hidden with `mix-blend-mode: multiply`. Stylesheet version bumped to
`?v=20261109b` on all 13 pages. Open: photo (item 2) and the 10:00 vs
10:15 Sunday time question (item 4). Wiki homepage.md updated.

## [2026-11-09] site | Wednesday Dinner holiday pause notice (PR #13)
Owner: dinners are cancelled after this coming Wednesday (Nov 11) for the
holidays and the Junior Convention; one dinner in November and one in
December, weekly schedule restarts after the new year; "stay tuned." Added
a `.pause-notice` box to `site/wednesday-dinner/index.html` with that
message and a dated pause in the script (`LAST_DINNER` 2026-11-11, `RESUME`
2027-01-03): ballot, countdown and results hidden until resume; the "This
Wednesday" banner stays through Nov 11. Rules unchanged. Stylesheet bumped
to `?v=20261109c` on all 13 pages. Wiki: wednesday-dinner-poll.md § Holiday
pause (new), summary and index line updated. Restart date and the spelling
"Junior Convention" are assumptions to confirm with the owner.

## [2026-11-09] ingest | what_we_believe.txt
Owner supplied a new five-article statement of faith (God and His Word;
Jesus Christ and Salvation; The Holy Spirit; The Church and Our Calling; Our
Hope) with an opening confession and scripture references per article. It
replaces the Google Site's 11-point list. Rewrote wiki/what-we-believe.md:
current statement table, site-page notes, previous statement kept as a
historical section; index.md and site-structure.md lines updated. New fact
surfaced: the church describes itself as a small, independent congregation
led by a team of elders.

## [2026-11-09] site | What We Believe page rebuilt from the new statement (PR pending)
`site/about/what-we-believe/index.html` now carries the five-article text
verbatim in a creed layout: large Playfair opening confession under a lime
rule, two-column article grid (title left, text right, stacks under 700px)
with hairline rules, scripture references as pills linking to Bible Gateway
in a new tab, and a closing invitation with "Plan a visit" and "Connect with
us" buttons. Meta description rewritten. Stylesheet: `.beliefs` rules
removed, "creed layout" block added; version bumped to `?v=20261109d` on all
13 pages. Branch `feat/what-we-believe` off main; preview on preprod via PR,
prod only on the owner's merge.

## [2027-01-01] KAN-304 | Firebase preview browsers
Added a separate desktop and mobile Chromium check with offline fixtures,
pinned schedule baselines and redacted failures. See [CI/CD](wiki/ci-cd.md).

## [2027-01-01] KAN-305 | Production smoke tests after Firebase deploy
Added `tests/smoke/run.mjs` and `tests/smoke/test.mjs`. The smoke runner reuses
`tests/preview/check.mjs` and `plans.json` and targets `https://gw-church.org`
with up to three Playwright attempts (30 s between retries) to handle CDN
propagation. A `--fixtures` mode exercises the browser logic against local site
files without hitting production. The `smoke` job in `prod-deploy.yml` runs after
both the prod and preprod-mirror deploy steps: unit tests first, then a fixture
sanity check, then the live smoke run. Wiki: ci-cd.md § Production smoke tests
(KAN-305) added.
