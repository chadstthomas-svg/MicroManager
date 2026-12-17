"""Advisory tools for the local MicroManager MCP."""

import os
from typing import Literal

from pydantic import StrictBool

from .backends import capabilities, policy_review, providers, session
from .hub import artifact
from .model import vector
from .router import Observation, score


def runtime_info() -> dict[str, object]:
    """Check Python architecture, installed local providers, pack availability and dispatch policy. No model downloads."""
    return capabilities()


def review_policy(
    orders: list[dict[str, object]],
    rules: list[dict[str, object]],
    boundaries: list[dict[str, object]],
    pack: Literal["XLSX", "DOCX", "Outlook", "Office"] = "Office",
    runtime: Literal["auto", "json", "onnx", "litert", "gguf"] = "auto",
    apply_feedback: StrictBool = False,
    dated: StrictBool = True,
) -> dict[str, object]:
    """Check supplied orders only. No file, screen, camera, or mailbox access. No editing.
    Each order needs id, unit, usd_cents and days as integers for the two measures, ISO date,
    event such as Ordinary, and statuses mapping each app in the pack to Hold or Clear.
    Rules need source, unit, revision, state, verified and text with explicit date windows.
    For whole-dollar policies without windows set dated=false, omit date, replace usd_cents
    with integer usd and supply boundaries=[].
    Use boundaries=[] without separately verified phrase evidence. Never infer approval.
    Use one app only for a single-app pack. Office requires Excel, Word, PowerPoint and Outlook.
    A proposal requires verification and never grants permission to edit."""
    return policy_review(
        orders, rules, boundaries, pack, runtime, apply_feedback, dated
    )


def score_batch(
    observations: list[Observation], runtime: Literal["auto", "json", "onnx"] = "auto"
) -> dict[str, object]:
    """Score 1 to 256 measured slides. Auto uses the native tree. ONNX verifies each vote and support against the pinned tree. No file or screen access."""
    if not 1 <= len(observations) <= 256:
        raise ValueError("Supply 1 to 256 observations")
    answers = [score(obs) for obs in observations]
    active = [i for i, v in enumerate(answers) if v["tree_used"]]
    if runtime != "onnx" or not active:
        return {
            "results": answers,
            "runtime": "json" if active else "guards",
            "edit_authorized": False,
        }
    import numpy as np

    key = "Office" if os.getenv("MICROMANAGER_SUITE_SLIDES") == "1" else "PPTX"
    raw = artifact(key, "slides.onnx" if key == "Office" else "MicroManager-PPTX.onnx")
    x = np.asarray(
        [vector(observations[i].model_dump()) + [1.0, 0.0] for i in active],
        dtype=np.float64,
    )
    for ep in providers():
        try:
            model = session(raw, ep)
            vote, support = model.run(None, {"features": x})
            if len(vote) != len(active) or len(support) != len(active):
                continue
            if all(
                int(vote[j]) == int(answers[i]["vote"] == "repair")
                and abs(float(support[j]) - answers[i]["leaf_support"]) < 1e-10
                for j, i in enumerate(active)
            ):
                return {
                    "results": answers,
                    "runtime": "onnx",
                    "provider": ep,
                    "verified": len(active),
                    "edit_authorized": False,
                }
        except Exception:  # noqa: BLE001, S112 -- provider plugins throw backend-specific exceptions
            continue
    raise ValueError("No verified ONNX backend for this tree. Try auto.")
