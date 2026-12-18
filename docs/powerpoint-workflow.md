# PowerPoint review and creation over local MCP

[Office preview setup and tool access](source-preview.md) · [Photo quality study](photo-study.html)

For presentation images, [audit and repair a copy](asset-templates.md#repair-pictures-on-a-new-copy) before a sharing test.

The v0.2.0rc2 preview includes file-level tools for local stdio clients. The stable PowerPoint release has four tools.

## Give the client the task

For a single presentation, ask the client to review the file and report measured findings and gaps. The tool takes a path or a filename.

```json
{"draft":"Office-60-1.pptx"}
```

Use `review_pptx` first. It reads the inventory and, on configured Windows hosts, renders the slides twice through PowerPoint. It checks repeatability, uniform frames and bounds of unrotated top-level text boxes. It returns locations and counts without slide text. A quiet report cannot confirm the facts, contrast, chart data, table cell fit, accessibility, or aesthetic quality.

If file access is unclear, call `pptx_workspace`. It reports the authorized folder, optional approved file and enabled capabilities. Never search package caches, guess folders or stage extra copies. A user must approve any expansion of scope.

For a user-designated baseline, use the same tool with two file references.

```json
{"draft":"April-v2.pptx","approved":"April.pptx"}
```

A comparison matches slide IDs and reports changed text, counts, positions and visual differences. A matched slide ID alone cannot establish revision lineage. An identical copy provides no independent reference. If a stable, localized change has a single identifiable object, a configured CPU observer measures the full slide and a detail crop. The model evaluates those observations. A vote describes a possible change to review. It cannot determine whether a new figure was intended. No edit is authorized. Do not manufacture observations or substitute a demo when a baseline is unavailable.

## Create an editable presentation

Call `create_pptx` only when the user requested a new file. Supply final copy from the brief and a new simple filename. The client can author copy. The MCP lays it out locally, checks saved bytes and ordered text and reuses the same review pipeline.

```json
{
  "filename": "Production-example.pptx",
  "accent": "#80E4CD",
  "font": "Georgia",
  "slides": [
    {"title": "Monthly production", "highlight": "100 units", "body": "Illustrative output from the sample line."}
  ]
}
```

This first layout supports 1–30 text slides. Each accepts a title of up to 90 characters, body up to 360 and optional highlight up to 28. Use legible colors against a navy background. Always inspect the returned coverage. A review copy may still need work. Creation never replaces an existing file. Only consider a revision approved after the user explicitly designates it.

## Local launcher

Use a trusted local folder that already exists. For Windows PowerPoint rendering and new slides, install the rc2 wheel or checkout with the `slides` extra. For optional CPU observations add the `observer` extra. No camera or hardware stick is required.

```sh
uv run --frozen --extra slides --extra observer micromanager
```

| Setting | Effect |
|---|---|
| MICROMANAGER_DIR | Dedicated local review and output folder. Defaults to ~/MicroManager. |
| MICROMANAGER_PPTX_FILE and MICROMANAGER_PPTX_SHA256 | One additional absolute .pptx path bound to its SHA-256 digest. A changed file needs fresh approval. |
| MICROMANAGER_RENDER=1 | Allow native PowerPoint to open trusted snapshots in a temporary folder. Requires Windows, PowerPoint and the slides extra. |
| MICROMANAGER_CREATE=1 | Register the write tool for new files only. Keep it unset to disable. |
| MICROMANAGER_OBSERVER | Local three-frame decision.onnx with the pinned digest from slide_observer.py. This optional research asset is separate from the PPTX router. |
| MICROMANAGER_HOME and HF_HUB_OFFLINE=1 | Use verified local policy and router files with no Hub downloads. |

Native review handles up to 60 slides. PowerPoint renders each slide with the longer edge at 960 pixels and preserves the page proportions, including portrait PDF conversions. Only matched dimensions support pixel comparisons. Observer scoring requires a 960 × 540 render. Rendering stops for external relationships, binary parts, embedded objects and unsupported packages. Native applications are not a sandbox. Restrict rendering to trusted files. The server never closes the user's other presentations. HTTP still exposes only the two numeric tools. Restart or reconnect the stdio server after changing its configuration.
