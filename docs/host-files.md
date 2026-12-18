# Local intake for PowerPoint, Excel, Word and PDF

This experimental profile handles plain English requests about **one labeled integer count per file**. It compares against a register supplied by an authorized caller and can produce a corrected copy. Examples include checking ticket counts, matching a number in a board packet to an approved register and preserving a closed record.

Install the development checkout with `python -m pip install -e ".[assets]"`. This is a separate host integration. The published rc2 clients and the default tool catalog stay as they are. Use the [PowerPoint host](host-powerpoint.md) for chart and workbook reconciliation.

## What levels 29–32 do

| Level | Decision |
| --- | --- |
| 29 | Match one metric in the user's request. A correction requires a complete, recognized positive instruction, an authorized new name, one unambiguous fact and a supported target. |
| 30 | Score wording against small hand-authored examples using nearest-neighbor token overlap. Low agreement defers to the host. A host may send only unresolved wording to a model. |
| 31 | Reuse a confirmed fact inside the same plan, scope and metric. Always inspect the next file separately. Exclude single-file exceptions from reuse. |
| 32 | Run the same app-only operation on a mixed batch and verify the saved copies and local JSON receipt. |

## Set up a request

An example Python host can prepare the following plan after the user approves a register and selects a working directory. Supply an absolute local directory and a real file containing a single visible count such as **Open orders: 317**. Use a fresh destination.

```python
from pathlib import Path
from micromanager_pptx.file_intake import FilePlan, question, parse_reply
from micromanager_pptx.lifecycle import digest, snapshot

root = Path("approved").resolve(strict=True)
name = "Brief.docx"
plan = FilePlan(
    items=[{
        "source": name,
        "sha256": digest(snapshot(root, name)),
        "scope": "June retail",
        "output": "Checked.docx",
        "request": "Please update open orders.",
    }],
    facts=[{"scope": "June retail", "metric": "Open orders", "value": 321}],
)
server_env = {
    "MICROMANAGER_DIR": str(root),
    "MICROMANAGER_CREATE": "1",
    "MICROMANAGER_FILE_PLAN": plan.model_dump_json(),
}
```

Launch `micromanager --host-files` over stdio in a dedicated session using that environment. Register the server as `micromanager`. Call the app-visible `process_files` through a trusted host. The profile serves a read-only receipt at `ui://micromanager/files.html`. HTTP, mixed profiles and unapproved creation are rejected.

```python
from micromanager_pptx.client_dispatch import codex_files, zcode_files

prompt = question(plan)
selection = ""
if prompt:
    reply = ask_once_without_tools(prompt)  # supplied by the host
    if parse_reply(plan, reply):
        selection = reply.strip()

receipt = codex_files(rpc, thread_id, plan, root, selection)
# For a separate ZCode session with its own fresh directory, use
# receipt = zcode_files(rpc, session_id, workspace, owner_id, plan, root, selection)
```

The host provides a synchronous `rpc(method, params)` returning the client result or raising on error. See [host dispatch](host-powerpoint.md) for the client transport. The ZCode owner ID belongs to the calling app instance. A batch may contain one to eight files, up to 32 facts and 12 distinct metric names. Use separate batches for different disclosure permissions. The scope should identify the business unit, period and audience. To limit a fact to a single file, supply both `only_source` and `only_sha256`. Conflicting applicable facts always require review.

## What can leave the machine

External assistance is off by default. A trusted host can enable `share_requests=True` only after approving the unresolved request text **and the complete metric menu** for disclosure. These strings may contain private information. The helper does not attach files, file hashes, paths or register values. Use a dedicated client session with no extra context or other tools. The client and provider may have separate logging policies.

With the default adaptive route, the host skips the model entirely when the local parser resolves the batch. For a controlled comparison set `route="model"` and enable approved sharing. This sends all requests in one prompt. The model selects an action and metric number. Malformed, partial or extra lines invalidate the proposed selection. Exact write authority still comes from the local request, file grant and evidence. A read-only interpretation based on a paraphrase can select the wrong metric. Check the metric in the receipt.

## File boundaries

- PowerPoint and Word require a plain, single-run label and integer in a paragraph. PowerPoint scans slides. Word scans the main document. Headers, charts, tracked changes and embedded objects are outside this workflow.
- Excel requires a unique plain label in columns A through Y and a numeric literal immediately to its right. Formula targets, protected or hidden targets and ambiguous labels require review. It preserves other package parts. It does not recompute dependencies, update pivot caches or validate business logic.
- PDF support is limited to short, simple text PDFs with a single supported text operator. Editing requires supported standard fonts, unrotated pages and a verified render difference confined to the target digits. Forms, scans, images and many exported PDFs need a different workflow.
- Counts are nonnegative integers up to nine digits. Changes must preserve digit count. Use files up to 8 MiB. Package checks and a limited worker reduce accidental changes. Use trusted local inputs. The worker is not a security sandbox.
- Originals remain untouched. Copies are published individually. A failure midway may leave earlier copies in place. Inspect the directory before retrying. The same successful operation can return its verified receipt again during that server session. A new session needs unused destinations.

The receipt distinguishes a confirmed match, a reported mismatch, a corrected copy, preservation and a review hold. A review can mean missing evidence, unsupported wording or a verification failure. Native Office rendering in the [live study](host-files-study.md) is a separate test step. The runtime checks Office content and package integrity.

The local examples are a small development set. Their overlap scores are routing heuristics and have no probability calibration. Free-form requests for arbitrary authoring, design, edits across multiple metrics or financial interpretation remain outside the tested scope.
