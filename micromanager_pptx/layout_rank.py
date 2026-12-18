"""Opt-in pairwise layout ranking. The package never learns from client traffic."""

import hashlib
import json
import math
import os
from pathlib import Path

from .asset_writer import content, table_points

FEATURES = (
    "body_legibility",
    "title_legibility",
    "contrast",
    "hierarchy",
    "row_pairs",
    "alignment",
    "slot_usage",
    "table_usage",
    "table_type",
    "picture_fit",
    "collision",
    "outside",
    "tiny_type",
    "low_contrast",
    "text_density",
    "margin",
)
SCHEMA = "mm-layout-pairwise-1"


def luminance(color):
    vals = [int(color[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return sum(
        w * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        for w, v in zip((0.2126, 0.7152, 0.0722), vals)
    )


def contrast(s, page):
    a, b = sorted([luminance(s["fg"]), luminance(s.get("fill") or page["background"])])
    return (b + 0.05) / (a + 0.05)


def overlaps(a, b):
    return all(
        min(a[x] + a[w], b[x] + b[w]) - max(a[x], b[x]) > 2
        for x, w in (("x", "w"), ("y", "h"))
    )


def features(page, section):
    """Position-independent measurements from the prepared layout. No words or IDs."""
    slots = page["slots"]
    text = []
    used = []
    extra = 0
    table_use = table_type = picture = 1.0
    for s, v in zip(slots, content(page, section), strict=True):
        if s["role"] in ("body", "title"):
            if not v:
                extra += 1
                continue
            text.append((s, v))
        elif s["role"] == "table" and section.rows:
            table_use = (
                len(section.rows)
                * max(map(len, section.rows))
                / (s["rows"] * s["cols"])
            )
            table_type = table_points(s) / 16
        elif "image" in s:
            im = s["image"]
            ratio = im.width * s["h"] / (im.height * s["w"])
            picture = min(picture, ratio, 1 / ratio)
        else:
            continue
        used.append(s)
    fonts = [min(s["size"], s["h"] * 0.72) for s, v in text]
    title = fonts[0] if fonts and section.title else 32.0
    body = fonts[1:] if section.title else fonts
    ratio = min((contrast(s, page) for s, v in text), default=7.0)
    pairs = []
    if section.fields and len(section.fields) % 2 == 0:
        fields = [s for s, _ in text[-len(section.fields) :]]
        pairs = list(zip(fields[::2], fields[1::2]))
    rows = sum(
        a["x"] + a["w"] <= b["x"] + 2
        and abs(a["y"] - b["y"]) <= 0.4 * min(a["h"], b["h"])
        for a, b in pairs
    )
    aligned = bool(pairs) and all(
        abs(a["x"] - pairs[0][0]["x"]) < 5 and abs(b["x"] - pairs[0][1]["x"]) < 5
        for a, b in pairs
    )
    overlap = any(overlaps(s, t) for i, s in enumerate(used) for t in used[i + 1 :])
    margin = min(
        (
            min(
                s["x"] / page["width"],
                s["y"] / page["height"],
                1 - (s["x"] + s["w"]) / page["width"],
                1 - (s["y"] + s["h"]) / page["height"],
            )
            for s in used
        ),
        default=0.05,
    )
    density = max(
        (
            min(1.0, len(v) * f * f * 0.5 / (s["w"] * s["h"]))
            for (s, v), f in zip(text, fonts)
        ),
        default=0.0,
    )
    return tuple(
        float(x)
        for x in (
            min(1.0, min(body, default=24) / 24),
            min(1.0, title / 34),
            min(1.0, ratio / 7),
            min(1.0, max(0.0, title - max(body, default=0)) / 10),
            rows / max(1, len(pairs)),
            aligned,
            len(used) / max(1, len(used) + extra),
            table_use,
            table_type,
            picture,
            overlap,
            margin < -0.001,
            min(body, default=24) < 16,
            ratio < 4.5,
            density,
            min(1.0, max(0.0, margin / 0.04)),
        )
    )


def read_model(path, pin):
    if not path or not pin or not Path(path).is_absolute():
        raise ValueError("Local pinned weights required")
    with Path(path).open("rb") as f:
        data = f.read(16385)
    if len(data) > 16384 or hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Unexpected model digest")
    model = json.loads(data)
    if (
        not isinstance(model, dict)
        or model.get("schema") != SCHEMA
        or model.get("features") != list(FEATURES)
    ):
        raise ValueError("Unexpected layout schema")
    w = model.get("weights")
    if (
        not isinstance(w, list)
        or len(w) != len(FEATURES)
        or not all(type(x) in (int, float) and -32 <= x <= 32 for x in w)
    ):
        raise ValueError("Invalid model weights")
    return tuple(w)


def configured():
    key = "MICROMANAGER_LAYOUT_MODEL"
    path = os.getenv(key)
    if not path:
        return None
    try:
        return read_model(path, os.getenv(key + "_SHA256"))
    except (ValueError, OSError, RecursionError):
        return ()


def score(x, w):
    return math.fsum(a * b for a, b in zip(x, w, strict=True))


def choose(xs, scores, base):
    """Only change a rule decision with a clear margin. Never increase geometric hazards."""
    if len(scores) != len(xs) or not all(math.isfinite(v) for v in scores):
        raise ValueError("Invalid layout scores")
    safe = [
        i
        for i, x in enumerate(xs)
        if all(x[k] <= xs[base][k] for k in (10, 11, 12, 13))
    ]
    order = sorted(safe, key=lambda i: (-scores[i], i))
    first = order[0]
    if first == base or len(order) < 2:
        return base, "agreement" if first == max(
            range(len(scores)), key=scores.__getitem__
        ) else "protected"
    # A close runner-up is not evidence for a much worse rule choice. Require
    # a clear improvement over the original choice, then prefer an exact grid.
    if scores[first] - scores[base] < 0.15:
        return base, "uncertain"
    near = [
        i
        for i in order
        if scores[first] - scores[i] < 0.15 and scores[i] - scores[base] >= 0.15
    ]
    return max(near, key=lambda i: (xs[i][7], scores[i], -i)), "reranked"
