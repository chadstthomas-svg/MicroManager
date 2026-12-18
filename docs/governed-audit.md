# Governed read-only audit · Levels 41–44

Development profile for a trusted host. [Audit plan and file limits](audit-files.md) · [Live comparison](governance-study.md) · [Enterprise roadmap](enterprise-roadmap.md)

## Run a local check

From the repository root, in a dedicated Python environment, run these commands.

```sh
python -m pip install -e ".[assets,governance]"
python -m benchmarks.governed_demo
```

The example builds a temporary workbook, approves “bottom line” as a synonym for net income, verifies a match, revokes read access, checks the denial and verifies a two-event log. It makes no model call. The example generates disposable test keys. A deployment needs separate administrative approval and audit services.

## Decisions

| Level | What the trusted host supplies | What the router does |
| --- | --- | --- |
| 41 · Vocabulary | Reviewed whole phrases and the measure each denotes, scoped to the signed plan | Matches normalized phrases with a small set of request prefixes. Keeps the original claim for exception checks. Rejects duplicated vocabulary, unknown measures and collisions with canonical labels. |
| 42 · Permissions | An authenticated caller, a pinned administrator public key, a workspace, an approved plan and a signed grant | Checks read permission, tenant, principal, department, client, provider, configured region, workspace digest, plan fingerprint and time before reading the evidence. |
| 43 · Privacy | An optional signed public menu and separate approved wording for specific claim IDs | Keeps raw claims local. When sharing is enabled on the plan and grant, batches permitted unresolved choices under temporary numeric IDs. Other unresolved work stays in review. |
| 44 · Governance | A fresh signed status for this grant and a separate receipt signer | Rechecks access before disclosure, parsing and acceptance. Emits signed event commitments and counts to the host. The host manages storage, deletion and the trusted log head. |

## Launch and integrate

1. Construct a validated `Audit` for the current UTC review date. Historical reporting periods remain valid. Use the adaptive route. Pin each file hash, locator, rule, exception and proposed amount. Provide a `Caller` from the host identity and provider configuration. Models and documents must never supply these values.
2. The issuer approves a `Grant` bound to `plan.fingerprint`, `workspace(root)` and that caller. Its `start` and exclusive `end` use Unix seconds. Set `read=True` explicitly. Sign using the issuer's Ed25519 key with `governance.sign`. Assemble a `Ticket`. Publish a signed `Status` with the digest of `message(grant)`, current validity window and active state. A different or missing status fails closed.
3. Supply a private, per-process configuration to `micromanager --governed-audit`. Use stdio, creation disabled and a dedicated document folder with read-only permissions. Keep all settings and keys outside the document folder.

| Environment setting | Value |
| --- | --- |
| `MICROMANAGER_DIR` | Absolute document folder |
| `MICROMANAGER_CREATE` | `0` |
| `MICROMANAGER_TICKET` | Absolute path to the approved ticket JSON |
| `MICROMANAGER_CALLER` | Host-authenticated caller serialized as JSON |
| `MICROMANAGER_AUTHORITY` | Pinned raw public key as hex, provisioned separately from the ticket |
| `MICROMANAGER_STATUS` | Absolute path to the current signed status JSON |

4. Construct `governed_delivery.Gate` in the trusted host from the same inputs. Call `gate.question()` immediately before any submission. A missing prompt means **no model turn**. Submit only an approved prompt through the matching configured client. Use `gate.bind(reply)` for the selection, or `"{}"` locally. Invoke `client_dispatch.codex_governed` or `client_dispatch.zcode_governed`. These call the app-only `audit_files` tool and verify the local receipt. The tool accepts only a selection. Never supply raw receipts or files to a client model.
5. A denial contains no evidence. A permitted receipt contains local values and outcomes. The client must honor a denial even if it previously received a permitted result. Use `governed_log.record` after verification, with actual disclosure count, trusted previous head, purge time and a separate signing key. Save the new head independently and verify the chain with `verify_log`. Rotate or delete expired records according to policy. Keep the retained prefix head when pruning.

## Outbound vocabulary example

```json
{
  "vocabulary": [
    {"phrase": "bottom line", "measure": "net", "review": "finance_approved"}
  ],
  "export": {
    "labels": {"net": "Net earnings", "gross": "Gross earnings"},
    "questions": {"claim_b": "profit before expenses"}
  }
}
```

This is an excerpt of a grant for a matching plan. Omit `export` to keep all work local. The issuer must review the full outbound wording and label menu. The schema limits the characters and length of public text. Words alone can contain private information. The host must enforce provider access and keep prompts, model logging and telemetry consistent with its policy. A quoted menu number is normalized only for the governed profile. Unknown IDs, leading zeros, duplicate keys and invalid responses never authorize exceptions.

## Limits before deployment

The prototype trusts the local launcher, OS clock, issuer key, status source, local parser and application. It cannot authenticate the caller's SSO session, prove provider residency, prevent rollback of an older still-valid status without a protected status source, or retract a prompt already sent. Signed status expiry bounds stale access. Protect the status publisher and public-key configuration, block fallback to less restrictive profiles, enforce log retention and test identity and network controls independently. The local document receipt is sensitive. The event log contains hashes and counts, which can still link activity over time. No automatic learning or persistent cross-tenant vocabulary is enabled.
