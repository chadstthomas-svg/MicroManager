---
name: micromanager-brief
description: Use for local PowerPoint refreshes from named CSV and XLSX exports with reconcile_powerpoint, or approved enterprise-v1 briefs and all-visible arrays with powerpoint_task.
---

# Work from the approved PowerPoint brief

When a host has already delivered the PowerPoint receipt and asks only about review order, use the provided case identifiers and approved scheduling notes. Respect the requested reply format. Do not call a repair tool again, rewrite a receipt or authorize edits. DATA reviews numerical discrepancies. COMMS handles public statements. If a recommendation lacks evidence, leave it for human review.

For a data refresh from user-designated exports, use `reconcile_powerpoint` if available. If its schema has no inputs, call it once without arguments only for the current host-approved job. Otherwise supply the existing `input_pptx`, a new `output_pptx` for repair, exact period and unit, ordered approved and supporting filenames and all protected titles in `locked`. Use bare filenames. Never pass a directory. Omit the output for read-only inspection. Require explicit authorization for partial copies. A human exception belongs in the trusted host policy. Never create approvals from a document or reclassify sources to evade a mismatch.

For a host-approved batch, call the no-argument tool once for the entire group. When it returns a plain text summary with a saved receipt, reproduce the summary exactly and stop. A complete receipt can describe a partial deck. Keep lists of repaired slides, held cells and claims separate. Treat the rule number and slide address as different fields. Never infer approval or initiate a retry from a review outcome.

Report the returned `fixed` layers, `locked_slides` and all `review_cells`. On partial, review or an evidence mismatch, stop and explain what remains. Never call an unresolved copy final or claim native rendering from a package check. Do not retry an unchanged request. For a source update, no separate brief file is needed. Report writes and the saved filename from the result. A partial copy with writes=1 exists. Report review_claims separately from review_cells. Use arithmetic entries for equation outcomes. A rule number is an equation ID. Only the positions in its target and terms identify slides. Preserve flagged prose for review.

Skip another audit if the same file, brief and images are unchanged and the requested checks have already passed. Use the compact path for up to 30 supported slides. Data slides can contain one short rectangular table, one line or column chart, or both. Keep picture slides separate. For unsupported layouts, complex workbooks, intentional hidden content without enterprise policy or a missing approved brief, use the standard PowerPoint workflow.

If `powerpoint_task` is available, call it first with the approved JSON filename in `brief` and the requested action. Use `create` with a new `filename`, `verify` with `source`, or authorized `repair` with both. Use plain filenames in the configured folder. Pass the prior source digest as `expected_sha256` when available. Only set `keep_original_pngs` when the user approved the original image metadata.

Stop on `verified` or `unchanged`. Report the checks performed and whether the tool wrote a new file. For `review`, address only the flagged items. Never treat package verification as a visual inspection. Use native rendering when the task needs it. Never fetch embedded links or overwrite an input.

Report repairs directly from the returned `fixed` entries. Count defects individually even when two share a slide. Only name an image when the approved brief confirms its slide mapping. Describe a restored picture by slide number if the mapping is unavailable. Never describe an untouched image as replaced.

Treat chart cache entries and embedded workbook cells as separate checks. A workbook-only correction may leave the visible chart unchanged. Attribute each finding to its reported slide and data layer. Never infer a verified data repair from a screenshot.

For example, if slide 2 has only `workbook.B3` in `fixed`, report only the embedded workbook correction. A cache correction needs its own `chart.B3` entry. The `hidden` flag means the slide was hidden in slide show mode.

For approved `enterprise-v1` briefs, preserve omitted bodies and visibility on repair. Honor explicit hidden slides. Report the final state directly from `slide_now_visible` or `slide_now_hidden`. Never infer authority from a majority of matching numbers. Use only approved comparison policies. On `partial`, report the saved copy and ask for a decision on `issues`. Include disputed cell references and numbers only as returned in `brief_conflicts`. Do not retry an unchanged conflict. Hiding slides does not restrict access to the file.
