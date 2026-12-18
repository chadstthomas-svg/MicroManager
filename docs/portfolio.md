# Grouped Office requests

Levels 33–36 extend [file intake](host-files.md) in the **development checkout**. The two profiles use the same local stdio flag, app-visible tool and client adapters. The installed Office prerelease does not include this workflow. See the [live comparison](portfolio-study.md) and [enterprise roadmap](enterprise-roadmap.md).

| Level | Decision | Result |
| --- | --- | --- |
| 33 | Can outstanding questions be resolved together? | Collect only approved comparison wording in one disclosure boundary. Map short question numbers back to file and request positions. |
| 34 | Does a phrase name a known business measure? | Use a supplied, temporary vocabulary for unambiguous checks. A model may identify a metric when wording is indirect. |
| 35 | Can one file satisfy several instructions? | Process up to four requests on one pinned source. Reopen the candidate after all changes and publish at most one output. |
| 36 | Is there sufficient evidence to release the copy? | Stop on conflicting instructions, missing evidence, disputed source counts or an unverifiable change. Keep the original and record why. |

## Set up a dedicated host

Use the [assets installation and client transport](host-files.md). Start with a working directory that contains only approved files. For this example, the slide and the document each have two separate text paragraphs with the labels shown in the menu followed by a colon, space and three-digit count.

```python
from pathlib import Path
from micromanager_pptx.lifecycle import digest, snapshot
from micromanager_pptx.portfolio_intake import Portfolio, packets, bind
from micromanager_pptx.client_dispatch import codex_files, zcode_files

root = Path("review").resolve(strict=True)
items = []
for name, texts in [
    ("Brief.pptx", ["Fix loads delivered.", "Check delayed starts."]),
    ("Letter.docx", ["Verify loads delivered.", "Do the late departures agree with dispatch?"]),
]:
    items.append({
        "source": name, "sha256": digest(snapshot(root, name)),
        "scope": "East Q2", "output": "Checked-" + name,
        "requests": texts, "share": False,
    })

plan = Portfolio(
    boundary="Distribution internal review", items=items,
    metrics=["Loads delivered", "Late departures"],
    facts=[
        {"metric": "Loads delivered", "value": 602, "scope": "East Q2"},
        {"metric": "Late departures", "value": 147, "scope": "East Q2"},
    ],
    aliases={"delayed starts": "Late departures"},
    share_requests=False,
)
server_env = {
    "MICROMANAGER_DIR": str(root),
    "MICROMANAGER_CREATE": "1",
    "MICROMANAGER_PORTFOLIO": plan.model_dump_json(),
}
```

Register `micromanager --host-files` with that environment in a dedicated local client session. Omit `MICROMANAGER_FILE_PLAN` when using a portfolio. The original single-request profile still uses that variable. Both reject HTTP. The client supplies a connected RPC function and the thread or session identifiers.

```python
replies = {}
for packet in packets(plan):
    replies[packet.id] = ask_model_without_tools(packet.prompt)
selection = bind(plan, replies)
report = codex_files(rpc, thread_id, plan, root, selection)
# The equivalent call on an independent ZCode workspace is
# report = zcode_files(rpc, session_id, workspace, owner_id, plan, root, selection)
```

The host supplies the model callback. With the example's privacy settings the loop is empty and ambiguous language stays unresolved. To enable the loop, explicitly approve the complete metric menu and eligible request wording. Set both the plan's `share_requests` and each permitted file's `share` to true. Use a fresh plan and workspace for a separate disclosure boundary. The boundary is a host declaration, and the caller is responsible for actual tenant and provider isolation. Do not put private data in shared wording. Never send the environment, file bytes or entire plan to the model.

## Contract and failure behavior

- One portfolio covers 1–16 files with 1–4 separately supplied requests per file. The host associates each request with a file. The router does not split arbitrary multi-clause prose into approved edits.
- Use a common menu of up to 12 distinct metric names. Supply up to 32 read-only aliases and 64 register entries. Use distinct scopes for different audiences, units or periods. The host supplies evidence and decides whether the register is trustworthy. An exception can pin both `only_source` and `only_sha256`.
- A packet contains at most eight questions and at most 4,096 characters. Lower `packet_limit` if needed. The model returns a JSON object mapping the supplied numeric keys to integer menu positions, with zero for uncertainty. Numbered assignment lines also work. The host binds each reply to the packet digest. Missing or malformed packets leave their requests unresolved. Exact file and question positions remain local.
- The model can only propose a read-only metric selection. Exact supported update commands require a local positive instruction, output grant, matching evidence and a verified target. A user-supplied alias cannot grant write access. A glossary is an additional input and costs time to prepare.
- Each unresolved step blocks changes in that document. A conflicting update and hold on the same count blocks both. Successful checks report the original values. The receipt describes verified changes, preserved content, differences and holds. The UI resource is `ui://micromanager/files.html`.
- This is an atomic copy operation per file. A process interruption can leave previously published files in the directory. Stop and reconcile those files before attempting a new session. Use fresh destinations. The in-process duplicate guard does not persist across restarts.
- The [file format limits](host-files.md#file-boundaries) still apply, including unsigned, equal-width integer counts, 8 MiB per file and restricted PDF text. A worker error or unsupported layout requires review. Large plans can exceed the launcher environment or client timeout. Split them inside the same approval boundary.
- Use trusted inputs. The host validates hashes and grants, but cannot establish source ownership or validate the user's business policy. Native rendering in the study was an independent benchmark step. Production deployment still needs the controls in the roadmap.

