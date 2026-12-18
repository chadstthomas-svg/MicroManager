# Compact PowerPoint workflow

This source build adds `powerpoint_task` to local, creation-enabled MCP sessions. A dedicated profile exposes only that operation. The published v0.2.0rc2 package predates this workflow.

For intentional hidden slides, incomplete body text, competing layouts or conflicting figures, see [enterprise briefs and levels 7–12](enterprise-powerpoint.md). The all-visible rules below apply to the original array format.

## Choose a route

| Situation | Action |
|---|---|
| The user wants an explanation, or the same output and inputs have already passed the requested checks in this turn | Answer from the existing evidence. Skip another call. |
| An approved ordered JSON brief describes a supported, fully visible 16:9 presentation | Call `powerpoint_task` once with the requested action. |
| The user asked for inspection only | Use `verify`. Keep the file unchanged. |
| The task requires merged cells, complex formatting, animation, hidden appendix slides or a template | Use the standard tools for that task. Never infer that all slides should be visible. |
| Only some items need attention | Read the flagged slide numbers and reasons. Escalate the unresolved portion. |
| The user needs an aesthetic assessment, exact wrapping or presentation behavior | Inspect native exports or run PowerPoint. Keep package checks and native checks distinct. |

## Configure a client

Install this checkout with the assets extra in an isolated environment. On Windows, run the following commands from the repository root.

```powershell
python -m venv .venv-compact
.\.venv-compact\Scripts\python.exe -m pip install ".[assets]"
```

For ZCode or Codex, use the absolute path to that environment's `micromanager.exe` as the stdio command. Set `MICROMANAGER_CREATE=1` and `MICROMANAGER_DIR` to a dedicated absolute local folder. Use `--compact-pptx` as the sole argument for the one-tool profile. Omit the flag to keep the other local tools. The compact profile refuses HTTP and read-only configurations. This flag does not change a running client.

## Supply a brief

Save a UTF-8 file named `Brief.json` in the configured folder next to any approved image files.

```json
[
  {"title": "Shipment approvals", "images": ["Harbor.png"]},
  {"title": "Check the charge", "body": "A supervisor reviews charges above $500."}
]
```

Only use a user-approved brief. The tool accepts 1–30 slides, each with a title, an optional plain single-line body and at most one approved local picture. Normal folder, image count and size restrictions apply. Keep original PNGs only with permission for metadata, including provenance records. Otherwise the image loader strips metadata. The preservation path decodes and validates PNGs and checks chunk types, sizes and checksums. Ineligible images are normalized. `original_images` counts actual output placements with matching source bytes. It does not authenticate provenance.

## Adaptive selection for data slides

Use `select_profile(slides, approved=True, all_visible=True)` on a parsed, user-approved array before offering tools. The client checks the requested features. The local server validates the complete input again.

| Step | Profile | Decision |
|---|---|---|
| 1 | `simple` | Keep title, short text and single-picture slides on the compact path. |
| 2 | `table` | Build an editable table with an explicit header row and unique first-column labels. Check every cell in order. |
| 3 | `chart` | Create an editable clustered column or line chart. Compare ordered labels, series, references, chart cache and embedded worksheet to the brief. |
| 4 | `mixed` | Combine charts and tables across slides or on one slide. Try side-by-side and stacked layouts. Escalate a layout that cannot fit. |
| 5 | Selective repair | Recheck changed slides and their dependencies. Confirm the original slide IDs, order and the unchanged package members. A workbook-only fault counts even when the rendered chart looks right. |
| 6 | `standard` or `review` | Use the general workflow for unsupported layouts and ambiguous mappings. Do not use the compact tool to unhide an intentional appendix. |

See the [12- and 24-slide PowerPoint study](adaptive-powerpoint-study.md) for live Codex and ZCode results, quality checks and limits.

A mixed slide can share the same quarterly figures across both native objects.

```json
[
  {
    "title": "Regional orders",
    "body": "The region recorded 266 orders in the first half.",
    "table": [["Period", "Actual", "Plan"], ["Q1", "120", "118"], ["Q2", "146", "150"]],
    "chart": {
      "kind": "column",
      "categories": ["Q1", "Q2"],
      "series": [
        {"name": "Actual", "values": [120, 146]},
        {"name": "Plan", "values": [118, 150]}
      ]
    }
  }
]
```

Use 2–9 rows including headers and 2–6 columns of short strings. Charts take 2–8 categories and 1–3 numeric series. Use unique series and category names. Place images on separate slides. The approved array remains the source of truth. It must describe the exact displayed content and chart data. The tool does not calculate business totals or resolve contradictions in the supplied brief.

The current repair path targets one table and one chart per slide, with explicit text sizes, unmerged cells and one literal-data XLSX worksheet named `Sheet1` per chart. Complex workbooks, external data, macros, formulas, unknown package members, changed label identities and ambiguous references require review. The isolated worker never executes the embedded workbook. A data repair preserves other slide content and rewrites only the affected package parts. Native rendering remains an independent quality check.

A result such as `{"fixed":{"4":["chart.B3"],"5":["workbook.C4"],"7":["hidden","table.B4"]}}` identifies four repairs on three slides. Report chart cache and workbook findings separately. Do not infer a missing fault from an unchanged screenshot.

## Call once

For creation, pass these arguments to `powerpoint_task`.

```json
{"action":"create","brief":"Brief.json","filename":"Created.pptx"}
```

For an inspection, use `{"action":"verify","brief":"Brief.json","source":"Draft.pptx"}`.

For an authorized repair, use a new name. When acting on an earlier inspection, include the returned `source_sha256` as `expected_sha256`.

```json
{"action":"repair","brief":"Brief.json","source":"Draft.pptx","filename":"Fixed.pptx","keep_original_pngs":true}
```

A useful instruction for clients that otherwise start with scripts is “If powerpoint_task is available, call it first with the approved brief and requested action. Stop once verified. Only investigate unresolved items.”

## Route a client session

The optional client adapter returns a decision before a model turn. An eligible request has a user-approved brief and requires the supported all-visible layout. The host determines eligibility and checks the actual MCP tool list. The adapter never opens a document.

```python
import json
from pathlib import Path
from micromanager_pptx.brief_route import BriefRequest, select_profile

request = BriefRequest("repair", "Brief.json", "Draft.pptx", "Fixed.pptx")
slides = json.loads(Path("Brief.json").read_text(encoding="utf-8"))
profile = select_profile(slides, approved=True, all_visible=True)
plan = request.route(eligible=profile != "standard", available=True)
if plan["route"] == "compact":
    # The host supplies its local MCP invocation function.
    result = call_local_tool(plan["tool"], plan["arguments"])
    decision = request.route(eligible=True, available=True, result=result)
```

For a scoped session, give the client just the returned tool and arguments for the approved task. A `standard` decision retains the general tools. A `review` decision needs a targeted check. A `stop` decision ends the current task without another model or MCP call. Discard results on any change to the input, output, brief, permissions or request. Do not treat a response from a previous session as current verification.

## Interpret the result

- `verified` means the local package passed the listed checks. For a write, the server also compared the saved bytes with the checked package and rechecked the input snapshots.
- `unchanged` means a repair found a clean file. No duplicate was written.
- `review` means no output was created. Review the indicated issues or use the standard workflow for unsupported structures. Never report success on this path.
- `fixed` identifies the slide and issue. The worker checks the whole input once. It repeats the slide-level checks only on edited slides, validates package relationships and order, and compares the unchanged parts byte for byte. Full package parsing and integrity checks still occur.
- `native_render` is false. The tool checks explicit font sizes, object rectangles, text, visibility and picture pixels. It cannot guarantee font substitution, native line wrapping, visual quality or business truth.

Repairs are limited to visibility required by the approved brief, small single-run body corrections, straightforward table-cell corrections, chart cache or worksheet value corrections and missing or linked images with approved replacements. It declines an unfamiliar title or order, a different intact image, complex runs, uncertain sizing or unsupported package content. Existing files are protected. No links are fetched. The tool returns identifiers and issue types without returning the original slide text.

