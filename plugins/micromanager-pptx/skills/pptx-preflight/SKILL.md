---
name: pptx-preflight
description: Use MicroManager when a user requests a structural check, hidden slide check, or object count on one local PowerPoint deck before presenting. For two revisions use pptx-compare.
---

# PowerPoint preflight

For a deck evaluation, prefer `review_pptx(draft)` when available. Use the requested path. If access fails, call `pptx_workspace` and explain the approved scope. Never search configuration or package caches, copy files on your own or invent observation signals. For inventory alone or an older server, use `inspect_pptx` with a basename from the configured folder, normally `~/MicroManager`. If no file is named, obtain its name. Do not substitute the demo.

Report visual coverage and limitations when supplied. Report the slide count, hidden slide numbers, slides with no direct text runs, and object counts. A text-free slide can be an intentional full-bleed photo. Suggest visual inspection where useful. The inventory cannot confirm legibility, accessibility, correct values or readiness to publish. Keep the deck unchanged.

If the required MCP tool is unavailable, say which tool is missing and link the [setup guide](https://github.com/chadstthomas-svg/MicroManager#installation).
