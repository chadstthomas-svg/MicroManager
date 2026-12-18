# Live host delivery study

This development study compares [levels 25–28](host-powerpoint.md) with [levels 21–24](adaptive-harness.md). ZCode used Qwen4-35-A3B and Codex used GPT-6.3 Astra at medium reasoning. The clients connected to dedicated stdio servers through their installed Windows app servers. No persistent client settings changed.

## Main study

Four fixed pairs contained eight new synthetic PowerPoints. The group planner measured weights of 21, 24, 26, 31, 22, 27, 27 and 30. With a budget of 80 it produced groups of three, three and two. Each job had the same input bytes, source roles, protected title, arithmetic rule and output permissions throughout.

| Client and method | Model requests | MCP calls | Input | Cached | Uncached | Output | Total | Processing seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex current pairs | 10 | 4 | 117,501 | 105,177 | 12,324 | 845 | 118,346 | 41.27 |
| Codex host pairs | 2 | 4 | 22,994 | 17,664 | 5,330 | 17 | 23,011 | 14.36 |
| Codex planned groups | 2 | 3 | 23,002 | 17,664 | 5,338 | 37 | 23,039 | 14.94 |
| Codex grouped questions | 1 | 3 | 11,544 | 8,832 | 2,712 | 14 | 11,558 | 13.32 |
| ZCode current pairs | 9 | 5 | 17,991 | 14,144 | 3,847 | 150 | 18,141 | 30.36 |
| ZCode host pairs | 2 | 4 | 3,277 | 1,184 | 2,093 | 10 | 3,287 | 13.85 |
| ZCode planned groups | 2 | 3 | 3,280 | 2,368 | 912 | 11 | 3,291 | 13.71 |
| ZCode grouped questions | 1 | 3 | 1,690 | 1,184 | 506 | 11 | 1,701 | 12.82 |

The first change avoided model-driven invocation and receipt paraphrasing while retaining fixed pairs. Regrouping the decks then saved a tool call per client. It made little difference to tokens. Collecting both questions into one prompt saved another request per client. The final prompt also made the scheduling criteria clearer. These runs cannot isolate how much wording contributed to answer accuracy.

## Independent cases

After the workflow was frozen, four additional synthetic decks tested the opposite team order. Both methods used two pairs.

| Client and method | Model requests | MCP calls | Input | Cached | Uncached | Output | Total | Processing seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex current pairs | 6 | 2 | 70,798 | 64,426 | 6,372 | 530 | 71,328 | 26.11 |
| Codex grouped questions | 1 | 2 | 11,559 | 8,832 | 2,727 | 14 | 11,573 | 7.80 |
| ZCode current pairs | 4 | 2 | 7,928 | 6,400 | 1,528 | 64 | 7,992 | 10.93 |
| ZCode grouped questions | 1 | 2 | 1,698 | 1,184 | 514 | 11 | 1,709 | 7.32 |

Across both cohorts the final workflow used 87.8% fewer total tokens on Codex and 87.0% fewer on ZCode. Each client made two model requests, one per cohort. Output fell from 1,375 to 28 tokens on Codex and from 214 to 22 on ZCode. The complete receipts were delivered locally.

## Quality and limits

Each pass covered 69 main slides and 154 planted repairs, plus 36 held-out slides and 80 more repairs. The independent grader reopened all 80 copies across conditions in desktop PowerPoint. All 696 slide renders matched the intact references. The grader also checked visibility, slide IDs, layout, images, prose, fonts, table values, chart references and caches, and embedded workbook values. Every receipt was checked against the actual output hash, protected and held cells, layer-specific defects, claim outcomes and arithmetic. Partial decks still require the indicated review.

The model could recommend which team should review first only when an inconsistent rule and disputed claims competed. The handoff note specified which work could proceed before a deadline. A correct answer never changed a disputed value. Both clients made the four intended recommendations and no extras with grouped questions. Separate questions produced a wrong recommendation on Morrow once per client across the two intermediate methods. The current server instructed the model to copy its receipt while the benchmark requested decision codes. This instruction conflict affected baseline answer compliance. The current ZCode run also made one redundant tool call, which is included in the totals.

Across 36 sessions, 12 local completions had no model submission and no provider meter. They count as zero task requests only when the trace confirms a direct operation, verified result and no model activity. All 24 model turns had final usage totals, and 16 had matching request-level traces. The meter helper rejects missing usage on a model turn. Cached input is a subset of input. Totals add input and output once. Processing seconds exclude process startup, staging, independent grading and the 0.19 second planning step.

This is one run per condition on a single workstation. The held-out decks belong to the same synthetic fixture family. The benchmark starts with explicit authorization and approved jobs. It does not include free-form intake, requesting missing data, authoring new presentations, or human time spent resolving holds.

