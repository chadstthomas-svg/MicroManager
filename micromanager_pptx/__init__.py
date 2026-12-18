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
from .router import Observation, example, score
from .slides import create_pptx, pptx_workspace, review_pptx
from .suite import review_policy, runtime_info, score_batch
from .visual_actions import recommend_pictures
from .web_image import import_web_image, source_web_image, web_image_options


def micromanager_demo() -> dict[str, object]:
    """Test the model with a built-in slide observation. No deck or user data required."""
    return example()


def score_observation(observation: Observation) -> dict[str, object]:
    """Advanced only. Use review_pptx for files. Score measured 960x540 inputs with real wide and detail signals. Never guess inputs or authorize edits."""
    return score(observation)


def create_server(http=False, port=8000):
    server = FastMCP(
        "MicroManager for Office",
        host="127.0.0.1",
        port=port,
        stateless_http=True,
        json_response=True,
        instructions="Numeric scoring only. Never invent observations."
        if http
        else "For PowerPoint evaluation start with review_pptx. Use pptx_workspace for approved paths. Use review_asset for other files. Never search config, copy inputs or invent signals. For requested public images use source_web_image on a requested public page or web_image_options and import_web_image only when approved. For automatic sourcing use section image_requests with approved candidates or an image_library and pin the plan. Never guess usage rights. Check audit_pictures with expected_count and min_ppi. Never use a URL as a picture. Pass approved local picture names to plan_asset and create_asset, preserve returned version pins. Resolve needs_input first. Use audit_pictures before sharing. For requested repairs call repair_pictures on a new copy with the audit SHA and only explicitly approved images or reference. Use recommend_pictures for read-only phone-width and zoom decisions. Prefer resize within the allowed budget. Use preview_photo only for explicitly approved photo previews with a new filename prefix. If pending or timed out, repeat the identical preview_photo request including its prefix. Never assume a proposed enhancement grants permission. Never fetch document links. Only create templates on request. Improve a copy with improve_asset. Never overwrite.",
    )
    writers = (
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
    create_server(args.http, args.port).run(
        transport="streamable-http" if args.http else "stdio"
    )
