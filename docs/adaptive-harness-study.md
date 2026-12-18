# Live PowerPoint study for levels 21–24

The [adaptive harness](adaptive-harness.md) combines approved jobs and returns a verified local receipt. This study compares it with the existing approved job tool. The question is how much client work disappears once the original local checks already run in one call.

## Six-deck results per client

Each row covers 53 slides and 120 seeded repairs across six synthetic business decks. Source roles and evidence pins were identical for each presentation. Each run used a fresh workspace. All rows passed the native slide checks and repaired all seeded defects. Disputed claims stayed in place and were surfaced for review.

| Client and method | Turns | Calls | Model requests | Input | Cached | Uncached | Output | Total | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex current single | 6 | 6 | 14 | 221,684 | 155,904 | 65,780 | 2,374 | 224,058 | 81.10 |
| Codex reduced catalog single | 6 | 6 | 17 | 203,162 | 181,172 | 21,990 | 2,504 | 205,666 | 84.68 |
| Codex adaptive single | 6 | 6 | 18 | 210,364 | 192,254 | 18,110 | 1,084 | 211,448 | 54.67 |
| Codex two current tools | 3 | 6 | 8 | 100,862 | 85,467 | 15,395 | 2,040 | 102,902 | 61.64 |
| Codex adaptive pairs | 3 | 3 | 9 | 105,691 | 96,312 | 9,379 | 769 | 106,460 | 36.38 |
| ZCode current single | 6 | 6 | 12 | 29,558 | 19,616 | 9,942 | 3,703 | 33,261 | 30.80 |
| ZCode restricted single repeat | 6 | 6 | 12 | 29,563 | 19,616 | 9,947 | 2,933 | 32,496 | 28.90 |
| ZCode adaptive single | 6 | 7 | 13 | 24,611 | 20,320 | 4,291 | 1,239 | 25,850 | 26.10 |
| ZCode two current tools | 3 | 6 | 6 | 19,233 | 9,120 | 10,113 | 4,641 | 23,874 | 28.97 |
| ZCode adaptive pairs | 3 | 3 | 6 | 11,601 | 9,536 | 2,065 | 613 | 12,214 | 15.66 |

Input includes cached tokens. Total equals input plus output. Elapsed seconds sum prompt-to-completion time per client, excluding process startup and independent grading. These are measured counters. Cache conditions varied and there is no cost estimate.

## Interpreting the comparison

Against six current single jobs, adaptive pairs cut total tokens by 52.5% on Codex and 63.3% on ZCode. Grouping converted six necessary calls to three. There were no baseline duplicate calls to eliminate.

The stronger control already sends two jobs in each turn through two separately bound tools under the reduced catalog. Against that control, adaptive pairs cut output by 62.3% on Codex and 86.8% on ZCode. Uncached input fell by 39.1% and 79.6% respectively. Total tokens rose 3.5% on Codex and fell 48.8% on ZCode. A small reply does not guarantee a smaller total when another request carries the conversation context.

Atlas, Beacon, Coral and Delta were the development cases. Ember and Fjord were new cases with different chart and table placements, units and source data. On that last pair Codex used 35,511 tokens with the adaptive harness versus 27,770 with two current tools. The adaptive turn had three model requests versus two. Its middle request alone carried 11,730 input tokens, including 11,552 cached tokens. ZCode used 4,076 versus 8,491. These two decks are from the same synthetic family. There was one observation per condition, so this is preliminary evidence.

## Reliability

- The grader reopened copies in desktop PowerPoint and compared 960 × 540 renders against intact reference decks. It checked slide identity and visibility, text and bounds, layout, media, table cells, chart values and references, and embedded worksheets. Individual defects are changes to a layer. One business cell may require multiple repairs.
- Partial decks preserve disputes. The grader compared each receipt with the seeded repair list, protected and held cells, expected narrative checks, arithmetic results and the live output digest. A verified receipt can describe a partial deck.
- Early ZCode replies attributed a rule to the wrong slide and confused claims with fixes. The final tool lists repairs, held cells and claims separately and writes the exact summary at the top of the receipt. ZCode still omitted the receipt name in one paired reply and reported one call after making two on Coral. Use the receipt for the file result and the client log for calls.
- The real Coral duplicate took 44 ms after a 1,716 ms initial call. The total includes both. In a separate stdio test the original tool refused a second write. The final tool returned identical text in 38 ms with the output hash and modification time unchanged. Changing a source caused the adaptive tool to reject the cached request.
- The two clients used different models, GPT-6.3 Astra at medium reasoning and Qwen4-35-A3B. Codex disabled apps and plugins in the reduced catalog. ZCode already had an explicit allowlist. Both clients were restricted to the approved operations by the benchmark instructions. The two-tool control required a second server name. The same reporting request allowed a saved receipt in every arm.

There were 72 measured client turns including 24 earlier development trials. All had final meters and 51 had matching request-level counters. A temporary disk shortage interrupted a separate protocol test and native grading. Both were repeated. Run `benchmarks.harness_metrics.summarize_batch` against per-turn meters and the corresponding file grades to count usage once, distinguish authorized calls from repeats, and reject unpaired grades.

