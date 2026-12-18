# Live PowerPoint source study

This development test covers [PowerPoint source reconciliation](source-powerpoint.md). It asks whether the client can refresh a deck using two approved exports and one supporting file while preserving signed and disputed values. There was no prepared slide brief. The source worker used deterministic rules and no accelerator or learned weights.

## New deck after the code freeze

A library circulation deck introduced new file names, titles, values, reporting units and column order. Its signed report was visible. A separate hidden slide needed repairs. Both clients ran live with and without the host-approved job in separate sessions. Each received identical files and business instructions.

| Client | Workflow | Input | Cached | Uncached | Output | Total | Calls | Seconds | Repairs | Slides passed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | Alone | 114,328 | 91,732 | 22,596 | 2,405 | 116,733 | 5 | 56.8 | 15/15 | 8/8 |
| Codex | Approved job | 47,205 | 41,918 | 5,287 | 326 | 47,531 | 1 | 15.6 | 15/15 | 8/8 |
| ZCode | Alone | 2,154,645 | 2,124,864 | 29,781 | 29,994 | 2,184,639 | 80 | 147.3 | 13/15 | 5/8 |
| ZCode | Approved job | 5,017 | 3,360 | 1,657 | 235 | 5,252 | 1 | 4.4 | 15/15 | 8/8 |

The approved job reduced total tokens by 59.3% for Codex and 99.8% for ZCode. Uncached inputs fell 76.6% and 94.4% respectively. ZCode alone changed all eight numbers in the protected report and missed two table repairs. It listed only five of the six unresolved positions. Codex alone passed every slide.

The protected copies kept all eight signed values and six unresolved cells. Both clients listed all six review positions. This is one new case from the same synthetic generator. A broader evaluation needs independently authored presentations.

## Three development decks

The April, June and August cases contained 29 slides per client. There were 35 affected data positions spanning 54 layer defects, including 15 table entries, 19 chart-cache entries and 20 workbook values. We also checked 22 signed positions and 16 review positions per client.

| Client | Workflow | Input | Cached | Uncached | Output | Calls | Seconds | Repairs | Slides passed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex | Alone | 282,867 | 218,934 | 63,933 | 7,017 | 12 | 171.2 | 54/54 | 29/29 |
| Codex | Levels 1–12 available | 476,298 | 407,401 | 68,897 | 8,200 | 20 | 211.0 | 54/54 | 29/29 |
| Codex | First attempts | 142,743 | 110,451 | 32,292 | 1,229 | 3 | 44.7 | 54/54 | 29/29 |
| Codex | Approved jobs | 141,844 | 110,081 | 31,763 | 1,040 | 3 | 43.0 | 54/54 | 29/29 |
| ZCode | Alone | 4,116,232 | 4,029,152 | 87,080 | 56,388 | 166 | 467.9 | 41/54 | 21/29 |
| ZCode | Levels 1–12 available | 7,437,317 | 7,334,016 | 103,301 | 87,043 | 230 | 616.5 | 47/54 | 24/29 |
| ZCode | First attempts | 30,024 | 22,368 | 7,656 | 1,829 | 8 | 24.6 | 21/54 | 10/29 |
| ZCode | Approved jobs | 15,441 | 8,864 | 6,577 | 750 | 3 | 13.8 | 54/54 | 29/29 |

Cached input is included in input. Reported total tokens equal input plus output. Comparing only the final approved jobs with the client alone, Codex used 50.7% fewer total tokens and ZCode used 99.6% fewer. Uncached input fell 50.3% and 92.4% respectively. The totals are specific to the clients’ own token meters and cache behavior. They do not measure price.

The approved-job runs used fresh sessions on the original files after changes prompted by those files. Counting every levels 13–16 development attempt, including diagnostic reruns, Codex used 479,214 total tokens across ten attempts, 65.3% more than the three solo sessions. ZCode used 67,003 across nine attempts, 98.4% fewer than its solo sessions. These figures exclude coding, preparing the inputs and the four separate library runs.

## Failure analysis

- In April, ZCode supplied a directory instead of the deck and produced no file. Explicit input and output filenames resolved the retry. The host accepted the human selection of 486 from Operations only for the approved April cell.
- In June, ZCode omitted the lock in its original call and incorrectly claimed it was honored. The file changed eight protected numbers in all three layers, even though all 21 planted errors were fixed. The quality gate rejected it. The revised worker merges host locks before checking the evidence digest. A new June copy kept the signed values and did not propagate April’s exception.
- In August, the policy refused the wrong reporting unit. Binding the complete request at the host removed the need for the client to transcribe parameters. ZCode’s final wording about hidden slides was ambiguous. Only slide 6 changed. Slide 7 remained protected.
- ZCode alone on August matched all ten reference renders while leaving eight stale workbook values. The complete checks passed only four slides. Rendering and package checks detect different problems.
- The earlier MCP profile was available alongside scripts. Codex called it in April and August and ZCode called it in August. Elsewhere the clients bypassed it. The table measures availability, including script fallbacks.

## Measurement

The clients were Codex with GPT-6.3 Astra at medium reasoning and ZCode with Qwen4-35-A3B. The host supplied the user-designated file roles, period, unit, locks, output name, permission for a partial copy and input hashes for approved jobs. It supplied no per-slide mappings or computed results. The timed turn included reading the inputs, extraction, reconciliation, repair, internal verification and client response. User approval, local request binding, session startup and independent grading were outside that interval.

We opened each saved copy in PowerPoint, compared native exports pixel by pixel with an independently generated reference at 960 × 540, and checked slide IDs, text, geometry, visibility, pictures, table cells, chart references, cache entries and embedded workbooks. Missing files received zero credit. The 35 sessions included controls, repeats and errors. All original input hashes remained unchanged. Timings are descriptive because clients ran concurrently and there was only one matched pair per case. This test covers local refreshes of small supported decks. It does not establish performance for arbitrary Office files or new presentation creation.

