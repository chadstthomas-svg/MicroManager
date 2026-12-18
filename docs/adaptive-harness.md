# Adaptive PowerPoint harness

For applications that can trigger the approved operation directly, see [host delivery and grouped advice](host-powerpoint.md).

Use this development profile for a bounded set of approved PowerPoint refreshes from CSV or XLSX. It uses the [source checks](source-powerpoint.md) and [business rules](source-rules-study.md). Both the original source profile and compact brief workflow remain available.

| Level | Decision | Behavior |
| --- | --- | --- |
| 21 | Is every input and action approved? | Bind the local job, source policy and optional rules before launch. Offer one no-argument capability to the client. |
| 22 | Can these decks share a turn? | Check the evidence and destinations for one to four jobs. Process each separately under its own policy, without changing the process environment between jobs. |
| 23 | Is this a repeat of a completed request? | Serialize calls. Recheck permissions, source bytes, output hashes and receipt before returning the previous result. Refuse changed files and interrupted requests. |
| 24 | What still needs attention? | Show the exact saved status, repaired slides, held cells, disputed claims and rule outcomes. Preserve detailed evidence in a local receipt when authorized. Direct unresolved cases to source review, evidence review or local inspection. |

## Configure the local host

Install the checkout with the assets extra. Create a private job configuration on the trusted host. For each deck, first use the read-only inspection in the [source workflow](source-powerpoint.md) with the intended roles, rules and protected titles. Confirm that inspection covers the correct versions. Use its `evidence_sha256` for that job. A content hash identifies evidence. The user or trusted host must still authorize the operation and any partial copy.

Set `MICROMANAGER_DIR` to the absolute dedicated working folder, `MICROMANAGER_CREATE=1` and `MICROMANAGER_SOURCE_BATCH` to the JSON below with your own values. Start a fresh `micromanager --adaptive-pptx` stdio process. The host should pass the settings directly to that process. Keep them outside the editable document directory and out of model arguments.

```json
{
  "items": [
    {
      "job": {
        "input_pptx": "Regional.pptx",
        "output_pptx": "Regional-checked.pptx",
        "period": "Q3",
        "unit": "visits",
        "approved": ["Operations.csv", "Finance.xlsx"],
        "supporting": ["Forecast.csv"],
        "locked": ["Signed close"],
        "partial_copy": false
      },
      "policy": {
        "evidence_sha256": "<replace with the inspected 64-character lowercase SHA-256>"
      }
    }
  ],
  "receipt": "Regional-review.txt"
}
```

Repeat the item for another deck in the same folder. Use unique deck names throughout. Put optional `rules` alongside `job` and `policy`. Include any one-time human decisions inside that item's policy. Do not set the single-job environment variables in the batch process. A batch is limited to 65,536 characters and also subject to the host's environment size limit.

Omit the output name for inspection. Omit the receipt name to return full details inline. A named receipt is a separate approved write even in a deck inspection. Only use a new bare `.txt` name. The client can receive filenames, summaries and review details. A host with privacy constraints should present the text locally. Never send private file contents or configuration to the model to construct its own approvals.

## Use the result

1. In the client session, allow only `reconcile_powerpoint` and disable unrelated integrations for the task. The server limits its own tools. It cannot disable other providers or shell access in a client.
2. Call `reconcile_powerpoint` with `{}` once for the approved group. Return its plain text unchanged. A host can invoke `micromanager_pptx.adaptive.adaptive_tool()` once to construct a bound callable, then call that object directly for a fully local workflow.
3. Display the tool response or the first paragraph of the saved receipt in the host UI. The header is identical. A model can omit a filename or confuse a claim review with a repair. Treat assistant prose as secondary. The rest of the receipt contains evidence and output hashes, repair locations by layer, protected and hidden slides, held positions with reasons, and statement and arithmetic checks.
4. A complete receipt can cover a partial deck. Resolve flagged evidence with the document owner. A hidden slide can still contain approved changes. A rule number identifies the equation. The target uses slide number and cell address. The local worker verifies supported package contents. Reopen in PowerPoint for a visual check before distribution.

On a lost response, a repeated call in the same live server returns the verified result without another repair. Changing the job, files or authorization requires a new inspection. This cache is process-local. After a restart or an interrupted batch inspect the destination first. Individual outputs publish without overwriting a file. An error on a later deck or receipt can leave earlier outputs in place. A missing receipt does not establish whether a deck was written.

See the [live client results](adaptive-harness-study.md) for the comparison, limitations and examples of client errors.

