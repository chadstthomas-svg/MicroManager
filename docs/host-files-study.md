# Live Office intake study

On December 18, 2026, we ran the [development host](host-files.md) through the Windows ZCode and Codex app servers. The study covered 48 new synthetic files across three stages. Each model received the same requests in two conditions. The baseline sent the entire group's wording for model interpretation. Adaptive intake sent only unresolved wording. Both used the same local file operation, approved facts, grant boundaries and verification code within each stage.

The earlier levels 25–28 PowerPoint host starts with structured jobs and has no four-format intake. We built the model-first baseline to isolate the effect of intake under equivalent file permissions. These results compare two ways to operate the new host. They do not measure either client working on its own.

## Live results across stages

| Client and method | Input | Cached | Uncached | Output | Total | Model requests | MCP calls | Correct | Processing seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex model-first | 138,777 | 105,984 | 32,793 | 557 | 139,334 | 12 | 12 | 48/48 | 47.84 |
| Codex adaptive | 80,868 | 61,824 | 19,044 | 100 | 80,968 | 7 | 12 | 48/48 | 30.75 |
| ZCode model-first | 20,585 | 14,208 | 6,377 | 1,240 | 21,825 | 12 | 12 | 29/48 | 30.59 |
| ZCode adaptive | 11,926 | 8,288 | 3,638 | 68 | 11,994 | 7 | 12 | 47/48 | 26.11 |

Adaptive intake reduced total tokens by **41.9% for Codex** and **45.0% for ZCode**. It passed 11 of 48 individual requests to each model. Five groups per client avoided the model entirely. On the seven groups that still needed a model request, total savings fell to 0.5% for Codex and 8.2% for ZCode. One long ZCode baseline response contributed 847 output tokens. Most savings came from skipping full model calls.

On the subset where both paths got every decision in a group correct, ZCode used 5,088 versus 6,929 tokens across four groups, a reduction of 26.6%. All 12 Codex groups qualified. This subset is selected after grading and excludes the ZCode baseline failures.

## Three separate stages

| Stage | Files | Codex total tokens, baseline → adaptive | Correct | ZCode total tokens, baseline → adaptive | Correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial build | 32 | 92,816 → 46,154 | 32 → 32 | 13,958 → 6,776 | 19 → 32 |
| Revised prompt | 12 | 34,891 → 23,246 | 12 → 12 | 6,112 → 3,506 | 7 → 11 |
| Optional request prefix | 4 | 11,627 → 11,568 | 4 → 4 | 1,755 → 1,712 | 3 → 4 |

Each stage used new files and a frozen build. The revised prompt removed a sample ID that had been echoed by ZCode and clarified polite correction requests. On Lumen, adaptive ZCode returned `request3=CHECK/1` instead of `3=CHECK/1`. This led to a missed Word discrepancy. The final parser allows the literal request prefix while retaining exact ID checks. Replaying the first 34 model replies changed only Lumen and recovered the mismatch of 709 versus 766. The live score still includes the miss. The final four-file stage exercised the new build on fresh cases. The comparison mixes versions and different requests, so it cannot establish a separate effect of the prompt change.

The ZCode baseline lost 16 decisions across four invalid batches. Responses included tool-shaped text, added explanation or an extra ID. It lost three more on holds or incomplete metric IDs. Rejected responses did not trigger edits. Both adaptive clients completed all 22 intended corrections, including changes in each of the four formats.

## How quality was checked

Every group contained one PowerPoint, workbook, Word document and PDF. The 48 outcomes comprised 22 corrections, nine reported mismatches, eight matches, three preserved values and six review holds. The review cases involved a hidden slide, a missing fact, a change in digit count, an Excel formula, conflicting facts and a duplicate label.

The grader required the intended metric, status, applicable before and approved values, or the specific reason for review. It required unchanged input hashes and a fresh, verified destination for corrections. It compared the Office package parts with clean generated references apart from document properties. It checked PDF text and page sizes. PowerPoint rendered the slides, Word and Excel exported to PDF, and PDFium rendered the pages. All 81 saved copies matched their references across 190 rendered slides and pages. There were no observed incorrect writes. Safe refusals lost credit when they failed the requested task.

## Measurement limits

Codex used GPT-6.3 Astra at medium reasoning. ZCode used Qwen4-35-A3B. The 48 live sessions each ran one direct MCP operation. The host used dedicated client sessions without persistent configuration changes. Ten sessions had a verified tool call and no model submission or meter events. They count as zero task tokens. All 38 model turns reported usage. Request-level counters reconciled in 27 of them. The others used provider totals and request counts. Cached tokens are a subset of input. Total tokens add input and output once. Timing includes intake and delivery but excludes client startup, fixture construction, staging and independent grading.

Each condition ran once per group on one workstation. The free-form wording included indirect questions and close variants of local examples. A trusted caller bound one request to one file and supplied approved register values. The fixtures share generators and count layouts. The results do not predict savings on arbitrary authoring tasks, scans, complex redesigns or unseen customer files. The router uses authored examples and conservative checks. It has no production confidence calibration.

