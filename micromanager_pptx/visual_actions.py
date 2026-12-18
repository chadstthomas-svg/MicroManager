"""Advisory picture actions. Source verification and permission gates always run locally."""

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .assets import _worker, check_version, source_data, suffix
from .decks import folder
from .lifecycle import digest, snapshot
from .picture_sources import DisplayTarget, NeedInput, Source, option
from .visual_features import ACTIONS, FEATURES, safe_action, vector

WEIGHTS_SHA256 = "fdc6b00c730ad13db76b1f95e474e9d7ce4dea1f693f5caf3c791d08ef49531d"


class PicturePolicy(BaseModel):
    """One 1-based drawing. Only supply an alternative explicitly approved for this position."""

    model_config = ConfigDict(extra="forbid", strict=True)
    position: int = Field(ge=1, le=128)
    kind: Literal["photo", "graphic", "unknown"] = "unknown"
    allow_enhance: bool = False
    allow_repeat: bool = False
    max_shrink: float = Field(default=0.20, ge=0, le=0.45)
    alternative: Source | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.alternative and not self.alternative.sha256:
            raise ValueError("A replacement requires the approved source SHA-256.")
        if self.allow_enhance and self.kind != "photo":
            raise ValueError("Only confirmed photographs support enhancement review.")
        return self


@lru_cache(maxsize=1)
def weights():
    content = Path(__file__).with_name("visual_weights.json").read_bytes()
    if digest(content) != WEIGHTS_SHA256:
        raise ValueError("Unverified picture model")
    model = json.loads(content)
    if tuple(model["features"]) != FEATURES or tuple(model["actions"]) != ACTIONS:
        raise ValueError("Incompatible picture model")
    return [(list(zip(*matrix, strict=True)), bias) for matrix, bias in model["layers"]]


def score(x):
    """Reference CPU implementation of the exported 1x1 convolutions."""
    for i, (columns, bias) in enumerate(weights()):
        x = [
            b + sum(a * c for a, c in zip(x, column, strict=True))
            for column, b in zip(columns, bias, strict=True)
        ]
        if i < 2:
            x = [max(0, a) for a in x]
    return x


def assess(rows, source_sha256):
    return [safe_action(score(x), x) for x in rows], {
        "runtime": "local_cpu",
        "model_sha256": WEIGHTS_SHA256,
        "features_sha256": digest(
            json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
        ),
    }


def recommend_pictures(
    source: Annotated[
        str,
        Field(
            description="Plain approved filename, for example Report.pptx. Never a JSON object or a serialized object."
        ),
    ],
    displays: list[DisplayTarget],
    policies: list[PicturePolicy] | None = None,
    expected_count: int | None = None,
    min_ppi: int = 1,
) -> dict[str, object]:
    """Read-only experimental image recommendations for a PPTX, DOCX or PDF. Pass physical fitted page_width_px and zoom for each display. Actions are keep, replace with an approved pinned alternative, resize the frame, consider enhancement of an allowed photo, or flag for review. No edits or downloads. A flag overrides any proposed edits."""
    if source.lstrip().startswith(("{", "[")):
        raise ValueError(
            "Pass source as a plain filename such as Report.pptx. Only alternative uses a file object."
        )
    kind = suffix(source)
    if (
        kind not in ("pptx", "docx", "pdf")
        or not 1 <= len(displays) <= 12
        or not 1 <= min_ppi <= 1200
    ):
        raise ValueError(
            "Use PPTX, DOCX or PDF with 1–12 displays and a valid PPI floor."
        )
    policies = policies or []
    by_id = {r.position: r for r in policies}
    if len(by_id) != len(policies) or sum(bool(r.alternative) for r in policies) > 16:
        raise ValueError(
            "Provide distinct positions and up to 16 approved alternatives."
        )
    if expected_count is not None and not 0 <= expected_count <= 128:
        raise ValueError("Check the expected picture count.")
    data = source_data(source)
    sha = digest(data)
    report = _worker(data, "visual-" + kind, min_ppi)
    check_version(source, data)
    rows = report.get("placements", [])
    base = {
        "sha256": sha,
        "writes": 0,
        "experimental": True,
        "limits": "Review suggestions only. Check intended content, provenance and visual fidelity independently.",
    }
    if (
        not rows
        or (expected_count is not None and len(rows) != expected_count)
        or any(n > len(rows) for n in by_id)
    ):
        return {
            **base,
            "status": "review",
            "action": "flag",
            "reason": "Missing, unsupported or unexpected drawings. Audit before making changes.",
        }
    if len(rows) * len(displays) > 384:
        raise ValueError("Use fewer display profiles per request.")
    features = []
    instructions = []
    versions = {}
    for row in rows:
        n = row["position"]
        policy = by_id.get(n, PicturePolicy(position=n))
        alternative = None
        if policy.alternative:
            try:
                alternative = option(policy.alternative)
            except NeedInput:
                return {
                    **base,
                    "status": "review",
                    "action": "flag",
                    "position": n,
                    "reason": "Approved replacement unavailable or changed.",
                }
            versions[policy.alternative.file] = alternative.record["source_sha256"]
        pixels = row["pixels"]
        for index, display in enumerate(displays, 1):
            measured = display.check(row)
            target = measured.get("required_pixels")
            unsafe = not target or any(
                f in row["flags"] for f in ("crop", "geometry_unverified", "distortion")
            )
            repeat = bool(row.get("duplicate_of") and not policy.allow_repeat)
            item = {"position": n, "display": index}
            if policy.kind == "photo":
                item["artifact"] = row.get(
                    "artifact", {"defect": "unknown", "support": 0.0}
                )
            if target:
                target = [
                    max(1, v, math.ceil(pt * min_ppi / 72 - 0.001))
                    for v, pt in zip(target, row["size_pt"], strict=True)
                ]
                item["required_pixels"] = target
            coverage = (
                min(a / b for a, b in zip(pixels, target, strict=True)) if target else 0
            )
            alt = 0
            if alternative and target:
                w, h = alternative.fingerprint[0]
                if abs(w * pixels[1] / h / pixels[0] - 1) <= 0.02:
                    alt = min(w / target[0], h / target[1])
            features.append(
                vector(
                    pixels,
                    row["appearance"],
                    coverage,
                    alt,
                    policy.max_shrink,
                    policy.allow_enhance,
                    policy.kind == "photo",
                    unsafe,
                    repeat,
                )
            )
            instructions.append(item)
    decisions, model = assess(features, sha)
    for item, d, x in zip(instructions, decisions, features, strict=True):
        item["action"] = d["action"]
        if d["basis"] != "model":
            item["reason"] = d["basis"]
        if d["action"] == "resize":
            item["max_frame_percent"] = math.floor(x[0] * 160 + 1e-8)
        elif d["action"] == "replace":
            item["replacement_sha256"] = by_id[item["position"]].alternative.sha256
        elif d["action"] == "enhance":
            artifact = item.get("artifact", {})
            if (
                artifact.get("defect") in ("clean", "unknown")
                or artifact.get("support", 0) < 0.5
            ):
                item.update(action="flag", reason="no_clear_defect")
            else:
                item["review_enhancement"] = True
                item["candidate"] = "jpeg" if artifact["defect"] == "jpeg" else "detail"
    for name, pin in versions.items():
        if digest(snapshot(folder(), name)) != pin:
            raise ValueError("Replacement changed during evaluation")
    check_version(source, data)
    return {
        **base,
        **model,
        "status": "review"
        if any(r["action"] != "keep" for r in instructions)
        else "keep",
        "placements": len(rows),
        "recommendations": instructions,
    }
