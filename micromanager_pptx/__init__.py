"""Run locally on stdio, or expose numeric scoring only over loopback HTTP."""

import argparse
import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .decks import compare_pptx, inspect_pptx
from .router import Observation, example, score


def micromanager_demo() -> dict[str, object]:
    """Test the model with a built-in slide observation. No deck or user data required."""
    return example()


def score_observation(observation: Observation) -> dict[str, object]:
    """Score a measured 960x540 observation with real wide and detail signals. Never guess inputs or authorize edits."""
    return score(observation)


def create_server(http=False, port=8000):
    server = FastMCP(
        "MicroManager-PPTX",
        host="127.0.0.1",
        port=port,
        stateless_http=True,
        json_response=True,
        instructions="Read-only PowerPoint checks. Use real observations only. A vote is advisory.",
    )
    tools = [micromanager_demo, score_observation]
    if not http:
        tools.extend([inspect_pptx, compare_pptx])
    for fn in tools:
        server.add_tool(
            fn,
            annotations=ToolAnnotations(
                readOnlyHint=True,
                destructiveHint=False,
                idempotentHint=True,
                openWorldHint=fn in (micromanager_demo, score_observation),
            ),
        )
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="Verify the model and exit")
    modes.add_argument(
        "--http",
        action="store_true",
        help="Loopback Streamable HTTP, without file tools",
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(example(), indent=2))
        return
    create_server(args.http, args.port).run(
        transport="streamable-http" if args.http else "stdio"
    )
