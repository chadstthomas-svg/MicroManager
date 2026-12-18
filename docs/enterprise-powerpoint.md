# Enterprise PowerPoint briefs

Use this opt-in profile when an approved 16:9 deck can include intentional hidden slides or the source brief is incomplete. It builds on the [compact workflow](compact-powerpoint.md) in the development checkout. Use the same creation-enabled local MCP command and `--compact-pptx` flag. Legacy arrays retain their all-visible contract.

## Decision staircase

| Level | Question | Decision |
|---|---|---|
| 7 | Is the brief approved, ordered and supported? | Check `select_profile(brief, approved=True)`. Only the versioned envelope can request enterprise policy. Use standard tools for unknown structures. |
| 8 | Is a body field or visibility decision missing? | Preserve omitted fields on an existing slide. For creation, omit missing bodies and ask for any missing visibility choice. |
| 9 | Should this slide appear in the slide show? | `visible` restores a hidden slide. `hidden` hides an exposed slide. Omit the setting or choose `preserve` for a repair that must keep its current state. |
| 10 | Can both data objects fit legibly? | During creation, try the preferred arrangement and fall back to the other feasible choice. Auto prefers larger table text, then a taller chart. Require at least 14 pt table text. Return review if neither fits. Keep original geometry on repair. |
| 11 | Do the chart and table describe the same values? | Reconcile the approved brief according to `comparison` before checking the native table, chart cache and embedded worksheet independently. |
| 12 | Can unrelated corrections proceed? | An unresolved source normally blocks writing. With explicit permission for a partial repair, freeze disputed data and recheck authorized changes. Return the new copy as `partial` for human review. |

## Example

This example is an inspection or repair brief for a pre-existing two-slide deck. The brief intentionally omits the second slide's body. The first slide contains contradictory numbers for April. This example permits a partial repair, so the tool can hide the appendix if it was exposed while preserving the first slide's data.

```json
{
  "schema": "enterprise-v1",
  "partial_copy": true,
  "slides": [
    {
      "title": "Service capacity",
      "visibility": "visible",
      "comparison": "match",
      "prefer": "stacked",
      "table": [["Month", "Orders"], ["April", "460"], ["May", "435"]],
      "chart": {
        "kind": "column",
        "categories": ["April", "May"],
        "series": [{"name": "Orders", "values": [415, 435]}]
      }
    },
    {"title": "Appendix", "visibility": "hidden"}
  ]
}
```

Use the existing `powerpoint_task` operation with an approved local filename. Supply a fresh output filename and pin the source digest after a prior inspection.

```json
{"action":"repair","brief":"Brief.json","source":"Transfer.pptx","filename":"Review.pptx"}
```

## Resolving the discrepancy

- `match` is the default for paired objects. A disagreement at B2 needs an owner decision. Check `brief_conflicts` for the cell and total count. Up to four addresses are returned per disputed slide. Numbers are omitted by default. A trusted host may set `MICROMANAGER_REVIEW_VALUES=1` only when the figures can be shared with the client. The document cannot enable this option.
- `table` means the approved brief's table governs both representations. `chart` means the approved brief's chart governs both. These policies never promote a possibly corrupt value from the input file into the source of truth.
- `independent` authorizes separate series and tables. Use it only when they intentionally measure different things.
- Comparable grids need exactly aligned category and series labels with plain decimal numbers. Mismatched labels, unsupported units and formatted currency need review. Different object counts, active or linked workbooks, formulas and unsupported layouts can block the entire copy.
- The client should distinguish `fixed` entries for `chart.B2`, `workbook.B2` and `table.B2`. In enterprise `fixed` entries, `slide_now_visible` and `slide_now_hidden` describe the final state. A read-only finding of `hidden` or `exposed` describes the original defect. The partial status describes a saved copy that still needs a decision. A review status writes nothing. If no other corrections were safe, there is no new file.
- Do not retry an unchanged conflicting brief. Ask which source is authoritative, update the approved brief and run a new inspection. Discard stale digests and approvals. Use the result of a new inspection to pin the intended source before a repair.

## Boundaries

This workflow requires an ordered list of 1–30 titles and an explicit inventory of charts, tables and approved pictures. Only body text and slide visibility have omission policies. An empty string and an absent body have different meanings. A missing chart, title or slide cannot be inferred from surrounding content. `prefer` may be `auto`, `stacked` or `side_by_side` on a paired slide. Hiding a slide controls normal playback. Anyone with the file can still read it.

The local worker checks the saved package. Request native exports separately for exact placement and rendering. An unresolved numeric discrepancy requires review even when the charts render correctly.
