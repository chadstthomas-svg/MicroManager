# Record a local MicroManager run

[Watch the recordings](https://chadstthomas-svg.github.io/MicroManager/watch.html) · [Original timing traces and repair digests](../../docs/recordings)

These silent videos capture a local browser display driven by real calls to the published rc2 MCP. The display is a benchmark console, separate from the ZCode and Codex interfaces. Inputs are synthetic. There are no user documents, customer data or recordings of a desktop.

## Reproduce a comparison

Install the [rc2 wheel with document extras](../../docs/source-preview.md#documents-and-photo-previews) in its own environment. The script takes the absolute path of the installed micromanager executable. In a second Python environment, install the recording tools. From the repository root on Windows with Edge installed, run the following in PowerShell. Change the server path and choose a new output folder.

~~~powershell
uv venv --python cpython-3.12-windows-x86_64-none .capture
uv pip install --python .capture/Scripts/python.exe mcp==1.30.0 playwright imageio-ffmpeg reportlab pypdf pypdfium2 pillow
& .capture/Scripts/python.exe -m playwright install ffmpeg
$server = "C:\Tools\MicroManager\.venv\Scripts\micromanager.exe"
& .capture/Scripts/python.exe benchmarks/recordings/record.py --server $server --output .capture/results
& .capture/Scripts/python.exe benchmarks/recordings/repair.py --server $server --output .capture/results
~~~

The recorder uses Edge by default. Select a different installed Chromium channel with the channel option. The first run of each model needs a pinned Hub download or a [verified local pack](../../docs/cookbook.md#use-an-extracted-pack-offline). The PDF test uses an isolated temporary folder and an original chart. Only the temporary repair server has creation enabled.

## Read the results

- Each timing clip shows one side-by-side run on a Windows on Arm machine using x64 Python 3.12. Two warm stdio servers run the JSON CPU path. The client starts both methods together and measures receipt of each response on the same clock. The two workloads share a machine and can contend for resources. Capture and display overhead can affect these times.
- The individual method uses 96 calls. Batching sends one request for all 96 inputs. Both sides use MicroManager. The speed ratio divides the individual elapsed time by the batch elapsed time. The slow replay uses recorded completion timestamps. It stretches the longer path to 7.8 seconds.
- Office, Excel, Word and Outlook use [the policy-card fixtures](../policy_cards.py). Both paths must agree on every result and match the expected actions and affected apps. PowerPoint uses synthetic variations of the sample observation, checks agreement including guard decisions and verifies that no edit is authorized. Agreement alone cannot establish visual accuracy.
- The PDF example removes one image object from a synthetic report. The MCP audits the damaged file, reads an approved reference and saves a separate copy. The verifier reopens the copy by itself and compares the rendered PNG with the original at twice the page dimensions. Pauses make the steps readable. No repair speed is claimed.
- The measurements describe the local MCP calls only. They do not establish model-token savings, a comparison with an unaided AI assistant or end-to-end Office speed. Existing model-card medians cover a separate repeated experiment.
