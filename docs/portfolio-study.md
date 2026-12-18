# Live enterprise-style Office study

We tested [grouped file intake](portfolio.md) on December 18, 2026 with ZCode using Qwen4-35-A3B and Codex using GPT-6.3 Astra at medium reasoning. The 54 Windows app-server sessions included the earlier builds and a separate stress test. The paired comparison covers 48 synthetic files with two instructions each. Eight additional files tested two changes in a single document.

## Fresh holdout

Transit and identity management were new portfolios reserved for the final parser. Neither was used to select the earlier wording fixes. The two clients each cut model submissions from four to two. Both returned 32 correct decisions using grouped intake. Total token use fell by 50.0% in Codex and 49.6% in ZCode. ZCode processing time increased on this subset.

| Client | Host | Model requests | MCP calls | Input | Cached | Output | Total | Correct | Processing seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | 29–32 | 4 | 4 | 46,383 | 35,328 | 134 | 46,517 | 32/32 | 21.22 |
| Codex | Final grouped | 2 | 2 | 23,190 | 17,664 | 58 | 23,248 | 32/32 | 20.25 |
| ZCode | 29–32 | 4 | 4 | 6,941 | 4,736 | 103 | 7,044 | 27/32 | 15.65 |
| ZCode | Final grouped | 2 | 2 | 3,472 | 2,368 | 79 | 3,551 | 32/32 | 18.03 |

## All matched portfolios

The same comparison also includes four development portfolios used to find parser mistakes. Treat the fresh results separately when estimating transfer to new work. The control runs are shared between build comparisons and counted once per portfolio below.

**Codex** saved 58.3% of combined input and output tokens. On the 6 portfolios where both paths got every decision right, savings were 58.3%. **ZCode** saved 58.4% of combined input and output tokens. Only one portfolio was entirely correct for both paths. Savings there were 49.6%.

| Client | Host | Model requests | MCP calls | Input | Cached | Output | Total | Correct | Processing seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | 29–32 | 12 | 12 | 138,835 | 105,984 | 338 | 139,173 | 96/96 | 61.54 |
| Codex | Final grouped | 5 | 6 | 57,878 | 44,160 | 125 | 58,003 | 96/96 | 60.12 |
| ZCode | 29–32 | 12 | 12 | 20,677 | 14,208 | 472 | 21,149 | 80/96 | 45.63 |
| ZCode | Final grouped | 5 | 6 | 8,595 | 5,920 | 202 | 8,797 | 94/96 | 54.30 |

ZCode recovered 15 previously missed decisions and lost one that had been correct. It declined to identify the metric for two purchasing questions about discontinued or rescinded orders. The Excel case also failed in the control. The PDF question had previously passed. Both requests called for read-only comparisons. We retained both misses in the score. The final grouped host increased ZCode processing time from 45.6 to 54.3 seconds. Total session time fell because it started fewer client sessions.

## Development sequence

The four original portfolios covered distribution, contact centers, manufacturing and procurement. We ran the full set at each stage and retained the failed attempts.

| Client | Host | Model requests | MCP calls | Input | Cached | Output | Total | Correct | Processing seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | 29–32 | 8 | 8 | 92,452 | 70,656 | 204 | 92,656 | 64/64 | 40.32 |
| Codex | First grouped | 3 | 4 | 34,601 | 26,496 | 66 | 34,667 | 62/64 | 39.93 |
| Codex | JSON revision | 3 | 4 | 34,712 | 26,496 | 67 | 34,779 | 64/64 | 38.80 |
| Codex | Final grouped | 3 | 4 | 34,688 | 26,496 | 67 | 34,755 | 64/64 | 39.88 |
| ZCode | 29–32 | 8 | 8 | 13,736 | 9,472 | 369 | 14,105 | 53/64 | 29.98 |
| ZCode | First grouped | 3 | 4 | 5,078 | 3,552 | 44 | 5,122 | 58/64 | 36.57 |
| ZCode | JSON revision | 3 | 4 | 5,126 | 3,552 | 101 | 5,227 | 53/64 | 31.83 |
| ZCode | Final grouped | 3 | 4 | 5,123 | 3,552 | 123 | 5,246 | 62/64 | 36.26 |

- The initial grouped parser misread two departure phrases as editing instructions. Some ZCode responses repeated the literal question ID label. Invalid answers produced review holds.
- The next build distinguished departure language and requested JSON. ZCode wrapped two valid replies in Markdown, which left 11 comparisons unresolved.
- The final parser accepts one plain JSON code block. Reprocessing the two recorded replies recovered those 11 decisions. Those offline results are excluded from the live scores. We tested the final snapshot live on both fresh portfolios and then repeated all four original portfolios.

## Independent validation

Each client used the first grouped build to process eight extra stress files with no model submission. Each client produced one verified copy per valid document, with both changes applied to all four formats. Conflicting instructions, missing sources, disputed values and incompatible digit lengths withheld the other four copies. Both clients got all 16 decisions right on this challenge. The old workflow cannot do this transaction, so these numbers are excluded from the cost comparison.

Across every attempt, 144 saved copies matched their clean references across 624 independently rendered slides and pages. Native PowerPoint rendered slides. Word and Excel exported PDFs. PDFium rendered the printouts and standalone PDFs. We checked hashes of original inputs, approved output names, the local receipts, relevant package parts, visible text and page geometry. No incorrect writes were observed. A safe refusal still lost credit when the job should have succeeded.

## Study design and limits

- The control was the final levels 29–32 host with its parser fix, using eight different files per call and two passes. Each task addressed a different metric on the original input. No paired case required the second action to consume the first output. The new host used one call and resolved several independent questions in a shared consent boundary. Both clients used temporary workspaces and session-specific configuration.
- The grouped host also had a small approved vocabulary, a tighter comparison-only response contract and additional local language rules. The control received the same requests, files and register. The study measures the combined changes. Vocabulary and register preparation costs were excluded.
- 8 local completions had a verified direct call with no model submission or usage event. These count as zero task tokens. All other sessions had final usage, and 29 had request-level counters that reconciled to the totals. Cached input is included in input. Total tokens add input and output once. Processing time includes intake, the model when needed, the local operation and its receipt verification. It excludes startup and independent grading.
- Formats included five-slide decks, Excel workbooks with additional ledgers and formulas, Word memos with tables and simple PDF reports. All were created for testing. The same fixture families were used across stages. One observation per condition on one workstation cannot establish customer reliability. The [roadmap](enterprise-roadmap.md) proposes a read-only pilot with independently labeled business files.
