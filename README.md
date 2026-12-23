# MicroManager · Local Office review

**[Office v0.2.0rc2](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.2.0rc2)** · **[Model library](https://chadstthomas-svg.github.io/MicroManager/office.html)** · **[Office cookbook](docs/cookbook.md)** · **[Runtime selection](docs/cookbook.md#choose-a-runtime)** · **[Client JSON](configs/preview.json)** · **[Codex TOML](configs/preview.toml)**

## [Watch the six recordings](https://chadstthomas-svg.github.io/MicroManager/watch.html)

| [96 individual calls vs. one batch](https://chadstthomas-svg.github.io/MicroManager/watch.html#Office) | [Restore a missing PDF chart](https://chadstthomas-svg.github.io/MicroManager/watch.html#Repair) |
| --- | --- |
| [![Two clocks show 481.0 ms and 18.9 ms](docs/recordings/Office.png)](https://chadstthomas-svg.github.io/MicroManager/watch.html#Office) | [![A blank chart area beside a repaired PDF](docs/recordings/Repair.png)](https://chadstthomas-svg.github.io/MicroManager/watch.html#Repair) |
| One local run saved 95 MCP calls with 96 matching decisions. | The offline copy rendered exactly like the approved original. |

[PowerPoint](https://chadstthomas-svg.github.io/MicroManager/watch.html#PPTX) · [Excel](https://chadstthomas-svg.github.io/MicroManager/watch.html#XLSX) · [Word](https://chadstthomas-svg.github.io/MicroManager/watch.html#DOCX) · [Outlook](https://chadstthomas-svg.github.io/MicroManager/watch.html#Outlook) · [Reproduce these runs](benchmarks/recordings)

## Document workflows

**[Source and verify pictures](docs/asset-templates.md#source-pictures-from-a-brief)** · Select approved alternatives, recover pictures from prior documents and check the final count, duplicates, resolution and cropping.

**[Check pictures at phone widths](docs/asset-templates.md#check-pictures-at-phone-widths)** · Preview keep, replace, resize, enhance and flag decisions for PPTX, DOCX and PDF files with the experimental local model.

**[Preview a photograph](docs/asset-templates.md#preview-a-photograph)** · Prefer an allowed frame reduction and create a separate PNG for an approved enhancement review. CPU previews work locally. Additional devices require a local driver.

**[Repair pictures for offline sharing](docs/asset-templates.md#repair-pictures-on-a-new-copy)** · Audit PPTX, DOCX and PDF files, then restore pictures from a cache, an approved matching document or local image files.

**[Reusable templates and new assets](docs/asset-templates.md)** · Preview the layout for each section, apply a design once or save a content-free template.

**[PowerPoint review and creation](docs/powerpoint-workflow.md)** · Optional native rendering and a new-file-only write tool.

**[Compact PowerPoint workflow](docs/compact-powerpoint.md)** · The development build can create, verify or repair a deck from an approved JSON brief with native tables, line charts and column charts in one local call. Includes a one-tool MCP profile and selective rechecks. The [enterprise brief](docs/enterprise-powerpoint.md) adds explicit visibility, preservation of omitted fields, layout preferences and review of conflicting figures.

**[Check a choice before acting on it](docs/selection.md)** · Compare options with their source records and show what the request leaves unsaid but the profile implies. Read-only, in the development build with `--selections`.

**[Refresh figures from raw exports](docs/source-powerpoint.md)** · Levels 13–16 in the development build infer the brief from an existing PowerPoint, reconcile approved CSV and XLSX files, preserve unresolved cells and honor evidence-bound human decisions. Use the local `--source-pptx` profile. Bind the job and policy at the host for protected reports. See the [ZCode and Codex study](docs/source-powerpoint-study.md). The [client harness comparison and levels 17–20](docs/source-rules-study.md) cover alternate headers, stale narrative claims, linked totals and reusable local policies.

**[Adaptive PowerPoint harness](docs/adaptive-harness.md)** · Levels 21–24 in the development build group one to four approved refreshes into a single call, verify repeat requests and save a detailed local receipt. See the [ZCode and Codex comparison](docs/adaptive-harness-study.md).

**[Excel verification plans](docs/workbook-discovery.md)** · Levels 53–56 draft checks for selected cells, verify saved text filters and grouped formulas, and retry interrupted reads. In the [live study](docs/discovery-study.md), both clients scored 43/43 with 62.5% fewer combined tokens. Five exact requests drove the savings. Three paraphrases still needed model assistance.

**[Multi-sheet workbook audits](docs/workbook-audit.md)** · Levels 49–52 verify selected PivotTable caches, cross-sheet links and structured formulas, with recoverable read-only jobs and isolated wheel deployment. The [live study](docs/workbook-study.md) separates first attempts, retries and transfer results.

**[Verified workbook copies](docs/integrity.md)** · Levels 45–48 check formula dependencies against approved evidence, verify a separate repaired copy and withdraw it by checksum. The [paired study](docs/integrity-study.md) covers five repairs, three holds and one clean draft per client.

**[Governed read-only audits](docs/governed-audit.md)** · Levels 41–44 add signed access, approved vocabulary, controlled question sharing and signed decision events. [Live results and limits](docs/governance-study.md) cover both clients, including denial tests.

**[Read-only business audits](docs/audit-files.md)** · Levels 37–40 check approved measures and one-time exceptions across Excel, Word, PowerPoint and PDF. [See the paired Codex and ZCode results](docs/audit-study.md), including abstentions, earlier failures and token counts.

**[Grouped Office requests](docs/portfolio.md)** · Levels 33–36 group unresolved questions across documents, use temporary business terminology and verify several requested changes before saving one copy. See the [enterprise evaluation](docs/portfolio-study.md) and [release roadmap](docs/enterprise-roadmap.md).

**[Free-form Office requests](docs/host-files.md)** · Levels 29–32 extend the development host to labeled counts in PowerPoint, Excel, Word and simple text PDFs. Route clear requests locally, use optional batched language help and check each saved copy. See the [paired study](docs/host-files-study.md).

**[Host delivery for PowerPoint](docs/host-powerpoint.md)** · Levels 25–28 add direct calls through ZCode and Codex app servers, verified local receipts, bounded deck groups and optional combined scheduling questions. Use the development build with `--host-pptx` and a trusted host adapter. See the [live client study](docs/host-powerpoint-study.md).

**[Local file workflow](docs/lifecycle.md)** · Use version-bound evidence, local PDF and Windows OCR, and HTML review copies.

## Install the Office preview

[Get v0.2.0rc2](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.2.0rc2) · [Client settings](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/configs.zip) · [MCP bundle](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager-pptx.mcpb) · [Skills](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/skills.zip) · [Checksums](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/SHA256SUMS)

Choose `preview.json` or `preview.toml` for the base server. It offers 14 local stdio tools by default. For creation, templates, image repair or photo previews, [install the optional dependencies and set a private work folder](docs/source-preview.md). Enabling new files adds six tools. Web images and exact-file evidence require separate grants.

[Photo quality study](docs/photo-study.html) covers classification by region, the cost of withholding uncertain corrections and the difference between warm device timing and a complete request. Use [the photo cookbook](docs/asset-templates.md#experimental-reference-free-review) for inputs, protections and limits. See [reference-free JPEG review](docs/asset-templates.md#reference-free-jpeg-checks) and [timeout recovery](docs/asset-templates.md#recover-a-preview-after-a-timeout). Try [selective review for isolated damage](docs/asset-templates.md#selective-review-for-isolated-damage) or [reproduce the CPU comparison](research/README.md). Accelerator comparisons require a separate local driver.

## Try the Office preview

The preview includes Word, Excel and local email preflight, dated policy review, hardware diagnostics and measured slide batches. Loopback HTTP remains limited to two scoring tools. The [stable installation](#installation) below is PowerPoint-only.

With uv installed, run a three-order check. The first two orders should be held. The third is one cent above the limit and stays clear.

```sh
uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager_pptx-0.2.0rc2-py3-none-any.whl micromanager --policy-example Office
```

Replace `Office` with `XLSX`, `DOCX` or `Outlook` for a single app. For the slide tree replace `--policy-example Office` with `--demo`. To connect your client, omit the example flags or use the settings above. No Hugging Face login is required.

| Model | Purpose | Hugging Face |
| --- | --- | --- |
| MicroManager-PPTX | Measured visual changes and guarded slide decisions | [Card](https://huggingface.co/tablinum/MicroManager-PPTX) · [ZIP](https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/MicroManager-PPTX.zip?download=true) |
| MicroManager-XLSX | Invoice cents, dates and worksheet status | [Card](https://huggingface.co/tablinum/MicroManager-XLSX) · [ZIP](https://huggingface.co/tablinum/MicroManager-XLSX/resolve/main/MicroManager-XLSX.zip?download=true) |
| MicroManager-DOCX | Approved rule revisions and Word status | [Card](https://huggingface.co/tablinum/MicroManager-DOCX) · [ZIP](https://huggingface.co/tablinum/MicroManager-DOCX/resolve/main/MicroManager-DOCX.zip?download=true) |
| MicroManager-Outlook | Quoted, revoked and current policy evidence | [Card](https://huggingface.co/tablinum/MicroManager-Outlook) · [ZIP](https://huggingface.co/tablinum/MicroManager-Outlook/resolve/main/MicroManager-Outlook.zip?download=true) |
| MicroManager-Office | All four statuses and the separate slide tree | [Card](https://huggingface.co/tablinum/MicroManager-Office) · [ZIP](https://huggingface.co/tablinum/MicroManager-Office/resolve/main/MicroManager-Office.zip?download=true) |

Single-format runtime variants have their own cards: [PPTX-ONNX](https://huggingface.co/tablinum/MicroManager-PPTX-ONNX) and, for the policy packs, [Office-ONNX](https://huggingface.co/tablinum/MicroManager-Office-ONNX) · [Office-GGUF](https://huggingface.co/tablinum/MicroManager-Office-GGUF) · [XLSX-ONNX](https://huggingface.co/tablinum/MicroManager-XLSX-ONNX) · [XLSX-GGUF](https://huggingface.co/tablinum/MicroManager-XLSX-GGUF) · [DOCX-ONNX](https://huggingface.co/tablinum/MicroManager-DOCX-ONNX) · [DOCX-GGUF](https://huggingface.co/tablinum/MicroManager-DOCX-GGUF) · [Outlook-ONNX](https://huggingface.co/tablinum/MicroManager-Outlook-ONNX) · [Outlook-GGUF](https://huggingface.co/tablinum/MicroManager-Outlook-GGUF). The MCP keeps choosing the fastest format that matches the reference answers on your hardware.

The policy packs share a trained language comparator. Each pack limits the apps and evidence it accepts. Only normalized records enter policy review. Structural preflight reads counts from local files independently. No Office installation, camera or mailbox connection is needed. GitHub distributes the MCP code and cookbooks. The model acquisition path uses pinned Hugging Face data or an explicit local model directory. The MCP checks the SHA-256 digest of every downloaded model file before use.

In a synthetic four-app test, interpreting 13 unfamiliar phrases in one call and checking 128 orders locally took 13,887 tokens. Four direct batches took 65,858. The workflows matched 128 and 127 decisions respectively. The measured 78.9% reduction includes fewer calls. This comparison is separate from the slide study below. A local lookup also matched all orders when given simulated approval examples.

## MicroManager-PPTX

The sections below cover the stable v0.1.1 PowerPoint release. For Office, use the [preview setup](docs/source-preview.md).

**[Try the live demo →](https://chadstthomas-svg.github.io/MicroManager/)** · **[Check your own slides →](https://chadstthomas-svg.github.io/MicroManager/#check)**

Run the model on sample observations or compare two PowerPoint revisions in your browser. No installation required. Files stay on your device. File checks inspect slide structure independently of the visual model.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/tokens-still.webp">
  <img src="https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/tokens.webp" width="100%" alt="MicroManager tosses gold coins into a chest. Across 128 slides, the original workflow used 177,946 tokens and the source rule plus tree used 88,499. That saved 89,447 tokens, or 50.3%.">
</picture>

**128 slides passed. Review calls fell from 9 to 4.** In a four-deck PowerPoint test, the workflow used **89,447 fewer tokens**. One rule accounted for all five avoided calls. When an approved source was missing, the workflow deferred the slide.

[Download the interactive savings report](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/MicroManager-savings.html) · [Raw results](https://huggingface.co/tablinum/MicroManager-PPTX/blob/main/Results.json) · [Compare the workflows](#what-saved-five-review-calls)

**Which slides changed since the last approved deck?** Ask your assistant to compare two PowerPoint files, check a single deck for hidden slides, or interpret a measured visual change. The server never edits a presentation.

[Install](#installation) · [Client settings](#choose-your-client) · [Four skills](#on-demand-skills) · [Model and benchmarks](https://huggingface.co/tablinum/MicroManager-PPTX) · [ChatGPT web](docs/chatgpt.md) · [Downloads](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.1.1)

## Installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. It includes `uvx`. Open a fresh terminal and try this on Windows, macOS or Linux.

```sh
uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl micromanager-pptx --demo
```

**Look for `"vote": "repair"` and `"next_step": "review"`.** Both visual signals in this example say to wait. A strong tree vote never grants permission to edit.

The first launch gets the server from **GitHub Releases** and installs Python dependencies. The first demo or eligible score downloads just [Router.json](https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/Router.json) from **Hugging Face**, checks SHA-256 and caches it. Public downloads need no API key. The model is 669 bytes. The Python runtime, server and libraries are larger.

## Download the model without the server

[Starter ZIP](https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/MicroManager-PPTX.zip?download=true) · [Original JSON](https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/Router.json?download=true) · [ONNX](https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/MicroManager-PPTX.onnx?download=true) · [Configuration and checksums](https://huggingface.co/tablinum/MicroManager-PPTX/blob/main/config.json)

Unzip the starter package and run `python run_example.py` for the dependency-free JSON demo. To use the ONNX version, install NumPy and ONNX Runtime and run `python run_example.py --onnx`. Both versions matched on all 2,310 held-out observations. This checks that the conversion preserves predictions. The MCP uses the JSON version.

## Choose your client

Install **once per client**. Pick a plugin, command or settings file. Start a new session after setup and ask “Run the MicroManager demo and explain the next step.”

### Claude Code

For the MCP **and four skills** together, run these in a terminal.

```sh
claude plugin marketplace add chadstthomas-svg/MicroManager
claude plugin install micromanager-pptx@tablinum-micromanager
```

For the server alone, use this instead.

```sh
claude mcp add --scope user --transport stdio micromanager -- uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl micromanager-pptx
```

Verify in `/mcp`. For a project-only configuration, merge [mcp.json](configs/mcp.json) into `.mcp.json`. [Claude Code reference](https://code.claude.com/docs/en/mcp)

### Codex

```sh
codex mcp add micromanager -- uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl micromanager-pptx
codex mcp list
```

Alternatively append [codex.toml](configs/codex.toml) to `~/.codex/config.toml`. The example gives the first launch 120 seconds. [Codex MCP reference](https://developers.openai.com/codex/mcp)

### OpenCode

```sh
opencode mcp add micromanager -- uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl micromanager-pptx
```

Or merge [opencode.json](configs/opencode.json) into your project configuration. If your installed version expects named entries directly under `mcp`, use [the older format](configs/opencode-legacy.json) instead. [OpenCode reference](https://opencode.ai/docs/mcp-servers/)

### ZCode

1. Open **Settings → MCP Servers → New → JSON**. Select **This computer · User** for all projects.
2. Paste the entire [JSON below](configs/zcode.json) into **Full configuration** and click **Save**. If `micromanager` already exists, edit that entry instead of adding a duplicate.
3. Start a new task or send `/reload` in the existing one. Ask “Run micromanager_demo and explain the result.” Expect a repair vote and a recommendation to review.

```json
{
  "mcpServers": {
    "micromanager": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--link-mode",
        "copy",
        "--from",
        "https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager_pptx-0.1.1-py3-none-any.whl",
        "micromanager-pptx"
      ]
    }
  }
}
```

**Editing a file directly?** Only the native settings files use the nested `mcp.servers` format. Merge [zcode-file.json](configs/zcode-file.json) into `~/.zcode/cli/config.json` or your project's `.zcode/config.json`. Review and trust workspace entries before use. [ZCode reference](https://zcode.z.ai/en/docs/mcp-services)

If you downloaded the v0.1.1 settings ZIP, use its **mcp.json** for the paste box. The ZIP’s original `zcode.json` is for direct file editing.

### Other clients

Preserve unrelated servers when merging these examples. On Windows, `~` means your user folder.

| Client | Setup |
| --- | --- |
| Claude Desktop | Use [the MCPB bundle](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/micromanager-pptx.mcpb) on hosts supporting UV bundles, or merge [mcp.json](configs/mcp.json) under Developer → Edit Config. Restart the app. |
| Cursor and compatible clients | Merge [mcp.json](configs/mcp.json) into `.cursor/mcp.json` or the host's `mcpServers` file. |
| VS Code / Copilot | Use [vscode.json](configs/vscode.json) in `.vscode/mcp.json` for the `servers` format, or add the stdio command through [MCP Servers](https://code.visualstudio.com/docs/agent-customization/mcp-servers). |
| ChatGPT web | [Connect a private or hosted server](docs/chatgpt.md). Local config files do not register a web plugin. No shared hosted service is provided. |
| Other stdio clients | Command `uvx`, with the five separate arguments in [mcp.json](configs/mcp.json). Omit `--demo`. |

## Try your own slides

1. Create a folder called `MicroManager` under your home folder. Windows example: `C:\Users\Alex\MicroManager`. On Mac or Linux use `~/MicroManager`.
2. Copy a deck there, or put two revisions of **the same deck** there. Use the actual filenames in your prompt.
3. Ask “Use MicroManager to check Draft.pptx for hidden slides and slides without text.” Or “Compare Approved.pptx with Draft.pptx. Group changes by slide number and tell me what still needs visual review.”

The local tools need no Office installation, visual hardware or model download. They read slide XML, never run macros or follow external links, and return counts, slide numbers and change categories. To use another folder, set `MICROMANAGER_DIR` in the server’s environment to an absolute path. For example, add `"env": {"MICROMANAGER_DIR": "C:/Work/Review"}` next to `command` in the generic JSON. OpenCode uses `environment`. Use a dedicated folder containing only decks you intend to review.

## On-demand skills

Claude Code plugin users already have these. For other skill-aware hosts, download [skills.zip](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/skills.zip) and extract the four folders into your project's `.agents/skills/` for [Codex](https://learn.chatgpt.com/docs/build-skills) or [OpenCode](https://opencode.ai/docs/skills/). For [ZCode](https://zcode.z.ai/en/docs/skill), extract them into `.zcode/skills/` or use Settings → Skills → Import. Skills require the MCP connection. They have no background triggers or hooks.

| Skill | Example request | MCP tool |
| --- | --- | --- |
| [pptx-preflight](plugins/micromanager-pptx/skills/pptx-preflight/SKILL.md) | Check Draft.pptx before I present. | `inspect_pptx` |
| [pptx-compare](plugins/micromanager-pptx/skills/pptx-compare/SKILL.md) | Which slides changed between Approved.pptx and Draft.pptx? | `compare_pptx` |
| [pptx-triage](plugins/micromanager-pptx/skills/pptx-triage/SKILL.md) | Interpret this measured observation. Should I escalate? | `score_observation` |
| [micromanager-check](plugins/micromanager-pptx/skills/micromanager-check/SKILL.md) | Check my connection and model download. | `micromanager_demo` |

Use `/micromanager-pptx:pptx-compare` in Claude Code or `$pptx-compare` in Codex to request a skill explicitly. Clients with automatic selection can also match a natural-language request.

## What actually runs?

**File checks** use presentation slide IDs to compare revisions. They flag additions, removals, position, hidden status, text runs and counts of shapes, charts, pictures and tables. Regenerated IDs and formatting can create false differences. Same-count replacements, underlying chart data, notes, animation, geometry and visual overlap may go undetected. Slides without direct text may be intentional. These checks do not run the tree or certify correctness.

**Model scoring** takes [an observation](micromanager_pptx/example.json) supplied as the `observation` argument. The research pipeline measured an approved render and two draft renders at 960 × 540. It produced wide and detail signals on two Intel Neural Compute Sticks. This release includes the decision tree interface, not those upstream networks or a slide renderer. Never fabricate scores to fill missing inputs.

| Input | Meaning |
| --- | --- |
| `kind` | `text`, `picture`, `table` or `chart` |
| `has_source`, `moving` | Boolean approved-source and motion flags |
| `region`, `changed_pixels` | Normalized left, top, right, bottom and integer pixel count from 0 through 518400 |
| `ncs1`, `ncs2` | Each has a label, score in [0, 1] and advice. See [exact values](micromanager_pptx/router.py). |

A missing source defers the decision. Motion causes abstention. Otherwise a leaf votes keep or repair. Its support is a smoothed training frequency. The wrapper recommends review for low support, no changed pixels or uncertain signals. Verify even high-support votes using native evidence.

## What saved five review calls?

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/time-still.webp">
  <img src="https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/time.webp" width="100%" alt="Two clock hands show review time falling from 41.67 seconds to 20.89 seconds. The combined workflow saved 20.78 seconds, or 49.9%.">
</picture>

The teal hand stops at **20.89 seconds**. The gold hand runs to **41.67 seconds**. That saves **20.78 seconds** in the review step. Each workflow ran once, so this measures one comparison, not a guaranteed speedup.

| Review workflow | Calls | Total tokens | Review time | Slides passed |
| --- | ---: | ---: | ---: | ---: |
| Original | 9 | 177,946 | 41.67 s | 128/128 |
| Source rule alone | 4 | 87,820 | 21.13 s | 128/128 |
| Source rule + tree | 4 | 88,499 | 20.89 s | 128/128 |

Of the 89,447 tokens saved, **60,544 were cached inputs**, 28,665 were uncached inputs and 238 were output tokens. The change in cost depends on how each category is priced.

[Download the interactive savings report](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.1.1/MicroManager-savings.html) · [Raw results](https://huggingface.co/tablinum/MicroManager-PPTX/blob/main/Results.json)

**How the tree performed.** Across 1,670 sourced test cases, the tree got 1,344 right. At the 0.95 cutoff it got 879 of 880 selected cases right. In a separate live test of the full research pipeline, the source rule alone reduced calls from nine to four. Adding the tree left calls at four. The downloadable structural checks are separate from that experiment. [Full evaluation](https://huggingface.co/tablinum/MicroManager-PPTX)

## Troubleshooting and removal

- **Command missing or timeout** — Verify `uvx --version`, run the demo in a terminal first, then restart the client. Use the full path from `where.exe uvx` or `command -v uvx` for desktop clients with a limited PATH.
- **Deck missing** — Check the server's account, folder and exact basename. Nested paths, symlinks, encrypted files and .pptm files are unsupported. Limits include 64 MiB per file, 300 slides, 4 MiB per XML part read and 32 MiB total XML read.
- **Offline** — After installing dependencies, set `MICROMANAGER_MODEL` to an absolute path to the verified Router.json, or warm the cache and set `HF_HUB_OFFLINE=1`. Use `uvx --offline` with a primed uv cache, or the installed executable. A digest mismatch stops scoring. Replace the invalid cached file with the pinned release from the Hub.
- **Privacy** — The server does not send decks to the Hub. Hosts can forward tool arguments and results to their AI provider. Review [data flows](docs/chatgpt.md) before handling sensitive material.
- **Uninstall** — Remove the entry or use `codex mcp remove micromanager`, `claude mcp remove --scope user micromanager` or `claude plugin uninstall micromanager-pptx@tablinum-micromanager`. Remove only the skill folders you installed. Preview data is cached under `~/.cache/micromanager/`. The stable cache is under `~/.cache/micromanager-pptx/`. Keep your decks.

[Release and marketplace guide](docs/distribution.md) · [Report an issue](https://github.com/chadstthomas-svg/MicroManager/issues) without confidential deck data.

The [MIT license](LICENSE) covers the server, skills and documentation. The [model](https://huggingface.co/tablinum/MicroManager-PPTX) is MIT licensed separately. Artwork and logos are excluded from the MIT grant.
