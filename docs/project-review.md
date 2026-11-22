# Project review: useful features and performance

Reviewed the current code and measured the local application against **145,825 lots**. This review changes no application behavior. Timing samples are three sequential local requests per endpoint, not a production load test.

## Measured baseline

| Request | Local times, milliseconds | Observation |
| --- | --- | --- |
| Newest-year search, 24 results | 610, 600, 367 | Find plan examined 145,825 documents and used a separate sort |
| Oregon newest-year search | 15, 13, 13 | State index reduced the examined set to 3,089 documents |
| Toyota Supra | 6, 5, 5 | Existing make/model index examined two documents |
| Distance from 97401, 250 miles | 1,082, 1,019, 1,024 | Distances are cached, but yard aggregation and result/location work repeat |
| All filter options | 2,451, 436, 427 | First request substantially slower; cached options still rebuild labels |
| Toyota filter options | 553, 432, 441 | Narrowing by make does not remove the repeated label work |

Buy It Now price and odometer sort plans also scanned all 145,825 documents to return 24. These explain results describe the find operation; the endpoint additionally calculates its exact result count.

The sampled newest-year response was approximately **66 KB**. Keeping only the fields required by result cards would produce approximately **15 KB**, a **77.3% smaller JSON payload**. Omitting only nested source details would produce approximately 38 KB. These are serialization estimates, not measured post-change speedups.

MongoDB documents the meaning of document scans and explicit sort stages in [explain results](https://www.mongodb.com/docs/manual/reference/explain-results/), and recommends [returning only necessary fields](https://www.mongodb.com/docs/manual/core/query-optimization/).

## Recommended optimization order

1. **Cache the complete filter-option payload by snapshot and relevant selections.** `app.py` caches option values, but the cached response still calls state/document label builders. Precompute shared labels and make/model spelling groups after publication. Retain immediate invalidation on a new snapshot and selected document-state/make behavior.
2. **Align indexes with actual sort/filter workloads.** Newest year, Buy It Now price and odometer are currently full scans in the sampled plans. Select compound indexes from explain measurements, and create them in the staging importer so they survive the next atomic snapshot swap. Avoid indexing every possible filter combination.
3. **Precompute search eligibility during import.** Every query currently repeats four negative INCOMPLETE regex checks, including one nested source field. An equivalent stored eligibility flag plus suitable indexes can reduce that repeated work and make counts cheaper. Backfill existing lots and retain exact boundary/near-miss behavior.
4. **Return a compact search-summary response.** Keep the existing full detail resource intact. Grid/list cards need a small subset of the full lot document; fetch full source details only on the item page. Optional response compression can reduce transfer further.
5. **Reuse geographic work.** Maintain a snapshot-level yard catalog and share per-origin distance calculations between result matching and location chips. Cache geographic city choices by snapshot, ZIP, radius and yard states; preserve origin-city visibility, city exclusions, cross-state behavior, and exact counts.
6. **Make site-event processing incremental.** The worker revisits enabled admins' historical site events every five seconds. Checkpoint completed processing and add owner/status/date indexes to alert, delivery, watch-match and popup queries. Preserve retry behavior and deduplication, including partial failures.
7. **Bound disposable cache growth.** Photo metadata and ZIP entries have expiration fields but no TTL indexes in the current setup. Clean up expired disposable entries; keep price history and account data under a separate explicit retention policy. Consider coordinating polling across tabs for the same account.

Do not remove exact counts, truncate result sets, reduce photo quality, or skip alert evaluations as shortcuts. Do not broadly cache time-relative search results: the minute/hour Newly added windows must continue to advance. Compare result IDs, counts, ordering, pagination, saved criteria and generated alerts before/after changes, and use the existing regression suite plus representative warm/cold timing measurements.

## High-value feature recommendations

- **Private shortlist and notes:** save individual lots, record why they matter, and hide dismissed candidates. Saved searches currently remember criteria, not a personal list of vehicles.
- **Compare selected lots:** a two-to-four vehicle comparison of price, damage, document, mileage, distance and source notes.
- **Secondary-damage filtering:** support primary only, secondary only, or either field, with the selected meaning preserved in saved searches and alerts.
- **Saved-search health:** current match count, last evaluation time, active channels, and a clear indication when account-wide push settings prevent a search's phone notifications. Render readable criteria instead of raw internal keys/JSON lists.
- **Explain each alert:** distinguish a newly observed lot, newly available Buy It Now, entry into a search, and a qualifying reduction. Show the prior/current amount and percentage where applicable. Optional phone digests can reduce one-push-per-match traffic.
- **Watch a particular lot:** allow a target price or reduction since the user's chosen baseline. Distinguish this from the current latest observed snapshot-to-snapshot reduction threshold.
- **Preserve removed-lot access:** keep a last-seen summary for shortlisted/alerted lots after they disappear from active inventory, rather than losing the item page while their history still exists.

## Recovery and maintenance findings

- **Backups are not operationally complete.** `backup_policy.py` and `backup_io.py` exist, but Compose has no backup service and `Dockerfile.backup` references a missing `backup_worker.py`. Finish scheduling, protected storage, status reporting and restore verification before relying on this code to protect accounts/history. Include the encryption secrets needed to restore notification settings.
- **Git has no commits.** Make a reviewed baseline commit with secrets and raw exports excluded, then checkpoint each completed feature. Application tests do not replace version history or database backups.
- **Keep user-facing boundaries clear.** Bulk deletion still needs an explicit distinction between deleting saved searches and clearing alert delivery history; neither should imply deleting live inventory. Browser autofill hints/neutral names are implemented, but suppression of a personal Chrome profile's native address popup cannot be guaranteed by these automated checks.

## Suggested next batch

Complete the snapshot-level option cache, measured search indexes/eligibility, and compact result payload first. In parallel planning, finish the backup/recovery path and establish a Git baseline. Follow with shortlist/notes and comparison; add alert refinements once delivery behavior is observable and stable.
