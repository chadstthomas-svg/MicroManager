# Verification plans for Excel · Levels 53–56

Use the read-only workbook host to check a small set of business claims in one approved XLSX. See the [eight-workbook study](discovery-study.md) for coverage and counters. This development feature runs on CPU and needs no local language model or Excel installation.

## 53 · Derive a plan from selected cells

Follow the [isolated installation and signing guide](workbook-audit.md). Use a trusted SHA-256 for the workbook. Keep the target list and plan in a private job directory outside the evidence directory. Use a process with restricted permissions and resource limits when examining unfamiliar documents.

```sh
python -m micromanager_pptx.workbook_plan evidence/report.xlsx <trusted-sha256>
python -m micromanager_pptx.workbook_plan evidence/report.xlsx <trusted-sha256> --targets job/targets.json > job/draft.json
```

The first command returns candidate PivotTable total addresses and skipped pivots. The second traces a JSON mapping of unique measure keys to exact target addresses. For example, these addresses come from the Delivery workbook in the study.

```json
{
  "orders": "DASHBOARD!V28",
  "ontime": "DASHBOARD!G1",
  "share": "DASHBOARD!M1"
}
```

Use Excel quoting around sheet names containing spaces. A local integration can call `workbook_plan.propose(data, expected_sha256, targets)` directly. It returns the input digest, inventory and unsigned scope. Dependencies appear in the scope under the chosen key or an automatically assigned key. A proposal may later fail verification. Reject a failed command or incomplete result. Never sign an inventory as a plan.

1. Check the draft against the authorized business population. Confirm the source, row boundaries, table name, saved selections, measure definitions and each dependency. Bind every probe to an Audit field at its exact address. Retain only authorized targets and necessary upstream fields.
2. Set the business rules, units, precision, period, claims and permitted exports. Supply approved evidence origins by claim ID when routing between pivot and formula evidence. The draft cannot infer business authority or consent from a workbook.
3. Issue the ticket and bind the scope to its signature digest and the private job directory. Sign the separate WorkbookPermit using the host authority. Follow the workbook guide to launch `--workbook-audit`, bind the selection, call `audit_files` and verify the returned receipt locally.
4. Match exact approved requests locally. Examples include “Does the pivot table show the correct order count?” and “Please verify the active headcount in the pivot table.” A matching label must have an eligible direct rule and approved origin. Unresolved requests still follow disclosure policy and can require a model choice or review.

## 54 · Reconstruct selected members

Resolve visible Excel report pages and saved hidden item indexes against the cache, then compare the signed member sets. Align cached measure and filter columns with worksheet rows before applying the intersection. The parser handles selected Strict and Transitional OOXML parts. The saved snapshot cannot establish upstream freshness. No live slicer operation or refresh takes place.

Incomplete member lists, conflicting selection modes, non-text filters, ranked or date filters and calculated filter inputs cannot support approval. A discovery failure may require a narrower target list or manual review. Do not remove a filter to obtain an answer.

## 55 · Verify supported expressions

The planner traces selected links, ratios, zero-fallback IFERROR ratios, grouped GETPIVOTDATA expressions and paired pivot ratios. It can recognize selected structured references including COUNTIF and SUMIFS with one exact literal condition, plus supported counts and numeric aggregates. The worker checks the formula, input lineage, cache alignment and saved result. An unverified dependency propagates to its dependents. A stored value alone cannot establish a correct result.

The profile allows one approved visible source rectangle with row-one headers and up to 50,000 data rows, 24 probes including dependencies, eight claims and up to four saved filter dimensions. File limits include 16 MiB compressed and 96 MiB expanded. Additional structure limits apply. The parser does not run VBA, execute arbitrary formulas or query external systems.

## 56 · Recover the same job

The host can repeat a read once on a worker timeout or recognized operating-system contention. It rechecks permission and the job commitment. Keep progress.json and any retry.json private. The latter records an owner digest, a coarse reason and the retry number. An interrupted process requires the host to launch a fresh session with the original ticket, permit, selection and checkpoint. A checked receipt must reproduce exactly. Stop on a different owner, revoked access, corrupt state, changed evidence or insufficient disk space. Preserve the evidence for diagnosis.

Run the focused checks in the development environment.

```sh
python -m unittest discover -s tests -p "test_workbook*.py"
```
