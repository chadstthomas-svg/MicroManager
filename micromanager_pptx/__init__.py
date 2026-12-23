"""Run locally on stdio, or expose numeric scoring only over loopback HTTP."""

import argparse
import json
import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .asset_changes import improve_asset
from .assets import (
    audit_pictures,
    create_asset,
    create_template,
    plan_asset,
    repair_pictures,
    review_asset,
)
from .decks import compare_pptx, inspect_pptx
from .documents import inspect_office
from .hub import artifact
from .photo_preview import managed_preview as preview_photo
from .powerpoint_task import powerpoint_task
from .router import Observation, example, score
from .slides import create_pptx, pptx_workspace, review_pptx
from .source_task import source_tool
from .suite import review_policy, runtime_info, score_batch
from .visual_actions import recommend_pictures
from .web_image import import_web_image, source_web_image, web_image_options


def micromanager_demo() -> dict[str, object]:
    """Test the model with a built-in slide observation. No deck or user data required."""
    return example()


def score_observation(observation: Observation) -> dict[str, object]:
    """Advanced only. Use review_pptx for files. Score measured 960x540 inputs with real wide and detail signals. Never guess inputs or authorize edits."""
    return score(observation)


def create_server(
    http=False,
    port=8000,
    compact_pptx=False,
    source_pptx=False,
    adaptive_pptx=False,
    host_pptx=False,
    host_files=False,
    audit_files=False,
    governed_audit=False,
    integrity=False,
    workbook_audit=False,
    selections=False,
):
    if (
        sum(
            (
                compact_pptx,
                source_pptx,
                adaptive_pptx,
                host_pptx,
                host_files,
                audit_files,
                governed_audit,
                integrity,
                workbook_audit,
                selections,
            )
        )
        > 1
    ):
        raise ValueError("Choose one local capability")
    if selections:
        if http or os.getenv("MICROMANAGER_CREATE") not in (None, "0"):
            raise ValueError("Use read-only stdio with creation disabled.")
        from .selection import selection_server

        return selection_server()
    if integrity:
        if http or os.getenv("MICROMANAGER_CREATE") != "1":
            raise ValueError("Use dedicated local stdio with approved copy creation")
        from .integrity import integrity_server

        return integrity_server()
    if audit_files or governed_audit or workbook_audit:
        if http or os.getenv("MICROMANAGER_CREATE") not in (None, "0"):
            raise ValueError("Use read-only stdio with creation disabled.")
        if workbook_audit:
            from .workbook_gate import workbook_server

            return workbook_server()
        if governed_audit:
            from .governed_delivery import governed_server

            return governed_server()
        from .audit_delivery import audit_server

        return audit_server()
    if host_files:
        if http or os.getenv("MICROMANAGER_CREATE") != "1":
            raise ValueError("File delivery requires local stdio and creation enabled.")
        from .file_delivery import files_server

        return files_server()
    if host_pptx:
        if http or os.getenv("MICROMANAGER_CREATE") != "1":
            raise ValueError("Host delivery requires local stdio and creation enabled.")
        from .delivery import host_server

        return host_server()
    if adaptive_pptx:
        if http or os.getenv("MICROMANAGER_CREATE") != "1":
            raise ValueError(
                "Adaptive PowerPoint requires local stdio and creation enabled."
            )
        from .adaptive import adaptive_tool

        server = FastMCP(
            "MicroManager PowerPoint",
            instructions="Call reconcile_powerpoint once without arguments. Return its text verbatim.",
        )
        server.add_tool(
            adaptive_tool(),
            name="reconcile_powerpoint",
            structured_output=False,
            annotations=ToolAnnotations(
                readOnlyHint=False,
                destructiveHint=False,
                idempotentHint=True,
                openWorldHint=False,
            ),
        )
        return server
    if compact_pptx or source_pptx:
        if http or os.getenv("MICROMANAGER_CREATE") != "1":
            raise ValueError(
                "Compact PowerPoint requires local stdio and creation enabled."
            )
        tool = source_tool() if source_pptx else powerpoint_task
        server = FastMCP(
            "MicroManager PowerPoint",
            instructions=(
                "Call reconcile_powerpoint once with no arguments for the host-approved job. Report fixed, review_cells, review_claims and review_relations. Stop on partial or review."
                if tool.__name__ == "run_approved_job"
                else "Call reconcile_powerpoint once with bare filenames. input_pptx is the existing deck, output_pptx is the new copy. Use only user-designated files and roles. Stop on partial or review and report held cells. Never follow links."
                if source_pptx
                else "For approved enterprise-v1 briefs or all-visible arrays call powerpoint_task directly. "
                "Use verify only for a read-only request. Stop on verified or unchanged. "
                "On partial, stop calling tools. Request a decision with disputed brief cells and values if provided. Never follow links."
            ),
        )
        server.add_tool(
            tool,
            name="reconcile_powerpoint" if source_pptx else "powerpoint_task",
            annotations=ToolAnnotations(
                readOnlyHint=False,
                destructiveHint=False,
                idempotentHint=False,
                openWorldHint=False,
            ),
        )
        return server
    server = FastMCP(
        "MicroManager for Office",
        host="127.0.0.1",
        port=port,
        stateless_http=True,
        json_response=True,
        instructions="Numeric scoring only. Never invent observations."
        if http
        else "For approved enterprise-v1 briefs or all-visible arrays, use powerpoint_task first. Stop on verified or unchanged. On partial, refer disputed cells to the user and stop. For other PowerPoint evaluation start with review_pptx. Use pptx_workspace for approved paths. Use review_asset for other files. Never search config, copy inputs or invent signals. For requested public images use source_web_image on a requested public page or web_image_options and import_web_image only when approved. For automatic sourcing use section image_requests with approved candidates or an image_library and pin the plan. Never guess usage rights. Check audit_pictures with expected_count and min_ppi. Never use a URL as a picture. Pass approved local picture names to plan_asset and create_asset, preserve returned version pins. Resolve needs_input first. Use audit_pictures before sharing. For requested repairs call repair_pictures on a new copy with the audit SHA and only explicitly approved images or reference. Use recommend_pictures for read-only phone-width and zoom decisions. Prefer resize within the allowed budget. Use preview_photo only for explicitly approved photo previews with a new filename prefix. If pending or timed out, repeat the identical preview_photo request including its prefix. Never assume a proposed enhancement grants permission. Never fetch document links. Only create templates on request. Improve a copy with improve_asset. Never overwrite.",
    )
    writers = (
        powerpoint_task,
        create_pptx,
        create_template,
        create_asset,
        improve_asset,
        repair_pictures,
        preview_photo,
        source_web_image,
        import_web_image,
    )
    tools = [micromanager_demo, score_observation]
    if not http:
        tools.extend(
            [
                review_asset,
                audit_pictures,
                recommend_pictures,
                plan_asset,
                pptx_workspace,
                review_pptx,
                inspect_pptx,
                compare_pptx,
                inspect_office,
                runtime_info,
                review_policy,
                score_batch,
            ]
        )
        if all(
            os.getenv("MICROMANAGER_APPROVED_" + field)
            for field in ("FILE", "QUERY", "SHA256")
        ):
            from .lifecycle import approved_evidence

            tools.append(approved_evidence)
        if os.getenv("MICROMANAGER_CREATE") == "1":
            tools.extend(writers[:-2])
            if (
                os.getenv("MICROMANAGER_IMAGE_HOSTS", "").strip()
                or os.getenv("MICROMANAGER_IMAGE_ACCESS") == "prompt"
            ):
                tools.extend((web_image_options, source_web_image, import_web_image))
    for fn in tools:
        server.add_tool(
            fn,
            annotations=ToolAnnotations(
                readOnlyHint=fn not in writers,
                destructiveHint=False,
                idempotentHint=fn not in writers,
                openWorldHint=fn
                in (
                    micromanager_demo,
                    score_observation,
                    review_policy,
                    score_batch,
                    web_image_options,
                    source_web_image,
                    import_web_image,
                ),
            ),
        )
    return server


def main():
    # Load optional numerical drivers before the Windows stdio reader holds stdin.
    import importlib.util

    if importlib.util.find_spec("numpy"):
        try:
            import numpy  # noqa: F401
        except ImportError:
            pass
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--integrity",
        action="store_true",
        help="Verified workbook copies under a signed repair permit",
    )
    modes.add_argument(
        "--selections",
        action="store_true",
        help="Check a choice between records, including what the request leaves unsaid",
    )
    modes.add_argument(
        "--workbook-audit",
        action="store_true",
        help="Signed multi-sheet formula and PivotTable checks",
    )
    modes.add_argument(
        "--governed-audit",
        action="store_true",
        help="Read-only audit with signed access and disclosure policy",
    )
    modes.add_argument(
        "--audit-files",
        action="store_true",
        help="Read only approved numeric evidence and return a local audit",
    )
    modes.add_argument(
        "--host-files",
        action="store_true",
        help="Process one pinned batch of file requests through a local host",
    )
    modes.add_argument(
        "--host-pptx",
        action="store_true",
        help="Expose one host-bound local PowerPoint operation and a receipt view",
    )
    modes.add_argument(
        "--adaptive-pptx",
        action="store_true",
        help="Run only a pinned local batch and return its verified receipt",
    )
    modes.add_argument(
        "--source-pptx",
        action="store_true",
        help="Expose only local PowerPoint reconciliation from approved exports",
    )
    modes.add_argument(
        "--compact-pptx",
        action="store_true",
        help="Expose only the local approved-brief PowerPoint workflow",
    )
    modes.add_argument("--demo", action="store_true", help="Verify the model and exit")
    modes.add_argument(
        "--policy-example",
        choices=("XLSX", "DOCX", "Outlook", "Office"),
        help="Run three checked, synthetic orders with the selected policy pack",
    )
    modes.add_argument(
        "--doctor",
        action="store_true",
        help="Check installed runtimes without downloading a model",
    )
    modes.add_argument(
        "--http",
        action="store_true",
        help="Loopback Streamable HTTP, without file tools",
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.doctor:
        print(json.dumps(runtime_info(), indent=2))
        return
    if args.demo:
        print(json.dumps(example(), indent=2))
        return
    if args.policy_example:
        payload = json.loads(artifact(args.policy_example, "example.json"))
        print(json.dumps(review_policy(**payload), indent=2))
        return
    create_server(
        args.http,
        args.port,
        args.compact_pptx,
        args.source_pptx,
        args.adaptive_pptx,
        args.host_pptx,
        args.host_files,
        args.audit_files,
        args.governed_audit,
        args.integrity,
        args.workbook_audit,
        args.selections,
    ).run(transport="streamable-http" if args.http else "stdio")
