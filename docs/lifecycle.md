# Local document evidence

[Office preview setup and tool access](source-preview.md) · [Photo quality study](photo-study.html)

For creating files or repairing pictures use the separately enabled asset tools.

The v0.2.0rc2 preview includes a file picker, an [offline browser handoff](local.html), a CLI, and a narrowly scoped MCP option. It uses the CPU. It does not call a remote model, change the original, edit a mailbox or send a message.

## Try it locally

The following commands use the source checkout and uv. With the [extended wheel installation](source-preview.md#documents-and-photo-previews), run `micromanager-file` directly from the environment’s scripts directory and omit the `uv run` options. Use a private, nonsynced folder for confidential inputs and results. The first installation fetches dependencies. Use a new output name each time.

```sh
uv run --frozen micromanager-file report.xlsx "invoice"
uv run --frozen --extra pdf micromanager-file packet.pdf "Invoice total" --review review.html
```

On Windows with a compatible Python installation, add the OCR extra. The tested Windows paths used Python 3.12 ARM64 and x64 with an installed Windows OCR language. Run `micromanager-view` for a desktop result window. Omit both positional arguments for a Tk file picker and search prompt.

```sh
uv run --frozen --extra pdf --extra ocr micromanager-file
```

For a browser handoff, open local.html on the same computer. Choose a file and search term, save the request and run the command below. The desktop asks you to select the source again. Use a UTF-8 terminal. Return the resulting JSON to the page. Use only files and replies you trust. Hashes establish a version match, not sender identity.

```sh
uv run --frozen --extra pdf micromanager-file --request request.json > result.json
```

The browser hashes the file locally. The downloaded request includes a filename and query. The result contains document excerpts. Protect these like the original. The Android source in android/src builds the same request using a content URI without exposing the URI. Host apps must control access, transport and identity. A provider may fetch remote data. The class has been compile-tested only.

## Temporary style guidance

Supply an approved JSON object such as `{"font":"Georgia","accent":"#146054"}` or a short text or SKILL.md with exact declarations on separate lines. No instructions, links or code are run.

```sh
uv run --frozen micromanager-file letter.docx "invoice" --brand SKILL.md --review summary.html
```

The Python Task API combines explicit instructions, approved declarations, supplied template values and inference in that order. Same-level conflicts and unconfirmed inference stop for review. The profile is task-scoped. Close the context to release references. Expiry is checked on access. The HTML retains applied styles. This version does not learn from the file, infer a palette from an image or certify a logo.

## Share an approved excerpt with MCP

The 14 standard stdio tools include `pptx_workspace`, `review_pptx` and `review_asset`. Loopback HTTP exposes only the demo and scorer. For a dedicated trusted stdio session only, set all three environment variables in the launcher.

| Variable | Value |
|---|---|
| MICROMANAGER_APPROVED_FILE | Absolute local file path |
| MICROMANAGER_APPROVED_SHA256 | Lowercase SHA-256 of the approved original |
| MICROMANAGER_APPROVED_QUERY | Fixed, nonempty search text |

The additional zero-argument tool `approved_evidence` returns up to five matching excerpts. The caller cannot change the path, file version or query. Review locally first. A client can forward tool results to an external model. Configure the tool only for an authorized recipient and terminate that session to revoke access. HTTP never registers it.

## Read coverage

| Format | Extracted | Gaps |
|---|---|---|
| PPTX, PPTM, POTX, PPSX | Shape text in presentation order | Charts, tables, notes, layout and masters |
| XLSX, XLSM | Sheet ordinal and cell address, formula expressions | Recalculation, visibility, types, pivot dependencies and visual presentation |
| CSV, TSV | UTF-8 delimited values | Single-column inputs and non-UTF-8 encodings |
| DOCX, DOCM, DOTX | Paragraphs in the main document | Fields, revisions, page layout and headers |
| PDF | Native text or Windows OCR on pages without text | Mixed content within one page, signature validation and reliable OCR confidence |
| EML | Headers, plain body, attachment digests | Authentication, HTML, quoted history and attachment semantics |
| DOC, XLS, PPT, MSG, RTF, XLSB, ODS, ODT | Stop for a separate reader | No conversion or native verification |

A read is never a certification. Forms, encrypted PDFs and common signature markers stop for separate handling. ZIP package structure, byte and evidence limits, a 45-second worker timeout and a worker memory limit apply. No external content is refreshed. The worker is a separate process, not a hostile-file sandbox. Use trusted files. Malformed or unsupported documents can stop with a generic error. Scans require manual confirmation, especially financial values. An HTML review reopens the saved file and compares the excerpts and source hash. It is not a native document repair.

## Reproduce the local batching measurement

Run from this source checkout with the verified Office pack available. This starts two separate warm runs, first batches then individual calls. Set MICROMANAGER_HOME to a directory containing the extracted MicroManager-Office pack and HF_HUB_OFFLINE to 1 for offline use.

```sh
uv run --frozen python benchmarks/extended.py timing.json 100
```

The script checks 9,600 synthetic orders against expected actions, affected applications and proposal targets, compares response hashes and emits per-call timings. The optional final flag `--concurrent` tests contention. This benchmark measures local JSON CPU policy calls over MCP stdio, including validation. Do not use this ratio to estimate document editing or language-model latency.
