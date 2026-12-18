"""Second pass for isolated blur, irregular damage and JPEG grid artifacts."""

from .artifact_policy import describe, scores
from .local_quality import local_restore, require_support, weights
from .quality_features import native_row


def mean_box(x, radius):
    import numpy as np

    a = np.pad(x, radius, mode="reflect")
    s = np.pad(a.cumsum(0, dtype=np.float64).cumsum(1), ((1, 0), (1, 0)))
    n = 2 * radius + 1
    return ((s[n:, n:] + s[:-n, :-n] - s[:-n, n:] - s[n:, :-n]) / (n * n)).astype("f")


def evidence(native, width, height):
    """Use aligned native gradients before any resizing. No candidate or reference is read."""
    import numpy as np
    from PIL import Image, ImageFilter

    gray = np.asarray(native.convert("L"), dtype="f")
    h, w = gray.shape
    if min(h, w) < 48:
        return None
    x = np.pad(np.diff(gray, axis=1), ((0, 0), (0, 1)))
    y = np.pad(np.diff(gray, axis=0), ((0, 1), (0, 0)))
    gradient = (abs(x) + abs(y)) * 0.5
    curvature = (abs(x - np.roll(x, 1, 1)) + abs(y - np.roll(y, 1, 0))) * 0.5
    boundaries = (
        abs(x) * (np.arange(w) % 8 == 7) + abs(y) * (np.arange(h)[:, None] % 8 == 7)
    ) * 4.0
    # Two neighborhoods distinguish a local patch from a single accidental edge.
    blur = np.ones((h, w), bool)
    jpeg = np.ones_like(blur)
    for radius in (11, 19):
        g = mean_box(gradient, radius)
        ratio = mean_box(curvature, radius) / (g + 0.05)
        grid = mean_box(boundaries, radius) / (g + 0.05)
        blur &= (g > 3.0) & (ratio > 0.6) & (ratio < 1.04) & (grid < 1.23)
        jpeg &= (g > 2.0) & (g < 11) & (grid > 1.7) & (ratio > 0.9) & (ratio < 1.35)

    # Near-Nyquist texture can survive on smooth subjects. True optical blur
    # suppresses higher derivatives relative to lower orders at this scale.
    def variation(order):
        span = order // 2, (order + 1) // 2
        dx = np.pad(abs(np.diff(gray, n=order, axis=1)), ((0, 0), span), mode="edge")
        dy = np.pad(abs(np.diff(gray, n=order, axis=0)), (span, (0, 0)), mode="edge")
        return mean_box((dx + dy) * 0.5, 10)

    fourth = variation(4)
    blur &= (fourth < 1.55 * variation(3)) & (fourth < 1.85 * mean_box(gradient, 10))

    # Require a second signal from the trained detector within the proposed area.
    # Bound extra classifier work on high-resolution targets.
    nx, ny = max(1, min(8, w // 48)), max(1, min(8, h // 48))
    for j in range(ny):
        for i in range(nx):
            left, top = round(i * w / nx / 8) * 8, round(j * h / ny / 8) * 8
            right = w if i == nx - 1 else round((i + 1) * w / nx / 8) * 8
            bottom = h if j == ny - 1 else round((j + 1) * h / ny / 8) * 8
            region = np.s_[top:bottom, left:right]
            if not blur[region].any():
                continue
            crop = native.crop((left, top, right, bottom))
            features = describe(crop)
            if (
                not features
                or scores(weights()["defect"], native_row(crop, features))[2] < 0.87
            ):
                blur[region] = False

    def feather(mask):
        support = mean_box(mask.astype("f"), 6)
        value = np.clip((support - 0.55) / 0.35, 0, 1)
        plane = Image.fromarray(np.rint(value * 255).astype("uint8")).resize(
            (width, height), Image.Resampling.BILINEAR
        )
        return np.asarray(plane.filter(ImageFilter.GaussianBlur(2)), dtype="f") / 255.0

    return feather(blur), feather(jpeg)


def recover(base, heads, protected, maps):
    """Require local spatial evidence. Keep original pixels wherever support is insufficient."""
    import numpy as np

    mask, fade, _ = protected
    if maps is None:
        return base, {"accepted": False, "reason": "insufficient_resolution"}
    blur, jpeg = maps
    # Require support in the same area as the learned detail or deblocking response.
    blur = blur * fade
    jpeg = jpeg * fade
    blur_mass = float(blur.mean())
    jpeg_mass = float(jpeg.mean())
    detail = heads[0].astype("f") - base
    smooth = heads[1].astype("f") - base
    energy = float((abs(detail[:, :, 0]) * blur).sum() / max(1.0, float(blur.sum())))
    kind = "hold"
    if 0.025 <= blur_mass <= 0.50 and energy >= 1.0:
        confidence = blur
        change = detail * 0.68
        kind = "isolated_blur"
    elif 0.045 <= jpeg_mass and blur_mass < 0.012:
        confidence = jpeg
        change = smooth * 0.42
        kind = "jpeg_grid"
    else:
        confidence = np.zeros_like(blur)
        change = detail
    corrected = (
        np.rint(base.astype("f") + change * confidence[..., None])
        .clip(0, 255)
        .astype("uint8")
    )
    if not np.array_equal(corrected[mask], base[mask]):
        raise ValueError("Protected pixel changed")
    ratio = float(np.any(corrected != base, axis=2).mean())
    yes = kind != "hold" and ratio > 0.005
    return corrected, {
        "accepted": yes,
        "reason": kind if yes else "insufficient_spatial_support",
        "basis": "selective",
        "changed_fraction": round(ratio, 6),
        "blur_support": round(blur_mass, 5),
        "jpeg_support": round(jpeg_mass, 5),
        "detail_energy": round(energy, 4),
    }


def selective_restore(base, heads, locations, protected, maps):
    current, info, decision = local_restore(base, heads, locations, protected)
    decision = require_support(decision, info)
    if decision["accepted"]:
        # A mixture of clean texture and compression can win a grid vote.
        # Reserve the full grid correction for consistent, widespread blur.
        if (
            maps is not None
            and float(maps[0].mean()) >= 0.12
            and all(c["defect"] == "blur" for c in info["cells"])
        ):
            return current, info, decision
        decision = dict(decision, accepted=False, reason="unconfirmed_widespread_blur")
    candidate, review = recover(base, heads, protected, maps)
    if not review["accepted"]:
        info["second_pass"] = review
        return current, info, decision
    import numpy as np

    info["first_pass_cells"] = info.pop("cells")
    info["first_pass_applied"] = info["applied"]
    info["applied"] = [
        k
        for k, ((x, y, right, bottom), *_) in enumerate(locations[1], 1)
        if np.any(candidate[y:bottom, x:right] != base[y:bottom, x:right])
    ]
    info["fallback"] = review["reason"]
    info["first_pass_held"] = decision["reason"]
    return candidate, info, review
