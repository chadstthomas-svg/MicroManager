"""Image-only evidence about block quantization and localized blur."""


def native_row(image, signals):
    import numpy as np
    from PIL import Image

    gray = image.convert("L")
    a = np.asarray(gray, dtype="f")
    h, w = a.shape
    blocks = (
        a[: h // 8 * 8, : w // 8 * 8]
        .reshape(h // 8, 8, w // 8, 8)
        .transpose(0, 2, 1, 3)
        .reshape(-1, 8, 8)
    )
    k = np.arange(8, dtype="f")
    dct = 0.5 * np.cos((2 * k + 1) * k[:, None] * (np.pi / 16))
    dct[0] /= np.sqrt(2)
    coeff = np.abs(dct @ blocks @ dct.T)
    stats = []
    for i, j in ((0, 1), (1, 0), (1, 1), (0, 2), (2, 0), (2, 2)):
        col = coeff[:, i, j]
        usable = col[col >= 2.0]
        stats.extend(
            (
                float(len(usable) / len(col)),
                float(np.percentile(usable, 10)) if len(usable) >= 4 else 0.0,
            )
        )
    reduced = np.asarray(
        gray.resize((w // 2, h // 2), Image.Resampling.BOX).resize(
            (w, h), Image.Resampling.BILINEAR
        ),
        dtype="f",
    )
    diff = np.abs(a - reduced)
    stats.extend([float(diff.mean()), float(diff.std()), float(np.mean(diff > 6))])
    return [*signals, *stats]
