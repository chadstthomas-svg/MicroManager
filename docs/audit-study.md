# Read-only audits in Codex and ZCode

Development study · 18 December 2026 · [Audit integration](audit-files.md) · [Enterprise readiness](enterprise-roadmap.md)

## Result

With an approved plan, local definitions avoided four of ten model turns in each client. Both approaches caught all 29 seeded discrepancies and applied all 10 intended exceptions. Neither accepted a discrepancy without its designated approval in the final comparison. Codex scored 80/80 in both approaches. ZCode scored 79/80 in both, deferring one correct rail claim. Each client still made ten MCP calls per approach.

| Final build, ten batches per row | Input | Cached subset | Uncached | Output | Total | Model turns | Correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex grouped | 112,903 | 90,368 | 22,535 | 396 | 113,299 | 10 | 80/80 |
| Codex adaptive | 67,440 | 57,088 | 10,352 | 74 | 67,514 | 6 | 80/80 |
| ZCode grouped | 17,323 | 11,840 | 5,483 | 404 | 17,727 | 10 | 79/80 |
| ZCode adaptive | 10,097 | 7,104 | 2,993 | 79 | 10,176 | 6 | 79/80 |

Total tokens fell **40.4% for Codex** and **42.6% for ZCode**. Output tokens fell 81.3% and 80.4% respectively. Uncached input fell 54.1% and 45.4%. Totals sum input and output. Cached input is part of input. Session ordering and cache warmth can affect these counts. These are within-client token measurements. They do not estimate billing or compare model capability across providers.

Of the final 80 claims, 72 were repeats. On the separate [2024 Q3 filing](https://www.berkshirehathaway.com/qtrly/3rdqtr24.pdf), seven questions became one. Both approaches still needed one model turn. Codex went from 11,356 to 11,236 tokens (1.1% lower) and scored 8/8 both ways. ZCode went from 1,783 to 1,677 (5.9% lower) and scored 7/8 both ways. Eight claims from one unfamiliar filing cannot establish a general savings rate.

## Comparison design

The live integrations used Codex GPT-6.3 Astra and ZCode Qwen4-35-A3B with a dedicated app-only audit tool. Each client received an isolated read-only copy of each approved document. The trusted host sent only a label menu and eligible request wording in the study prompt. It invoked the same deterministic extractor and business rules in both approaches. The grouping control sent 79 eligible questions across ten batches. The adaptive host sent 11, resolving most of the rest by straightforward label matching. One unsupported qualifier stayed local for review in both approaches. The control measures the cost of sending all eligible choices to the model. This study does not estimate savings against an unaided client or the previous writing profile.

The host verifies the receipt, selection and hashes. All 108 sessions completed one verified tool call each. The 156 staged file instances retained their original hashes. No new files appeared in the document workspaces. The final 40 sessions used the same candidate code. Each of 16 Codex model turns had a detailed meter trace. Six of 16 ZCode turns had detailed traces and the remainder used provider turn totals and request counts. A local session counted zero model tokens only with a completed verification and no prompt, model completion or usage events. The study excludes authoring and approving the plan, labels, exceptions and human follow-up. Client pairs ran concurrently and regression tests overlapped part of the study. Wall times are descriptive.

## Independent checks and failure history

The files were published by the issuers and left intact. The developer supplied the rule definitions, selectors, artificial claims, approvals and separate answer keys before running each batch. The software had no access to the key through its tool. There was no independent human reviewer. A separate program recalculated the numbers with spreadsheet and Word XML and PDFium, checked issuer totals and applied a separate schedule of one-time exceptions. It verified the workbook side of slide corroboration. It did not grade slide pixels independently.

- [Microsoft FY25 Q4](https://www.microsoft.com/en-us/Investor/earnings/fy-2025-Q4/press-release-webcast) and [FY26 Q1](https://www.microsoft.com/en-us/investor/earnings/fy-2026-q1/press-release-webcast) supplied XLSX, DOCX and PPTX files. Checks covered product and service revenue, operating income, gross profit, earnings, signed capital expenditure, unit conversions and rounded cash flows corroborated against image slides.
- [Airbus FY24](https://www.aircraft.airbus.com/en/newsroom/press-release/2025-01-airbus-reports-766-commercial-aircraft-deliveries-in-2024) and [FY25](https://www.airbus.com/sites/g/files/jlcbta136/files/2026-02/press-release-airbus-fy2025-results_hm0612.pdf) provided deliveries by aircraft family, gross and net orders and backlog. The test kept orders distinct from deliveries.
- Berkshire financial reports were checked against the separate [Q1 2025](https://www.berkshirehathaway.com/news/may0325.pdf), [Q2 2025](https://www.berkshirehathaway.com/news/aug0225.pdf), [Q3 2025](https://www.berkshirehathaway.com/news/nov0125.pdf) and [Q3 2024](https://www.berkshirehathaway.com/news/nov0224.pdf) releases. The Q2 operating measure excluded both investment results and a signed impairment. The next period had its own definition.

| Version | Live sessions | Result per approach |
| --- | ---: | --- |
| Initial, ten source files | 32 | Both clients scored 56/64. An empty PDF form dictionary blocked all eight Q2 checks. They went to review. |
| PDF reader revision, one additional report | 36 | Codex scored 72/72 and ZCode 71/72. For the same Q2 claim, ZCode abstained in grouped mode and raised a false flag in adaptive mode. |
| Definition revision, one additional report | 40 | A complete approved subject and component pair distinguished including from excluding investment results. Codex scored 80/80 and ZCode 79/80. |

A decision requires the correct measure, status and observed amount. A valid exception retains the observed discrepancy. Approval tests included expired, revoked and changed approvals and attempts to apply an earlier exception to another claim. The final key has 33 matches, 29 flags, 10 exceptions and eight required reviews. The observed zero false approvals is limited to this sample.

## Next decision

Keep approval authority outside the model. Test new issuer families and de-identified customer workflows with independent reviewers, unapproved terminology and ambiguous time periods. Include the time to create a register and resolve abstentions. Keep the enterprise evaluation gate open until that evidence exists.
