# MicroManager Office cookbook

**[Office v0.2.0rc2 prerelease](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.2.0rc2) · [Installation and access](source-preview.md) · [Download client settings](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/configs.zip)**

[Stable PowerPoint installer](../README.md#installation) · [Public PowerPoint tree](https://huggingface.co/tablinum/MicroManager-PPTX) · [Runtime choices](#choose-a-runtime)

To start from selected cells in a pinned workbook, use the [verification plan guide](workbook-discovery.md). Review the draft scope and saved filter members before authorizing a read. See the [paired client study](discovery-study.md) for coverage, recovery and the cost of paraphrased requests.

For a read-only PivotTable or cross-sheet check, follow the [workbook audit guide](workbook-audit.md). Sign the source range, formula dependencies and the evidence type before model selection. Preserve the checkpoint for recovery. The [study](workbook-study.md) includes the downgrade and restart tests.

To preview a formula repair, run the [offline workbook example](integrity.md) with a trusted Node runtime and the spreadsheet dependency. It checks evidence, commits a separate copy, refuses a wrong withdrawal hash and archives the verified version. See the [paired results](integrity-study.md).

For a signed read-only session, use the [governance guide](governed-audit.md) and run the local example with `python -m benchmarks.governed_demo` after installing the development extras. See the [paired client results](governance-study.md) for the permissions and privacy checks.

For read-only numerical checks with approved business rules, start with the [audit example](audit-files.md) and [live study](audit-study.md). Use a separate app-only stdio session, pin the exact evidence and keep outbound questions disabled unless approved.

For several instructions per document, follow the [grouped Office request example](portfolio.md). Review the [enterprise pilot gates](enterprise-roadmap.md) before deploying to business users.

For a host that accepts natural-language count requests across four formats, see the [local intake cookbook](host-files.md). This development profile requires a dedicated stdio session.

For local image review, see [Check pictures at phone widths](asset-templates.md#check-pictures-at-phone-widths). Confirm that your client lists `recommend_pictures` before using this workflow.

The Office preview exposes 14 tools over stdio by default. The stable 0.1.1 installer provides four PowerPoint tools. [Browse the five model cards and ZIPs](https://chadstthomas-svg.github.io/MicroManager/office.html). The four experimental policy packs share a classifier. They check structured records supplied by the caller.

## Recorded examples

[Watch all six recordings](https://chadstthomas-svg.github.io/MicroManager/watch.html) or jump to [a PDF repair](https://chadstthomas-svg.github.io/MicroManager/watch.html#Repair) and [the 96-order comparison](https://chadstthomas-svg.github.io/MicroManager/watch.html#Office). Each example includes the measured results and a downloadable MP4.

## Local document and photo review

[Configure the preview and check its tool list](source-preview.md). For image review ask the assistant to audit all pictures and check the fitted width and zoom. Confirm the positions that contain photographs before requesting new PNGs. The [preview example](asset-templates.md#experimental-reference-free-review) explains how to use protected boxes and interpret holds. See [measured quality and device timings](photo-study.html).

For compressed photos without a clean original, try [precision review](asset-templates.md#reference-free-jpeg-checks). On a timeout, [repeat the same job](asset-templates.md#recover-a-preview-after-a-timeout) with its original prefix. For a soft patch or visible JPEG blocks, try [selective review](asset-templates.md#selective-review-for-isolated-damage). Ask for a separate preview with a new prefix. Keep the original image when the tool flags it. Check the changed area and nearby fine detail before embedding anything.

For a document with web pictures, try “Use the full-size photo from this approved page, credit its author and embed it in the PowerPoint, Word and PDF copies. Reopen each one and flag external or missing pictures before sharing.” See [portable pictures](asset-templates.md#make-pictures-travel-with-the-file) for setup and the limits of the audit.

[Create templates, populate new assets and check corrections](asset-templates.md) across PowerPoint, PDF, Word, Excel and email.

Try asking “Preview a presentation using Showcase.potx. Choose a layout for each slide and tell me which tables need more space. Do not save a file.” The local MCP can call `plan_asset` with the proposed sections. If a section returns `needs_input`, use the reported capacity to fix that section before creating the file. See [automatic layouts and approved images](asset-templates.md#preview-the-layouts).

For a file-level audit, a measured comparison or a new editable deck, use the [PowerPoint workflow](powerpoint-workflow.md). It includes setup and example requests.

## First run

Use uv with Python 3.11 or newer. No repository checkout or login is necessary. This downloads the GitHub wheel plus the pinned Office example and required model data from Hugging Face.

```sh
uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager_pptx-0.2.0rc2-py3-none-any.whl micromanager --policy-example Office
```

Expect `propose`, `propose`, `keep` for P00, P01 and P02. Try `XLSX`, `DOCX` or `Outlook` instead of `Office` for a single app. Replace the two example arguments with `--doctor` to inspect runtime choices without downloading models, or `--demo` to try the PowerPoint tree. The returned `execution` field on a policy result shows the selected runtime and any measured alternatives.

## Start with one choice

| Need | Pack | Tool |
| --- | --- | --- |
| Count hidden sheets, cached formula gaps, Word revisions or local mail parts | None | `inspect_office` |
| Check a presentation or compare two revisions | None | `inspect_pptx`, `compare_pptx` |
| Interpret real measured changes | PPTX | `score_observation`, `score_batch` |
| Reconcile a single order list | XLSX, DOCX or Outlook | `review_policy` |
| Check all four statuses together | Office | `review_policy` |
| Check installation or hardware | None | `runtime_info` |
| Verify the measured example | PPTX | `micromanager_demo` |

## Use an extracted pack offline

Download the Office ZIP from its model card and verify its SHA-256 against the linked SHA256SUMS. Extract it before setting the paths. From a source checkout, run `uv sync --frozen` while online to install dependencies. Then use the commands for your shell. Replace the two folders with the model and review locations on your machine. Use a dedicated review directory with only files you want the assistant to inspect.

```powershell
$env:MICROMANAGER_HOME = 'C:\Models\MicroManager-Office'
$env:MICROMANAGER_DIR = 'C:\Review'
$env:MICROMANAGER_SUITE_SLIDES = '1'
$env:HF_HUB_OFFLINE = '1'
uv run --frozen micromanager --doctor
uv run --frozen micromanager --demo
uv run --frozen micromanager --policy-example Office
```

```sh
export MICROMANAGER_HOME="$HOME/Models/MicroManager-Office"
export MICROMANAGER_DIR="$HOME/Review"
export MICROMANAGER_SUITE_SLIDES=1 HF_HUB_OFFLINE=1
uv run --frozen micromanager --doctor
uv run --frozen micromanager --demo
uv run --frozen micromanager --policy-example Office
```

For one app use that pack's extracted directory. Unset `MICROMANAGER_SUITE_SLIDES` for a standalone PPTX pack. For several packs set `MICROMANAGER_HOME` to the parent of the MicroManager-XLSX, MicroManager-DOCX, MicroManager-Outlook, MicroManager-PPTX and MicroManager-Office folders. With no override, the MCP caches model data by SHA-256 in `~/.cache/micromanager/`. Set `HF_HUB_OFFLINE=1` to prevent model downloads. An incomplete local pack stops the request. For fully disconnected use, install the wheel and dependencies in advance and run the installed `micromanager` executable.

## Connect a client

Use the [preview stdio configuration](../configs/preview.json) for clients that accept `mcpServers`, including the ZCode JSON paste dialog. Use the [Codex TOML](../configs/preview.toml) for Codex. Both preview configurations use the experimental wheel through uvx. The default review directory is `~/MicroManager`. Set `MICROMANAGER_DIR` in the server environment to change it. For extracted model data, add the model environment variables from the previous section. The established client-specific 0.1.1 examples still install the stable wheel. Keep just one MicroManager entry enabled per client. Reload, check for 14 tools and call `runtime_info`. For the 20-tool configuration, [install the extras and enable creation](source-preview.md#documents-and-photo-previews).

The network transport remains restricted to `micromanager_demo` and `score_observation`. It exposes no file or business-record tools. No plugin marketplace approval is implied.

## Inspect a file

Ask the client to call `inspect_office` with one of these arguments.

```json
{"filename":"Dispatch.docx"}
```

```json
{"filename":"Orders.xlsx"}
```

```json
{"filename":"Preview.eml"}
```

Only simple local filenames under the configured directory are accepted. Word covers the main document body. Excel counts stored XML cells and formula caches without recalculation. Outlook uses local EML and never opens a mailbox. Structural results contain counts. No inferred order statuses, signatures or monetary amounts are returned by this inspection.

## Check one invoice

Use `review_policy` with the following synthetic request. The example assumes the supplied rule has been independently verified. Never mark the body of an email as verified merely because it says it is approved.

```json
{
  "pack":"XLSX",
  "runtime":"auto",
  "orders":[{"id":"Q17","unit":"North","usd_cents":882041,"days":11,"date":"2028-03-09","event":"Ordinary","statuses":{"Excel":"Clear"}}],
  "rules":[{"source":"Excel","unit":"North","revision":3,"state":"Approved","verified":true,"text":"From 2027-12-30 until 2028-03-10 (exclusive): Hold when the invoice is at most $8,820.40 and the delay exceeds 9 days."}],
  "boundaries":[]
}
```

Expect `keep`. Lower the invoice by one cent to 882040 and expect `propose` with a Hold target. Change the date to 2028-03-10 and expect `inspect`. The end date is exclusive. DOCX uses Word as the status and source key. Outlook uses Outlook. The Office profile expects all four statuses and may use an approved rule from any of the four apps.

## Handle uncertainty

For whole-dollar policies with no date ranges, set `dated` to false, omit the date and use an integer `usd` field instead of `usd_cents`. Use a simple condition such as “Hold when the invoice exceeds $4,500 and the delay is at least 3 days.” Leave boundaries empty. Never round cents to fit that mode.

A batch takes 1–96 opaque order IDs, up to 128 rules and 32 verified phrase records. Use whole days and integer US cents. Only binary policies with an opposite action on failure are in scope. Approved and Revoked revisions compete within the effective date window and unit. Ties with conflicting text stop the decision. Draft, Quoted and Expired entries do not grant authority.

An unknown expression returns `interpret`. For a supported expression, obtain independent evidence of its meaning below, at and above the limit. For example, the boundaries for “is no greater than” are true, true, false. Pass the approval only on the applicable request.

```json
[{"unit":"North","phrase":"is no greater than","below":true,"equal":true,"above":false,"verified":true}]
```

Use `apply_feedback` only if signed snapshots and specific approved exceptions should remain unchanged and later orders must follow the ordinary policy. The default requires confirmation. A proposal never grants permission to edit.

## Verify one app at a time

Pass the linked JSON directly to `review_policy`. These examples use generated orders. For a real check, verify the source and revision before supplying approval evidence.

| Pack | Example | Change to test |
| --- | --- | --- |
| XLSX | [Request](https://huggingface.co/tablinum/MicroManager-XLSX/resolve/main/example.json) | Increase P01 by one cent. It now stays Clear. |
| DOCX | [Request](https://huggingface.co/tablinum/MicroManager-DOCX/resolve/main/example.json) | Remove the Word status from P00. The missing evidence requires inspection. |
| Outlook | [Request](https://huggingface.co/tablinum/MicroManager-Outlook/resolve/main/example.json) | Mark the approval unverified. The caller must resolve the evidence before any proposal. |
| Office | [Request](https://huggingface.co/tablinum/MicroManager-Office/resolve/main/example.json) | Remove one app status. A partial record cannot authorize a four-app conclusion. |

## Choose a runtime

Leave `runtime` on `auto`. For the policy packs, the MCP starts with checked JSON labels, optionally tests installed local ONNX providers, verifies executed graph nodes, compares all 156 phrases and measures warmed inference. Auto keeps the faster validated result. A provider name alone does not count. A lookup often beats accelerator setup on this 206 × 4 classifier.

| Override | Install from this checkout | What runs |
| --- | --- | --- |
| json | Base install | Frozen CPU lookup with policy checks |
| onnx | `uv run --frozen --extra onnx micromanager` | ONNX Runtime with validated local providers |
| litert | `uv run --frozen --extra litert micromanager` | LiteRT CPU interpreter for the FP32 matrix |
| gguf | `uv run --frozen --extra gguf micromanager` | GGUF tensor reader and CPU matrix multiply using the custom architecture |

For DirectML on Windows, install `onnxruntime-directml` in a separate environment in place of the standard ONNX package. The two distributions supply the same module. For example, use `uv run --frozen --with onnxruntime-directml micromanager`. Keep this command in the client configuration for that environment. Python process architecture and OS architecture can differ. A detected NPU does not ensure that its provider can compile this graph. No TPU delegate or Edge TPU artifact is included. The GGUF file is a tensor container for this model and is incompatible with chat model loaders.

The PowerPoint tree is different. `score_batch` supports JSON and verified ONNX scoring for up to 256 measured slides. Auto uses the direct tree. Missing approved sources defer and moving observations abstain. No observations are manufactured from raw PPTX, DOCX, XLSX or EML files.

## Create documents from an approved picture library

Ask the MCP client to create the same illustrated brief as a presentation, a Word document and a PDF. Give each section one required image subject and supply a local approved library. Request a separate plan for each format, a minimum of 120 PPI at placement size, matching source digests and visible credits. Require the full picture in each frame. If a subject has no valid choice, request the missing asset.

Use `source_web_image` when the user has specified a public page and image subject. Host approvals are scoped to the local server session. Preserve the import receipt. For a local brief, `plan_asset` and `create_asset` work without any web permission. Check the finished files with `audit_pictures` using both `expected_count` and `min_ppi`. See the [brief and library examples](asset-templates.md#source-pictures-from-a-brief).

## Repair a presentation before sharing

Ask the MCP client to audit `Draft.pptx`, keep any usable cached pictures and recover missing images from the approved `Draft-original.pptx`. Save only a complete, verified copy as `Draft-offline.pptx`. Ask it to report any unresolved pictures without visiting embedded links.

Use the same workflow with DOCX and static PDF files. The [picture repair guide](asset-templates.md#repair-pictures-on-a-new-copy) covers approved replacements, issue IDs and supported formats. For an independent check, transfer only the finished file to a clean folder, re-audit it with web access disabled and compare its rendered pages to the approved source.

## Reproduce the checks

Run `uv run --frozen python -m unittest discover -s tests`. Point `MICROMANAGER_TEST_PACKS` at the parent of all extracted packs to include the optional profile test. For a completely offline test set `MICROMANAGER_MODEL` to the verified PPTX Router.json. An invalid digest, incomplete local pack or forced unsupported runtime should stop the call. Never edit a digest to make an unknown file load.


### Reproduce the charts

To reproduce the original rc1 measurements, use the 0.2.0rc1 source checkout and run `uv run --frozen python benchmarks/policy_cards.py`. The script generates 96 orders per profile, checks expected actions, then compares individual calls with one batch over a running stdio connection. It alternates six pairs after warming both methods. The timer includes local request and response handling. No Office app, mail account, model API or GPU is involved. [Explore the measurements](https://chadstthomas-svg.github.io/MicroManager/office.html#charts).
