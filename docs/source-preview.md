# MicroManager source preview

The source checkout adds local document workflows and experimental photo review. The published 0.1.1 wheel has four PowerPoint tools. The published 0.2.0rc1 wheel has eight Office tools. The v0.2.0rc2 source tag includes the document and photo tools below. Check the tool list after reconnecting.

## Connect a local client

For a fresh installation, clone the tagged source in a new directory.

~~~powershell
git clone --branch v0.2.0rc2 --depth 1 https://github.com/chadstthomas-svg/MicroManager.git MicroManager-rc2
Set-Location MicroManager-rc2
~~~

From the repository root, install the dependencies and test a private directory. The portable photo path runs on CPU.

~~~powershell
uv sync --frozen --extra assets --extra onnx --extra observer
$env:MICROMANAGER_DIR = 'C:\Review'
$env:MICROMANAGER_CREATE = '1'
$env:HF_HUB_OFFLINE = '1'
& .\.venv\Scripts\micromanager.exe
~~~

Create the review directory first. A stdio server waits for a client. For ZCode, paste the following into its MCP JSON settings after changing both paths. Use an absolute executable path and a directory containing only approved files. On macOS or Linux use the executable in .venv/bin. Remove the creation setting for read-only use.

~~~json
{
  "mcpServers": {
    "micromanager": {
      "command": "C:\\Tools\\MicroManager\\.venv\\Scripts\\micromanager.exe",
      "args": [],
      "env": {
        "MICROMANAGER_DIR": "C:\\Review",
        "MICROMANAGER_CREATE": "1",
        "HF_HUB_OFFLINE": "1"
      }
    }
  }
}
~~~

For Codex, configure the same executable and environment.

~~~toml
[mcp_servers.micromanager]
command = 'C:\Tools\MicroManager\.venv\Scripts\micromanager.exe'

[mcp_servers.micromanager.env]
MICROMANAGER_DIR = 'C:\Review'
MICROMANAGER_CREATE = '1'
HF_HUB_OFFLINE = '1'
~~~

On Windows, include --extra ocr in the same sync command for local text detection and --extra slides for native slide rendering. Enable rendering only on trusted presentations. Optional Office scoring needs the [downloaded packs](cookbook.md#use-an-extracted-pack-offline) in offline mode. The source checkout includes small local image predictors and an ONNX restoration graph. It does not include the machine-specific accelerator workers or private benchmark fixtures.

## Check access before asking for edits

| Access | Tools added |
| --- | --- |
| Standard stdio, 14 tools | micromanager_demo, score_observation, score_batch, runtime_info, review_policy, inspect_office, inspect_pptx, compare_pptx, pptx_workspace, review_pptx, review_asset, plan_asset, audit_pictures, recommend_pictures |
| Creation enabled, six more | create_pptx, create_template, create_asset, improve_asset, repair_pictures, preview_photo |
| Creation plus approved image access, three more | web_image_options, source_web_image, import_web_image |
| Exact file, query and digest set, one more | approved_evidence |
| Loopback HTTP | Only micromanager_demo and score_observation |

Optional dependencies still apply when a tool is listed. [Document evidence](lifecycle.md) explains the exact-file grant. [The asset guide](asset-templates.md) explains per-host Windows prompts, pins, local libraries and new-file-only outputs. The example above leaves web image access disabled. A connected AI client can receive tool arguments, metadata and requested evidence. Review its data policy before using sensitive content.

## Choose a workflow

1. For PowerPoint, start with [review_pptx](powerpoint-workflow.md). Use pptx_workspace for scope and inspect_pptx for inventory. Never infer model signals from a filename.
2. For new assets, use [plan_asset](asset-templates.md#preview-the-layouts). Resolve missing inputs, pin chosen images and create only a new file. Save a reusable template only on request.
3. For sharing, [audit and repair](asset-templates.md#repair-pictures-on-a-new-copy) a copy. Reopen the output with network access disabled. Check appearance and the expected number of pictures.
4. For phone displays, [recommend_pictures](asset-templates.md#check-pictures-at-phone-widths) uses fitted page width and zoom. Prefer a permitted frame resize or a better approved source. Request a [photo preview](asset-templates.md#preview-a-photograph) only for confirmed photos.
5. For experimental local defect detection, see the [quality study](photo-study.html) and [reference-free review](asset-templates.md#experimental-reference-free-review). For fine texture and JPEG blocks, [opt in to selective review](asset-templates.md#selective-review-for-isolated-damage). For [JPEG verification without an original](asset-templates.md#reference-free-jpeg-checks), use precision mode. [Recover a pending preview](asset-templates.md#recover-a-preview-after-a-timeout) with the original arguments and prefix. Inspect any preview before embedding it.

## Troubleshooting

- Missing preview_photo usually means an older wheel, HTTP mode or creation disabled. Verify the process launched by the client and restart the connection.
- A source argument is a plain filename. Never paste a file object into that field. If a digest fails, audit the current file and obtain approval for its new version.
- A flag, missing input or zero writes is a valid result. Inspect the reason before requesting another action. Do not create another copy to bypass an access failure.
- The default automatic runtime uses CPU without a calibrated local driver. An explicit device request must run there or fail. Use the returned runtime field to verify the selection.
