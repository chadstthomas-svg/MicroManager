"""Run locally on stdio, or expose numeric scoring only over loopback HTTP."""

import argparse
import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .decks import compare_pptx, inspect_pptx
from .documents import inspect_office
from .hub import artifact
from .router import Observation, example, score
from .suite import review_policy, runtime_info, score_batch


def micromanager_demo() -> dict[str, object]:
    """Test the model with a built-in slide observation. No deck or user data required."""
    return example()


def score_observation(observation: Observation) -> dict[str, object]:
    """Score a measured 960x540 observation with real wide and detail signals. Never guess inputs or authorize edits."""
    return score(observation)


def create_server(http=False, port=8000):
    server = FastMCP(
        "MicroManager for Office",
        host="127.0.0.1",
        port=port,
        stateless_http=True,
        json_response=True,
        instructions="Read-only Office checks. Use approved inputs only. A recommendation never authorizes an edit.",
    )
    tools = [micromanager_demo, score_observation]
    if not http:
        tools.extend(
            [
                inspect_pptx,
                compare_pptx,
                inspect_office,
                runtime_info,
                review_policy,
                score_batch,
            ]
        )
    for fn in tools:
        server.add_tool(
            fn,
            annotations=ToolAnnotations(
                readOnlyHint=True,
                destructiveHint=False,
                idempotentHint=True,
                openWorldHint=fn
                in (micromanager_demo, score_observation, review_policy, score_batch),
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
