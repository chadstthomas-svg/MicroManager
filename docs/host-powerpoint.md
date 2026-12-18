# Host delivery for PowerPoint

Levels 25–28 extend the [adaptive source workflow](adaptive-harness.md). They apply when a trusted host already has permission to refresh specific PowerPoint files using named exports. The application can show the exact saved receipt and ask the model only for a scheduling recommendation. Disputed content stays on hold.

| Level | Decision | Action |
| --- | --- | --- |
| 25 | Is this an approved, fully specified job? | Use a direct MCP call through the connected client. Stop if the job lacks authorization or its evidence changed. |
| 26 | Can the host confirm the result? | Check the receipt name, hash and summary, each evidence pin and each saved file hash. Display the full local receipt. |
| 27 | How many decks fit together? | Preserve order and keep each deck with its sources. Limit the group by layout complexity, number of files and available question space. |
| 28 | Do two review priorities compete? | Queue only cases with both inconsistent arithmetic and flagged claims plus an approved scheduling note. Accept only bounded suggestions. Leave every unresolved issue visible. |

## Configure a dedicated session

Use the development checkout and assets extra. Approve the exports and inspect each deck as described in the [source cookbook](source-powerpoint.md). Use the [adaptive batch configuration](adaptive-harness.md), including a new, explicitly approved `.txt` receipt. Set the executable to `micromanager` and the argument to `--host-pptx`. Use a short-lived stdio instance per group with an absolute `MICROMANAGER_DIR` and `MICROMANAGER_CREATE=1`. Keep the manifest on the trusted host. Do not give the model a writable copy of it or access to shell tools.

The host entry point registers one application-visible `reconcile_powerpoint` tool and a read-only receipt view at `ui://micromanager/receipt.html`. A direct client call performs the requested work. Reading the view cannot start a repair. A host that cannot call the tool directly can still use the existing `--adaptive-pptx` workflow. This feature does not switch installed client settings.

## Plan the work

The host prepares `approved_items`, a list of the same item dictionaries used in the adaptive batch. Set the approved input directory in the planning process. Use one directory and authorization scope throughout a plan.

```python
from micromanager_pptx.adaptive import Approved, Batch
from micromanager_pptx.delivery import plan_batches

items = [Approved.model_validate(row) for row in approved_items]
sizes, weights = plan_batches(items, budget=80, max_decks=4, context_chars=4096)
offset = 0
groups = []
for i, size in enumerate(sizes):
    groups.append(Batch(items=items[offset:offset + size], receipt=approved_receipts[i]))
    offset += size
```

The host must supply a distinct, approved receipt name for each group. Each slide and each table counts once. A chart counts twice because the chart and its workbook are checked separately. The default budget of 80 is a heuristic. The planner reserves 640 characters per candidate and checks actual question length later. It never truncates a deck or its evidence. If the budget is too small, review locally or raise the planning allowance before execution. An individual deck must also meet the existing source workflow limits.

## Deliver directly

For each group set `MICROMANAGER_SOURCE_BATCH` to `batch.model_dump_json(exclude_none=True)` in its own local server environment. Use an already connected client session with this server registered as `micromanager`. The synchronous `rpc(method, params)` callback sends one app-server request, handles session events and deadlines, and returns the decoded result object. The host owns the session and approval prompts.

```python
from micromanager_pptx.client_dispatch import codex_delivery, zcode_delivery

# Choose the call for the connected client.
delivery, receipt_text = codex_delivery(rpc, thread_id, batch, root)
# Or use the ZCode application's workspace and instance owner.
# delivery, receipt_text = zcode_delivery(rpc, session_id, workspace, owner_id, batch, root)
```

Use the trusted working directory as a `Path` for `root`. Render `receipt_text` locally. The Codex adapter calls `mcpServer/tool/call`. The ZCode adapter opens an app instance, calls `mcp/uiCallTool` and closes that instance. Host integration depends on the client supporting these app-server interfaces. A no-model operation still consumes local compute. It does not need a model to paraphrase a verified file result.

## Combine review questions

Ordinary holds stay in the receipt even when no model is consulted. The host opts in by providing a schedule for particular positions. Use only text explicitly approved for the configured provider. Never pass source documents, automatic extracts or a full receipt as the note.

```python
from micromanager_pptx.delivery import review_packets

# Each entry has one verified delivery and approved notes keyed by deck position.
for packet in review_packets(verified_batches, limit=4096):
    reply = ask_without_tools(packet.text)
    suggestions = packet.resolve(reply)
    if suggestions is None:
        show_for_manual_review(packet.positions)
    else:
        show_advice(suggestions)
```

The example callbacks belong to the host. Only `packet.text` is needed by the model. Keep the mapping and receipts local. Each answer maps a one-based batch and deck position to a proposed first team. DATA reviews figures. COMMS reviews public statements. Neither can approve a repair. Missing, duplicate, unknown and extra responses fail validation. A syntactically valid recommendation can still be wrong. Keep it advisory.

Keep the order of verified batches fixed. Recheck the original inputs, receipt and saved outputs before resuming a delayed queue. Never combine different users' or clients' documents without authorization. A failed batch can leave earlier copies intact. Inspect the directory after an interruption. Do not invent a replacement filename or silently repeat a failed write.

See [the paired client measurements](host-powerpoint-study.md) for the limits of the evidence.

