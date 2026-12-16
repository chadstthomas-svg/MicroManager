---
name: pptx-compare
description: Use MicroManager when a user wants to compare an approved PowerPoint deck to a revision, check what changed after edits or find added and removed slides.
---

# Compare PowerPoint revisions

Identify the approved and draft filenames. If direction is unclear, ask which is the baseline. Call `compare_pptx` once with `approved` and `draft` basenames. Keep the original versions intact.

Lead with added and removed slides, using the draft numbering for additions and approved numbering for removals. Group changes by text, object counts, visibility and position. A shift of every position after an insertion can be one change. Warn if the files may be unrelated or slide IDs were regenerated. A text run can split during formatting. Unchanged counts do not establish visual equivalence, unchanged images or correct chart values. Never turn this structural result into a tree vote.

If the required MCP tool is unavailable, say which tool is missing and link the [setup guide](https://github.com/chadstthomas-svg/MicroManager#installation).
