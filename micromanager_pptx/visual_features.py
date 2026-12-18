"""Small image statistics computed in the bounded reader. No decoded pictures leave it."""

import math

ACTIONS = ("keep", "replace", "resize", "enhance", "flag")
FEATURES = (
    "coverage",
    "alternative",
    "resize_budget",
    "enhance_allowed",
    "photo",
    "unsafe_geometry",
    "duplicate",
    "megapixels",
    "contrast",
    "entropy",
    "edges",
    "detail",
    "flat",
    "colour",
    "texture",
    "strong_edges",
)


def appearance(image):
    from PIL import Image, ImageChops, ImageFilter, ImageStat

    # Fixed sampling support keeps the CPU cost independent of the target screen.
    small = image.convert("RGBA")
    small.thumbnail((320, 320), Image.Resampling.LANCZOS)
    matte = Image.new("RGB", small.size, "white")
    matte.paste(small, mask=small.getchannel("A"))
    gray = matte.convert("L")
    hist = gray.histogram()
    count = sum(hist)
    entropy = -sum((n / count) * math.log2(n / count) for n in hist if n) / 8
    texture = ImageChops.difference(
        gray, gray.filter(ImageFilter.GaussianBlur(1.0))
    ).histogram()
    edges = ImageChops.difference(gray, ImageChops.offset(gray, 1, 0)).histogram()
    red, green, blue = matte.split()
    chroma = ImageStat.Stat(
        ImageChops.subtract(
            ImageChops.lighter(ImageChops.lighter(red, green), blue),
            ImageChops.darker(ImageChops.darker(red, green), blue),
        )
    ).mean[0]
    return [
        round(min(1, v), 6)
        for v in (
            ImageStat.Stat(gray).stddev[0] / 100,
            entropy,
            sum(edges[8:]) / count * 3,
            sum(texture[10:]) / count * 5,
            sum(texture[:2]) / count,
            chroma / 100,
            sum(i * n for i, n in enumerate(texture)) / count / 12,
            sum(edges[48:]) / count * 5,
        )
    ]


def vector(
    pixels,
    appearance_values,
    coverage,
    alternative,
    shrink,
    enhance,
    photo,
    unsafe,
    duplicate,
):
    return [
        min(coverage, 1.6) / 1.6,
        min(alternative, 1.6) / 1.6,
        shrink / 0.45,
        float(enhance),
        float(photo),
        float(unsafe),
        float(duplicate),
        min(1, math.sqrt(pixels[0] * pixels[1]) / 2000),
        *appearance_values,
    ]


def safe_action(scores, x, margin=0.65):
    """An invalid recommendation or a close vote always goes to the reviewer."""
    if len(scores) != 5 or not all(math.isfinite(s) for s in scores):
        raise ValueError("Invalid action scores")
    first, second = sorted(range(5), key=scores.__getitem__, reverse=True)[:2]
    gap = scores[first] - scores[second]
    ratio, alternative, budget = x[0] * 1.6, x[1] * 1.6, x[2] * 0.45
    unsafe = bool(x[5] or x[6])
    permitted = (
        not unsafe and ratio >= 1 - 1e-6,
        not unsafe and alternative >= 1 - 1e-6,
        not unsafe and 1 - budget - 1e-6 <= ratio < 1,
        not unsafe and bool(x[3] and x[4]) and 0.65 <= ratio < 1,
        True,
    )
    reason = "model"
    if unsafe:
        reason = "drawing_review"
    elif not permitted[first]:
        reason = "policy"
    elif gap < margin:
        reason = "close_vote"
    action = ACTIONS[first] if reason == "model" else "flag"
    if action == "enhance" and permitted[2]:
        # A real scale change keeps the original pixels. Never override an abstention.
        action, reason = "resize", "resize_first"
    return {
        "action": action,
        "vote": ACTIONS[first],
        "basis": reason,
        "margin": round(gap, 3),
    }
