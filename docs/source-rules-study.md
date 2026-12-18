# PowerPoint rules and client harness study

The development build extends [approved source jobs](source-powerpoint.md). It uses deterministic checks. It does not train weights or infer permission from source documents.

## Rules for levels 17–20

| Level | Behavior |
| --- | --- |
| 17 | Match six column roles by header, independent of order. Accept a limited set of aliases such as reporting period, unit of measure, report title, row label, series name and reported value. Ambiguous roles stop processing. |
| 18 | Compare short numeric and directional statements with resolved values. Preserve the prose and flag unsupported, stale or unresolved claims. |
| 19 | Check named sums and differences across reports. Hold all members of a failed relation, including dependent groups. Never evaluate spreadsheet formulas. |
| 20 | Reuse a host-approved set of column names, protected titles and relations for the specified unit. Human selections stay in the single-job policy. |

Set `MICROMANAGER_SOURCE_RULES` to a JSON object on the trusted local host before inspecting a job. Use the same rules on the inspection and write servers. The evidence digest includes the rules. An alias that overrides a canonical name or another recognized role is refused. The host must opt in to each profile. Avoid passing free-form agent or document content into this setting.

```json
{
  "unit": "loans",
  "columns": {"Cycle": "period"},
  "protected_titles": ["Council return"],
  "relations": [{
    "operation": "sum",
    "target": ["Combined district", "Aspen", "Issued"],
    "terms": [
      ["West district", "Aspen", "Issued"],
      ["East district", "Aspen", "Issued"]
    ]
  }]
}
```

Each position names a report title, category and series. A difference uses exactly two terms in order. Missing or repeated positions and references to protected snapshots prevent evaluation. Unknown inputs, arithmetic conflicts and dependencies block the relevant updates. A partial copy still requires explicit approval.

The narrative checker covers a single literal body statement such as “Aspen issued was 253 loans.” It also checks whether a category and series exceeded, trailed or matched another series in the same category. It can check a stated difference. It treats recognized but unsupported numeric or directional text as a review item. It does not interpret general prose, titles, speaker notes or the accuracy of the original wording. Use `review_claims`, `verified_claims`, `arithmetic`, `review_cells` and `locked_slides`. Rule numbers identify equations. The positions in each equation use slide number followed by cell address.

For the host UI, pass the worker result directly to `micromanager_pptx.source_receipt.source_receipt(result)`. The function returns plain text and needs no language model. It checks the write record before describing a saved copy. Treat the file as a working copy until all issues are resolved. The existing MCP still returns structured data.

The two PowerPoint writers now finish a temporary file in the destination directory, flush it, verify its bytes and recheck inputs before publishing under the requested name. An existing destination is never replaced. Tests simulate insufficient space and a competing writer.

## Client differences

We compared Codex with GPT-6.3 Astra at medium reasoning and ZCode with Qwen4-35-A3B. In June and October synthetic cases each client started with an identical raw transfer deck and three exports. Together they had 19 slides and 36 planted errors. The shared runner exposed one local Node command through stdio MCP, the same prompt, JSZip, a fresh process per script and a 40 second script timeout. Its reply cap was either 5,000 or 640 characters. The smaller Codex session disabled apps and plugins for the trial. Installed client settings remained unchanged.

| Client and method | Tool calls | Model requests | Input | Cached | Uncached | Output | Total | Slides passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex original | 9 | 11 | 209,602 | 165,461 | 44,141 | 4,761 | 214,363 | 19 |
| Codex shared 5,000 | 8 | 12 | 215,910 | 179,815 | 36,095 | 5,142 | 221,052 | 19 |
| Codex shared 640 | 20 | 25 | 446,852 | 411,563 | 35,289 | 5,917 | 452,769 | 19 |
| Codex shared 5,000 with reduced catalog | 7 | 11 | 152,002 | 137,165 | 14,837 | 4,145 | 156,147 | 19 |
| Codex approved job | 2 | 6 | 94,522 | 78,598 | 15,924 | 689 | 95,211 | 19 |
| Codex approved job with reduced catalog | 2 | 6 | 73,233 | 64,908 | 8,325 | 693 | 73,926 | 19 |
| ZCode original | 129 | 131 | 3,406,781 | 3,345,376 | 61,405 | 52,146 | 3,458,927 | 16 |
| ZCode shared 5,000 | 68 | 70 | 1,879,381 | 1,797,152 | 82,229 | 59,370 | 1,938,751 | 19 |
| ZCode shared 640 | 223 | 225 | 6,737,233 | 6,655,040 | 82,193 | 92,531 | 6,829,764 | 19 |
| ZCode approved job | 2 | 4 | 10,274 | 6,752 | 3,522 | 583 | 10,857 | 19 |

Five identical print statements produced matching code hashes and output lengths. Codex used seven requests and 108,639 input tokens. Disabling apps and plugins lowered that input to 82,748 across seven requests. ZCode used six requests and 10,879 input tokens. These controls isolate part of the client cost. Different models and system instructions still confound the cross-client comparison.

Cached input is included in input. Total equals input plus output. ZCode consumed fewer total tokens in the shared runner than in its original setup but used more uncached input and output. Neither token totals nor elapsed time establish a billing estimate. Heavy truncation increased calls and total tokens in both clients. The smaller app catalog and a complete local operation made the greatest practical difference for Codex.

The 35 measured sessions include eight previous controls, seven calibration sessions, 12 new scripting and approved-job sessions, and eight monthly checks. Two permission-handler failures and two storage-interrupted attempts are separate. Of the 35 sessions, 31 have matching per-request counters. The others use final meters only. The repeated tests used one observation per condition and synthetic decks. Native grades reopened outputs in PowerPoint and checked reference pixels, geometry, visibility, images, tables, chart caches and embedded workbook cells.

On the November and December jobs the same rules found stale November statements and held three linked positions when December's total differed by three. Both clients passed 16/16 slides and 26/26 expected fixes. ZCode initially misreported November's sum. Explicit results helped with arithmetic but ZCode still contradicted the recorded write and confused a rule number with a slide number. Use the direct receipt for saved status and held positions.

To audit saved meters, use `python benchmarks/harness_metrics.py turn.json --requests counters.json --grade grade.json`. The optional counters file must contain per-request deltas. The helper rejects inconsistent sums, duplicate counting of cached input and grades for a different file.

