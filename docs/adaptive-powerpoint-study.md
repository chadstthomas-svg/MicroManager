# Adaptive PowerPoint pilot

This study compares a [local development profile](compact-powerpoint.md) with the same client alone and the published v0.2.0rc2 server. Each client completed one creation and one independent repair in each condition. The two workloads used the same structured brief format. These are 24 individual tasks, with one observation per condition.

## What changed

The client evaluates the features of an approved, all-visible brief before choosing the tool list. Both cases qualified for the mixed profile. The adaptive session received one MCP tool and its arguments. Local code selects a layout for each slide, checks the saved package and returns a compact result. The controls could use scripting, and rc2 also offered its general MCP tools. The profile, explicit instructions and local work all contribute to this comparison.

On 24 slides both adaptive clients used one call for creation and one for repair. Against Codex alone, the share of uncached input saved rose from 29.3% to 40.1% as the workload grew. Its total input savings fell from 83.4% to 65.6%. The two larger ZCode controls made many repeated calls. The 99.8% total input reduction against ZCode alone reflects those particular runs.

## Measured totals per pair of tasks

Cached input is included in total input. Uncached input is the difference. Output uses provider totals. Seconds run from prompt to completion, summed over creation and repair. Each fixed count covers only planted faults. Each pass count covers slides in both output files.

| Slides | Client | Tools | Input | Cached | Uncached | Output | Calls | Seconds | Fixed | Pass |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 | Codex | Alone | 378,213 | 333,070 | 45,143 | 5,886 | 16 | 152.5 | 8/8 | 24/24 |
| 12 | Codex | rc2 | 326,771 | 281,318 | 45,453 | 6,112 | 17 | 171.5 | 8/8 | 24/24 |
| 12 | Codex | Adaptive | 62,773 | 30,838 | 31,935 | 391 | 2 | 18.8 | 8/8 | 24/24 |
| 12 | ZCode | Alone | 1,088,697 | 1,058,560 | 30,137 | 21,180 | 69 | 187.8 | 7/8 | 23/24 |
| 12 | ZCode | rc2 | 1,419,814 | 1,386,944 | 32,870 | 21,968 | 61 | 171.3 | 8/8 | 24/24 |
| 12 | ZCode | Adaptive | 12,460 | 7,584 | 4,876 | 530 | 3 | 24.5 | 8/8 | 24/24 |
| 24 | Codex | Alone | 222,778 | 179,925 | 42,853 | 5,466 | 10 | 138.0 | 16/16 | 48/48 |
| 24 | Codex | rc2 | 472,671 | 426,760 | 45,911 | 6,305 | 22 | 187.1 | 16/16 | 48/48 |
| 24 | Codex | Adaptive | 76,674 | 51,003 | 25,671 | 491 | 2 | 28.9 | 16/16 | 48/48 |
| 24 | ZCode | Alone | 4,228,198 | 4,164,544 | 63,654 | 54,042 | 154 | 375.5 | 14/16 | 45/48 |
| 24 | ZCode | rc2 | 2,335,272 | 2,300,896 | 34,376 | 32,138 | 87 | 254.5 | 16/16 | 25/48 |
| 24 | ZCode | Adaptive | 9,909 | 7,584 | 2,325 | 533 | 2 | 11.8 | 16/16 | 48/48 |

## How to repeat the comparison

1. Use two new datasets. Beacon contained 7 charts and 6 tables with 99 cells on 12 slides. Trestle contained 15 charts and 14 tables with 231 cells on 24 slides. Include a PNG cover, standalone objects, paired charts and tables, and ordinary text.
2. Prepare the JSON and a clean repair reference independently. In a copy, hide some slides and change individual body text, table cells, chart caches and embedded workbook values. Corrupt only one chart layer in some cases and both layers in others. Retain an answer key by slide, cell and layer.
3. Start each trio of client sessions in separate directories with byte-identical inputs. Use the same content and verification requirements. Save the event log, token counters, final answer and output digest. Run creation and repair separately. This pilot used Codex with gpt-6.3-astra and ZCode with Qwen4-35-A3B. The Codex controls used local Node scripting. ZCode controls had local shell tools.
4. Check the actual files independently. Validate editable objects, copy, visibility, image content, category and series order, cell references, cache points and embedded XLSX values. Check geometry and text sizes in native PowerPoint. Compare repaired slide IDs and rendered pixels with the intact reference. Count the faults the client reported separately from the faults fixed in the file.

ZCode alone left three slides hidden across the two repairs, even though their individual slide exports matched the reference. Its 24-slide creation with rc2 placed objects outside the bounds on 23 slides. All adaptive files passed. ZCode's adaptive answer claimed an extra cache fix for a workbook-only fault on slide 2 and called hidden slides hidden objects. Display the returned `fixed` list directly when accurate change reporting matters.

## Interpretation

Preparing the approved JSON, starting clients and independently grading the files are outside the measured interval. Tool costs, cache behavior, concurrent load and client behavior vary. This is a file integrity and layout test on two synthetic workloads. It cannot establish general speedups, subjective design quality or how often a real deck qualifies. A follow-up should include free-form briefs, unsupported objects, intentionally hidden slides and multiple randomized trials with preparation cost counted.
