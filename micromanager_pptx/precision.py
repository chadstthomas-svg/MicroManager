"""Reference-free checks for block boundaries and localized optical blur."""

from .selective import evidence, mean_box, selective_restore


def quantization(gray):
    """Look for periodic AC coefficients on the aligned luminance block grid."""
    import numpy as np

    h, w = gray.shape
    if min(w, h) < 64:
        return None
    blocks = (
        gray[: h // 8 * 8, : w // 8 * 8]
        .reshape(h // 8, 8, w // 8, 8)
        .transpose(0, 2, 1, 3)
    )
    k = np.arange(8, dtype="f")
    dct = 0.5 * np.cos((2 * k + 1) * k[:, None] * (np.pi / 16))
    dct[0] /= np.sqrt(2)
    coeff = abs(dct[:3] @ blocks @ dct[:3].T)
    # Index of the quality scale is unknown. Test several independent AC bands.
    bands = coeff[..., [0, 1, 1, 0, 2, 2], [1, 0, 1, 2, 0, 1]]
    steps = np.rint(np.arange(0.65, 4.01, 0.01)[:, None] * [11, 12, 12, 10, 14, 13])
    score = []
    for i in range(6):
        col = bands[..., i].ravel()
        usable = col[col >= 6]
        if len(usable) < 20:
            return None
        # Bound work on larger photographs.
        sample = usable[:: max(1, len(usable) // 1024)]
        unique, inv = np.unique(steps[:, i], return_inverse=True)
        residual = np.cos(sample[None, :] * (2 * np.pi / unique[:, None]))
        score.append(residual.mean(axis=1)[inv])
    votes = np.array(score)
    peak = int(votes.mean(axis=0).argmax())
    if float(votes[:, peak].mean()) < 0.65 or min(votes[:, peak]) < 0.4:
        return None
    step = steps[peak]
    distance = abs(bands - np.rint(bands / step) * step)
    aligned = (distance < 2.0).sum(axis=-1) >= 5
    return float(step.mean()), aligned


def seams(gray, step, aligned):
    """Measure only jumps between two quiet neighborhoods on the verified grid."""
    import numpy as np

    def axis(a, blocks):
        result = np.zeros_like(a)
        hh, ww = blocks.shape
        borders = np.arange(8, ww * 8, 8)
        left = a[: hh * 8, borders - 1]
        right = a[: hh * 8, borders]
        jump = right - left
        same = (blocks[:, :-1] & blocks[:, 1:]).repeat(8, axis=0)
        flat = np.maximum(
            abs(left - a[: hh * 8, borders - 2]), abs(right - a[: hh * 8, borders + 1])
        )
        depth = np.maximum(
            abs(left - a[: hh * 8, borders - 3]), abs(right - a[: hh * 8, borders + 2])
        )
        use = (
            same
            & (abs(jump) >= 4)
            & (abs(jump) < min(32, step * 1.15))
            & (flat < abs(jump) * 0.45)
            & (depth < abs(jump) * 0.85)
        )
        amount = np.where(use, np.clip(jump * 0.20, -4, 4), 0)
        result[: hh * 8, borders - 1] = amount
        result[: hh * 8, borders] = -amount
        result[: hh * 8, borders - 2] = amount * 0.35
        result[: hh * 8, borders + 1] = -amount * 0.35
        return result, int(use.sum())

    x, n = axis(gray, aligned)
    y, m = axis(gray.T, aligned.T)
    return (x + y.T).clip(-4, 4), n, m


def mixed_focus(gray, tight):
    """Avoid sharpening distributed background blur around a sharp subject."""
    import numpy as np

    y, x = np.where(tight > 0.35)
    if (
        not len(x)
        or np.hypot(x.std() / tight.shape[1], y.std() / tight.shape[0]) <= 1 / 3
    ):
        return False

    def contrast(order):
        dx = abs(np.diff(gray, n=order, axis=1))
        dy = abs(np.diff(gray, n=order, axis=0))
        return mean_box((dx[:-order] + dy[:, :-order]) * 0.5, 10)

    gradient = contrast(1)[:-1, :-1]
    return bool(np.mean((gradient > 3) & (contrast(2) > 1.15 * gradient)) > 0.10)


def detect(native, width, height):
    import numpy as np
    from PIL import Image

    maps = evidence(native, width, height)
    if maps is None:
        return None, None, False
    gray = np.asarray(native.convert("L"), dtype="f")
    # Discard weakly attached pixels and thin bands near the boundary.
    blur, jpeg = maps
    interior = mean_box((blur > 0.55).astype("f"), 4)
    tight = blur * np.clip((interior - 0.45) / 0.5, 0, 1)
    q = quantization(gray)
    grid = None
    if q:
        step, blocks = q
        field, n, m = seams(gray, step, blocks)
        if min(n, m) >= max(16, gray.size * 0.001):
            direction = np.asarray(
                Image.fromarray(field).resize(
                    (width, height), Image.Resampling.BILINEAR
                )
            )
            grid = (direction, n, m, round(step, 3))
    return (tight, jpeg), grid, mixed_focus(gray, tight)


def deblock(base, head, protected, grid):
    import numpy as np

    mask, fade, _ = protected
    field, n, m, step = grid
    # Only combine residuals that agree on the sign of the seam correction.
    raw = head.astype("f") - base
    delta = raw.mean(axis=2)
    adjustment = np.sign(field) * np.minimum(
        abs(field), np.maximum(0, np.sign(field) * delta)
    )
    applied = np.rint(adjustment * fade)
    result = np.clip(base.astype("f") + applied[..., None], 0, 255).astype("uint8")
    if not np.array_equal(result[mask], base[mask]):
        raise ValueError("Protected pixel changed")
    fraction = float(np.any(base != result, axis=2).mean())
    # Test the rendered pixels, independently of the proposed strength.
    seam = interior = prior = after = 0.0
    for axis in (0, 1):
        edges = np.diff(field, axis=axis)
        a = np.diff(base.astype("f").mean(axis=2), axis=axis)
        b = np.diff(result.astype("f").mean(axis=2), axis=axis)
        boundary = (edges * a < 0) & (abs(edges) > 0.8)
        prior += float(abs(a[boundary]).sum())
        after += float(abs(b[boundary]).sum())
        seam += float((abs(a) - abs(b))[boundary].sum())
        interior += float(np.maximum(0, abs(b) - abs(a))[~boundary].sum())
    drop = 1 - after / max(prior, 1.0)
    spill = interior / max(seam, 1.0)
    yes = fraction >= 0.045 and drop >= 0.13 and spill < 1.1
    return result, {
        "accepted": yes,
        "reason": "verified_seams" if yes else "weak_seam_gain",
        "basis": "spatial_check",
        "seam_votes": [n, m],
        "quantization_step": step,
        "changed_fraction": round(fraction, 6),
        "seam_reduction": round(drop, 5),
        "interior_ratio": round(spill, 5),
    }


def precision_restore(base, heads, locations, protected, observations):
    import numpy as np

    maps, grid, mixed = observations
    current, info, decision = selective_restore(base, heads, locations, protected, maps)
    if (
        mixed
        and decision["accepted"]
        and decision["reason"] in ("predicted_gain", "isolated_blur")
    ):
        return (
            current,
            info,
            dict(decision, accepted=False, reason="possible_intentional_focus"),
        )
    if grid is None or decision["accepted"] and decision["reason"] != "jpeg_grid":
        return current, info, decision
    candidate, check = deblock(base, heads[1], protected, grid)
    if not check["accepted"]:
        info["seam_review"] = check
        return current, info, decision
    if "cells" in info:
        info["first_pass_cells"] = info.pop("cells")
        info["first_pass_applied"] = info["applied"]
    info["fallback"] = check["reason"]
    info["first_pass_held"] = decision["reason"]
    info["applied"] = [
        i
        for i, ((x, y, r, b), *_) in enumerate(locations[1], 1)
        if np.any(base[y:b, x:r] != candidate[y:b, x:r])
    ]
    return candidate, info, check
