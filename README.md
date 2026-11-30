# Salvage Lot Watch — CS 322

**Bitbucket repository:** Pending. Replace this line with the repository URL after uploading the project to Bitbucket.

**Canvas demo video:** Pending. Replace this line with the Canvas link after uploading the 2–3 minute demo.

Salvage Lot Watch helps users search auction vehicles, save searches, and monitor individual vehicles for status and Buy It Now changes.

## How the app works

![Demo architecture showing Docker Compose, vanilla JavaScript fetch requests, Flask, MongoDB, fixture import, and the background worker](docs/readme/stack.svg)

![Search flow from a plain-English request through editable filters to vehicle results and watch actions](docs/readme/search-flow.svg)

[Detailed architecture and customer flow](docs/application-diagrams.md) · [Printable diagram viewer](docs/application-diagrams.html)

## Tech stack and MVP requirements

| Requirement | Implementation / remaining action |
| --- | --- |
| Docker | Flask web, MongoDB, and background worker run in Compose. Public demo uses `compose.demo.yaml`; private live feed uses `compose.yaml`. |
| Flask | Flask 3.1.2 JSON API, served by Gunicorn 23.0.0 on Python 3.12. |
| MongoDB | MongoDB 7.0 container; PyMongo 4.15.3. Inventory, users, settings, saved searches, watches, and alerts persist in MongoDB. |
| JavaScript + AJAX | Vanilla JavaScript and browser `fetch()`; no frontend framework or third-party JavaScript libraries. |
| REST / CRUD | Saved searches and individual lot watches support create, read, update, and delete. Representative routes appear below. |
| UX | Grid/list results, asynchronous loading and error feedback, validated filters, detail galleries, saved searches, watch checkboxes, and notification inbox/popups. |
| AI tool | OpenAI Codex assisted development, debugging, and test creation. No live model API is used by the app. See the exact prompt examples and scope below. |
| Repository | Upload the project to Bitbucket and share the repository URL by the course deadline. |
| No real credentials | `.env` and private exports/configuration are excluded from Git. `.env.example` contains placeholders only. A final staged/history secret scan remains a release check before publication. |
| README | Setup, versions, test commands, API, and required question answers included. Student must review the reflection draft below. |
| Video | Pending student recording and Canvas link. Suggested script: `docs/demo-video-plan.md`. |

## MongoDB data model

The demo uses separate MongoDB databases for inventory and account data. The app uses lot IDs to find vehicle history and account IDs to keep saved searches, watches, notes, and alerts scoped to their owners.

![MongoDB collections in copart_demo and copart_demo_accounts, linked by lot ID and account ownership and stored on a persistent Docker volume](docs/readme/database.svg)

## Run the public demo locally

Install Docker with the Compose plugin and Python 3 on the host. From the repository root:

```sh
python3 scripts/init_env.py
docker compose -p slw-demo -f compose.demo.yaml up --build -d
docker compose -p slw-demo -f compose.demo.yaml exec -T web python importer.py data/sample.csv
docker compose -p slw-demo -f compose.demo.yaml ps
```

Open **http://localhost:8001**. The public demo deliberately uses port 8001 so it can coexist with the private app on 8000. MongoDB is reachable only on the Docker network at port 27017. The demo has its own database and named volume; importing fixtures here does not replace private live inventory. Try temporary watches and saved searches as a guest, then create an account through the save notice or **Sign in → Create account** to preserve them and enable alerts. Regular accounts can demonstrate the core flow; administrator access is not needed.

`init_env.py` generates random local secrets. Do not copy the placeholder values from `.env.example` into `.env`. A fresh demo starts with scheduled live refresh disabled. Search, accounts, saved searches, watches, and tests work without an external feed. Synthetic rows do not include real vehicle photographs. Live galleries and actual inventory refresh require authorized Copart access and the private configuration described later; an evaluator does not need those to run the app.

To stop without deleting data:

```sh
docker compose -p slw-demo -f compose.demo.yaml down
```

## Run the tests

With the demo stack running, execute the automated suite against isolated test databases:

```sh
docker compose -p slw-demo -f compose.demo.yaml exec -T web python -m unittest discover -s tests -v
```

Tests stub external feed, ZIP, photo, and phone notification calls. They exercise real MongoDB persistence and account isolation.

## Required questions

### What is cool about your project?

A user can describe a vehicle search in ordinary language, review the interpreted filters, save the search, and track individual lots from either search results or their detail pages. Watchlists distinguish status changes, Buy It Now availability, and price changes, with separate opt-ins per vehicle. Alerts include why they triggered. A new watch starts with a baseline so simply watching an existing vehicle does not produce an immediate change alert. Inventory refreshes stage a complete snapshot before publishing, keeping the prior inventory searchable if a download or import fails.

### What AI tool(s) did you use, and for what specific tasks?

OpenAI Codex was used as a coding assistant for iterative Flask/Python and vanilla JavaScript implementation, debugging, MongoDB integration, automated tests, and documentation. The project owner supplied feature requests and reviewed the behavior. Examples of exact user prompts from the development conversation are:

> Add color as a filter.

> Store whether the user last used list view or grid view and always go back to last used.

> NOw that all the filters are in place do a deep dive on the describe what you're looking for to make sure we can pull out almost anything we want from a text request. Put together around 50 test cases to make sure it works.

> Create a watchlist. Allow vehicles to be added to the watchlist in any situation that makes sense. Make a watch list page that lists all of the vehicles on the watchlist. Add check boxes for each item on the watchlist to chose if we want alerts and for what type of alerts. You can figure out the alert optins that make sense.

Codex helped build and test **Describe what you’re looking for**, which turns a plain-English vehicle request into editable search filters. At runtime, `POST /api/search-draft` calls the rules-based parser in `search_parser.py`. The public demo runs without a model API key or inference service.

![Codex assists development and testing, while the running app calls a local Python parser and returns editable filters](docs/readme/codex-workflow.svg)

### What did you learn by applying the code / building the project?

Student reflection draft — review and adapt to your own experience before submitting: Building the project demonstrated how a Flask JSON API connects browser `fetch()` calls to MongoDB, how to keep account-owned resources separate, and why imported data needs normalization and validation. The notification workflow showed the importance of baselines and stable event IDs: repeatedly processing the same snapshot must not repeatedly alert the user. AI-generated changes still needed code review and tests against database and browser behavior.

### What were the main technical challenges? How did you solve them?

Feed values are inconsistent, so the app normalizes imported fields and groups safe spacing/hyphen variants of vehicle names while avoiding unrestricted fuzzy merges. Natural-language requests can be ambiguous, so a deterministic parser presents a reviewable draft and flags unsupported restrictions. Failed imports must not erase the searchable inventory, so refreshes stage and validate a replacement before atomically publishing. Alerts need account isolation and retry safety, so resources are owner-scoped and notifications use durable baselines, unique IDs, and queued delivery. Private feed credentials must stay out of a public project, so the live key is stored encrypted server-side with its encryption secret outside Git; the public demo uses fixtures instead.

## Individual vehicle watchlist

![A watch captures a baseline, the worker compares snapshots, and a matching change appears in the alert inbox](docs/readme/watch-alerts.svg)

Use **Watch** on any search card (grid or list) or a vehicle detail page. Guests can create temporary watches and saved searches. A notice offers immediate account creation; signing up or signing in transfers their selections into the account. Guest cookies last for the browser session, though browser session-restore settings may retain them. Temporary database records have an expiration for cleanup; only accounts receive notifications. **Watchlist** in the main menu lists all watched vehicles, including last-known details for lots that have left the inventory.

Each vehicle has checkboxes for alerts on/off, status changes (sale status, run status, condition, disappearance/reappearance), Buy It Now added/removed, Buy It Now price changes (increases and reductions), and phone push. In-app delivery follows the account's notification setting. Phone push also requires account-level setup. Initial creation establishes a baseline without sending a change alert. Checks happen after published inventory refreshes; changes between snapshots cannot be observed. Disappearance means no longer present in the feed, not proof of a completed sale.

| REST resource | Methods | Purpose |
| --- | --- | --- |
| `/api/watchlist` | GET, POST | List owned watches or watch an existing lot using `{"lot_id":"00010001"}`. |
| `/api/watchlist/<id>` | PATCH, DELETE | Update boolean opt-ins or remove an owned watch. |
| `/api/saved-searches` | GET, POST | Read or create named filter sets. |
| `/api/saved-searches/<id>` | GET, PATCH, DELETE | Read, modify, or delete an owned saved search. |
| `/api/saved-searches/<id>/status` | GET | Current match count, monitoring check time, and active methods. |
| `/api/lots`, `/api/lots/<id>` | GET | Search inventory or read a vehicle. |
| `/api/search-draft` | POST | Turn text into a reviewable filter draft. |
| `/api/alerts` | GET | Account notification inbox. |

Mutating API requests require the session's `X-CSRF-Token`; durable account-owned watches and notifications require sign-in. The UI supplies these automatically.


## Private live deployment reference

The following existing deployment notes apply to the private live-feed setup, not the public fixture demo above.

## Start and preserve data

Enable Docker Desktop’s WSL integration for Ubuntu. From this checkout:

```sh
python3 scripts/init_env.py
docker compose version
docker info
docker compose up --build -d
docker compose ps
```

`init_env.py` creates only missing deployment secrets in ignored `.env`, mode
600. Back up `.env` securely: `FEED_ENCRYPTION_KEY` decrypts stored feed keys and
notification topics. Do not regenerate it for an existing database. MongoDB uses
the `mongo-data` named volume. Restart/recreate containers without `down -v` to
preserve inventory and accounts. Flask listens on `127.0.0.1:8000`; MongoDB is not
published to the host. Use HTTPS and `COOKIE_SECURE=true` if deploying beyond
this local setup.

This WSL session needed `sudo -n -u andy docker ...` to refresh stale supplementary
group membership. A fresh Ubuntu login should accept the plain commands above.

The worker uses the standard Copart sales-data endpoint. No exporter file is
required. Enter your authorized feed key in Admin → Settings. The app stores the
key encrypted and excludes it from refresh history and logs.

A deployment with a custom legacy exporter can mount its private file and set
`COPART_EXPORTER_PATH` explicitly. To migrate only the key, copy the file into a
private temporary path in the worker and run
`python manage.py import-feed-config /path/in/container/copart.py` there. The
import preserves an existing encrypted key. Keep raw exports and credentials out
of Git.

## Inventory and refresh

The initial live snapshot was downloaded **2026-11-11T19:03:18.270343+00:00**:
140,285 rows read, 140,283 distinct lots, two malformed rows skipped, no duplicate
CSV lot IDs. Later schema updates reused this local snapshot without downloading
again. No fixture IDs are mixed into the live inventory.

Once the key is saved, queue a manual refresh:

```sh
bash scripts/refresh_inventory.sh
```

The refresh script **queues** a run; it does not block until download completes.
Check Admin → Overview for completion/failure. Manual and scheduled work share a
MongoDB queue and worker lease. After a failure, **Refresh now** can start a
retry immediately, consuming any retry already scheduled for that run. Automatic
refreshes and manual requests after a successful run retain the minimum interval. Scheduling starts disabled. Admin →
Settings includes **Refresh now** to queue a one-off run without saving or
changing schedule fields. Settings supports a fixed interval or a fresh randomized interval within bounds
after each completed run. The minimum allowed interval is 15 minutes (or the
larger deployment feed minimum). The independent worker downloads, validates,
stages and atomically swaps inventory; a download/validation/staging failure
leaves the last complete snapshot searchable. Credentials never enter responses,
analytics or application error messages.

To republish an already downloaded snapshot without calling the feed:

```sh
docker compose cp copart/salesdata.csv web:/tmp/salesdata.csv
docker compose cp copart/salesdata.csv.metadata.json web:/tmp/salesdata.csv.metadata.json
docker compose exec -T web python importer.py /tmp/salesdata.csv --snapshot
```

Lot numbers remain strings and are unique `_id` keys. Reimport uses replacement
upserts; repeated identical files do not create duplicates. Snapshot publication
stages data, indexes it, and atomically renames the collection. Source metadata
is recorded after the swap; a database failure in that narrow interval can leave
old metadata until a later publication. Snapshot validation rejects missing or
duplicate headers, empty data, unusable IDs, or more than 1% invalid rows.

For a **clean synthetic demo only**, before publishing live data:

```sh
docker compose exec -T web python importer.py data/sample.csv
docker compose exec -T web python importer.py data/sample.csv
```

Ordinary fixture imports into a collection marked live are rejected. Automated
checks use isolated collections/databases. Keep `data/sample.csv`,
`data/filter-sample.csv` and `data/matching.csv` for repeatable tests.

## Search, locations and photos

Categorical fields support multiple choices (OR within a field). Different
fields are ANDed. Year choices come from inventory, newest first; cylinder
counts sort numerically. Display labels preserve canonical feed values, including
engine decimals without trailing zeros and `DEFAULT` run status displayed as
**NONE**. Four lots with INCOMPLETE in make/model/trim are hidden by the shared
query builder without deleting their source records. This also applies to saved
searches, alerts and radius location counts.

ZIPs are five-character strings, including leading zeros. Exact city/state
filters refer to the **yard**, not the title’s issuing state. ZIP stays visible beside Sort. Nearest reveals
a typed distance field (default 0, meaning no limit; positive limits accept 1–3,000 miles). Distances
are approximate straight-line Python haversine distances, using yard coordinates
when available and cached Zippopotam.us ZIP centers otherwise. Radius and
ordering apply before count and pagination, cross state lines unless a state is
selected, and report lookup failures. The six closest matching cities are shown
first; expand More locations for the rest. Excluding a city excludes every yard
with that city name, including same-named cities in another state. Exclusions
remain visible for restoration and persist with saved searches.

The browser uses [ipapi.co’s client-IP endpoint](https://ipapi.co/api/) to suggest
an approximate US ZIP once per browser session when no ZIP/default is supplied.
This direct HTTPS request uses the visitor’s public IP, not the Flask server’s IP,
and sends no account data or cookies. Only postal/country are read; the app does
not store the returned IP or provider response. A manually entered/restored ZIP
wins. A five-second timeout or provider quota/error leaves manual entry available.
The suggestion adds display distances to the current result page without
changing filters, count or pagination; select Nearest to apply radius/order.
`distance_zip` is presentation state, omitted from saved search matching criteria.
Every displayed vehicle shows approximate miles or “Distance unavailable” for
a yard with no usable coordinates. VPNs and IP databases can suggest the wrong
ZIP; users can edit or clear it. ipapi.co is an external, rate-limited service;
production traffic may need a suitable plan. Automated checks stub the provider.

Yard distances are persisted in `yard_distances` per origin ZIP and yard with a
geometry fingerprint and computation time. Admin → Settings controls refresh
interval in days (1–3,650) and can request a rebuild. The worker precomputes known
origins and ZIPs in account defaults/saved searches; new origins backfill on
search. This is not a precomputed table of every US ZIP. Foreign/missing ZIPs
without usable yard coordinates cannot participate in US radius matching.

Reverse order flips the selected sort and its unique lot-ID tie-breaker, returns
to page one and is saved as structured criteria. Clearing the top ZIP resets to
the account’s non-geographic default sort, or Lot number if Nearest is the
default. Reset all clears criteria and loads a valid unfiltered search.

Grid uses source **standard-definition** URLs; List uses native thumbnails
(144×108 observed; scaled down on mobile, never stretched to row height).
Gallery metadata supplies actual supported URLs; no resolution suffixes are
invented. Observed source roles: thumbnails 144×108, standard 960×720, high
1280×960. Videos/blurred frames are excluded. Some lots lack particular sizes;
the viewer falls back to the best available source size and reports the gap.
Search only requests photos for displayed results, lazily near the viewport.
Enlarge opens an in-place high-resolution viewer with on-image arrows, keyboard
Left/Right, Escape and focus return. High-resolution URLs load only when opened
or navigated. No full gallery is downloaded in advance. Copart attribution stays
visible. Broken/missing photos use a consistent placeholder.

Vehicle detail pages have a photo gallery, wrapping thumbnail rows, readable
information sections, topic navigation, collapsed source metadata and an Explore
on Copart link where available. Returning restores criteria, view, sort, page
and scroll position. Grid/List share the same fields and result set.

Search fields use search-specific controls and autocomplete suppression hints;
Chrome can still override site hints or show extensions/OS suggestions. Field
help appears only after a one-second mouse hover. Keyboard focus receives an accessible text description without a visual popup. Escape
or leaving the control dismisses it.

## Describe a search — deterministic Python, no AI service

In **Refine your search**, expand **Describe what you’re looking for**, type a
sentence and choose **Build search**. The review shows interpretations,
unresolved phrases and conflicts; it fills editable manual controls. Choose
**Search** to apply. Building a draft never executes an inventory search.
Unresolved drafts are blocked until the text is corrected and rebuilt or the
user explicitly acknowledges using only the edited structured filters. Unsupported
restrictions are never silently discarded.

Examples:

- `Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now`
- `2017–2020 Tesla Model X within 250 miles of 97405, rear damage only, keys present, Buy It Now under $8k`
- `F-150 Lightning within 100 miles of 02108, under 50,000 miles, closest first`
- `2018 or newer Toyota Tacoma in OR or WA, no flood damage`
- `Subaru WRX STI with keys present`

`search_parser.parse_search(text, reference, now=aware_datetime)` accepts plain
reference data and returns `filters`, `interpretations`, `unresolved`,
`conflicts`, `ready`. It has no Flask, database, network or query execution.
`parser_reference.py` caches bounded make/model/yard/city references for five
minutes, keyed by collection and snapshot publication; it does not scan the
inventory on every request. `POST /api/search-draft` supplies references and
resolves origin ZIPs using the existing cache outside the parser. Search text is
not stored in saved searches, account preferences or analytics.

Precedence is explicit: cross-field OR guard, date/sort phrases, longest vehicle
identity aliases, typed prices/mileage, years, locations, categorical phrases,
then residual words. The shared `inventory.saved_criteria()`/`search()` validators
and `geo` query pipeline serve manual search, drafts, pagination, saved searches
and alert matching.

Supported grammar:

- Source makes/model families; longest phrases such as Model X, WRX STI and
  F-150 Lightning. Case/punctuation/dash normalization and reviewed spelling
  aliases such as Suburu, Chevy and VW. Ambiguous shared model names require a
  make. Unknown trims remain unresolved; only reviewed variants are translated.
- Single model years, `2002 to 2003`, `2017–2020`, `2018 or newer/older`,
  `after 2018` (2019 onward), `before 2018` (2017 or earlier).
- Exact `in Eugene, Oregon`, `in OR or WA`, `in ZIP 01001`, or `yard OR - EUGENE`.
  `within 100 miles of 02108` and unambiguous inventory-city origins are radius
  searches. City origins use the yard ZIP; multiple plausible states or ZIPs
  require a decision. No guessed geocoding beyond the existing ZIP resolver.
- `Buy It Now under $8k`, `current bid at least 500`, `estimated retail value
  between 8k and 12k`. `under/below/less than` and `over/above/more than` are
  **exclusive**; `up to/at most/at least/between` are inclusive. `8k` and `$8,000`
  are accepted. A price without its type is unresolved. Amounts use listed
  currency; there is no exchange-rate conversion or implied USD restriction.
- `under 50,000 miles`, inclusive odometer ranges with explicit miles. Miles
  restricts to US lots; source readings/brands remain unverified where indicated.
  Kilometers and unspecified odometer units require a decision. Exceptional
  source notes can still describe different units; inspect the source listing.
- Primary `rear/front/side/flood/hail/mechanical/rollover/burn` damage, same-field
  alternatives such as `rear or side damage`, and `no flood damage`. Secondary
  damage is not filtered and is explicitly stated in the interpretation.
- Keys present/absent/unknown are separate. Run and drive, engine-start source
  phrases, clean/salvage title, supported vehicle/fuel/transmission aliases.
- `auction today/tomorrow/this week/next week` uses America/Los_Angeles, with
  fixed-clock tests. ISO `auction on 2026-11-14` is supported. Date bounds are
  inclusive; weeks are Monday–Sunday (this week starts today).
- `closest first`, `lowest mileage first`, `soonest auction first`, `newest first`,
  `lowest Buy It Now first`. Sort intent is separate from filtering; missing
  values are not excluded merely by sorting.

Cross-field OR (e.g. BIN under 8k **or** bid under 5k), contradictory keys/ranges,
unknown places, unsupported equipment/color/feature requests and unconsumed
restrictions block a draft. Complex boolean expressions, negation outside the
supported exclusion grammar, arbitrary trim inference and fuzzy language are
not supported. This deliberately conservative grammar may ask for review of
some sentences a human finds obvious. Input is limited to 1,200 characters and
rejects malformed/control-character input.

**WRX evidence:** the inspected snapshot has 233 records mentioning WRX across
model group/detail/trim: 230 use group WRX, two IMPREZA, one IMPR 2.5I. Trim can be
WRX, WRX STI, STI, STI LIMITED and others. Reviewed `SUBARU_WRX` includes these
identities using fixed server predicates; `SUBARU_WRX_STI` requires STI in trim.
The electric F-150 Lightning spans F150/F150 LIGHT/All Models and LIGHTNING trims;
the older SVT LIGHTNING is excluded. Buy It Now is **price > 0**, not current bid.
The specific 2002–2003 WRX/Eugene/BIN request currently returns zero; the draft is
still correct.

To add aliases, update `vehicle_variants.ALIASES` and its fixed predicates for a
cross-group identity, `parser_reference.py` for model spelling aliases, or
`search_parser.CATEGORIES` for exact source categories. Confirm against the local
snapshot first, add table-driven cases and positive/near-miss Mongo fixtures,
and keep unsupported/ambiguous alternatives visible. Never construct MongoDB
operators or regexes from user text.

## Title and condition code research

[Full sale-document audit](docs/title-documents.md) covers every code and issuing
state in the snapshot, including the previously untranslated codes. Many are
state-specific document variants; they are not all salvage. Examples: RS/MN and
PS/CO are salvage; DV/CA and NU/ON are clean; BP/WI and CD/FL are non-repairable.
Unverified combinations stay unclassified. The menu distinguishes verified
states from unverified ones rather than applying a guess to an entire code.
Official broad categories do not guarantee registration eligibility.

`title_evidence.py` records newly reviewed Copart source links; `locations.py`
contains conservative pair mappings. The existing snapshot can be recategorized
without downloading or replacing lots:

```sh
docker compose exec -T web python scripts/update_title_groups.py
python3 scripts/title_document_report.py copart/salesdata.csv
```

D = Run & Drive Verified, S = engine starts, E = Enhanced vehicle. Enhanced is an
enhancement-program designation, not a mechanical inspection grade. N remains
Not specified / unverified: all 13 N records have blank Runs/Drives, and a later
public listing for one shows Run and Drive, so N must not be called a non-runner.
The audit links Copart’s definitions and source examples.

## Accounts, saved searches and alerts

Sign up/sign in through the account menu. Passwords use Werkzeug scrypt; sessions
are opaque server-side records with HttpOnly SameSite=Lax cookies. Mutations
require the session’s `X-CSRF-Token` (obtain from `GET /api/session`); JSON calls
must include `Content-Type: application/json`. Account status/role is checked
server-side. There is no email verification or password-reset flow yet.

Guest defaults live in browser sessionStorage. Signed-in Search preferences in
Settings persist grid/list, ZIP/radius, sort and page size across browsers;
defaults are distinct from an applied search. Saved searches are owner-scoped,
store validated structured criteria without pagination, and query current
inventory when reopened. A guest’s session-owned saves migrate on sign-in.
Existing ownerless local saves can be claimed explicitly by an admin.

Bootstrap a first admin securely, without putting a password in command history:

```sh
docker compose exec web python manage.py create-admin your-email@example.com --claim-local-searches
```

This refuses to overwrite an existing account. Admin supports Overview usage
ranges and refresh history, Users roles/activation (protecting the last active
admin), and Settings for refresh, distance cache and masked feed-key replacement.
Account/settings/analytics data lives in `copart_accounts` by default; inventory
and saved searches retain their original database. Events contain kind/time and
account ID where needed, never raw search text, ZIPs, passwords or feed keys.

Settings → Notifications enables private in-app alerts and optional ntfy push
(default off). Enable a saved-search watch to baseline current matches; only
subsequent new matches alert. Editing criteria re-baselines. The worker evaluates
after successful refresh, outside import and HTTP requests. Unique keys per
search/lot/channel prevent duplicate records on reruns. Failed push deliveries
have separate status and bounded retries; the in-app alert remains available.
A crash after provider acceptance can still cause external at-least-once push
delivery; the app guarantees unique database records, not provider exactly-once
transport.

Phone setup:

1. Sign in → Settings → Notifications → enable Phone push.
2. Install the ntfy phone app and add a subscription on `https://ntfy.sh` using
   your exact random topic from Settings. Copy topic is provided.
3. Choose Send test push (limited to one per minute). Provider acceptance is
   shown separately from actual receipt on your phone.
4. Enable alerts and push for a saved search. A subsequent successful manual
   inventory refresh can produce a new-match notification.

Anonymous ntfy topics are public to anyone who knows them. Match/change notices use brief messages. Opted-in morning digests include vehicle details; grouped auction-start reminders contain a count and direct users to the app for the full list. Keep the topic private. Requests target
only the fixed HTTPS ntfy.sh host, without redirects. Topic rotation cancels old
queued deliveries and requires a new phone subscription. Disable push stops new
app deliveries; unsubscribe from old topics on the phone separately.

## REST resources

- `GET /api/lots`, `/api/lots/<id>`, `/api/lots/<id>/photos`, `/api/filter-options`,
  `/api/snapshot`; pagination, validated filters, stable sort and empty/error JSON.
- `POST /api/search-draft`: interpret text only; no result execution or storage.
- Saved-search collection/item GET/POST/PATCH/DELETE; owner-enforced access.
- Session/auth, account preferences, Settings, alerts/read-all and per-search
  watch endpoints require session/CSRF as appropriate; settings/alerts require
  an account. Admin endpoints require server-enforced active admin access.

Filter schema/query validation is in `inventory.py`. Supported numeric bounds
for BIN (`price`), current bid, estimated value and odometer include min/max and
min_exclusive/max_exclusive; years use integer inclusive min/max. Exact filters
use source choices; exclusions use `$nin`. User-supplied operators, repeated or
unknown parameters, nonfinite numbers and reversed bounds are rejected.
`reverse=true`, `has_sale_date=true`, variant/keys/odometer_unit and excluded city
criteria work identically through saved searches and alerts. `page` and
`page_size` are validated then omitted from saved criteria.

## Verification commands

```sh
# Pure Python parser and boundary contracts; no services/dependencies required:
python3 -m unittest discover -s tests -p test_search_parser.py -v
python3 -m unittest discover -s tests -p test_contract.py -v
# Full suite with real MongoDB; uses isolated test collections/databases:
docker compose exec -T web python -m unittest discover -s tests -v
bash -n scripts/refresh_inventory.sh
# Browser dependencies in a project environment:
python3 -m venv .venv-browser
.venv-browser/bin/pip install playwright==1.56.0
.venv-browser/bin/playwright install --with-deps chromium
INVENTORY_URL=http://localhost:8000 .venv-browser/bin/python scripts/parser_browser_check.py
INVENTORY_URL=http://localhost:8000 .venv-browser/bin/python scripts/search_controls_check.py
INVENTORY_URL=http://localhost:8000 .venv-browser/bin/python scripts/gallery_browser_check.py
```

Browser checks can also run in a Playwright-equipped container on the Compose
network with `INVENTORY_URL=http://web:8000`. `parser_browser_check.py` creates and
deletes only its own guest saved search. `search_controls_check.py` checks the
live search controls without inventory writes. `gallery_browser_check.py` uses a
live OR/Lexus gallery and checks every frame/wraparound and lazy high resolution.
`seed_browser_fixture.py` and `platform_browser_check.py` use dedicated
`slw_test_*` databases, guard against production names, stub image/provider
traffic and cover accounts/alerts with fixtures.

Automated ntfy and refresh tests use stubs, never repeated live feed calls.
Tests cover pure grammar, zero results, query parity, WRX/STI/Lightning near
misses, ZIP errors/cache/radius, strict price bounds, ownership, alert baselines,
provider failure, scheduling, key encryption and distance persistence.
Screenshots go in ignored `artifacts/review/`.

## Course references and attribution

Read-only course/reference patterns, with new AI-assisted implementation and no
copied course solution code:

- `../Reference Files/CS322_PROJECT_REQUIREMENTS.txt`: November 29 Docker,
  Flask, JavaScript/AJAX, MongoDB, REST and UX requirements and MVP AI permission.
- `../Reference Files/Copart_MVP_Getting_Started.pdf`: CSV boundary, unique lot
  keys, validated saved criteria and vertical-slice milestone.
- `../cs322-reference/proj4-brevets/README.md`, `brevets/flask_brevets.py`,
  `brevets/templates/calc.html`: page/JSON routes and asynchronous DOM updates.
- `../cs322-reference/proj5-mongo/README.md`, `DockerMongo/app.py`: configured
  MongoClient and Flask collection access.
- `../cs322-reference/proj6-rest/README.md`, `DockerRestAPI/laptop/api.py`: JSON
  resources, query selection and browser consumption.

Projects 5/6 permit reuse of the student’s own prior work. No completed personal
Brevets checkout was available; Project 4 was a scaffold. Earlier course projects
remain untouched. Inventory/photos are attributed to Copart. Logo processing is
documented in `static/brand/README.md`; the original logo asset is unchanged.


## Refresh history, retries and admin site notifications

Admin → Overview lists the latest 50 refresh attempts with start/completion time,
manual/scheduled/retry source, attempt number, Passed/Running/Fault status,
import counts and safe fault codes (plus HTTP status where available). Records
are created before work begins and persisted across restarts. An interrupted
worker lease is recorded as a fault. A first fault gets **one** automatic retry,
no earlier than the feed minimum since the previous start; retry faults do not
create further retries. Regular enabled scheduled runs remain separate jobs.
The last successful inventory stays active when download/staging fails. A local
CSV-archive failure after successful publication is reported as a warning rather
than falsely marking the published inventory as failed.

Admin → Settings → Admin site notifications has independent In-app and ntfy
switches and category choices: refresh successes, refresh faults/retries, new
accounts, account access changes, site settings/feed-key changes, terminal
notification-delivery errors and worker/distance rebuild errors. Preferences
belong to each active admin. They affect future events; enabling a category does
not backfill old notices. In-app events appear in Alerts and link to Admin.
Phone setup uses the existing account topic; disabling site push leaves vehicle
watch settings alone. Disabling account-wide push stops all phone deliveries.
Site pushes contain only “Site update on Salvage Lot Watch. Open the app to view
it.” Failed site pushes never generate recursive site-error pushes. Role/status
and ownership checks apply when reading notices and delivering jobs.

## Relative inventory and Buy It Now windows

Select Newly added vehicles to reveal Number and Period (default **1 day**).
Days, weeks and calendar months are supported. Bounds are inclusive and use the
app’s Pacific timezone; month ends clamp to the last valid day. The filter uses
`first_seen_at`, recorded by this app, rather than the source creation timestamp.
Existing saved searches without a period retain their legacy “latest refresh”
meaning. Relative criteria stay relative when saved and when alerts run.

Buy It Now added recently has its own Number/Period controls, also defaulting to
1 day. `buy_now_added_at` is recorded when a subsequent import observes a
nonpositive/missing price become positive, or a new positive-price lot appears
once a snapshot baseline exists. Price changes while availability stays positive
preserve the date. Removal clears the current availability date; later return
gets a new observed date. Reimporting a snapshot preserves dates and is
idempotent. Existing positive-price lots have an **unknown** availability start
until a real transition is observed; recent-BIN searches exclude them. No past
dates are invented and refresh observations cannot reveal an exact change time
between snapshots. New parser phrases include `newly added in the last 3 months`
and `Buy It Now added in the last 1 day`.

The inline × immediately before the Apply filters arrow runs the same complete
reset as Reset all filters. It is a separate keyboard-accessible control rather
than a nested button. Field-help placement avoids visible option lists, preferring
the opposite side and then a clear adjacent position. List photo arrows use
smaller 24×28 controls with a slightly more transparent background.

Copart’s [published image/data license](https://www.copart.com/Content/US/EN/buyer/Sales/Image-and-Data-License-Agreement)
requires appropriate copyright/source notices with licensed material. The exact
per-thumbnail wording has not been established from the available feed
agreement, so existing per-photo and footer credits remain.


Latest local refresh verified: **2026-11-11T22:48:16.183791+00:00** downloaded,
**22:48:37.259362 UTC** published: 142,362 rows read, 142,360 lots, 2 malformed
rows skipped; 7,214 inserted and 135,146 modified relative to the previous view.
Historical Buy It Now start dates in this snapshot are unknown; tracking begins
with observed transitions in subsequent imports. Buy it Now is a single primary
filter; selecting it reveals the optional recently-added restriction and then
its Number/Period controls.

## Saved searches page

Use the top-menu **Saved searches** link (`/saved-searches`) to open, modify or
delete searches and switch new-match alerts and ntfy push on/off. The inventory
page retains Save this search; its former saved-search dropdown is removed.
Modify search opens the existing inventory filters with the saved name and
update option selected. Apply edited filters, then save to update the search.
Alerts require a signed-in account; guest searches can still be opened/deleted.

The page includes paginated alert delivery history, with separate in-app and
ntfy rows and queued/sent/failed/cancelled statuses. Push-only matches are included.
Sent means provider acceptance, not confirmed receipt on a phone. History is
owner-scoped and remains visible after a search is deleted.

Buy It Now price monitoring now uses **Price reduced**, a Measure selection,
and one inclusive Change threshold. Defaults are 5% or 100 in the listed
currency. There is no time window, direction selector or maximum threshold.
Only observed positive-to-positive same-currency reductions qualify. Each new
qualifying price event can alert again for the same lot; repeated evaluations
of that event are deduplicated. Existing saved time/direction/maximum fields
are ignored and removed on the next save. Baselines still exclude current
matches when enabling a watch.

Multi-select suggestions retain the typed query while choosing options, so
SUPRA and GR SUPRA can be selected without typing Supra twice. Leaving the
field restores the selected-value display. Grid photo preview arrow boxes are
about 20% shorter, trimmed from their top edge.

## Live in-app notification popups

Signed-in pages poll for new notification batches every 15 seconds while visible.
Vehicle alerts from a completed inventory evaluation share one popup; batches
with more than three alerts use one compact line per alert, with year/make/model,
city/state (or yard), BIN price, lot number, saved search and reduction percentage
when available. Vehicle details are preserved at match time. Popups remain until
dismissed and link to vehicles and the Alerts inbox. Dismissal is account-scoped
and does not mark inbox alerts read. Admin site notices also receive popups.
Previously generated alerts remain in the inbox without being replayed as popups.
No notification details are added to phone push messages.

Sale status is available in the search's Sale date section as a multi-select
source-value filter. It combines with other filters and persists in saved
searches/alert criteria. New imports normalize the source Sale Status column;
`scripts/update_sale_status.py` backfills older lots from their existing Auction
source details without downloading the feed or changing snapshot dates.

## Document, color and offer filters

Title & condition now separates **Document state** (the issuing jurisdiction)
from **Document type** (reviewed Copart title-code wording). State labels use
`OR - Oregon` and `ON - Ontario - Canada`; they do not use yard geography.
Document type suggestions narrow to the selected issuing states. The separate
broad Vehicle title type category remains available. Existing saved raw
`title_type` criteria still work. Document state/type and Color support multiple
selections. Make an offer eligible matches only an explicit Y/YES source value.
All filters use the shared inventory, saved search and alert validators.

`document_types.py` records 18 reviewed code/state names with Copart listing
URLs; [the audit](docs/title-documents.md) records uncertainty. Unverified
combinations keep their code/state rather than receiving a guessed description.
`scripts/update_document_filters.py` derives descriptions, color and offer flags
from stored source details without changing snapshot dates or calling the feed.
New CSV imports derive these fields automatically. The reverse-sort button now
shows only its arrows and retains its accessible label.

Newly added vehicles also supports minutes and hours (1–3,650). These use
elapsed time in UTC, including across daylight-saving changes. Saved criteria
remain relative; the existing 1-day default is unchanged.

## Describe-search audit and name grouping

[The 50-request audit](docs/describe-search-audit.md) records positive requests,
compound filters and deliberately blocked ambiguities. The parser now covers
natural color/status phrases, source-field alternatives, issuing-state names,
comma-containing document names, BIN shorthand, price reductions, amount/date
ranges, explicit state restrictions with radius searches and supported exclusions.
Negative amounts, unsupported equipment/negations and cross-field OR remain
visible for review. Drafts still do not execute inventory queries.

[The name audit](docs/vehicle-name-groups.md) found 28 equivalent make groups and
25 model groups within a make in the reviewed export. `vehicle_names.py` rebuilds
spacing/hyphen groups from each snapshot; the shared query expands selections
for inventory, saved searches and alerts without rewriting source names. It
preserves distinct trim words, numbers and other punctuation. Manual controls
suggest nearby spellings; text drafts list possible corrections for review.

Search controls use neutral HTML names plus `data-filter` application keys and
`autocomplete="off"`; API/saved criteria keep their established field names.
This reduces address-field signals without dummy password inputs or readonly
focus tricks. Chrome or extensions may still offer suggestions; the site cannot
control the user's saved-address setting.

City labels in Locations in your radius are multi-select toggles. Selected
labels are light blue; the separate × excludes a city and + restores it. The
picker uses all yard cities in the geographic radius and selected yard states,
independently of current vehicle/city filters. City inclusions/exclusions persist
in saved searches and alert criteria. Distance sorting remains available as
Distance: nearest first. View on Copart shares the card footer at bottom right
in grid and list views. Last refresh is shown at the upper right of the header.

Alert delivery history has an owner-scoped search-name dropdown, including
searches with historical deliveries. Alert popups omit BIN entirely when no
positive price is listed.

## Item Buy It Now price history

Item pages show paginated, confirmed snapshot observations, including initial
prices, later prices, availability removal/return and currency changes. Only
positive-to-positive same-currency changes populate price-reduction filters.
Staged events are confirmed against the published inventory before becoming
visible. Reimports are idempotent; failed snapshot swaps do not expose staged
prices. Existing older price-change records remain readable.

`scripts/seed_price_history.py` records the current snapshot as a baseline using
its known download timestamp; it does not invent earlier prices or dates or
call the feed. Future imports record observations automatically. The importer
cannot see changes between snapshots. No full image archive is downloaded.

The enlarged item-photo viewer uses on-image side arrows, keyboard navigation
and the 200% → 300% → 400% → original click-zoom cycle.

Last-used grid/list view now persists separately from search defaults: an account
field for signed-in users and account-scoped browser storage as a local fallback;
guests use browser storage. An explicit view-button choice becomes the remembered
view and takes precedence over an older view in a restored URL. ZIP and radius
are edited only in the results toolbar; hidden structured values preserve saved
searches and matching. The city picker always shows the search ZIP, and marks
its city as Your location when cached ZIP metadata identifies it. That origin
remains present even when other filters leave no matching local yards.

Signed-in Account opens an anchored dropdown with Settings, Saved searches,
Alerts, search preferences and Sign out. It supports outside-click dismissal,
Escape and arrow-key navigation. Guest sign-in continues to use the auth dialog.
Lot number is removed from the visible sort choices; the fallback is Year:
newest first. Legacy API/saved criteria remain valid, and old Lot number UI
preferences are displayed as newest-year sorting rather than an invalid choice.

## Parser responsiveness and listing-language fixes

Make/model lookup maps are built once instead of rebuilt for every feed alias. Literal substring prechecks avoid compiling patterns for values absent from the request. Reference data stays cached for a published snapshot and invalidates when its publication timestamp changes; unversioned fixtures retain a short fallback expiry. Requests still produce the same reviewable validated drafts. On a 145,825-lot local snapshot, representative requests parsed in about 55–69 ms with loaded references; the initial reference build took about 2.6 seconds. Timings vary by machine, snapshot, and request; a new web worker can still pay the initial reference-loading cost. Generic “for sale” text is not a make/model filter, and contextual key-status phrases are consumed before matching a feed make named KEYS.

Popup batches containing one to three alerts show an individual popup per item. Four or more show one grouped box with one line per item. Dismissing an individual popup preserves its siblings and does not mark inbox alerts read.

## Admin user management

Admin → Users supports creating accounts with an email, password, role, and active switch. Email search updates as you type with a short debounce, escaped literal matching, pagination, and cancellation of stale requests. Delete removes the chosen account and its sessions, saved searches, watches, notifications, and delivery records; administrator audit records remain. The current administrator cannot delete their own account, and the last active administrator cannot be deleted. Passwords use the same scrypt hashing and validation as sign-up and are never returned in API responses or audit logs. Creation does not send an invitation email.

`GET /api/admin/users?email=partial&page=1`, `POST /api/admin/users`, and `PATCH`/`DELETE /api/admin/users/<id>` require an active administrator; mutations also require CSRF.

Search-result Enlarge supports the shared click-centered photo zoom: 200%, 300%, 400%, then original size. Photo changes and reopening reset the zoom. A mocked browser regression is available with:

```sh
INVENTORY_URL=http://localhost:8001 .venv-browser/bin/python scripts/photo_zoom_browser_check.py
```

### Daily auction list

Open **Daily auction list** in the top menu to see today and the following six days, with previous/next-week controls. Select **Daily auction list** on any watched vehicle or saved-search card. On Watchlist, select one or more rows (or Select all watches) and use **Add to daily auction list** beside Delete selected for bulk inclusion. **Remove all alerts** turns off every alert checkbox and daily-list inclusion for selected vehicles, cancels queued change pushes, and keeps the vehicles on the watchlist. Current saved-search matches and watched vehicles are combined by lot number; overlapping selections appear once. Filters on saved searches still apply. Removed vehicles and vehicles without an auction date are excluded. Auction dates and any available sale times use the yard calendar/time zone supplied by the feed.

Account holders can enable a morning digest, choose a delivery time before noon (default 07:00), and select in-app and/or existing ntfy phone delivery. The default delivery time zone is calculated locally with tzfpy from the cached coordinates of the user's ZIP; users can override it. The last detected browser ZIP is offered when no account search default is set and is retained with the delivery settings. DST follows the selected IANA zone. No email service is configured.

The worker checks the schedule independently of inventory refreshes. Digests use the latest published inventory, send only on days with matching vehicles, and have stable per-user/date IDs to avoid duplicates after retries or dismissals. A worker returning after the scheduled time catches up until noon local time. Phone lists are split into messages below 3 KB so all selected vehicles fit. Provider acceptance does not guarantee phone receipt. Guest selections remain session-only and migrate with saved searches/watches when an account is created or signed into.

REST endpoints: `GET /api/daily-auctions?start=YYYY-MM-DD` (seven-day calendar), `PUT /api/daily-auctions/settings` (account delivery settings), and `PATCH /api/daily-auctions/sources/{watch|search}/{id}` with `{"enabled": true}`. All changes require the existing CSRF token; source updates are owner-scoped.

### Password changes

Users can change their password in **Account → Settings**, supplying the current password and confirming the new password. Administrators can use **Admin → Users → Change password** to reset an account password without knowing the old one. Passwords must contain 12–256 characters, are stored only as scrypt hashes, and are never returned or written to audit logs. A change revokes the affected user's other sessions. A password version also invalidates stale sign-ins that race with a reset. The current session stays signed in when changing your own password. No password email is sent.

REST: `PUT /api/account/password` with `current_password` and `new_password`; admin-only `PUT /api/admin/users/{id}/password` with `password`. Both require the existing session CSRF token.

Reduced Buy It Now prices in grid/list search cards show the first recorded positive price crossed out above the current price when the current price is lower and the currencies match. Multiple reductions retain the starting price rather than the penultimate price. The search API batches first-price history lookups for the visible page; cards do not request separate histories.

### Filter choices and persistent searches

Make, model and other chooser lists now use the rest of the current search: for example, Tesla limits model choices to Tesla models, and choosing a model narrows colors, locations and other fields. Each chooser omits its own selection when finding alternatives, so users can still select multiple models or colors. Numeric, sale-date, exclusion, archive and positive-radius filters are included. Choices load on focus and use bounded snapshot-aware caching; stale responses cannot overwrite newer choices. The existing full `GET /api/filter-options` response remains supported; the UI requests one field at a time with `field=model` (or another known field) and the same validated search parameters.

The bottom of the filter panel provides **Lot number**, accepting up to 20 comma-separated exact numeric lot IDs and preserving leading zeros. Lot number combines with other criteria and is supported in saved searches and saved last-search parameters.

Returning to Inventory restores the last successful search, including filters, sorting, page size, page and view. Guests retain these parameters in localStorage across browser sessions; this does not make guest watchlists or saved searches permanent. Account holders also store their last search on the server, without expiry, so another signed-in browser can restore it. Explicit query links, saved searches, Reset, and Start a new search with defaults are user actions that can replace the previous parameters. Search-state changes use `PUT /api/preferences/last-search` with a validated local query string and CSRF protection. Browser/site-data clearing removes local copies; the signed-in account copy remains until replaced or the account is deleted.

Search cards show **Auction Date – M/D/YYYY** or **Auction Date – Pending** in grid and list views. List-view Watch sits at the top right, above the bottom-right Copart link. Make an Offer eligible is inside the Buy It Now options; previously saved eligible-only criteria remain visible without silently adding a Buy It Now restriction. Daily auction cards include direct Copart links when supplied by the feed, and readable sale-type labels: Pure Sale, On Approval, and On Reserve for the feed's On Minimum Bid value. Auction date/time details are read from the feed's Auction section.

### Account auction notifications and daily briefing

Use **Account → Auction notifications** for morning delivery time, ZIP-derived or manual time zone, in-app/phone channels, optional starting-soon reminders (1–1440 minutes), and inclusion of all watched vehicles and/or all current saved searches. Existing per-source Daily auction list selections remain available. An explicit per-vehicle mute, including **Remove all alerts**, excludes the vehicle even when it also matches a saved search. Rechecking Daily auction list or using the bulk Add action clears its mute. Account-wide inclusion automatically covers newly added vehicles/searches.

Morning delivery on the Daily auction list is a collapsed summary linking to those central settings. The calendar displays only days with vehicles; an empty week explains how to select sources. A compact briefing shows the latest three changed watched vehicles from the last seven days and a private unread-alert link.

The reminder worker checks eligible accounts at most once per minute. It requires a usable source auction date, time and time zone, and refuses ambiguous/nonexistent DST wall-clock times. It groups nearby reminders (up to 15 minutes, shortened for short lead times), flushes urgent pending starts, freezes delivery batches for recovery, deduplicates by account/lot/start time, and drops phone jobs after the auction starts. In-app reminders contain all due vehicles; phone reminders summarize the group. Times describe auction starts, not the precise time each vehicle crosses the block.

### Private vehicle notes

Signed-in users can save up to 10,000 characters below At a glance on a vehicle page. A notepad button appears on search, watchlist and daily auction cards with an existing note. Notes remain associated with the account and lot number across inventory removal/reappearance, and are separate from archive retention. Empty notes delete the record. Guests have no notes controls or API access; another account, including an app administrator, cannot retrieve someone else's note through the API. Admin account deletion removes that account's notes.

### User activity and performance analysis

Admin → Users shows 30-day usage summaries and an Activity dialog with adjustable 7/30/90-day totals, recent visits, active days, searches, detail views, saved searches, watches and unread-alert counts. Foreground heartbeats estimate active seconds; hidden/unfocused tabs and tabs without interaction for two minutes stop contributing. Overlapping tab heartbeats are rate-limited and capped by server elapsed time. A 30-minute reporting gap starts a new visit. Active time and elapsed visit duration are displayed separately. Timing begins with this deployment; historical session durations cannot be reconstructed. Daily totals use UTC. Visit and day records remain until account deletion.

Admin → Performance provides the top ten accounts by server API request count in the selected range, literal email search for other accounts, and comparison of up to ten users' average/p95 series. Solid/dashed lines distinguish average/estimated p95. Global summary cards and volume remain site-wide. Global timings remain anonymous; a separate, admin-only account-attributed collection retains seven days of minute aggregates. Identity is derived from the server session, never a client-supplied account ID. No request bodies, query strings, note text, ZIPs or credentials are collected. Historical anonymous samples cannot be attributed retrospectively. Inventory refresh markers show import windows and outcomes; missing historical finish times are marked as unknown.

Refresh history can show only non-passing outcomes, including currently running attempts. Filtering happens before the latest-50 limit, so faults older than the latest fifty successful attempts can be found.

### Archived photo metadata

Successful source gallery lookups now retain the explicitly supplied thumbnail, standard and high-resolution URL sets without a TTL. Archiving freezes an available gallery manifest into the full archived record. Existing expired cache metadata can be recovered with `python scripts/preserve_photo_metadata.py`; this downloads no images. Purging the last retained record for a removed lot also removes its standalone manifest, while active/relisted lot metadata is protected. **Image bytes are not copied:** full galleries that disappeared before their URLs were recorded cannot be reconstructed, and Copart may eventually remove the referenced image files. The UI uses the same gallery/zoom controls and reports thumbnail fallback honestly.

### Copart purchase-cost estimates

The triangle appears only next to non-crossed-out Buy It Now prices and opens a read-only fee breakdown. Account Settings saves buyer type and secure/non-secure funds, bidding method and title delivery; defaults are **public/non-licensed + non-secure funds**. All adjustments are made in Account Settings, including title/vehicle category overrides, optional tax, transport, broker/other amounts and applicable Copart-affiliated financing. Optional amounts apply per vehicle; the dropdown always uses the displayed Buy It Now price. Only U.S. USD schedules are verified; CrashedToys needs a separate schedule. Unclassified titles assume non-clean with a confirmation notice; missing market/currency metadata is labelled as an assumption.

`data/copart-fees-us.json` contains 36 factual fee schedules extracted on **2026-11-14** from Copart's public CMS pages, with source URLs and SHA-256 hashes: public, licensed-standard and licensed-preferred; clean/non-clean titles; standard/heavy vehicles; secure/non-secure funds; and preliminary/live virtual bid bands. Buy It Now uses the non-live virtual bid schedule. Decimal arithmetic rounds percentage fees to cents, half up. Where Copart prints adjacent whole-dollar shared endpoints, the next band's lower bound wins (e.g. $100 enters the $100 band); explicit .99 boundaries are preserved. Title delivery assumes a single title, so combined shipments can differ. Membership, taxes, transport, location-specific charges, storage and late/relist penalties are not silently inferred. The estimate is not an invoice; Copart's actual terms, eligibility and future fee changes govern.

Sources: [public buyer fees](https://www.copart.com/content/us/en/member-fees-us-non-licensed), [licensed standard fees](https://www.copart.com/content/us/en/member-fees-us-licensed-less), [licensed preferred fees](https://www.copart.com/content/us/en/member-fees-us-licensed-more), [fee explanations](https://www.copart.com/Content/us/en/blog/how-auction-fees-work-at-copart). No paid API or email service was added.


### Display currencies

The top-right currency selector supports USD, CAD, MXN, EUR, GBP, CHF, PLN, UAH, GEL, AED, SAR, JPY, KRW, CNY, INR, AUD, NZD, BRL, COP and NGN. Account choices persist on the user record; guest choices remain in browser local storage. Converted amounts are estimates displayed only in the selected currency with its symbol. US dollars use $; other dollar symbols carry a country prefix (CA$, MX$, AU$, NZ$, BR$, CO$). Missing source currency or unavailable rates remain explicit. Vehicle data, saved filter thresholds, historical observations and alert matching retain their original amounts and currencies. Notification delivery text retains source amounts; on-site structured prices and fee breakdowns use the display selection. All fee calculations still occur in USD before display conversion.

[Frankfurter](https://frankfurter.dev/) supplies daily reference rates through its v2 API, with no account or key. The background worker updates one shared MongoDB table, default every 60 minutes. Admin → Settings → Currency exchange rates accepts 15–10,080 minutes and shows the provider link, attempt/success times, next attempt, reference-date range and errors. Errors retain the last successful table and retry after at most 15 minutes. The API is called by the server, never once per user or price. Frequent polling does not make the source rates real-time. Currency settings and scheduling are separate from inventory refreshes.

The site remains English-only. Interface translation, including dataset field labels, is a future decision; source vehicle data and the English search parser have not been translated.

### Pushover phone notifications

In **Account settings → Notifications**, select **Pushover**, enter the Pushover
user key and an application API token from your Pushover account, then select
**Use this provider**. Use **Send test push** to check delivery. Existing phone
push selections for saved searches, watched lots, and auction notifications
use the selected provider. Saved credentials are encrypted and kept private.
