"""Local defect classes and predicted improvement from the input and proposed pixels only."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from .artifact_policy import LABELS, candidate_features, describe, scores
from .quality_features import native_row
from .region_policy import strengths

PIN = "0414aa03d87625942c2145055c6c3a83a488e28c1cb8e6d70e78e72e6cd00519"


@lru_cache(maxsize=1)
def weights():
    raw = Path(__file__).with_name("local_trees.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("Local quality model digest mismatch")
    return json.loads(raw)


def locate(native, width, height):
    """Partition the target evenly. Align native evidence with JPEG block boundaries."""
    nx, ny = max(1, round(width / 128)), max(1, round(height / 128))
    cells = []
    for j in range(ny):
        for i in range(nx):
            x, y = round(width * i / nx), round(height * j / ny)
            r, b = round(width * (i + 1) / nx), round(height * (j + 1) / ny)
            box = (
                int(x * native.width / width) // 8 * 8,
                int(y * native.height / height) // 8 * 8,
                math.ceil(r * native.width / width),
                math.ceil(b * native.height / height),
            )
            crop = native.crop(box)
            features = describe(crop)
            row = native_row(crop, features) if features else []
            votes = scores(weights()["defect"], row) if row else []
            label = LABELS[votes.index(max(votes))] if votes else "unknown"
            cells.append(((x, y, r, b), features, row, label, max(votes, default=0.0)))
    return (nx, ny), cells


def local_restore(base, heads, locations, protected):
    import numpy as np

    mask, fade, report = protected
    (nx, ny), cells = locations
    height, width = base.shape[:2]
    if len(heads) != 2 or any(x.shape != base.shape for x in heads):
        raise ValueError("Expected two aligned restoration outputs")
    result = base.copy()
    records = []
    accepted = []
    support = []
    for index, ((x, y, r, b), signals, row, label, confidence) in enumerate(cells):
        info = {"defect": label, "support": round(confidence, 4), "apply": False}
        records.append(info)
        if label in ("clean", "unknown") or confidence < 0.55:
            continue
        patch = np.s_[y:b, x:r]
        original = base[patch]
        channel = int(label == "jpeg")
        candidate = heads[channel][patch]
        gain = 1.0
        if channel:
            gain = min(
                1.0,
                max(
                    0.0,
                    scores(
                        strengths(), candidate_features(original, candidate, signals, 1)
                    )[0],
                ),
            )
        delta = candidate.astype("f") - original
        scaled = (
            np.rint(original.astype("f") + gain * delta).clip(0, 255).astype("uint8")
        )
        features = candidate_features(original, scaled, row, channel)
        prob = scores(weights()["gain"], features)[1]
        info.update(gain_vote=round(prob, 5), strength=round(gain, 4))
        _, mean, _, fraction, _, _, high, clipped = features[len(row) :]
        if (
            prob < weights()["threshold"]
            or fraction < 0.005
            or mean < 0.015
            or high > 2.1
            or clipped > 0.015
        ):
            continue
        # Taper inside each internal boundary. No correction can leak into a held cell.
        dx = np.ones(r - x, "f")
        dy = np.ones(b - y, "f")
        ramp = np.arange(1, 7, dtype="f") / 7
        if x:
            dx[:6] = ramp
        if y:
            dy[:6] = ramp
        if r < width:
            dx[-6:] = ramp[::-1]
        if b < height:
            dy[-6:] = ramp[::-1]
        factor = fade[patch] * dx[None, :] * dy[:, None] * gain
        proposal = (
            np.rint(original.astype("f") + delta * factor[..., None])
            .clip(0, 255)
            .astype("uint8")
        )
        if not np.any(original != proposal):
            continue
        result[patch] = proposal
        info["apply"] = True
        accepted.append(index + 1)
        support.append(prob)
    if not np.array_equal(result[mask], base[mask]):
        raise ValueError("Protected pixel changed")
    ratio = float(np.count_nonzero(np.any(result != base, axis=2))) / (width * height)
    reason = "predicted_gain"
    if not accepted:
        reason = "no_supported_region"
    elif ratio < 0.005:
        reason = "negligible_change"
    elif len(accepted) == 1 and len(cells) > 1 and min(support) < 0.95:
        reason = "isolated_weak_evidence"
    info = {
        **report,
        "grid": [nx, ny],
        "cells": records,
        "applied": accepted,
        "protected_changed": 0,
    }
    decision = {
        "accepted": reason == "predicted_gain",
        "reason": reason,
        "basis": "local_prediction",
        "quality_support": round(min(support, default=0.0), 5),
        "changed_fraction": round(ratio, 6),
    }
    return result, info, decision


def require_support(decision, regions):
    """Veto weak spatial support when no aligned, approved reference is available."""
    if not decision["accepted"]:
        return decision
    cells = regions["cells"]
    detail = sum(c["apply"] and c["defect"] in ("blur", "mixed") for c in cells)
    # A gain vote on compressed texture alone can mask a loss of structure.
    # Corroborate across at least half the image and two independent locations.
    required = max(2, math.ceil(len(cells) / 2))
    checked = {**decision, "detail_regions": detail, "required_regions": required}
    if detail < required:
        checked.update(accepted=False, reason="needs_reference_or_review")
    return checked
