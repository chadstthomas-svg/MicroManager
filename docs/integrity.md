# Verified workbook copies · Levels 45–48

This local development profile adds a signed repair plan to the [governed audit](governed-audit.md). A trusted host checks claims across documents and can issue a separate verified workbook. It leaves every input unchanged. See the [paired study](integrity-study.md) and [enterprise roadmap](enterprise-roadmap.md).

## Run the offline example

Use a dedicated Python environment and a trusted Node runtime. The study used Node 24.24.0 with an existing installation of @oai/artifact-tool 2.8.263. The Python wheel contains the JS worker. The host supplies Node and the JS dependency separately. If that runtime is unavailable, keep creation disabled and use read-only audits.

From a development checkout, set MICROMANAGER_NODE to an absolute path to node.exe and MICROMANAGER_RUNTIME to a private, writable directory containing node_modules/@oai/artifact-tool. Run the following commands.

```sh
python -m pip install -e ".[assets,governance]"
python -m benchmarks.integrity_demo
python -m unittest discover -s tests -p test_integrity.py
```

The example uses temporary evidence and a draft, a temporary signing key and no model. It changes a subtraction to a sum, checks the expected result of 100, repeats the commit, tests a wrong withdrawal hash and withdraws the unchanged version. Temporary files are removed when the example exits. Keep real signing keys outside the client and MCP processes.

## Decide whether to change a workbook

| Level | Host decision | Stop condition |
| --- | --- | --- |
| 45 · Formula checks | Compare signed references, signs, repetitions, stored results and expanded dependencies. Accept reordered addition with the same references. | Reject unsupported expressions or an invalid, cyclic or unbound repair plan. |
| 46 · Reconciliation | Check every bound literal against evidence. Check labels, period and unit. Require the listed cross-checks to resolve before publication. | Hold on missing, incompatible or disputed evidence. A claim exception cannot approve a replacement input. |
| 47 · Verified publication | Recalculate in private storage. Reopen the export, test +1 on each input in memory, inspect formulas and stored results, and compare non-target cells and tracked formatting. | Reject a changed authorization, input digest, preview, target result, label, non-target value, style table or tracked dimensions. |
| 48 · Withdrawal | Move an intact, host-owned active directory to the withdrawn location using the preview and published digest. | Refuse a missing right, edited copy, mismatched manifest, unexpected file or ambiguous state. Preserve disputed files for a reviewer. |

A signed reference such as `Check Review!C10.` can resolve locally when the configured sheet, period, units and target label match. It cannot override a prior hold. For overlapping labels such as “Sales excluding AWS” and “AWS”, authorize the including and excluding measures explicitly. The two-label rule requires an exact qualified phrase or a supported request prefix. Negative commands still go to review.

## Connect a trusted client

Use a dedicated local stdio process with `micromanager --integrity`. This mode exposes only the app-visible `check_workbook` operation. Keep the normal read-only profile in a separate process. The launcher controls the environment and paths. The model may select from approved vocabulary, and has no authority to set formulas, choose output paths or issue permits.

| Host setting | Value |
| --- | --- |
| MICROMANAGER_DIR | Private absolute input directory containing the evidence and draft |
| MICROMANAGER_TICKET, MICROMANAGER_STATUS | Absolute paths to the signed grant and live signed status from the governance profile |
| MICROMANAGER_CALLER, MICROMANAGER_AUTHORITY | Authenticated caller JSON and pinned administrator Ed25519 public key in hex |
| MICROMANAGER_CREATE | Set to 1 for this profile. Each operation also needs the appropriate signed right. |
| MICROMANAGER_PERMIT | Absolute path to a signed Permit JSON, at most 64 KiB |
| MICROMANAGER_OUTPUT | Separate, existing host-owned directory outside the input tree, dedicated to the job |
| MICROMANAGER_NODE, MICROMANAGER_RUNTIME | Absolute paths to the approved executable and the private runtime described above |

Use the Recipe and Permit types from micromanager_pptx.reconcile. The issuer binds the SHA-256 of the ticket signature text, output workspace fingerprint, job, book name and digest, sheet, period, unit, labeled input mappings, labeled target formulas, required checks and separate create_copy and withdraw rights. Both rights default to false. The example shows the complete signing sequence. A host must authenticate the caller, supply a trusted clock and status service, isolate directories and protect the worker and module path.

1. Obtain the authorized public prompt with `gate.question()`. If empty, skip the model. Bind the reply with `gate.bind(reply)`. Keep the same selection for the whole transaction.
2. Call `codex_integrity` or `zcode_integrity` in micromanager_pptx.client_dispatch with action `preview`. Inspect both the claim audit and workbook assessment. The nested audit records zero evidence writes. The outer status describes publication. Hold and clean require no commit.
3. For a permitted repair, pass the preview digest and action `commit`. The host rechecks the receipt and files. Store the preview and returned copy hash in the host's protected job history. The signed governance event covers the evidence audit. Production use needs a durable change journal as well.
4. To reverse publication, pass action `rollback`, that preview and the copy hash as `expected`. Confirm `withdrawn`. The input remains the original version. This operation cannot recall previously distributed files.

The job moves from a private staging area to `<job>-ready`, then `<job>-active`, then optionally `<job>-withdrawn`. Each contains copy.xlsx and manifest.json. A repeat commit verifies the existing active copy. A ready copy can resume after verification. A withdrawn job cannot be republished under the same identifier. On a blocked response or lost connection, inspect the directories, authorization and digests before retrying. A blocked response alone does not establish the state of the file system. Windows rename errors 5, 32 and 33 allow three bounded retries with repeat permission, state and byte checks. Other errors stop the operation.

## Supported envelope

The target is a simple one-sheet XLSX with one visible worksheet, a restricted package structure, automatic calculation, integral values, no auxiliary document parts and no formulas outside the signed targets. The package limit is 2 MiB compressed and 4 MiB expanded. Use columns A–Z and rows 1–9999, with labels directly left of the inputs and targets. Support covers up to 64 inputs, 16 targets and 8 required checks, + and − on cell references and a single-column SUM over up to 64 rows. Targets use integer additive business rules with divisor 1. OCR inputs, macros, external links, structured references, pivots and multi-sheet targets are outside this profile.

Use approved [read-only evidence extractors](audit-files.md) for original documents. The preservation checks cover labels, tracked cell styles, column widths, row heights, other formulas and numbers. Native Excel rebuilds were a separate study step. This profile does not promise pixel-level fidelity, full OOXML preservation, an operating system sandbox or atomic behavior across sync providers. Protect the output tree against other writers. Test application crashes, interrupted sync, stale status, quota exhaustion, cancellation and concurrent access before an enterprise rollout.

