"""Distortion classification and conservative preflight of photo candidates."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

LABELS = ("clean", "jpeg", "blur", "mixed")
MODEL_SHA = "e23c9af4e92031e0e5485f1530f196793e85bfcccedcd9eaf2d3635d73ea4942"
# The minimum is fixed before evaluating held-out scenes. These scores are
# tree votes, not calibrated probabilities or proof of perceptual improvement.
MIN_SUPPORT = 0.80


def luma(x):
    import numpy as np

    a = np.asarray(x, dtype=np.float32)
    return (
        a
        if a.ndim == 2
        else (a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114)
    )


def describe(image):
    """Work on native pixels, retaining the original 8x8 grid alignment."""
    import numpy as np

    y = luma(
        image.crop((0, 0, min(384, image.width), min(384, image.height))).convert("RGB")
    )
    if min(y.shape) < 32:
        return []

    def axis(x):
        g = np.diff(x, axis=1)
        a = np.abs(g)
        g2 = np.abs(np.diff(g, axis=1))
        inner = a[:, np.arange(a.shape[1]) % 8 != 7]
        between = a[:, 7::8]
        ratio = between.mean() / (0.1 + inner.mean())
        relative = (np.minimum(between, 4).mean() + 0.1) / (
            0.1 + np.minimum(inner, 4).mean()
        )
        return np.asarray(
            [
                a.mean(),
                a.std(),
                (a < 0.6).mean(),
                (a > 12).mean(),
                g2.mean() / (a.mean() + 0.02),
                np.abs(np.diff(g, n=2, axis=1)).mean() / (g2.mean() + 0.02),
                ratio,
                relative,
                (between > 2).mean() - (inner > 2).mean(),
                np.minimum(a, 3).mean() / (0.1 + a.mean()),
            ]
        )

    measures = (axis(y) + axis(y.T)) * 0.5
    h, w = y.shape
    blocks = (
        y[: h // 8 * 8, : w // 8 * 8]
        .reshape(h // 8, 8, w // 8, 8)
        .transpose(0, 2, 1, 3)
        .reshape(-1, 8, 8)
    )
    k = np.arange(8, dtype=np.float32)
    dct = 0.5 * np.cos((2 * k + 1) * k[:, None] * (np.pi / 16))
    dct[0] /= np.sqrt(2)
    coeff = np.abs(dct @ blocks @ dct.T)
    band = k + k[:, None]
    result = [*measures, float(y.std())]
    for lo, hi in ((1, 2), (3, 5), (6, 8), (9, 14)):
        values = coeff[:, (band >= lo) & (band <= hi)]
        result.extend(
            [
                (values < 1.2).mean(),
                (values > 3).mean(),
                values.mean(),
                np.minimum(5, values).mean(),
            ]
        )
    return [float(v) for v in result]


def candidate_features(base, pixels, signals, channel):
    import numpy as np

    a, b = luma(base), luma(pixels)
    delta = np.abs(a - b)

    def edges(im):
        return np.abs(np.diff(im, axis=0)).mean() + np.abs(np.diff(im, axis=1)).mean()

    def high(im):
        return np.abs(
            4 * im[1:-1, 1:-1]
            - im[:-2, 1:-1]
            - im[2:, 1:-1]
            - im[1:-1, :-2]
            - im[1:-1, 2:]
        ).mean()

    return [
        *signals,
        float(channel),
        float(delta.mean()),
        float(delta.std()),
        float((delta > 0.49).mean()),
        float((delta >= 8).mean()),
        float((edges(b) + 0.1) / (edges(a) + 0.1)),
        float((high(b) + 0.1) / (high(a) + 0.1)),
        float(((b < 1) | (b > 254)).mean() - ((a < 1) | (a > 254)).mean()),
    ]


@lru_cache(maxsize=1)
def weights():
    data = Path(__file__).with_name("artifact_trees.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != MODEL_SHA:
        raise ValueError("Unverified artifact model")
    return json.loads(data)


def scores(trees, row):
    if not all(math.isfinite(v) for v in row):
        raise ValueError("Invalid measured values")
    votes = []
    for tree in trees:
        node = 0
        while tree[node][0] >= 0:
            col, threshold, left, right = tree[node]
            node = left if row[col] <= threshold else right
        votes.append(tree[node][1:])
    return [sum(column) / len(trees) for column in zip(*votes, strict=True)]


def classify(signals):
    if not signals:
        return {"defect": "unknown", "support": 0.0}
    votes = scores(weights()["type"], signals)
    idx = max(range(len(votes)), key=votes.__getitem__)
    return {"defect": LABELS[idx], "support": round(votes[idx], 5)}


def gate(signals, base, pixels, classification, channel):
    """Never consult the clean reference here. Optional paired checks are a separate veto."""
    if not signals or classification["defect"] in ("clean", "unknown"):
        return {"accepted": False, "reason": "no_clear_defect"}
    row = candidate_features(base, pixels, signals, channel)
    support = scores(weights()["quality"], row)[1]
    # Unpack by the same named measures for either head, independent of its index.
    _, mean_change, _, changed_fraction, _, _, high_gain, clipped_fraction = row[
        len(signals) :
    ]
    reason = "predicted_gain"
    if classification["support"] < 0.5:
        reason = "ambiguous_defect"
    elif changed_fraction < 0.005 or mean_change < 0.015:
        reason = "negligible_change"
    elif clipped_fraction > 0.015 or high_gain > 2.1:
        reason = "clipping_or_ringing"
    elif support < MIN_SUPPORT:
        reason = "quality_risk"
    return {
        "accepted": reason == "predicted_gain",
        "reason": reason,
        "quality_support": round(support, 5),
    }


def reference_metrics(reference, pixels):
    """Float64 RGB PSNR and mean 7x7 sample SSIM. Use only registered, aligned pixels."""
    import numpy as np

    if reference.shape != pixels.shape or min(pixels.shape[:2]) < 7:
        raise ValueError("Reference and target dimensions must match")
    x, y = reference.astype(np.float64), pixels.astype(np.float64)

    def mean(a):
        v = np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0), (0, 0)))
        return (v[7:, 7:] - v[:-7, 7:] - v[7:, :-7] + v[:-7, :-7]) / 49

    u, v = mean(x), mean(y)
    vx = (mean(x * x) - u * u) * (49 / 48)
    vy = (mean(y * y) - v * v) * (49 / 48)
    cov = (mean(x * y) - u * v) * (49 / 48)
    a, b = 2.55**2, 7.65**2
    ssim = (
        (2 * u * v + a) * (2 * cov + b) / ((u * u + v * v + a) * (vx + vy + b))
    ).mean()
    mse = float(np.mean((x - y) ** 2))
    return {
        "psnr_db": round(10 * math.log10(255**2 / max(mse, 1e-12)), 6),
        "ssim": round(float(ssim), 8),
    }


def veto(decision, old, new):
    """A clean reference can veto a predicted improvement, never authorize one."""
    if new["psnr_db"] <= old["psnr_db"] or new["ssim"] <= old["ssim"]:
        return {**decision, "accepted": False, "reason": "reference_no_gain"}
    return decision.copy()
