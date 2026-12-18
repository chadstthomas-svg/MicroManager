# Multi-sheet audits and local recovery · Levels 49–52

The development profile reads selected measures from one approved XLSX. It never launches Excel, refreshes data, executes workbook code or writes the workbook. The [prior copy profile](integrity.md) remains separate. Read the [live study](workbook-study.md) and [enterprise roadmap](enterprise-roadmap.md) before choosing a rollout scope.

For the newer development profile, see [automatic plans and filter checks](workbook-discovery.md). The coverage below describes the 49–52 baseline.

## Set up an isolated host

Use a development checkout with Python 3.11 or later and uv. Prepare a private environment with the project dependencies and assets and governance extras. Test with the same interpreter that will launch the MCP. These commands build a development wheel and run the focused checks.

```sh
python -m pip install -e ".[assets,governance]"
python -m unittest discover -s tests -p test_workbook_gate.py
uv build --wheel --out-dir dist
```

For offline staging, supply the built wheel, its independently trusted SHA-256 and a private, existing absolute installation directory. The dependency environment must already exist. Replace the arguments in angle brackets with local values.

```sh
python -I -B benchmarks/deploy_workbook.py stage <directory> <wheel> <sha256>
python -I -B benchmarks/deploy_workbook.py activate <directory> <wheel> <sha256>
python -I -B benchmarks/deploy_workbook.py verify <directory> <wheel> <sha256>
python -I -B benchmarks/deploy_workbook.py rollback <directory> <previous-wheel> <previous-sha256>
```

The helper stages only the MicroManager module tree with uv offline and checks its bytes against the pinned wheel. Activation tests imports in a separate isolated interpreter, verifies the files again and replaces current.json. Rollback accepts only the previous verified pin. Use one administrative writer per installation. Keep pins and the launcher outside the installation under host control. A SHA-256 from the same untrusted download does not authenticate a publisher.

The existing global console command keeps its current installation. For a side-by-side client, the trusted launcher calls `active(directory, wheel, pin)` from the deployment helper immediately before startup. Insert its returned path at the start of the isolated interpreter's search path before importing micromanager_pptx. Call the package's `main()` with `--workbook-audit`. Use a fresh process after changing versions. Existing sessions continue with the version they loaded.

## Approve a workbook

1. Configure the [governed read-only profile](governed-audit.md) with the pinned authority, authenticated caller, status file, ticket and input directory. Require local stdio and disable creation. Bind a single XLSX in an adaptive Audit. Each field must have a unique signed sheet and cell. Set up one business rule per direct measure. Claim units, period and labels remain part of the approved plan.
2. Issue a separate WorkbookScope from micromanager_pptx.workbook_gate. Bind authorization to the digest of the ticket signature text and journal to the workspace fingerprint of a private job directory outside the evidence tree. Set source to the data sheet, area to the full approved rectangle with headers on row 1, and table to the structured table name when applicable. The host is responsible for confirming that the declared source covers the intended business population.
3. For every field, supply a Probe with the same sheet and cell as its locator. For a PivotTable, bind the exact PivotTable name, source column, source header and operation. Bind derived targets to their upstream keys. For any ambiguous claim eligible for model assistance, set its origin to pivot or formula in the signed origins map. Leave the origin absent to keep an unresolved claim local for review.
4. Sign the scope through the administrative authority with the governance signing function. Store the WorkbookPermit at the absolute path in MICROMANAGER_WORKBOOK. Set MICROMANAGER_JOBS to the dedicated journal path. Signers stay outside model and client processes.

For example, these two probes bind a saved pivot total and a dashboard formula reading that total. The signed audit fields must use the same locations.

```json
{
  "source": "Orders",
  "area": "A1:D701",
  "table": "OrdersData",
  "origins": {"first": "pivot"},
  "fields": {
    "amount": {"sheet": "Summary", "cell": "B9", "op": "sum", "pivot": "ByRegion", "column": "D", "field": "Sales"},
    "display": {"sheet": "Dashboard", "cell": "B2", "op": "get", "inputs": ["amount"]}
  }
}
```

Use WorkbookGate with the same ticket and permit in the trusted caller. Request `gate.question()` immediately before any approved model use. Bind the response through `gate.bind(reply)` and call the existing codex_governed or zcode_governed client adapter. The app-only audit_files operation returns a workbook-v1 receipt or a generic refusal. The host independently recomputes selected evidence when checking the first receipt. Do not grant a model filesystem tools or access to source material solely to use this path.

## Supported checks

| Level | Coverage | Deliberate limits |
| --- | --- | --- |
| 49 | Direct links across sheets, full-column ranges within the approved area, static workbook names, SUM, COUNTA, ROWS, COUNTBLANK, ratios and IFERROR division with a nonzero denominator. | Exact recognized expressions only. Cycles, dynamic names and unverified dependencies cannot establish a result. |
| 50 | Selected worksheet-backed PivotTable grand totals using sum, count or average. Match data field, location, saved cache and source rows. Support direct GETPIVOTDATA, a ratio of two such calls and one structured SUM minus SUMIFS expression with a signed text criterion. | No grouped GETPIVOTDATA, arbitrary SUMIFS, hidden evidence, filtered totals or external models. A held result has no approved value. |
| 51 | One private directory per job with exclusive lock, atomic checkpoint replacement and an owner commitment binding the permit and selection. | Checkpoints hold only digests and state. Restart recomputes from the beginning. It cannot resume midway through an XML stream. |
| 52 | Local offline staging, package drift checks, clean imports and activation or rollback by hash. | No automatic trust bootstrap, full dependency lock, signed installer, OS-level isolation or fleet deployment. |

The worker accepts up to 24 probes, 50,000 data rows in the declared area and 256 source columns. It limits file size to 16 MiB compressed, 96 MiB expanded, 2,048 ZIP members and 40 seconds per worker. Standard shared strings, visible sheets and a narrow package structure are expected. Only the declared columns and target cells are checked. Saved results cannot establish whether an upstream system is current. Keep source access and process limits under administrative control.

## Recover a stopped audit

Inspect the job state locally. With a started checkpoint, validate the original ticket, status, permit, selection and evidence digest. Restart the client with those same inputs and call audit_files again. Do not resend the model request when the selection is already bound. A checked checkpoint requires the recomputed receipt digest to match. Preserve an unexpected or corrupt checkpoint for investigation. After a permission change, different selection or edited workbook, issue a new authorized job in a different directory. A denial is never a completed review.

The helper handles cooperative writers on the local filesystem. Production needs a durable service for audit records, restart diagnostics, cancellation and disk pressure, protected launchers, signed builds, managed dependencies and independent review of authorization and isolation.

