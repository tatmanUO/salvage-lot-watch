# Describe-search audit

50 realistic requests, plus separate regression checks for negation, cross-field OR, numeric model names, negative amounts, and radius restrictions. The parser remains deterministic and uses source-backed choices. Unknown equipment, unsupported exclusions and ambiguous alternatives require review.

Initial audit: 31 of the 50 requests failed their expected draft. The fixes cover natural colors, sale statuses, document state names, grouped choices/exclusions, BIN shorthand, price reductions, contextual prices, date ranges, years, cities, and explicit destination states with radius searches.

Run: `python3 -m unittest discover -s tests -p "test_search_parser*.py" -v`

| # | Area | Request | Expected outcome | Result |
| --- | --- | --- | --- | --- |
| 01 | combined | Show black Toyota Supra from 2018 or newer with Buy It Now up to $15k and make-an-offer eligible | Ready draft | Passed |
| 02 | model alternatives | Toyota Supra or GR Supra in OR | Ready draft | Passed |
| 03 | color alternatives | red or blue cars with no flood damage | Ready draft | Passed |
| 04 | unsupported exclusion | Toyota but not red | Requires review | Passed |
| 05 | sale status | Toyota pure sale vehicles | Ready draft | Passed |
| 06 | sale alternatives | sale status on approval or on minimum bid | Ready draft | Passed |
| 07 | document jurisdiction | document state Oregon document type Certificate Of Title | Ready draft | Passed |
| 08 | foreign document versus yard | document state Ontario Canada document type Permit Salvage in Washington | Ready draft | Passed |
| 09 | comma in document name | document state OR document type Lien Papers, Clean Title | Ready draft | Passed |
| 10 | unknown document | document state OR document type magical export certificate | Requires review | Passed |
| 11 | legacy document code | sale document SC in Oregon | Ready draft | Passed |
| 12 | document exclusions | exclude sale document BS and CT | Ready draft | Passed |
| 13 | title alternatives | clean title or salvage title Toyota | Ready draft | Passed |
| 14 | title exclusion | Toyota without non-repairable titles | Ready draft | Passed |
| 15 | vehicle exclusions | exclude boats and RVs | Ready draft | Passed |
| 16 | offer eligibility | Show vehicles eligible for make an offer | Ready draft | Passed |
| 17 | wholesale and keys | wholesale vehicles only with keys present | Ready draft | Passed |
| 18 | drivetrain | manual transmission diesel all wheel drive | Ready draft | Passed |
| 19 | body and color | white 4dr sport utility vehicles | Ready draft | Passed |
| 20 | engine and cylinders | engine 2.0L 4 with 4 cylinders | Ready draft | Passed |
| 21 | minutes | newly added in the last 30 minutes | Ready draft | Passed |
| 22 | hours | added in the past 2 hours | Ready draft | Passed |
| 23 | calendar months | newly added in the last 3 months | Ready draft | Passed |
| 24 | availability window | BIN added in the last 2 days | Ready draft | Passed |
| 25 | percentage reduction | BIN price dropped by at least 10% | Ready draft | Passed |
| 26 | amount reduction | Buy It Now price reduction of $500 | Ready draft | Passed |
| 27 | default reduction | Buy It Now price reduced | Ready draft | Passed |
| 28 | two price fields | BIN between $3000 and $8000 with current bid under $2000 | Ready draft | Passed |
| 29 | inclusive mileage | mileage at most 50k miles | Ready draft | Passed |
| 30 | mileage range | between 20k and 50k miles | Ready draft | Passed |
| 31 | contextual price | Buy It Now Toyota cars under $10k | Ready draft | Passed |
| 32 | estimated value | estimated retail value at least $15,000 | Ready draft | Passed |
| 33 | bid range | current bid between $1000 and $2500 | Ready draft | Passed |
| 34 | year range | Toyota from 2015 through 2019 | Ready draft | Passed |
| 35 | inclusive newer year | Toyota 2018 and newer | Ready draft | Passed |
| 36 | inclusive older year | Toyota 2010 or earlier | Ready draft | Passed |
| 37 | radius nearest | Toyota within 100 miles of 02108 closest first | Ready draft | Passed |
| 38 | radius destination restriction | within 100 miles of 97402 only in Washington | Ready draft | Passed |
| 39 | city exclusion | Toyota in Portland, Oregon excluding Eugene | Ready draft | Passed |
| 40 | auction location | auction location OR - PORTLAND NORTH | Ready draft | Passed |
| 41 | multiple excluded cities | exclude cities Eugene and Portland | Ready draft | Passed |
| 42 | sale date range | auction between 2026-11-14 and 2026-11-20 | Ready draft | Passed |
| 43 | condition and status | condition code D run status DEFAULT no keys | Ready draft | Passed |
| 44 | descending price | Buy It Now highest price first | Ready draft | Passed |
| 45 | currency and schedule | currency CAD with a sale date | Ready draft | Passed |
| 46 | ambiguous model | GT | Requires review | Passed |
| 47 | cross field alternatives | black or keys present | Requires review | Passed |
| 48 | unsupported offer negation | not make an offer eligible | Requires review | Passed |
| 49 | unsupported equipment | Toyota with leather seats and no structural damage | Requires review | Passed |
| 50 | operator injection | Toyota {"$where":"sleep(1000)"} | Requires review | Passed |

## Practical limits

The 50 cases are an explicit regression contract, not a promise to understand every sentence.
Unsupported equipment (leather seats, accident history, structural damage), secondary-damage filters, arbitrary nested OR logic, negative switches absent from the filter schema, unknown model identities and unverified document wording stay unresolved.

Spelling suggestions come from actual inventory makes/models and never silently change a typo into a different vehicle. Spacing/hyphen aliases use the same snapshot-derived name groups as manual searches and alerts. Generic prices such as “Tesla under $8k” still require the user to specify Buy It Now, current bid or estimated value.
