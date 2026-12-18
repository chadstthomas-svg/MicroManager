# MicroManager enterprise roadmap

## Release decision

**Development preview.** The next milestone is a controlled, read-only pilot on approved business files. Keep automated publication and unrestricted document changes disabled. The proposed first enterprise product is local review of operational counts with optional, explicitly approved corrections to new files. A person remains responsible for releasing an output.

There are three separate product states. The project identifies PowerPoint v0.1.1 as the stable channel and Office v0.2.0rc2 as the prerelease. Levels 29–56 are local development capabilities. The [distribution checklist](distribution.md) explains what each channel contains. This roadmap does not imply a new release or certification.

## Where we started

| Stage | What the work established | What carried forward |
| --- | --- | --- |
| Kinect and Intel Neural Compute Sticks | MyriadForge and MyriadSight explored low-cost visual observation on NCS1, NCS2 and CPU. | Keep capture optional. Collect local evidence before asking a larger model. |
| Visual computer use | UI Automation, screen observation, visual memory and PrismPad drawing trials explored how to act and verify the result. | Use native state when possible and preserve original artifacts for comparison. |
| Office research | The PowerPoint showcase and Excel experiments explored layout defects, OCR, formulas, abstention and human corrections. | Treat scope, source credibility and protected records as first-class inputs. |
| Tablinum distribution | The PowerPoint MCP, Office policy previews, document reader, image workflows and five model repositories made the work installable in stages. | Separate model artifacts from the client and keep versioned evidence. |
| Host integration through level 28 | Compact PowerPoint jobs, source reconciliation, adaptive tool selection, grouped calls and direct receipts moved repeated work into the host. | Measure full client input, cache, output, requests and final quality separately. |
| Levels 29–32 | [File intake](host-files.md) brought plain-language count requests to PowerPoint, Excel, Word and simple PDFs. | One ambiguous request could still trigger a full model context. |
| Levels 33–36 | [Grouped intake](portfolio.md) accepts several instructions per file, applies temporary terminology and can consolidate unresolved questions across documents. | Check each document after all edits. Hold the copy on unresolved instructions and keep a separate receipt. |

## Where we are

The [live study](portfolio-study.md) compares a real, fully batched levels 29–32 host with grouped intake in dedicated Codex and ZCode sessions. It separates early failures, repeat tests, fresh cases and a multiple-edit stress test. The clients still require a trusted host integration. The new router uses CPU rules, explicit vocabulary, small authored examples and optional model assistance. This study did not train a new neural model or test accelerator performance.

The current workflow needs a trusted caller to select files, pin hashes, supply the register, approve disclosure, and assign each request to a file. Simple counts, native file checks and bounded text PDFs are the demonstrated scope. Complex financial models, full slide redesign, encrypted documents, arbitrary scans, arbitrary desktop control and mailbox actions require separate validation. The host does not infer company authority from a document.

### Read-only evaluation progress

The [levels 37–40 study](audit-study.md) used unmodified public Microsoft, Airbus and Berkshire reports and developer-authored claims. The [audit profile](audit-files.md) checks selected numeric evidence in four formats. It handles signed arithmetic, scope, optional corroboration, explicit business definitions and one-time grants. The only available action returns a local receipt.

**Gate 1 remains open.** Repeat on newly authorized customer files with independently adjudicated labels, varied templates, additional model versions and estimates of reviewer effort. Measure wrong approvals and wrong flags separately. Treat the public study as engineering evidence for the pilot.

### Policy evaluation progress

The [governed audit profile](governed-audit.md) adds approved terminology, signed grants, independent status checks, explicit public wording and signed event commitments. The [live study](governance-study.md) halved model turns in both clients on 64 authored claims. All 18 denied sessions returned no evidence and used no model turns.

**Gate 2 remains open.** Integrate enterprise identity, protect trust anchors and current approval state, verify provider routes, measure disclosure across the client boundary and enforce deletion. Test customer terminology and the cost of preparing terms against independently labeled files before expanding beyond read-only access.

The [workbook integrity pilot](integrity.md) adds signed single-sheet formula checks, evidence reconciliation, verified working copies and withdrawal by checksum. The [paired study](integrity-study.md) matched the prior 70/72 claim score in each client with five fewer model turns. Three of four initial withdrawals succeeded on the first attempt. The fourth succeeded on retry. The integrity gate below remains open for complex workbooks, independent validation, crash recovery and deployment controls.

The [multi-sheet profile](workbook-audit.md) verifies selected formulas and saved PivotTable totals from pinned local XLSX files. The [live study](workbook-study.md) includes recovery from a started checkpoint and a side-by-side package downgrade. Three initial refusals required retries. The deployment gate still needs diagnosis of those failures, a signed installation chain, independent scopes and a clean-machine test.

The [verification planner](workbook-discovery.md) drafts a scope from selected cells. It supports saved text filters and grouped pivot formulas, and the worker can retry a transient interruption. In the [53–56 study](discovery-study.md), each client matched 43/43 selected decisions on eight public workbooks. Exact phrases accounted for all token savings. Test independent requests, stale caches, unsupported filters and operator approval time before broadening deployment.

## What is left

These are proposed release gates. Scope and thresholds should be agreed with a pilot customer before evaluation. A later gate depends on the evidence from the preceding gates.

| Gate and proposed levels | Work and accountable role | Evidence required to advance |
| --- | --- | --- |
| 1 · Evaluation · 37–40 | Evaluation lead and business reviewers collect de-identified files with permission, freeze unseen templates, label decisions independently and record the allowed source of truth. Include unmatched requests, unusual layouts, conditional actions, changed sources and plausible wrong metrics. | Repeat both clients on at least three independent business domains and multiple model versions. Measure false approvals, missed discrepancies, abstention, human effort and paired token use. Require zero critical errors in the test set and report sample size and uncertainty. |
| 2 · Policy · 41–44 | Security and platform owners bind the user, workspace, document grant, model provider, geography and disclosure policy. Add admin-controlled vocabularies, signed and expiring evidence, data minimization, retention controls and local-only enforcement. | Demonstrate that a denied or expired request sends no text and writes nothing. Show tenant isolation, redacted audit records, deletion and an independent review of the data flows. |
| 3 · Integrity · 45–48 | Office and platform engineers verify formula dependencies, cached values, totals, visible content and layout with supported native applications. Add change previews, resumable jobs and recovery after crash, lock, low disk, cancellation or timeout. | A reviewer can trace every edit to approved evidence. An interrupted operation leaves a recoverable state, and retries never overwrite the source or duplicate a published result. Prove unsupported formats reliably abstain. |
| 4 · Deployment · 49–52 | Release engineering packages the host, clients, skills and pinned model dependencies. Provide signed artifacts, software inventory, offline installation, diagnostics, compatibility tests and a tested downgrade. | A clean standard-user workstation can install, update, operate offline where required, and roll back. Reproduce the same decisions across the documented support matrix. Validate provider or model changes before rollout. |
| 5 · Pilot and release · 53–56 | Customer operations starts in shadow mode, then enables reviewer-approved copies for a small group. Establish support ownership, escalation, incident response, latency targets and an immediate disable switch. | Customer reviewers sign off on quality and cost. Compare against current human and model workflows, including preparation and rework. Complete a rollback drill. Promote only the tested formats and workflows. |

## What to measure before launch

1. **Safety and quality first.** Treat any unauthorized write, cross-boundary disclosure, silent corruption, or wrong approval of a protected fact as release-blocking. A safe refusal still counts as incomplete whenever the workflow should have finished.
2. **Compare matched work.** Report private and shared requests separately. Track token use per completed case, cache contribution, model submissions, redundant tools and the cost of building the vocabulary or resolving exceptions. Show complete and successful-pair cohorts together.
3. **Include operational costs.** Capture cold start, median and tail latency, memory, CPU, storage, power, retry rates and review time. Evaluate local accelerators only where the end-to-end bottleneck warrants them.
4. **Keep a feedback boundary.** Store case-specific corrections with a file hash and expiration. Promote rules only through an approved, versioned policy change. Re-evaluate on held-out data before changing the default.

## Parallel work after the first pilot

Extend coverage to chart caches, dependent formulas, revised Word documents and more PDF structures one capability at a time. Keep Outlook send actions, mobile integration, unattended publication, additional runtimes and wider hardware coverage on separate tracks. They are not prerequisites for a narrowly scoped enterprise review pilot.

**First practical step.** Build a consented, read-only acceptance set and a review screen that shows the requested change, exact source, before and after values, evidence scope, reasons for abstention and a rollback path. This is the shortest route from the current local experiments to a credible business pilot.

