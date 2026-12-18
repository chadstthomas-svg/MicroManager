# Live workbook integrity study · Levels 45–48

On 18 December 2026, the host resolved five of nine approved batches locally in both clients. Each client matched the earlier profile on 70 of 72 claims with zero false approvals. The new profile also made the expected decision on all nine working copies. These results apply to this set of signed plans and controlled drafts.

[Implementation and limits](integrity.md) · [Enterprise roadmap](enterprise-roadmap.md)

## Paired results

| Client and profile | Claims | Turns | MCP calls | Input | Cached input | Uncached input | Output | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex 41–44 | 70/72 | 9 | 9 | 100,616 | 83,584 | 17,032 | 104 | 100,720 |
| Codex 45–48 | 70/72 | 4 | 14 | 44,718 | 37,376 | 7,342 | 44 | 44,762 |
| ZCode 41–44 | 70/72 | 9 | 9 | 14,599 | 10,656 | 3,943 | 59 | 14,658 |
| ZCode 45–48 | 70/72 | 4 | 14 | 6,492 | 4,736 | 1,756 | 25 | 6,517 |

Total usage fell 55.6% in Codex and 55.5% in ZCode. Input already includes cache reads. For the four groups requiring language help in both arms, Codex used 44,765 then 44,762 tokens. ZCode used 6,514 then 6,517. Five approved cell references explain the savings. Changing the share of direct references changes the result. The older profile checked the same claims in read-only mode. The new profile additionally checked draft formulas and made five commit calls per client. There was no equally capable repair baseline or latency claim.

Codex used GPT-6.3 Astra and ZCode used Qwen4-35-A3B. Sessions used dedicated app servers, isolated workspaces, a local trusted host and public question menus. Direct local MCP operations did not require a model turn. The study used client usage counters and verified separate request traces where present, covering 13 of 13 paired Codex turns and 4 of 13 paired ZCode turns. The other nine ZCode turns use provider-reported counters. Compare each client against itself.

## Evidence and outcomes

Fourteen fresh issuer files supplied evidence. Five [Microsoft earnings packages](https://www.microsoft.com/en-us/investor/earnings/fy-2026-q2/press-release-webcast) supplied paired XLSX and DOCX files for fiscal 2024 Q2–Q4, 2025 Q1 and 2026 Q2. Two [Amazon releases](https://ir.aboutamazon.com/files/doc_financials/2024/q3/AMZN-Q3-2024-Earnings-Release.pdf) and two [UPS releases](https://investors.ups.com/news-events/press-releases/detail/2146/ups-releases-2q-2025-earnings) supplied Q2 and Q3 PDFs from 2024 and 2025 respectively. The originals stayed read-only. Each group used a separately authored, small one-sheet draft and eight claims. Scoring required the expected measure, value and disposition. The test keys included deliberate holds. A separate XML and PDFium check re-read the source values. There was no independent human grading.

| Case | Expected and observed behavior in both clients |
| --- | --- |
| Suite | Restore the omitted revenue row and recalculate gross profit. |
| Parcel | Replace a hardcoded subtotal with the same current value and correct the sign of the downstream total. |
| Cloud | Subtract cost from revenue. |
| Trade | Exclude AWS from the subtotal so the final result counts it once. |
| Systems | Fix references in both targets. |
| Ledger | Leave the equivalent reordered formula alone. |
| Services | Withhold the repair on a one-unit draft discrepancy. |
| Market | Withhold the repair because the PDF contained an unsupported annotation. |
| Freight | Withhold the repair because the split heading prevented reliable extraction. |

Each client replaced seven formulas, checked ten target results and ran fifteen input perturbations in the five main repairs. The claim about sales excluding AWS went to review twice when the component and qualified label both matched. An explicit signed definition and narrower matching rule resolved both cases in a follow-up, scoring 16/16 per client on reused material.

## Recovery and controls

Of four first withdrawal attempts, three succeeded. The Codex Cloud attempt returned a generic refusal and left an active copy. The failed attempt consumed 11,189 tokens, including 8,832 cached input tokens, and three direct tool calls outside the paired comparison. A fresh session used the same permission, preview and copy hash to withdraw that exact version. The underlying reason is unknown. Tests now simulate transient Windows rename errors, loss of permission during backoff, persistent failure and changed files. Four additional withdrawals on the same cases succeeded after the retry change. Both attempts to publish with read-only permits were blocked.

The 36 paired sessions, four completed withdrawal sessions, two denied writes, four vocabulary rechecks and four withdrawal repeats total 50 completed sessions plus the separate failed attempt. Native Excel opened 20 saved versions read-only, ran a full rebuild, checked input values, labels, formulas, totals and numeric display, then closed without saving. All passed. Repeated versions and clients share the same cases.

This is a development pilot with temporary issuer keys. It leaves open larger workbook support, reliable extraction of complex PDFs, blind testing on new layouts, UI fidelity, durable change logging, crash and sync recovery, least-privilege deployment and independent security review. These results do not establish production readiness or general savings on customer documents.

