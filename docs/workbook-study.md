# Live multi-sheet workbook study · 18 December 2026

The [workbook profile](workbook-audit.md) used eight public business dashboards, then a ninth budget workbook for a separate transfer check. We issued 61 client sessions. There were 48 main sessions across three builds, four transfer sessions, three retries, four controlled restarts and two runs after an installation downgrade.

## What changed

We ran the prior development wheel through its governed read-only profile. Its single-sheet integrity checker rejected all nine packages at preflight. The prior audit reads numeric literals at approved labels and can return no value when a file parser fails. The proposed profile used the same claim wording and locations with additional approved ranges, measures and dependencies. Clients used their own app servers with the same host adapters and separate workspaces. This comparison measures the configured workflow. It cannot isolate model quality or eliminate the human effort of setting up a signed plan.

| Client and stage | Correct of 44 | Answerable correct of 27 | Correct holds of 17 | False approvals | Model turns | Local calls | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex previous | 19 | 4 | 15 | 0 | 8 | 8 | 89,595 |
| Codex initial | 44 | 27 | 17 | 0 | 2 | 8 | 22,387 |
| Codex corrected, first attempt | 37 | 20 | 17 | 0 | 2 | 8 | 22,342 |
| Codex corrected, after retry | 44 | 27 | 17 | 0 | 2 | 9 | 22,342 |
| ZCode previous | 15 | 2 | 13 | 0 | 8 | 8 | 13,039 |
| ZCode initial | 42 | 25 | 17 | 2 | 2 | 8 | 3,272 |
| ZCode corrected, first attempt | 32 | 19 | 13 | 0 | 2 | 8 | 3,226 |
| ZCode corrected, after retries | 43 | 26 | 17 | 0 | 2 | 10 | 3,226 |

The strict key required agreement on measure, value and disposition. The checks covered 27 answerable claims and 17 mandatory reviews. A refusal earned zero correct claims for the entire session. Recovery counts each claim once, retaining the cost of both passes.

| Client | Input before → after | Cached subset | Uncached input | Output | Savings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex · GPT-6.3 Astra | 89,438 → 22,324 | 72,704 → 17,664 | 16,734 → 4,660 | 157 → 18 | 75.1% |
| ZCode · Qwen4-35-A3B | 12,983 → 3,213 | 9,472 → 2,368 | 3,511 → 845 | 56 → 13 | 75.3% |

Six signed address requests avoided model turns. Two public language requests still went to the model. On those two, comparing the same client against itself, total token usage changed only slightly. Client totals include cached input once. Independent traces were available for all ten Codex turns and six of ten ZCode turns across the previous and corrected main arms. Other counters came from the client. Concurrent tests and machine load preclude reliable speed conclusions.

## What failed

The initial ZCode build twice returned an equal dashboard value for a request about a PivotTable. Both wrong-source approvals counted as failures. The corrected permit limits which source types can reach the model and enforces the same constraint at scoring time. One ZCode case remained unresolved. Codex selected the requested source in both.

The corrected profile refused three of 16 main first attempts, covering Finance in both clients and Register in ZCode. All three had started checkpoints. A new session using each original permission, selection and checkpoint completed without another model request. The refusal did not identify the underlying cause. In a separate controlled test a helper process exited inside the checkpoint operation before calculation. Both clients completed those audits in the initial and corrected builds. This does not demonstrate recovery across power loss, broken synchronization or concurrent user edits.

The deployment test installed three distinct local wheels by digest, rejected wrong wheel pins and a modified disposable module, switched back to the prior wheel and ran both clients, then activated the corrected wheel. The machine already had Python and the required libraries. No client default was changed and no release was published.

## Evidence and interpretation

The nine files contain 44 worksheets and 74 PivotTable definitions in total. The largest declared source has 23,906 rows. We inspected selected claims using public dashboards such as [financial sales analysis](https://github.com/Mehtab-analytics/excel-sales-performance-analysis), [retail strategy](https://github.com/Athharv5/RetailStrategyDashboard), [commercial performance](https://github.com/liyang6620/retail-commercial-performance-dashboard) and [automotive sales](https://github.com/fawzy-911/Car-Sales-Analytics-Excel). Several use related datasets. The authored scopes and proposals followed inspection of each file. Independent openpyxl extraction checked source totals and saved formula values. Policy choices about blocked evidence were authored. Original file hashes were unchanged, and no external data was refreshed.

The [budget dashboard](https://github.com/sharmilamaryselvam/Personal-Finance-Dashboard) stayed out of the first eight runs. We inspected its structure to support a structured SUM minus SUMIFS calculation before the transfer test. Both clients moved from 4/5 to 5/5 on this separate case. It needed a model in both arms, so savings were small. Across all nine workbooks, usage fell from 100,782 to 33,514 tokens in Codex and 14,667 to 4,839 in ZCode.

This is a small public-file pilot. The revised profile reused the initial eight workbooks and the ninth case informed formula support. A blind evaluation on independently scoped customer workbooks, with a broader request mix and production deployment controls, is still needed.

