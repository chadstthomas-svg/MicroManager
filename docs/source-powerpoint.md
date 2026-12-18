# Refresh PowerPoint figures from approved exports

Use this development profile for a narrowly scoped update to an existing deck. A person identifies the files, reporting period, unit and protected slide titles. MicroManager derives the slide structure locally. No author needs to transcribe the deck into a JSON brief.

| Level | Question | Decision |
| --- | --- | --- |
| 13 | Can the deck be read unambiguously? | Derive ordered slide titles, bodies, visibility, tables, chart axes and embedded images. The existing design and wording are preservation targets. |
| 14 | Do the exports describe the same cell? | Join by period, unit, title, category and series. Check each table, chart cache and embedded worksheet independently. |
| 15 | Is the evidence sufficient? | A single approved value or unanimous approved values can authorize an edit. A conflict, missing record or supporting-only record goes to review. |
| 16 | Does a human decision apply here? | Keep protected reports unchanged. Apply a decision only to its specified cell and file in the pinned request. Never infer an exception for another cell. |

## Connect a client

Install the development checkout with its assets extra as described in the [compact workflow](compact-powerpoint.md). Use that environment's `micromanager` executable with `--source-pptx`, `MICROMANAGER_CREATE=1` and an absolute `MICROMANAGER_DIR` containing only the intended local inputs. This stdio profile exposes only `reconcile_powerpoint`. Other profiles are unchanged. Existing installations need a development build to use this flag.

Use a short-lived host process for one approved job. Expose only this tool to the model and keep host settings out of the writable document folder. A client with shell access can bypass an MCP policy. Documents stay in the local worker. The client may send tool results, prompts and filenames to its configured model provider.

## Prepare the exports

Use UTF-8 CSV or a literal six-column XLSX sheet. Header order can vary. Report names come from slide titles. Categories are table row labels or chart categories. Series are numeric column headings or chart series names.

```csv
Period,Unit,Report,Category,Series,Value
April,loads,North dispatch,Dock East,Actual,486
April,loads,North dispatch,Dock West,Actual,523
```

Pass these arguments to inspect the deck without writing.

```json
{
  "input_pptx": "Transfer.pptx",
  "period": "April",
  "unit": "loads",
  "approved": ["Operations.csv", "Finance.xlsx"],
  "supporting": ["Forecast.csv"],
  "locked": ["Signed close"]
}
```

Use bare filenames. An omitted output requests inspection. A full repair requires a new `output_pptx` ending in `.pptx`. A request with unresolved cells writes nothing unless `partial_copy` is true and there are verified changes elsewhere. An unchanged deck needs no new file. Reuse `evidence_sha256` as `expected_sha256` when continuing the same request. Never change source roles to resolve a dispute.

### Pin protections before delegating a repair

For signed reports or human exceptions, have the trusted host inspect the original arguments and confirm the digest. Set the following JSON as `MICROMANAGER_SOURCE_POLICY` on the repair server process, replacing the placeholder with the complete inspected digest. Keep this setting outside the agent and its document folder.

```json
{
  "evidence_sha256": "<digest returned by inspection>",
  "locked": ["Signed close"],
  "decisions": [
    {
      "report": "North dispatch",
      "category": "Dock East",
      "series": "Actual",
      "file": "Operations.csv",
      "value": 486
    }
  ]
}
```

Omit `decisions` when only the lock and file roles are approved. The host merges its locks before validating the digest, even if the client omits the list or sends an empty list. Without a policy, a write requires an explicit `locked` list. An empty client list alone cannot prove a report has no protections. For higher assurance, bind the policy before allowing writes.

The digest covers the deck name and bytes, ordered source names, contents, roles, exact scope and protected titles. Period, unit, labels or file changes require renewed inspection. The selected number must appear in the specified approved file. Up to 32 corrections are supported. A correction is scoped to the evidence and cell. Identical reruns with the same policy can use it again. End the process or remove the policy after the job. This procedure records no general preference and trains no weights.

### Bind the complete job

For a recurring workflow, provide the trusted host with the user-approved inputs. Set `MICROMANAGER_SOURCE_JOB` to the JSON inspection arguments above plus `"output_pptx": "Fixed.pptx"` and, when approved, `"partial_copy": true`. Set `MICROMANAGER_SOURCE_POLICY` with the matching pin and locks on the same short-lived server. The job requires the policy and an explicit lock list. Its strict schema refuses extra fields, including decisions.

The server now advertises `reconcile_powerpoint` with zero arguments. The model can request the job without transcribing each field. The worker still extracts the slide structure and reconciles the source exports at execution time. To run a different task, start a new server with fresh settings. A pinned job is safest in a dedicated directory with only the requested inputs and a new output name.

### Read the result

- `fixed` describes actual edits by slide and layer. `table.B2`, `chart.B2` and `workbook.B2` are separate checks of one logical cell. Row 1 and column A contain labels.
- `confidence` counts decisions by evidence type. These categories describe the evidence. They carry no probability estimate. `basis` maps edits and human choices to positions in the one-based approved list.
- `review_cells` lists unresolved positions. Preserve the existing value in each layer even if the layers disagree. A `partial` file is a working copy. Obtain decisions before treating it as final.
- `locked_slides` and `hidden_slides` are separate. Hidden content can still be editable. The user designates a signed snapshot. The tool does not validate digital signatures.
- `native_render` is false. The worker reopens and checks the package and changed data locally. Use independent PowerPoint rendering when visual equivalence matters. The worker does not check whether preserved narrative claims remain true.

## Supported scope

Use a supported widescreen file up to 32 MiB with 1 to 30 slides, unique titles, simple single-run text, at most one compatible embedded picture per slide and simple native data objects. A table has up to 8 data rows and 5 series. Line and clustered column charts have 2 to 8 categories and up to 3 series. A paired table and chart need matching labels in the same order. Existing layout, text size, image and safe replacement checks still apply.

Use 1 to 8 exports up to 2 MiB each and 4,096 records per file. Use plain decimal values with at most 4 fractional digits. Matching folds case and repeated spaces. No fuzzy joins, unit conversion, totals inference or majority voting occurs. Duplicate keys, formulas, hidden or merged spreadsheet data, external links, unsupported layouts and unsafe edits stop the workflow. Inspect `out_of_scope_rows` and `unmapped_keys` before relying on the source coverage. Use the [enterprise brief](enterprise-powerpoint.md) for content creation or an approved redesign.

See the [live client study](source-powerpoint-study.md) for the failed initial attempts and protected reruns.

