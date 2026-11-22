# Salvage Lot Watch — application diagrams

Reviewed November 15, 2026 against the current source and recorded verification status. These diagrams describe the existing repository, not a proposed replacement architecture. Mermaid diagrams render directly on GitHub; [the browser viewer](application-diagrams.html) presents the same diagrams together.

## System architecture

```mermaid
flowchart TB
    Customer["Customer browser<br/>Inventory · vehicle details · saved searches<br/>Watchlist · daily auctions · alerts · account"]
    Admin["Administrator browser<br/>Users · refresh history · performance · settings"]
    subgraph Docker["Docker Compose — application host"]
        Web["Gunicorn + Flask 3.1.2<br/>HTML templates · REST JSON API<br/>Authentication · CSRF · ownership checks"]
        Search["Search engine<br/>Validated filters · local text parser<br/>Contextual choices · distance calculations<br/>Indexes · reference and result caches"]
        Features["Account features<br/>Saved searches · watches · notes<br/>Auction schedules · fee estimates<br/>Alerts · administration · metrics"]
        Worker["Background Python worker<br/>Refresh queue and lease<br/>Scheduled digests and reminders<br/>Alert evaluation · delivery retries · cleanup"]
        Import["Snapshot pipeline<br/>Download → validate → stage → index<br/>Record history and removed lots<br/>Atomically publish active inventory"]
        Mongo[("MongoDB 7.0 · persistent volume<br/>Active and archived lots · price history · gallery metadata<br/>Accounts · sessions · saved searches · watches · notes<br/>Alerts · delivery jobs · settings · metrics · refresh logs")]
        Files["Private local files<br/>Ignored .env and deployment secrets<br/>Read-only exporter configuration · CSV exports"]
        Fees["Versioned U.S. fee tables<br/>Local Decimal-based calculator<br/>Buyer and payment preferences"]
    end
    Feed["Authorized Copart inventory feed"]
    Gallery["Copart gallery metadata and image CDN"]
    Geo["ZIP lookup service<br/>Browser IP-to-ZIP suggestion"]
    Phone["ntfy service → subscriber phone"]
    Customer -->|"HTML + vanilla JS fetch / JSON"| Web
    Admin -->|"Administrator-only requests"| Web
    Web --> Search
    Web --> Features
    Search <--> Mongo
    Features <--> Mongo
    Features --> Fees
    Web -->|"Queue manual refresh"| Mongo
    Worker <--> Mongo
    Files --> Worker
    Worker -->|"Authorized scheduled download"| Feed
    Feed --> Import
    Worker --> Import
    Import --> Mongo
    Web -->|"Resolve gallery; retain URL manifest"| Gallery
    Customer -->|"Load image files"| Gallery
    Search -->|"Resolve ZIP when needed"| Geo
    Customer -->|"Optional approximate ZIP suggestion"| Geo
    Worker -->|"Queued phone deliveries"| Phone
    Mongo -->|"Account alerts returned through API"| Web
    Web -->|"Inbox and polled popups"| Customer
```

The browser never receives the private feed key. The worker uses server-side configuration; protected credentials are encrypted at rest with deployment secrets outside Git. MongoDB is internal to the Docker network. The current private Compose configuration exposes HTTP port 8000 on the host; a production HTTPS gateway is a separate deployment step.

Inventory change alerts evaluate published snapshots. Morning digests and auction reminders run on their own schedules. A failed staging import retains the previous searchable snapshot. Archive retention is configurable. Gallery manifests retain URLs, not image bytes, so upstream image removal can still affect archived galleries.

The application uses no runtime AI model service. OpenAI Codex assisted development; the natural-language search feature uses the local deterministic parser. Fee tables are local reference data, not a live Copart billing API.

## Feature roadmap

Deployment update: the batch shown below as in development has now passed all 194 automated tests and the integrated browser checks, and has been deployed. The live-site fee triangle and breakdown were also verified. The diagram preserves the original planning snapshot.

Status means: **completed** = previously implemented and verified; **in development** = implemented in source with final regression/deployment still to confirm; **planned** = explicitly deferred work or recommendations, as labelled. No delivery dates are implied.

```mermaid
flowchart LR
    subgraph Done["Completed — verified baseline"]
        D1["Inventory search<br/>Structured and text filters · contextual choices<br/>Distance · grid/list · remembered searches"]
        D2["Vehicle research<br/>Photos and click-centered zoom<br/>Auction dates · Buy It Now history"]
        D3["Accounts and monitoring<br/>Guest-to-account migration<br/>Saved searches · compact watchlists<br/>Change alerts · bulk selection and deletion"]
        D4["Auction planning and operations<br/>Daily auction calendar · morning delivery<br/>Archives and retention · refresh history<br/>Admin users · baseline performance metrics"]
    end
    subgraph Current["In development — final verification / deployment"]
        C1["Buyer tools<br/>Private vehicle notes<br/>U.S. fee breakdowns and account defaults"]
        C2["Auction experience<br/>Central notification settings · start reminders<br/>Only populated calendar days<br/>Compact morning controls · recent-change briefing"]
        C3["Admin insight<br/>User activity and visit estimates<br/>Per-user performance comparisons<br/>Inventory refresh markers · non-passing filter"]
        C4["Archive galleries<br/>Durable photo URL manifests<br/>Recover available cached gallery metadata"]
    end
    subgraph Next["Planned / deferred — scope labelled"]
        P1["Deferred by owner<br/>GitHub publication paused<br/>Email delivery on hold"]
        P2["Submission tasks<br/>Owner records 2–3 minute demo<br/>Add Canvas link and review reflection"]
        P3["Recommended release work<br/>HTTPS hosting · restore-tested backups<br/>Production capacity validation<br/>Credential review before publication"]
        P4["Ideas — not approved or scheduled<br/>Vehicle comparison · bid budgets<br/>Inspection checklist · purchase tracking"]
    end
    D1 --> C1
    D2 --> C4
    D3 --> C2
    D4 --> C3
    C1 -.-> P4
    C2 -.-> P3
    C3 -.-> P1
    C4 -.-> P2
```

The current batch has had an earlier 193-test full run and an integrated browser workflow pass. Subsequent refinements still require a final run and deployment confirmation; neither source presence nor this document proves that they are live. Historical activity cannot be reconstructed, and older full galleries cannot be recovered if their metadata was never captured. Fee estimates cover verified U.S./USD schedules; CrashedToys and other countries need separate support.

GitHub is the repository host. Bitbucket is not part of this project. Recommendations are possibilities, not commitments; public hosting and backup work should be assessed before opening the app broadly.

## Customer user flow

```mermaid
flowchart TB
    Enter["Open Inventory<br/>Restore last search and grid/list preference"]
    Query["Type a description or choose filters<br/>Review interpreted filters · ZIP and distance · sort"]
    Results["Browse matching vehicle cards<br/>Photos · auction date · current price · source link"]
    Detail["Open vehicle<br/>Gallery and zoom · details · price history<br/>Copart link · fee estimate"]
    Auth{"Signed in?"}
    Guest["Temporary watch or saved search<br/>Warn that browser-session selections can be lost"]
    Join["Create account or sign in<br/>Transfer temporary watches and searches"]
    Account["Account-owned watch or saved search<br/>Choose monitoring options"]
    Notes["Write private vehicle notes<br/>Open notepad icon on future cards"]
    Watch["Manage Watchlist<br/>Review last change · select vehicles<br/>Delete · disable alerts · add to daily list"]
    Saved["Manage Saved searches<br/>Edit filters · enable/disable monitoring<br/>Review matches and delivery history"]
    Settings["Account → Auction notifications<br/>Choose sources, lead time and morning time<br/>ZIP-derived or manual zone · in-app/phone"]
    Daily["Daily auction list<br/>Only dates with scheduled vehicles<br/>Navigate weeks · recent changes · Copart links"]
    Check["Background checks<br/>Published inventory changes<br/>Morning time or auction reminder becomes due"]
    Alerts["Receive in-app alert or configured phone push<br/>Change popups: up to 3 individual; larger batches grouped"]
    Inbox["Alerts page<br/>Read · manage unread alerts<br/>Select individual or all alerts · delete selected"]
    Return["Return to Inventory<br/>Last search remains available"]
    Enter --> Query --> Results
    Results --> Detail
    Detail -->|"Back to results"| Return
    Return --> Results
    Results -->|"Watch or save search"| Auth
    Detail -->|"Watch vehicle"| Auth
    Auth -->|"No"| Guest
    Guest -->|"Sign up or sign in now"| Join --> Account
    Guest -->|"Continue as guest"| Results
    Auth -->|"Yes"| Account
    Detail -->|"Account required"| Notes
    Account --> Watch
    Account --> Saved
    Watch -->|"Include vehicles"| Daily
    Saved -->|"Include matching vehicles"| Daily
    Account --> Settings
    Settings -->|"All selected source types or explicit selections"| Daily
    Daily -->|"Open vehicle"| Detail
    Settings --> Check
    Watch --> Check
    Saved --> Check
    Check -->|"Eligible event and delivery enabled"| Alerts --> Inbox
    Inbox -->|"Investigate vehicle"| Detail
```

Guests can explore and temporarily save selections, but notifications and durable account data require an account. Private notes also require an account. Auction reminders refer to the auction's start time, not an exact vehicle crossing time. Vehicles without usable auction dates do not appear in the daily schedule. Phone delivery requires the user's ntfy setup; email remains on hold.

The user-flow diagram includes the current batch's intended final behavior. Use the roadmap above to distinguish that behavior from the verified baseline. Administrative workflows are represented in the architecture and roadmap, rather than mixed into the customer journey.
