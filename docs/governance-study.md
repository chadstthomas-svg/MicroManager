# Business vocabulary and permissions · 18 December 2026

[Governed integration](governed-audit.md) · [Enterprise roadmap](enterprise-roadmap.md)

## Main comparison

The same 64 claims ran on the previous adaptive audit build and the first frozen levels 41–44 build. Both used the same file hashes, original requests, proposed amounts, locators, arithmetic, exception grants and read-only tool. The new profile also received an approved vocabulary, signed access policy and optional public wording. This is a comparison of the combined changes. It cannot isolate how much of the accuracy gain came from vocabulary versus prompt wording.

| Client and build | Correct | Questions sent | Model turns | Input | Cached subset | Uncached | Output | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex 37–40 | 64/64 | 48 | 8 | 90,080 | 72,704 | 17,376 | 267 | 90,347 |
| Codex 41–44 | 64/64 | 4 | 4 | 44,728 | 39,424 | 5,304 | 36 | 44,764 |
| ZCode 37–40 | 47/64 | 48 | 8 | 13,624 | 9,472 | 4,152 | 372 | 13,996 |
| ZCode 41–44 | 63/64 | 4 | 4 | 6,494 | 4,736 | 1,758 | 27 | 6,521 |

The live models were GPT-6.3 Astra in Codex and Qwen4-35-A3B in ZCode. Total input plus output fell **50.5% in Codex and 53.4% in ZCode**. Each approach used eight direct MCP calls per client. Half of the new batches skipped the model. The approved terms covered 44 of 64 requests. Eight used canonical measures, eight required review and four needed a model choice. The vocabulary was deliberately well matched to the authored prompts. This mix limits extrapolation.

The key required 25 matches, 23 flags, eight one-time exceptions and eight reviews. A correct outcome required the exact measure, disposition and observed value. Both new routes caught all 23 discrepancies and honored the eight valid grants. Neither produced a false approval. ZCode previously had 16 excess reviews and one incorrect flag. Its remaining miss was an unnecessary review.

## Failure analysis and separate checks

ZCode selected the correct UPS measure but encoded the number as a string. The initial parser rejected it. The revised governed parser accepts canonical quoted menu IDs in range. Other profiles retain strict integer responses. A local replay of the recorded answer passed all eight UPS checks. Both clients scored 32/32 in live retests of the four batches that needed a model. ZCode had scored 31/32 in those batches. Its new live UPS reply used an integer. Keep the replay and the original result separate.

The additional [Amazon Q3 filing](https://ir.aboutamazon.com/files/doc_financials/2025/q3/AMZN-Q3-2025-Earnings-Release.pdf) used eight new claims with the same vocabulary. Codex scored 8/8 on both builds and went from 11,289 to 11,190 tokens. ZCode went from 7/8 to 8/8 and from 1,741 to 1,628 tokens. Both approaches needed one model turn. The next optimization target is the number of batches that need a model at all.

## Permissions and privacy

There were 64 live sessions in all. The main comparison used 32, policy checks 20, parser retests eight and the additional report four. The signed profiles generated 46 independently verifiable test events, one per session.

- Both clients denied all nine invalid-access conditions. The tests covered user, tenant, department, region and provider mismatches, missing read permission, expired access, revoked access and a forged signature. All 18 returned a minimal denial with zero model turns and no evidence payload.
- Two more sessions allowed reading with no public wording approved. Each resolved six claims and deferred two without a model turn. The ambiguous request and the normally model-assisted request stayed in review.
- The fictional project name appeared in four previous-build prompts per client and no governed prompt. The comparison inspected submitted task text. It did not audit all provider telemetry. The earlier route was explicitly authorized to send these synthetic test questions.
- All input hashes and staged folder contents passed the read-only checks. The live study used disposable issuer and audit keys. The host supplied test identities and policy attributes. External identity, provider residency, protected log storage, deletion and resistance to a compromised host require additional testing.

## Sources and limitations

The main comparison used two periods from [Amazon](https://ir.aboutamazon.com/files/doc_financials/2025/q2/AMZN-Q2-2025-Earnings-Release.pdf), [Microsoft](https://www.microsoft.com/en-us/Investor/earnings/fy-2025-Q3/press-release-webcast), [TSMC](https://investor.tsmc.com/schinese/encrypt/files/encrypt_file/qr/phase4_reports/2025-07/3145487c31efd1e24ab378d0e64e4a83ef9776ef/2Q25ManagementReport.pdf) and [UPS](https://investors.ups.com/news-events/press-releases/detail/2142/ups-releases-1q-2025-earnings). The 12 documents were new to the test collection. They were public and unchanged. The first period was used to confirm locators before the live runs. A UPS heading initially produced a year instead of revenue. Matching the full column header fixed the locator before either client ran. Each issuer used the same term dictionary across periods. Public reports may be familiar to the underlying models.

The developer prepared the terms, rule plans, challenge values, exceptions and expected labels. A separate checker used PDFium, workbook and Word XML and an exception schedule. It verified all 72 numerical and disposition keys including the additional report. The second reader checked the workbook side of slide corroboration. No independent human review or private customer testing took place.

Only client input and output are counted. Cached input is included once. All 12 Codex model turns in the main comparison had detailed usage traces. Four of 12 ZCode turns had detailed traces. The remaining counts used client-reported totals. A verified host action with no model events counted zero. The comparison excludes the labor of approving terms, the cost of preparing plans and human review. Timing is descriptive because client pairs and some regression tests ran concurrently.
