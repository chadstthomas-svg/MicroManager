# Live Excel verification study · Levels 53–56

On 18 December 2026, both clients scored 43/43 on eight newly selected public workbooks. Each correctly accepted 25 claims, flagged 13 incorrect proposed values and held five claims for review. First-attempt totals were 61/86 for the previous build and 86/86 for the new one across both clients. The clients repeated the same 43 questions. Treat the results as eight paired workbooks.

## Live results

Each row covers eight primary sessions. Input includes cached input. Total equals input plus output.

| Client | Levels | Correct | Turns | Input | Cached | Uncached | Output | Total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Codex | 49–52 | 29/43 | 8 | 89,304 | 74,752 | 14,552 | 72 | 89,376 |
| Codex | 53–56 | 43/43 | 3 | 33,488 | 28,544 | 4,944 | 27 | 33,515 |
| ZCode | 49–52 | 32/43 | 8 | 12,832 | 9,472 | 3,360 | 59 | 12,891 |
| ZCode | 53–56 | 43/43 | 3 | 4,814 | 3,552 | 1,262 | 23 | 4,837 |

Both versions used one local MCP call per primary workbook. Codex ran GPT-6.3 Astra and ZCode ran Qwen4-35-A3B when a model was needed. Only authorized wording and menu choices went to the model. The local host verified the evidence. All 22 model turns have client counters, 15 have a second matching usage trace. The totals exclude development work, installed software, host setup and the human work of approving plans.

Five batches used exact phrases that the new local route recognized. Those batches fell from 63,920 model tokens to zero across the two clients. Three batches used paraphrases. Those went from 38,347 tokens to 38,352 with six turns on both builds. They improved from 30/32 to 32/32 correct. Overall savings of 62.5% depend on this request mix. They cannot be projected to arbitrary natural language.

Six workbooks completed on the first attempt for every build and client. Restricting the comparison to those six gives 29/33 to 33/33 per client, with 76,702 to 38,352 combined tokens, about 50% less. Both builds avoided incorrect decisive answers in this sample. The earlier build lost credit for extra reviews and denied audits.

## What changed

The [verification guide](workbook-discovery.md) covers discovery, saved filters, formula checks and bounded recovery. The comparison used the previously tested 49–52 wheel and the development 53–56 wheel in separate installations. The same host-approved targets, rules, requests, file bytes and client configuration were used for each pair. The earlier profile used its supported probe schema without member conditions or saved filter sets. It had no COUNTIF operation and could only attempt a count probe for that target. The new host regenerated its scope from selected cells and checked it against approved scope data before signing. The median of 16 draft computations was 40 ms, excluding authorization and worker execution. This study compares complete configurations. It does not measure the individual contribution of the planner.

| Workbook and public repository | Claims | Key observation |
|---|---:|---|
| [Delivery](https://github.com/satendrakumar01/Supply-Chain-Performance-Dashboard-Excel) | 8 | Verified 52 on-time orders and 48 delayed orders, including a grouped ratio of 0.52. |
| [Retention](https://github.com/Vamreith/Portfolio_03_HR_Dashboard) | 6 | Hiding No left 237 of 1,470. The conditional count and grouped result agreed. |
| [Roster](https://github.com/jayesh-analytics/HR-analytics-excel-dashboard) | 4 | A saved report filter selected 118 of 171 staff in a Strict XML workbook. |
| [Tenure](https://github.com/markesandhya/HR-Attrition-Dashboard-Excel) | 5 | Verified attrition and held the average of an unverified calculated column. |
| [Factory](https://github.com/SaadShaikh1234/Supply-Chain-MIS-Dashboard-Excel) | 5 | Checked quantity and time measures in a ten-sheet workbook. |
| [Freight](https://github.com/Synthora7/Excel-Dashboards) | 5 | Compared five shipping, price and sales claims. |
| [Retail](https://github.com/AkshayM-03/superstore-sales-dashboard-excel) | 6 | Traced a profit margin across measures backed by 9,994 rows. |
| [Stores](https://github.com/Zisanminhaz/store-sales-employee-tracker-excel) | 4 | Held four claims because the filter or measure depended on calculated inputs. |

The files were unfamiliar at intake, then inspected for suitable targets. They are public enterprise-style dashboards. The study used selected calculations and authored proposed values, including deliberate errors. A separate source-XML reader computed reference amounts. Exact measure, value and disposition were required. The study did not assess every cell, independently validate the business policy or refresh data in Excel. A saved value can agree with the current workbook and still be outdated in the business.

## Recovery and deployment

There were 39 live sessions across isolated client servers. First attempts accounted for 32. Three additional sessions retried every previous-build denial using its bound choice without a new model turn. The Retention retry completed for Codex with 3/6 correct. The initial denial has no confirmed cause. Both Roster retries were denied. After retries the earlier score was 32/43 per client. Original and retry receipts were retained.

Four additional new-build sessions exercised recovery. In each client a helper exited after writing the started checkpoint for Delivery. A new session completed 8/8. A separate test injected a worker timeout on Retention and the same MCP call completed 6/6 after one local retry. The exercise did not simulate an OS crash or measure a 40-second real timeout. No input changed. Both isolated wheels were checked against their pins. Default client settings and published builds remain unchanged.

In the accompanying study bundle, open Report.html offline or run CheckResults.py with Python and cryptography to re-score the events. Run CheckKeys.py with defusedxml and a directory containing the eight locally named originals listed in Sources.json to repeat the source checks. The package omits original documents, signers, host settings and client credentials. Included public keys check internal consistency. External distribution still requires an independently authenticated package.

## Next validation

Freeze the routing rules before collecting independently worded requests. Include a blind set of changed filter states, stale caches, date and top-N exclusions, and multiple source tables. Compare correctness, abstentions, client tokens and operator time on the same cases before expanding automation.
