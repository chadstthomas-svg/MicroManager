# MicroManager for Office v0.2.0rc2

[GitHub prerelease](https://github.com/chadstthomas-svg/MicroManager/releases/tag/v0.2.0rc2) · [Client settings ZIP](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/configs.zip) · [Python wheel](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager_pptx-0.2.0rc2-py3-none-any.whl) · [MCP bundle](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager-pptx.mcpb) · [Skills](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/skills.zip) · [SHA-256 checksums](https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/SHA256SUMS)

## Start with read-only review

Use uv with Python 3.11 or later. Try a synthetic PowerPoint observation from a terminal before connecting a client.

~~~sh
uvx --link-mode copy --from https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager_pptx-0.2.0rc2-py3-none-any.whl micromanager --demo
~~~

The first run installs dependencies and downloads the pinned PowerPoint tree from Hugging Face. Expect `vote` to be `repair`, `next_step` to be `review` and `edit_authorized` to be false. Try [three synthetic orders](cookbook.md#first-run) to test the Office policy pack.

Use [preview.json](../configs/preview.json) for ZCode and other `mcpServers` clients or [preview.toml](../configs/preview.toml) for Codex. Both run the base wheel. Alternatively, open the MCP bundle in a compatible client with uv installed. Set `MICROMANAGER_DIR` to an existing folder containing only approved files. Reconnect and look for 14 tools, including `pptx_workspace`. Keep one MicroManager entry enabled per client.

Use the attached `configs.zip` or the links above. The automatic source archives at this tag still contain rc1 client URLs. The other client examples and marketplace plugin stay on the [stable PowerPoint release](../README.md#installation).

## Documents and photo previews

Install the extras in a new folder for templates, document creation, picture repair or CPU photo review. The following PowerShell example uses x64 Python on Windows and checks the wheel against the release SHA-256. The location of this folder determines the executable path in the client settings below.

~~~powershell
uv venv --python cpython-3.12-windows-x86_64-none .venv
uv pip install --link-mode copy --python .\.venv\Scripts\python.exe "micromanager-pptx[assets,onnx,observer] @ https://github.com/chadstthomas-svg/MicroManager/releases/download/v0.2.0rc2/micromanager_pptx-0.2.0rc2-py3-none-any.whl#sha256=4c677ad6509a866cc3ab3925018f7fd1f09087839c12904c0b90e918ec52a82e"
uv pip check --python .\.venv\Scripts\python.exe
& .\.venv\Scripts\micromanager.exe --doctor
~~~

Look for `CPUExecutionProvider`. The `assets` extra installs document readers and writers, `onnx` enables local restoration and `observer` supplies OpenCV and NumPy. On Windows on Arm, use x64 Python for this combination if native packages are unavailable. On macOS or Linux use `uv venv --python 3.12 .venv` and replace the Windows paths with `.venv/bin/python` and `.venv/bin/micromanager`. For native Windows slide rendering add `slides` to the list of extras. For local Windows OCR add `ocr`.

### Install from source instead

For a checkout with locked dependencies, use a fresh directory. The wheel installation above is sufficient for the client examples.

~~~powershell
git clone --branch v0.2.0rc2 --depth 1 https://github.com/chadstthomas-svg/MicroManager.git MicroManager-rc2
Set-Location MicroManager-rc2
uv sync --link-mode copy --frozen --extra assets --extra onnx --extra observer
~~~

## Connect a local client

To enable creation, point the client to the installed executable. Use a dedicated folder for new files. Test the following from the installation directory after creating the review folder.

~~~powershell
$env:MICROMANAGER_DIR = 'C:\Review'
$env:MICROMANAGER_CREATE = '1'
$env:HF_HUB_OFFLINE = '1'
& .\.venv\Scripts\micromanager.exe
~~~

A stdio server waits for a client. Stop the terminal test with Ctrl+C before connecting. For ZCode, paste the following into its MCP JSON settings after changing both paths. For read-only use, remove the creation setting.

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

Enable native rendering only on trusted presentations. Optional Office scoring needs the [downloaded packs](cookbook.md#use-an-extracted-pack-offline) in offline mode. The rc2 wheel and MCP bundle include small local image predictors and an ONNX restoration graph. Machine-specific accelerator workers and private research fixtures are separate.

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
