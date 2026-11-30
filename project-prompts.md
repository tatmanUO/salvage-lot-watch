# Salvage Lot Watch project prompt log

Chronological record of **76 project-related user prompts** from this chat. The original prompt text is preserved, including spelling, punctuation, formatting, repeated requests, and later corrections. The short entry titles are editorial labels.

This log includes project planning, implementation requests, verification, progress requests, and account or deployment troubleshooting. It records what was requested, rather than asserting that each request was completed. Later prompts can revise or replace earlier requirements.

Times come from the saved chat transcript and are shown in **America/Los_Angeles** and UTC. All included project prompts were recorded on November 11, 2026.

Excluded: environment and recovery metadata, the standalone `+` fragment, and the later questions or instructions about compiling this log. Assistant replies, generated passwords, and tool output are not included.

## 1 First working milestone

**Recorded:** 2026-11-11 10:24:42 PST · 2026-11-11 18:24:42 UTC

````text
Read the CS 322 rubric, my existing Copart CSV exporter, and the scrubbed sample in this repo. Build the first working milestone using Flask, MongoDB, Docker Compose, and plain JavaScript fetch(). Use the CSV as the integration boundary and preserve the existing exporter. Use the actual CSV headers to choose the lot identifier and initial filters.  

Make the sample import repeatable without creating duplicate lots. Serve paginated inventory through a Flask JSON endpoint and build a browser page where changing a filter updates the results without reloading. Document the startup and test commands. Run the Compose stack and verify the import, API, and browser flow. Show me the files changed and the checks that passed.
````

## 2 Course requirements and reference projects

**Recorded:** 2026-11-11 10:38:48 PST · 2026-11-11 18:38:48 UTC

````text
Build my CS 322 Copart Auction Search MVP in this repo. Inspect the course requirements, reference projects, and existing data pipeline first, then implement and verify the first milestone.

Read `CS322_PROJECT_REQUIREMENTS.txt` and any MVP outline or rubric in the repo. The November 29 deliverable uses Docker, Flask, JavaScript, AJAX, MongoDB, REST, and UX.

Look for **`copart.py` in the reference files folder**. This is my existing script for pulling the Copart dataset and exporting it to CSV. Read it before designing the importer or MongoDB schema. Identify its dependencies, configuration variable names, CSV output path, and the fields it writes. Compare those fields with any sample CSV to confirm the lot identifier, missing-value conventions, and available filters. Preserve `copart.py` and build a separate importer that reads its CSV output. Use a scrubbed sample for development and tests, and keep credentials and live exports out of Git. If the sample is missing, use the confirmed headers from `copart.py` to build a small synthetic fixture and document that choice.

Inspect the Fall 2026 course repos in `~/projects/cs322-reference` or wherever they’re available in this workspace. Focus on Project 4 for Flask and AJAX, Project 5 for MongoDB, and Project 6 for REST. Include my completed Brevets checkout if available. Treat these files as read-only reference, identify the specific patterns you use, and follow the course rules on code reuse.

**First milestone**

- Start Flask and MongoDB with Docker Compose and persist MongoDB data across restarts.
- Import the sample CSV. Importing it twice should leave one record per lot.
- Build a paginated Flask REST endpoint with server-side validation for filters based on the CSV fields.
- Build an inventory page using plain JavaScript `fetch()` so changing a filter updates results without reloading the page. Include loading, empty, and error states.
- Document how to start the stack, import the sample, open the page, and run the checks from a clean checkout.

Give me a short implementation plan, then proceed with the build. Run the Compose stack and verify the import, duplicate handling, API filters, pagination, and browser behavior. If a check is blocked, report the exact command and error. At the end, summarize what changed, which course files informed the implementation, and which checks passed.

The next milestones are saving the same validated search, refreshing inventory through `copart.py`, and sending one test email when a new lot matches. Add editable AI-drafted filters once the manual workflow works. For this first pass, focus on getting the CSV into MongoDB and making it searchable in the browser.
````

## 3 Docker verification and milestone recovery

**Recorded:** 2026-11-11 10:48:37 PST · 2026-11-11 18:48:37 UTC

````text
Resume work on my CS 322 Copart Auction Search MVP. Docker Desktop is now installed on Windows. The first milestone is already implemented, and four contract tests passed. The previous run could not verify MongoDB, the Flask API, persistence, or the browser flow because Docker was unavailable.

Read the README, inspect git status, and use the existing Compose configuration, importer, tests, and browser check. Preserve my current changes and keep fixes focused on issues you find during verification.

Run docker compose version and docker info from Ubuntu to confirm this session can reach Docker Desktop. If either fails, give me the exact error and the Windows or WSL action needed to unblock it.

Start the existing stack with docker compose up --build -d. Confirm Flask responds and can connect to MongoDB. If startup fails, inspect the container logs and fix the project-side cause.

Import data/sample.csv twice using the documented command. Run the contract and integration tests and verify against real MongoDB that the second import creates zero duplicate lots. Check API filtering, pagination, and invalid filter handling. Restart the stack without deleting its volumes and confirm that the imported lots are still searchable.

Run scripts/browser_check.py against the running app. If Playwright is missing, use the project’s documented setup or a project virtual environment. Verify in a real browser that changing a filter updates the displayed results without a full page reload.

Fix any project-side failures and rerun the affected checks. Update the README with the commands that worked and any remaining blockers. Leave the stack running and give me the local URL so I can try it in my Windows browser.

Use the synthetic fixture for this run. The existing copart.py in the reference files folder is the source for the CSV format and should remain unchanged. Finish verifying this milestone before starting saved searches, scheduled refreshes, alerts, or AI-drafted filters.
````

## 4 WSL integration

**Recorded:** 2026-11-11 10:50:19 PST · 2026-11-11 18:50:19 UTC

````text
WSL integration was off. Continue with last prompt
````

## 5 Live inventory and saved searches

**Recorded:** 2026-11-11 11:00:55 PST · 2026-11-11 19:00:55 UTC

````text
Add saved searches and load a fresh Copart inventory snapshot into my local CS 322 MVP. The existing Flask, MongoDB, Docker Compose, and JavaScript app works at `http://localhost:8000`, and the first milestone passed its integration and Chromium checks.

Read the README and inspect `git status`, the importer, filter validation, and inventory page. Preserve my current changes and build on the existing implementation.

**Download and import live inventory**

- Find my existing `copart.py` in the reference files folder. It downloads the Copart inventory CSV to `copart/salesdata.csv`. Use its existing authorized feed configuration to run a fresh download. If credentials or feed access are missing, tell me which configuration is needed. Keep credentials and the raw export out of Git and command output.
- Validate that the download is a readable CSV with the expected headers and usable lot numbers before publishing it to the app. Run the existing importer against it and report rows read, lots inserted or updated, and rows skipped.
- Keep synthetic fixture lots out of the live inventory view. If the download or import fails, keep the current inventory searchable. Keep the fixture available for repeatable tests.
- Confirm that the browser shows actual Copart lots and that filtering and pagination work against the imported inventory. Record when the snapshot was downloaded and document how I can refresh it manually.

**Add saved searches**

- Let me name and save the filters currently applied to the results. Store the criteria in MongoDB independently of pagination and reuse the inventory API’s server-side filter validation.
- Add REST endpoints and browser controls to create, list, reopen, and delete saved searches. Reopening a search should restore its filters, return to page one, and query the current inventory without a full page reload.
- Use the fixture for repeatable tests. Verify that a saved search survives a reload and container recreation, picks up a newly imported matching fixture lot, and stays deleted after deletion. Then confirm that saving and reopening a search works against the live snapshot.

Run the existing tests and add focused coverage for saved searches. Fix any failures, update the README, and leave the stack running at `http://localhost:8000`. Report the snapshot timestamp, imported lot count, and verification results. Keep refresh manual for this milestone.
````

## 6 Responsive search page redesign

**Recorded:** 2026-11-11 11:16:35 PST · 2026-11-11 19:16:35 UTC

````text
Redesign the existing Salvage Lot Watch inventory page into a polished, responsive vehicle auction search interface. Work in the current Flask, MongoDB, Docker Compose, and vanilla JavaScript app at `http://localhost:8000`. Preserve filtering, pagination, saved searches, and the manual inventory refresh.

Inspect the existing page and a representative sample of live lots first. Identify the actual photo fields and verify whether they contain direct image URLs or links to galleries. Use a card thumbnail where the feed provides a usable image, with a clear placeholder for missing or broken photos. Preserve the aspect ratio, lazy-load offscreen thumbnails, and verify that the page only requests images for results it displays. Use the feed’s existing authorized photo access and preserve any required attribution.

Build a responsive search page with the Salvage Lot Watch name in the header. If I’ve added a selected logo asset to the repo, use it. Give desktop users a filter sidebar and a photo-first results grid. Give mobile users a filter drawer with a clear Apply button. Show the result count, removable active filter chips, and a clear reset action. Put common filters first and group advanced filters by topic. Make Save Search easy to find once filters are applied, and make saved searches easy to reopen or delete.

Use consistent card layouts and plain-language labels. Show the available fields that help buyers decide whether to open a lot. Distinguish current bid, Buy It Now, and estimated value when the feed supports them. Include a clear link to the source listing where available. Use a restrained palette, readable typography, and accessible focus states. Keep loading, empty, error, and missing-photo states visually consistent with the rest of the page.

Start the Compose stack and verify the redesign in Chromium at desktop and mobile widths. Check filter changes, pagination, saved-search restoration, keyboard navigation, and cards with missing or broken photos. Run the existing backend tests and capture one desktop and one mobile screenshot for review. Leave the app running and tell me what changed and which checks passed.
````

## 7 On demand auction photos

**Recorded:** 2026-11-11 11:30:17 PST · 2026-11-11 19:30:17 UTC

````text
Are the auction photos downloaded as needed?
````

## 8 Additional search parameters

**Recorded:** 2026-11-11 11:31:30 PST · 2026-11-11 19:31:30 UTC

````text
It looks great. We need to have the following search parameters:
````

## 9 Requested filter list

**Recorded:** 2026-11-11 11:31:32 PST · 2026-11-11 19:31:32 UTC

````text
Filters
Lots anyone can bid on
New
Wholesale Iconvehicles only
Newly added vehicles
Exclude
Vehicle title type
Odometer
Year
Vehicle condition type
Search near ZIP code
Vehicle type
Make
Model
Engine type
Transmission
Fuel type
Drive train
Cylinder
Auction name
Location
Body style
Sale date
````

## 10 Logo based page design

**Recorded:** 2026-11-11 11:42:38 PST · 2026-11-11 19:42:38 UTC

````text
I added Salvage Lot Watch Logo.jpg to the reference page. Redesign the appearance of the page based on the look of the logo.
````

## 11 Remove the introductory banner

**Recorded:** 2026-11-11 11:50:25 PST · 2026-11-11 19:50:25 UTC

````text
This takes too much space. Let's just remove it. THE SEARCH BEFORE THE BID

Find your next opportunity.
Explore Copart inventory. Narrow the field. Keep the finds that matter.
````

## 12 ZIP search vehicle details accounts and administration

**Recorded:** 2026-11-11 11:57:50 PST · 2026-11-11 19:57:50 UTC

````text
Extend my existing Salvage Lot Watch app at `http://localhost:8000`. Work in the current Flask, MongoDB, Docker Compose, and JavaScript codebase. Start by reading the README and inspecting the search UI, saved-search logic, inventory schema, photo fields, and `scripts/refresh_inventory.sh`. Preserve the existing inventory and saved searches. Give me a short implementation plan, then build and verify the work in stages.

### 1. ZIP code and radius search

Use Zippopotam.us server-side to resolve U.S. ZIP codes to approximate coordinates. Calculate straight-line distance in Python using the auction yard’s coordinates where available and its ZIP center as a fallback. Cache ZIP lookups and calculate distance once per yard per search. Keep ZIPs as strings so leading zeros survive.

Add a ZIP field, radius selector, and **Nearest** sort. Show approximate distance in both search layouts. Apply radius filtering and sorting before counting and paginating results. Searches should cross state lines unless a state filter is also selected. Save ZIP and radius as part of saved searches. Give users clear feedback when a ZIP is unknown or the lookup service is temporarily unavailable.

### 2. Card and list views with a vehicle detail page

Add a **Grid / List** toggle. Both views must show the same vehicle fields, filters, sort order, result count, and pagination. Switching views should preserve the current results and page. Use **standard-definition photos in the card grid** and **thumbnails in the list view**.

Make each vehicle open a dedicated detail page with all available user-facing vehicle and auction information. Group the fields into readable sections such as vehicle details, condition and damage, title, auction, pricing, and yard. Put the vehicle name, key auction details, and source-listing link near the top. Label price fields according to what the feed actually provides.

Spend time on the detail page. Make it responsive and photo-first, with a large main image, a thumbnail strip, keyboard-friendly gallery controls, and a full-screen viewer for high-resolution photos. Load high-resolution images as the user opens or navigates the gallery. Make returning to search restore the filters, sort, view mode, page, and scroll position.

Inspect the actual photo links and supported sizes before implementing. Use the source’s supported photo URLs and preserve attribution. If a requested size is unavailable, use the best available image and report the gap. Handle broken and missing photos gracefully.

### 3. Accounts and preferences

Create a separate logical MongoDB database for accounts, user preferences, site settings, and analytics. Keep inventory in its existing database. Add sign-up, sign-in, and sign-out using established password hashing and server-side session handling.

Remember guest preferences in the browser session. Persist signed-in preferences to the account across browsers. Start with grid/list mode, default ZIP and radius, sort order, and results per page where supported. Keep these defaults distinct from the filters applied to a particular search. Scope saved searches to their owner and provide a migration path for the existing local saved searches.

### 4. Admin panel and inventory refresh

Add a separate admin area with server-enforced admin access. Include sections for **Overview**, **Users**, and **Settings**.

- **Overview** shows inventory count, last successful refresh, next scheduled refresh, recent failures, and basic usage metrics over a selected date range. Track searches, vehicle detail views, saved searches, and active accounts. Keep analytics useful without collecting raw search text, ZIPs, or credentials in event logs.
- **Users** shows account details, role, status, creation date, and last activity. Allow admins to activate or deactivate accounts and manage roles. Record administrative changes and protect the last active admin from accidental removal.
- **Settings** provides a fixed refresh interval in minutes and a **Randomize refresh interval** checkbox. When checked, show minimum and maximum minute fields and select the next interval within that range after each completed run. Validate settings on the server and respect the feed’s allowed refresh rate. Keep manual refresh available and prevent manual and scheduled runs from overlapping. Run scheduled work outside Flask’s request process. A failed refresh should leave the last successful inventory searchable.
- Add a masked admin control to set or replace the API key used for the inventory feed. Show whether a key is configured. Keep the key server-side and encrypted at rest if stored in MongoDB, with the encryption key supplied separately through the deployment environment. Exclude secret values from logs, API responses, and analytics.

### Verification and handoff

Use fixtures for repeatable tests and the existing live snapshot for visual review. Verify ZIP radius and Nearest sorting, grid/list field parity, photo sizes, detail-to-search navigation, guest and signed-in preferences, saved-search ownership, admin permissions, and fixed and randomized refresh settings. Test scheduling with a stubbed refresh so verification does not repeatedly call the live feed.

Run the existing backend and Chromium checks. Capture desktop and mobile screenshots of the search and vehicle detail pages, plus an admin screenshot with secrets masked. Update the README with setup, admin bootstrap, refresh behavior, and test commands. Leave the app running at `http://localhost:8000` and report what passed and any limitations you found in the feed.
````

## 13 Admin account and generated password

**Recorded:** 2026-11-11 11:59:46 PST · 2026-11-11 19:59:46 UTC

````text
- I’ll provide the admin email. tatmana@gmail.com. Generate a password for me and display it so I can save it.
````

## 14 Individual text field clear controls

**Recorded:** 2026-11-11 12:00:10 PST · 2026-11-11 20:00:10 UTC

````text
add an × inside the right edge of each text search field. Show it only when the field contains text. Clicking it should clear that field and leave the other filters alone. Give it a keyboard-accessible label, such as “Clear ZIP code.”
````

## 15 Account settings and alerts

**Recorded:** 2026-11-11 12:13:45 PST · 2026-11-11 20:13:45 UTC

````text
Add account-only alerts and a **Settings** page to Salvage Lot Watch. Support two channels: **in-app alerts** and **phone push through ntfy.sh**. Start by reading the README and inspecting the existing authentication, account preferences, saved searches, and inventory refresh workflow. Reuse the existing Flask, MongoDB, Docker Compose, and JavaScript setup.

### Account settings

Add a Settings page accessible from the signed-in account menu. Organize it into **Search preferences** and **Notifications**.

- Under Search preferences, let users edit their default grid/list view, ZIP code and radius, sort order, and results per page where supported. Save preferences to the account so they apply across browsers.
- Under Notifications, let users enable in-app alerts and opt into ntfy push. Show which saved searches have alerts enabled and let users change those settings. Default push to off.
- Require a signed-in account for all alert and settings endpoints. Enforce ownership server-side for saved searches, alerts, and preferences.

### In-app alerts

Add an **Alerts** link or bell with an unread count. Show the matching vehicle, auction yard, saved search name, and match time. Let users open the lot, mark alerts as read, or mark all as read.

After a successful inventory refresh, evaluate alert-enabled saved searches using the same matching logic as the search page, including ZIP radius. When a user enables alerts or changes a search’s criteria, record the current matches as the baseline. Alert on subsequent new matches. Store a unique delivery key per saved search, lot, and channel so reruns and overlapping worker attempts don’t create duplicate records. Keep notification delivery outside the web request and inventory import.

### ntfy phone push

Generate a long, random ntfy.sh topic per account when the user opts in. Show instructions for subscribing in the ntfy mobile app, plus **Copy topic**, **Send test push**, **Rotate topic**, and **Disable push** controls. Rate-limit test pushes and send requests only to the fixed `https://ntfy.sh` host.

Anonymous ntfy.sh topics are public. Explain that in Settings and use a generic push message such as **“New match on Salvage Lot Watch. Open the app to view it.”** Keep vehicle details, search criteria, account information, and private links inside the authenticated app. Keep the topic out of logs and other users’ responses. If ntfy delivery fails, keep the in-app alert available and track the delivery status separately.

### Verify and hand off

Use two test accounts and fixture inventory. Enable alerts for one saved search, import one new matching lot and one nonmatching lot, and verify one in-app alert and one queued push. Repeat the import and verify no duplicates. Test unread counts, account isolation, preference persistence, push opt-out, topic rotation, and provider failure. Stub ntfy in automated tests. Use the Settings page’s test button for a live phone check.

Run the existing tests and the new alert and settings checks. Update the README, leave the stack running at `http://localhost:8000`, and give me the steps to subscribe on my phone and try an alert.
````

## 16 Multiple choice filters

**Recorded:** 2026-11-11 12:19:13 PST · 2026-11-11 20:19:13 UTC

````text
In the search fields, I want to be able to choose multiple options like choose Tesla and Toyota under vehicles or choose Eugene, Portland, and Seattle in city. Add this feature to any search field that it makes sense to add to.
````

## 17 Remove unavailable bidder eligibility

**Recorded:** 2026-11-11 12:22:32 PST · 2026-11-11 20:22:32 UTC

````text
Remove this from the reine your search: 
Lots anyone can bid on
Not available in this feed. Check bidder eligibility on Copart.
````

## 18 Buy it Now label

**Recorded:** 2026-11-11 12:22:56 PST · 2026-11-11 20:22:56 UTC

````text
Change buy it now avilable to just Buy it Now
````

## 19 State province and country labels

**Recorded:** 2026-11-11 12:25:17 PST · 2026-11-11 20:25:17 UTC

````text
For the location state filter it shows the 2 letter abbreviation. I want it to show something more like OR - Oregon. For places not in the united states I want to include the Country name after the state name. Like AB - Alberta - Canada
````

## 20 Vehicle type code research

**Recorded:** 2026-11-11 12:27:43 PST · 2026-11-11 20:27:43 UTC

````text
The vehicle type dropbox doesn't make sense. It's just a bunch of letters. Try to figure out what the letters mean. Maybe there is another column we can use that makes more sense.
````

## 21 Resume canceled project work

**Recorded:** 2026-11-11 12:28:18 PST · 2026-11-11 20:28:18 UTC

````text
I accidently canceled something. PLease rerun the canceled thing and I'll approve it and then continue where we left off.
````

## 22 Project progress list

**Recorded:** 2026-11-11 12:29:11 PST · 2026-11-11 20:29:11 UTC

````text
Make a list of what you are working on and the progress.
````

## 23 Vehicle title type research

**Recorded:** 2026-11-11 12:30:57 PST · 2026-11-11 20:30:57 UTC

````text
Vehicle title type also doesn't make sense. It's just a bunch of two letter values. See if there is a better field we can use for Vehicle title type.
````

## 24 Search and detail photo navigation

**Recorded:** 2026-11-11 12:36:48 PST · 2026-11-11 20:36:48 UTC

````text
On the search area, can we put arrows on each side of the photo that allows us to go between photos of the item? Also, add these arrows on the individual items page.
````

## 25 Precomputed yard distances

**Recorded:** 2026-11-11 12:42:58 PST · 2026-11-11 20:42:58 UTC

````text
Precompute yard distances and save in a table. Add a parameter in the admin panel to let me choose the table refresh interval in days.
````

## 26 Continue project work

**Recorded:** 2026-11-11 12:44:19 PST · 2026-11-11 20:44:19 UTC

````text
Continue
````

## 27 Dataset photo counts and gallery iteration

**Recorded:** 2026-11-11 12:48:15 PST · 2026-11-11 20:48:15 UTC

````text
Most of the items have 10 or 12 images. Inspect the dataset and confirm that we are able to interate through images with the arrows.
````

## 28 Compact list thumbnails

**Recorded:** 2026-11-11 13:01:07 PST · 2026-11-11 21:01:07 UTC

````text
Under list view check the height of the thumbnail and make sure the list view photo is the same height, not enlarged.This will probably decrease the height of each item in list view which will allow us to see more items in a window.
````

## 29 Chrome location autofill

**Recorded:** 2026-11-11 13:01:07 PST · 2026-11-11 21:01:07 UTC

````text
When I click on some fields like the various location fields I get a google chrome popup that tries to autofill a location. Can we tell Chrome to not do that?
````

## 30 ZIP control beside Sort

**Recorded:** 2026-11-11 13:06:49 PST · 2026-11-11 21:06:49 UTC

````text
When I choose to search for zip code, I'd like to have a zip code field pop up next to the sort thing.
````

## 31 Available year dropdowns

**Recorded:** 2026-11-11 13:07:53 PST · 2026-11-11 21:07:53 UTC

````text
When I am in the refine your search area I would like a popup list of the available years to show.
````

## 32 Deterministic natural language parser

**Recorded:** 2026-11-11 13:09:31 PST · 2026-11-11 21:09:31 UTC

````text
Build a deterministic natural-language search parser for Salvage Lot Watch. I want to type a sentence like “Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now” and get an editable search draft that the existing inventory search can run. Use Python and the app’s existing data. The parser should work without an LLM or paid API.

### Inspect the existing search first

Read the README and inspect the filter schema, query builder, saved searches, alerts, yard and ZIP-radius logic, and the MongoDB fields for vehicles, titles, damage, mileage, and prices. Check representative values from the actual inventory. Identify how Subaru WRX, Impreza WRX, and WRX STI appear in the data, and determine which field actually indicates Buy It Now availability.

Give me a short implementation plan, then proceed. Put the parser in a dedicated Python module that accepts text and reference data and returns a structured draft. Keep request handling, database lookups, and query execution outside the core parser. Reuse the existing filter validator and query builder.

### Parse the phrases buyers actually use

- **Vehicle identity.** Recognize makes, models, and trims using aliases grounded in the inventory. Prefer the longest matching phrase so `Model X`, `F-150 Lightning`, and `WRX STI` are handled as units. Handle capitalization, punctuation, and common spelling variants. Keep ambiguous matches visible for review. Support explicit year ranges, single years, and open-ended phrases such as `2018 or newer`, with clear inclusive or exclusive bounds where supported.
- **Location.** Distinguish an exact yard city and state from a radius search. `In Eugene, Oregon` means Eugene yards. `Within 100 miles of Eugene, Oregon` uses a resolved location and a 100-mile radius. Support ZIPs, state names and abbreviations, and yard names when the existing filters allow them. Preserve leading zeros in ZIPs. Ask for clarification when a place has multiple plausible matches. Reuse the existing location lookup and cache.
- **Prices and mileage.** Support `8k`, `$8,000`, `under`, `up to`, `at least`, and `between`. Keep Buy It Now price, current bid, estimated retail value, and odometer separate. `Buy It Now under $8k` means Buy It Now is available and its price is below $8,000. If someone says `under $8k` and the price type is unclear, ask which price they mean. Apply the same care to odometer units.
- **Condition and auction details.** Recognize supported phrases for damage, title, keys, run and drive, vehicle type, fuel type, auction date, and other fields the feed and search actually support. Treat `keys present` differently from `keys unknown`. Handle relative dates using the app’s timezone and test them with a fixed clock.
- **Alternatives and exclusions.** Support same-field choices and exclusions where the existing filter schema can express them, such as `rear or side damage` and `no flood damage`. Keep `under $8k Buy It Now or under $5k current bid` as an unresolved expression unless the app can represent that cross-field OR correctly. Surface conflicts such as `keys present and no keys`. Never silently turn an OR into an AND or drop a restriction.
- **Sort intent.** Map phrases like `closest first`, `lowest mileage first`, and `soonest auction first` to supported sort modes. Keep sort intent separate from a filter that excludes vehicles.

Use small, readable parsing functions and explicit precedence rules. Resolve specific phrases before generic ones so `Buy It Now under $8k` stays together. Keep aliases maintainable and avoid scanning the full inventory on each request. Bound input length and handle malformed input cleanly.

### Add the search experience

Add a **Describe what you’re looking for** field and a **Build search** button. Return validated filters, human-readable interpretations, and any unresolved phrases or conflicts. Show what the parser understood and what needs a decision. Populate the existing form with editable values, then let me click **Search** to apply them. An ambiguous request should never quietly run a much broader search.

Use the same filters for regular search, pagination, saved searches, and alerts. A saved search should work from its structured filters without parsing the original sentence again.

### Verify it end to end

Add table-driven tests with expected filters and expected warnings. Include these cases:

- `Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now`
- `2017–2020 Tesla Model X within 250 miles of 97405, rear damage only, keys present, Buy It Now under $8k`
- `F-150 Lightning within 100 miles of 02108, under 50,000 miles, closest first`
- `2018 or newer Toyota Tacoma in OR or WA, no flood damage`
- `Subaru WRX in Springfield` with multiple plausible locations
- `Tesla under $8k` with an ambiguous price field
- A cross-field OR, a contradictory request, an unsupported filter, and a request that yields zero matches

For the WRX example, verify that the draft represents **2002–2003, Subaru, the correct WRX model or trim mapping, Eugene yards, and Buy It Now availability**. A zero-result search can still be correct. Verify that the form displays the interpreted criteria, that I can edit them, and that applying the draft returns the same results as entering those filters manually.

Run the existing tests and a Chromium check covering **type → build → review → edit → search → save → reopen**. Document supported phrases, known ambiguities, and how to add aliases in the README. Leave the app running and give me a few example searches to try.
````

## 33 Radius locations and city exclusions

**Recorded:** 2026-11-11 13:10:30 PST · 2026-11-11 21:10:30 UTC

````text
When I seach by radius, i'd like to have a display of all the locations included in the search and have an x I can click to remove a city from the search.
````

## 34 Closest cities and additional locations

**Recorded:** 2026-11-11 13:12:03 PST · 2026-11-11 21:12:03 UTC

````text
When displaying the locations in the search radius, let's display the 6 or 8 closest cities with a drop down to show and choose to x each of the remaining locations.
````

## 35 Numeric cylinder ordering

**Recorded:** 2026-11-11 13:13:10 PST · 2026-11-11 21:13:10 UTC

````text
Cylinder count in the search field goes from 0,1,20,12,2,3,4. It needs to be sorted from lowest to highest integer values.
````

## 36 Default sorting after clearing ZIP

**Recorded:** 2026-11-11 13:14:01 PST · 2026-11-11 21:14:01 UTC

````text
When I am searching by location and click the x to remove the zip code on the top of the search I want to go back to the default sort option.
````

## 37 Exclude Incomplete vehicles

**Recorded:** 2026-11-11 13:15:02 PST · 2026-11-11 21:15:02 UTC

````text
Do not display any items that say Incomplete in the title.
````

## 38 Enlarged photos on the search page

**Recorded:** 2026-11-11 13:16:07 PST · 2026-11-11 21:16:07 UTC

````text
On the search page, I want an enlarge photo button that brings up high definition photos of the car I click on so I don't have to leave the search page to get the high def photos.
````

## 39 Only lots with sale dates

**Recorded:** 2026-11-11 13:17:34 PST · 2026-11-11 21:17:34 UTC

````text
Under sale date in the search fields, add a button that only shows items with sales dates.
````

## 40 Reset filters loading failure

**Recorded:** 2026-11-11 13:18:26 PST · 2026-11-11 21:18:26 UTC

````text
When I choose reset filters it is unable to load inventory. Fix that so it loads a default search of some sort.
````

## 41 Custom distance beside ZIP

**Recorded:** 2026-11-11 13:21:40 PST · 2026-11-11 21:21:40 UTC

````text
When I search by nearest a zip code field is added. I want a distance field added as well with a default value of 100. Let me change the value to whatever number I want.
````

## 42 Disable search field autofill

**Recorded:** 2026-11-11 13:22:53 PST · 2026-11-11 21:22:53 UTC

````text
My chrome browser is still asking to autofill location fields when I don't want that to happen. Can we disable the autofill on all search fields?
````

## 43 Enlarged gallery arrows

**Recorded:** 2026-11-11 14:18:35 PST · 2026-11-11 22:18:35 UTC

````text
When I enlarge the photos in the search I want to use arrows to move between images like we did in the thumbnails.
````

## 44 Sale document code meanings

**Recorded:** 2026-11-11 14:20:56 PST · 2026-11-11 22:20:56 UTC

````text
Under sale document, There are a lot of items that start with 'Other sale document' and end with a 2 letter code. Is there a way to make sense of this. Is it possible each one is for a salvage title for an individual state or something? Can you look at data for each item that has an other sale document and try to narrow down what each one means?
````

## 45 Vehicle condition code meanings

**Recorded:** 2026-11-11 14:21:32 PST · 2026-11-11 22:21:32 UTC

````text
Vehicle condition gives me four options D, E, N, S. Can you narrow down what those mean?
````

## 46 NONE run status label

**Recorded:** 2026-11-11 14:21:59 PST · 2026-11-11 22:21:59 UTC

````text
Under run status, instead of displaying default, I want it to say 'NONE'
````

## 47 Engine decimal formatting

**Recorded:** 2026-11-11 14:23:26 PST · 2026-11-11 22:23:26 UTC

````text
On engine type, remove in zeros in the decimal place. So 0.150000L would become 0.15L
````

## 48 Collapsible description search

**Recorded:** 2026-11-11 14:26:46 PST · 2026-11-11 22:26:46 UTC

````text
For the Describe what you’re looking for, I want something I can click on in the refine search thing that opens a field I can type my search in. Istead of having a dedicated field on the top.
````

## 49 Organize vehicle detail information

**Recorded:** 2026-11-11 14:27:42 PST · 2026-11-11 22:27:42 UTC

````text
When I open a specific item the picture and data to the right seem great. Under the image though the data isn't very well organized. Figure out a better way to organize and display the data.
````

## 50 Wrap detail thumbnails into rows

**Recorded:** 2026-11-11 14:28:22 PST · 2026-11-11 22:28:22 UTC

````text
On the item display page, the thumbnails below the image need to be scrolled to see them all. I would prefer to have a second or third row of thumbnails instead of a scroll.
````

## 51 Explore on Copart button

**Recorded:** 2026-11-11 14:28:51 PST · 2026-11-11 22:28:51 UTC

````text
On the item page, instead of a Explore vehicle information button, I would like an expore on copart button.
````

## 52 Reverse search order

**Recorded:** 2026-11-11 14:30:21 PST · 2026-11-11 22:30:21 UTC

````text
Next to the sort button in the search page, put in another button that lets me reverse the order of the search.
````

## 53 Delayed field information

**Recorded:** 2026-11-11 14:31:16 PST · 2026-11-11 22:31:16 UTC

````text
Make sure that when I hold me mouse over a field for more than 1 second a pop up shows up that gives us information about the field.
````

## 54 Permanent ZIP and IP location suggestions

**Recorded:** 2026-11-11 14:35:05 PST · 2026-11-11 22:35:05 UTC

````text
Let's parmanently leave zip code next to the sort dropdown. Is there an api we can use to get the zip code based on their ip address? Implement if so. Once this feature is enabled then make sure we include vehicle distance for each vehicle.
````

## 55 Access the admin panel

**Recorded:** 2026-11-11 14:40:37 PST · 2026-11-11 22:40:37 UTC

````text
How do I access the admin panel?
````

## 56 Admin sign in troubleshooting

**Recorded:** 2026-11-11 14:42:47 PST · 2026-11-11 22:42:47 UTC

````text
When I type in tatmana@gmail.com in the sign in page a ling does not appear.
````

## 57 Retrieve the admin password

**Recorded:** 2026-11-11 14:43:06 PST · 2026-11-11 22:43:06 UTC

````text
I don't know what the password is.
````

## 58 Refresh now in schedule settings

**Recorded:** 2026-11-11 14:44:09 PST · 2026-11-11 22:44:09 UTC

````text
In the admin panel in the refresh schedule let me click refresh now.
````

## 59 Refresh history faults and one retry

**Recorded:** 2026-11-11 14:48:16 PST · 2026-11-11 22:48:16 UTC

````text
Keep track of inventory refreshes. List if it passed or if there is a fault. Do one retry on a fault.
````

## 60 Admin site notification channels

**Recorded:** 2026-11-11 14:49:20 PST · 2026-11-11 22:49:20 UTC

````text
Add admin site notifications that will show up in app or with ntfy.sh. Allow the admin to choose these option indepentetly.
````

## 61 Admin site notification categories

**Recorded:** 2026-11-11 14:50:05 PST · 2026-11-11 22:50:05 UTC

````text
Also add options for what will show up on site notifications. New users, faults, errors, etc... add anything that may be useful
````

## 62 Field help placement beside dropdowns

**Recorded:** 2026-11-11 14:51:42 PST · 2026-11-11 22:51:42 UTC

````text
The field information pop up is popping up over the data drop down. Make sure it pops up on the opposite side of the data.
````

## 63 Newly added time windows

**Recorded:** 2026-11-11 14:52:43 PST · 2026-11-11 22:52:43 UTC

````text
On the newly added vehicles search, add a field that lets me choose a number and then a period. Like enter 1 and choose week. Or enter 3 and choose month. Like taht.
````

## 64 Conditional newness options and one day default

**Recorded:** 2026-11-11 14:53:15 PST · 2026-11-11 22:53:15 UTC

````text
I only want those newly added options to show up when newly added is slected. Default to 1 day.
````

## 65 Recent Buy It Now availability

**Recorded:** 2026-11-11 14:54:44 PST · 2026-11-11 22:54:44 UTC

````text
Also, can we keep track of when a buy it now is added to a vehicle so I can search by buy it nows where they were added in the last x number of periods?
````

## 66 Inline reset beside Apply filters

**Recorded:** 2026-11-11 14:56:10 PST · 2026-11-11 22:56:10 UTC

````text
On the apply filters button, add a x that will reset all filters. To the left of the arrow.
````

## 67 Smaller list arrows and Copart attribution

**Recorded:** 2026-11-11 15:05:20 PST · 2026-11-11 23:05:20 UTC

````text
When I search by list view, make the arrows that cycle between photos smaller and increase the transparacy just a little bit. Do we have to keep the photo: copart credit on these?
````

## 68 Hover only field help

**Recorded:** 2026-11-11 15:06:43 PST · 2026-11-11 23:06:43 UTC

````text
When I click on a fied the infomration window pops up right away. I only want it to show if I hover over a field for more than 1 second.
````

## 69 Combined Buy it Now controls

**Recorded:** 2026-11-11 15:08:45 PST · 2026-11-11 23:08:45 UTC

````text
Under refine search, let's combine 'Buy it Now' with 'Buy it now added recently'. I just want it to say buy it now but when a user clicks it I want the option to look at recently added buy it nows.
````

## 70 Automated backups and tested recovery

**Recorded:** 2026-11-11 15:17:47 PST · 2026-11-11 23:17:47 UTC

````text
Set up automated MongoDB backups and a tested restore for Salvage Lot Watch. Inspect the current Docker Compose stack, databases, admin settings, and worker first. Verify that MongoDB uses a named volume and preserve the live deployment and its data.

### Make backups configurable

Add a **Backups** section to the existing admin panel. Make these settings adjustable without rebuilding the containers.

- **Schedule:** Enable or pause automatic backups. Choose either a recurring interval or a daily run time with a timezone. Show the next scheduled run. After downtime, run one catch-up backup if a run was missed.
- **Retention:** Configure how many daily and weekly copies to keep. Start with seven daily and four weekly copies. Apply retention only after a new backup succeeds, and protect the last verified backup.
- **Backup scope:** Always include accounts, settings, saved searches, alert preferences, and delivery records. Add toggles for rebuildable current inventory and, if present, historical auction data. Include history by default because it may be difficult to recreate. Confirm where these collections actually live.
- **Restore checks:** Make the automatic restore-check interval adjustable. Use an isolated temporary MongoDB instance and show the timestamp and result of the last check.
- **Off-machine copy:** Support an optional encrypted copy to a destination configured on the host. Let admins enable or pause copying and adjust its frequency or choose to copy after every successful backup. Show copy status separately from local backup status. Leave it disabled until I provide a destination.
- **Failure handling:** Make the retry interval, retry limit, and stale-backup warning threshold adjustable. Show the last attempt, last successful backup, archive size, and any sanitized error. Add a **Back up now** button.

Reuse the existing admin authorization and settings patterns. Validate settings server-side, persist them across container recreation, and prevent scheduled and manual runs from overlapping. Keep host paths and credentials in deployment configuration. Document the defaults and which settings apply immediately.

### Build and verify recovery

Use `mongodump` to create compressed, timestamped archives outside the Git repo and MongoDB volume. Restrict access to the archives. Document how to back up deployment secrets separately, including any encryption key needed to recover stored credentials.

Run the first backup and restore it with `mongorestore` into a separate temporary instance. Verify representative account settings, saved searches, and alert records. Confirm that the restore leaves the live database untouched. Test schedule changes, manual backup, retention, and failure handling with disposable archives. Verify what happens when Windows sleeps or Docker Desktop is stopped.

Update the README with the backup location, configuration options, and exact recovery steps for a new host. Report the first successful backup, what the restore verified, and whether the off-machine copy is active.
````

## 71 Parse the 250 mile radius

**Recorded:** 2026-11-11 15:19:05 PST · 2026-11-11 23:19:05 UTC

````text
The parser did not parse out the 250 from this: Buy it now tesla within 250 miles of 97401
Fix it
````

## 72 Show parsed radius in the header

**Recorded:** 2026-11-11 15:20:13 PST · 2026-11-11 23:20:13 UTC

````text
Actually, the parser might have worked but it doesn't show the search radius in the header when I do this type of search.
````

## 73 Parser coverage for newer filters

**Recorded:** 2026-11-11 15:21:50 PST · 2026-11-11 23:21:50 UTC

````text
The parser does not handle newer additions to the refine your search. Make sure all the new additions work with the parser.
````

## 74 Parse a sale date requirement

**Recorded:** 2026-11-11 15:22:39 PST · 2026-11-11 23:22:39 UTC

````text
This did not parse properly: Tesla in Eugene, OR with a sale date
````

## 75 Description clear control and Enter shortcut

**Recorded:** 2026-11-11 15:24:11 PST · 2026-11-11 23:24:11 UTC

````text
Add an x in the desribe what you want to delete the text. It's annoying hitting the build search button. I'd like the enter key to trigger the parsing action
````

## 76 Buy It Now price change filters

**Recorded:** 2026-11-11 15:26:20 PST · 2026-11-11 23:26:20 UTC

````text
Add options to seach for when a buy it now price changes and by how much.
````
