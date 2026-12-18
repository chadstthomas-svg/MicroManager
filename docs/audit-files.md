# Read-only business audits · levels 37–40

Development profile for a trusted local application. [Live evaluation](audit-study.md) · [Enterprise roadmap](enterprise-roadmap.md)

Use this profile when a reviewer already has an approved definition, a named source and a value to check. The previous [portfolio profile](portfolio.md) can produce edited copies. This profile returns decisions in memory. Keep it isolated from any writer.

| Level | Local decision |
| --- | --- |
| 37 · Evidence | Pin the permitted files by basename and SHA-256. Check labels and read only the requested values into the receipt. |
| 38 · Independent rules | Apply signed decimal arithmetic, declared units, period, rounding and optional second-file corroboration. A named pair can distinguish measures that include or exclude a particular component. |
| 39 · Exceptions | Require a matching approval for this claim and measure on these exact inputs. An accepted exception remains a discrepancy with its own status. |
| 40 · Routing and verification | Batch unresolved measure choices once when disclosure is allowed. Recheck the plan, local decisions and source hashes before the host accepts the receipt. |

## Local example

Install the development checkout with the assets extra in a dedicated environment. This example checks an existing workbook named `Quarter.xlsx`. Its visible statement has a literal value in B12 beside “Revenue” and a literal value in B16 beside “Cost of sales”. Adapt both labels, both cells and the asserted value to the actual workbook before running it. The host must establish which period, unit and column are authoritative.

```python
from pathlib import Path
from hashlib import sha256

from micromanager_pptx.audit_delivery import report, verify
from micromanager_pptx.audit_rules import Audit, bind, question

root = Path("approved").resolve()
name = "Quarter.xlsx"
plan = Audit.model_validate({
    "domain": "Operations", "period": "FY26 Q1", "as_of": "2026-12-01",
    "files": [{"file": name, "sha256": sha256((root / name).read_bytes()).hexdigest()}],
    "fields": {
        "sales": {"file": name, "sheet": "Statement", "cell": "B12", "anchor": "Revenue"},
        "cost": {"file": name, "sheet": "Statement", "cell": "B16", "anchor": "Cost of sales"},
    },
    "rules": {"gross": {"label": "Gross profit", "unit": "USD millions",
                        "add": ["sales"], "subtract": ["cost"]}},
    "claims": [{"id": "q1", "request": "Check gross profit.", "proposed": "525",
                "unit": "USD millions", "period": "FY26 Q1"}],
})
assert question(plan) is None
selection = bind(plan, "")
raw = report(root, plan, selection)
print(verify(raw, plan, root, selection)["records"])
```

For an MCP integration, start a dedicated stdio process with `micromanager --audit-files` using this checkout. Set `MICROMANAGER_DIR` to the approved absolute folder, `MICROMANAGER_CREATE` to `0`, and `MICROMANAGER_AUDIT` to the trusted host's `plan.model_dump_json()`. Use private per-process settings. The plan contains sensitive information. Keep it out of shared configuration, model prompts and general logs. The only tool is the app-only `audit_files`, whose only argument is a selection string. The host adapters are `client_dispatch.codex_audit` and `client_dispatch.zcode_audit`. Verify against the same plan and selection. The receipt includes local amounts, evidence, hashes and decisions. Keep it in the trusted application.

## Policy and outcomes

- A measure has a label, unit, fields to add and optionally fields to subtract, a divisor of 1, 1000 or 1000000, and zero to four decimal places. Subtracting a signed loss adds its magnitude. Rounding uses decimal half-up. An optional corroborating field must come from a different file and equal the rounded result. The host establishes that the sources are independent.
- Optional `definitions` pair two approved measures. For example, `[{"subjects":["profit","earnings"],"components":["investment results"],"including":"net","excluding":"operating"}]` requires rules named `net` and `operating` in the same unit. Only a complete supported subject and qualifier can select the measure. An unsupported “including” or “excluding” phrase stays in review. The business owner must define any other adjustments in the underlying arithmetic.
- The default route is adaptive. Set `share_questions` only after approving the **full text of each outbound question and all measure labels** for the selected provider. Text may itself contain private data. The host may send `question(plan)` once if nonempty and pass the reply through `bind`. No automatic document upload is needed. A missing, ambiguous or malformed selection leaves unresolved work for review. An otherwise valid model choice for a paraphrase can still be wrong.
- `match` requires numeric equality. `flag` marks a mismatch. `exception` requires one valid matching approval. `review` covers missing evidence, scope mismatches, conflicting approvals and unresolved selections. A changed file hash rejects the job. A read failure never becomes a match.
- Only a trusted approver supplies an exception. Record its reference, claim ID, measure, period, proposed amount string, inclusive start and end dates, revocation state and `plan.basis(claim_id, measure)` from the approved plan. The digest covers the claim, source hashes, relevant locators, measure and applicable definitions. A new claim needs its own approval. Repeated evaluations of the identical approved claim are idempotent. A digest does not authenticate the issuer. The host controls the as-of date and revocation list.

## Boundaries

Up to eight files (16 MiB each), 48 fields, 12 rules, eight claims and eight grants per job. The isolated worker has a time and memory limit. Treat the worker as a parser with resource limits. It does not provide an operating-system security boundary.

Use a visible numeric Excel literal with its column A label, a Word paragraph, a text PDF page or a PowerPoint slide. Page and number indices start at one. Text anchors require a unique match in the selected scope. For numeric PDF rows use `row=true` with a unique row label. Interactive forms and unsupported annotations are rejected. A default font dictionary with an empty field array is allowed. For a single uncropped slide image, Windows OCR can corroborate a value from another file. Missing OCR support means review. Formula validation, scanned PDF interpretation, hidden-content detection across formats and visual fidelity require additional checks.

A receipt verifies consistency with the supplied evidence and source hashes. It trusts the local extractor. It does not independently authenticate a hostile server or validate the business owner's policy. Run with read-only file permissions, controlled clients and manual review before consequential decisions. This profile has no automatic editing, publishing or mailbox workflow.
