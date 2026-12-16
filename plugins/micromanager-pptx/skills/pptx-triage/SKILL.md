---
name: pptx-triage
description: Use MicroManager to interpret a measured PowerPoint observation with wide and detail signals, or explain a keep, repair, abstain or defer vote. A deck alone is insufficient.
---

# Triage a slide observation

Use `score_observation` with the supplied observation object. Check for kind, has_source, moving, changed_pixels, normalized region and two real signal records named ncs1 and ncs2. Never infer scores from screenshots or reuse demo inputs for a live case. If only a deck is available, offer the structural checks. For remote scoring, send only authorized measurements.

Report `tree_used`, `vote` and `next_step` separately. If the approved source is missing, obtain it. If the scene is moving, wait for new evidence. A strong vote can still require review. Explain leaf support as a training-leaf statistic. Check against native evidence before accepting any change. The server never grants edit permission.

If the required MCP tool is unavailable, say which tool is missing and link the [setup guide](https://github.com/chadstthomas-svg/MicroManager#installation).
