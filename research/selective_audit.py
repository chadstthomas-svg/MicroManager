"""Reproduce the CPU study with local DIV2K validation files. No downloads."""

import argparse
import hashlib
import io
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from micromanager_pptx.local_quality import local_restore, locate, require_support
from micromanager_pptx.photo_preview import (
    heads,
    inference,
    pixels,
    prepare,
    reference_metrics,
    selective_release,
)
from micromanager_pptx.region_policy import protection
from micromanager_pptx.selective import evidence, selective_restore

CONFIRMATION = [
    "0900.png",
    "0893.png",
    "0844.png",
    "0811.png",
    "0851.png",
    "0892.png",
    "0815.png",
    "0877.png",
    "0809.png",
    "0832.png",
    "0849.png",
    "0816.png",
    "0828.png",
    "0862.png",
    "0805.png",
    "0845.png",
    "0830.png",
    "0814.png",
    "0891.png",
    "0898.png",
    "0870.png",
    "0824.png",
    "0818.png",
    "0837.png",
]
REPLAY = [
    "0823.png",
    "0802.png",
    "0819.png",
    "0879.png",
    "0858.png",
    "0857.png",
    "0806.png",
    "0872.png",
    "0838.png",
    "0820.png",
    "0897.png",
    "0813.png",
    "0865.png",
    "0875.png",
    "0871.png",
    "0833.png",
    "0826.png",
    "0822.png",
    "0881.png",
    "0803.png",
    "0855.png",
    "0863.png",
    "0867.png",
    "0852.png",
]


def clean(path, size=(384, 256)):
    with Image.open(path) as im:
        return ImageOps.fit(im.convert("RGB"), size, method=Image.Resampling.LANCZOS)


def degrade(image, size, blur, jpeg):
    small = image.resize(size, Image.Resampling.LANCZOS)
    if blur:
        small = small.filter(ImageFilter.GaussianBlur(blur))
    if jpeg:
        buf = io.BytesIO()
        small.save(buf, "JPEG", quality=jpeg, subsampling=2)
        small = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return small


def png(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


conditions = {
    "island": (0.95, 0),
    "strong": (0, 18),
    "curve": (0.95, 0),
    "clean": (0, 0),
    "moderate": (0, 38),
    "streak": (1.1, 0),
    "dual": (0.9, 18),
    "blur": (0.85, 0),
}


def mask(key, effect):
    rng = random.Random(558193 + int(key[1:]))
    y, x = np.mgrid[0:192, 0:288].astype("f")
    x -= rng.uniform(98, 190)
    y -= rng.uniform(76, 116)
    if effect == "island":
        dist = 1 - np.hypot(x / 57, y / 48)
    elif effect == "curve":
        t = np.arctan2(y, x)
        dist = (
            1 + 0.25 * np.sin(t * 3) + 0.19 * np.cos(t * 5) - np.hypot(x / 90, y / 60)
        )
    elif effect == "streak":
        dist = np.minimum(1 - np.abs(y - 32 * np.sin(x / 32)) / 30, 1 - np.abs(x) / 114)
    elif effect == "dual":
        dist = 1 - np.hypot((x + 49) / 57, y / 66)
    else:
        dist = x * 0 + (-1 if effect == "clean" else 1)
    return Image.fromarray(np.uint8(np.clip(0.5 + dist * 13, 0, 1) * 255))


def generate(folder, output, files):
    hashes = {}
    for index, name in enumerate(files, 1):
        key = f"s{index:02d}"
        source = folder / name
        hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
        ref = clean(source)
        ref.save(output / f"{key}.png")
        baseline = degrade(ref, (288, 192), 0, 0)
        for effect, (blur, jpeg) in conditions.items():
            alpha = mask(key, effect)
            damaged = Image.composite(
                degrade(ref, (288, 192), blur, 0 if effect == "dual" else jpeg),
                degrade(ref, (288, 192), 0, jpeg) if effect == "dual" else baseline,
                alpha,
            )
            alpha.save(output / f"{key}-{effect}-truth.png")
            damaged.save(output / f"{key}-{effect}.png")
            yield key + "-" + effect
    if len(set(hashes.values())) != len(hashes):
        raise ValueError("Repeated image content")
    (output / "sources.json").write_text(json.dumps(hashes, indent=2))


def predict(data):
    native = Image.open(io.BytesIO(data)).convert("RGB")
    base, tiles = prepare(data, (384, 256))
    pair = heads(base, inference(tiles, None))
    protected = protection(base, [])
    where = locate(native, 384, 256)
    old, info, q = local_restore(base, pair, where, protected)
    before = require_support(q, info)
    now, regions, after = selective_restore(
        base, pair, where, protected, evidence(native, 384, 256)
    )
    if (
        after["accepted"]
        and after["reason"] == "predicted_gain"
        and (not before["accepted"] or not np.array_equal(old, now))
    ):
        raise RuntimeError("Unexplained first pass decision")
    if not np.array_equal(now[protected[0]], base[protected[0]]):
        raise RuntimeError("Changed protected pixels")
    return {"local": before, "selective": after, "regions": regions}, {
        "base": base,
        "local": old,
        "selective": now,
    }


def run(folder, output, files):
    output.mkdir(parents=True, exist_ok=False)
    keys = list(generate(folder, output, files))
    rows = {}
    for key in keys:
        row, images = predict((output / f"{key}.png").read_bytes())
        row["without_reference"] = selective_release(
            row["selective"], paired=False
        ).copy()
        row["hashes"] = {}
        for label, x in images.items():
            image = png(Image.fromarray(x))
            (output / f"{key}-{label}.png").write_bytes(image)
            row["hashes"][label] = hashlib.sha256(image).hexdigest()
        rows[key] = row
        if len(rows) % 24 == 0:
            print("Predicted", len(rows), flush=True)
    frozen = json.dumps(rows, indent=2)
    (output / "predictions.json").write_text(frozen)
    print("Prediction SHA256", hashlib.sha256(frozen.encode()).hexdigest(), flush=True)
    for key, row in rows.items():
        photo, effect = key.split("-")
        ref = pixels((output / f"{photo}.png").read_bytes())
        for label, digest in row["hashes"].items():
            image = (output / f"{key}-{label}.png").read_bytes()
            if hashlib.sha256(image).hexdigest() != digest:
                raise ValueError("Candidate changed")
            x = pixels(image)
            metrics = reference_metrics(ref, x)
            if label == "base":
                base = x
                row["baseline"] = metrics
                continue
            before = row["baseline"]
            decision = row[label]
            decision["metrics"] = metrics
            decision["better"] = all(
                metrics[n] > before[n] for n in ("psnr_db", "ssim")
            )
            if label == "selective" and effect in ("curve", "island", "streak"):
                # Include a three-pixel halo for bicubic interpolation.
                with Image.open(output / f"{key}-truth.png") as alpha:
                    region = (
                        np.asarray(
                            alpha.resize((384, 256), Image.Resampling.BILINEAR).filter(
                                ImageFilter.MaxFilter(7)
                            )
                        )
                        > 0
                    )
                changed = np.any(x != base, axis=2)
                row["changed"] = int(changed.sum())
                row["outside"] = int((changed & ~region).sum())
    (output / "scores.json").write_text(json.dumps(rows, indent=2))
    approved = [
        v["selective"] for v in rows.values() if v["without_reference"]["accepted"]
    ]
    print(
        "Selective without a reference",
        len(approved),
        "misses",
        sum(not z["better"] for z in approved),
    )
    for method in ("local", "selective"):
        approved = [v[method] for v in rows.values() if v[method]["accepted"]]
        print(
            method,
            "approved",
            len(approved),
            "misses",
            sum(not z["better"] for z in approved),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "photos", type=Path, help="Directory of original numbered validation PNGs"
    )
    cli.add_argument(
        "output", type=Path, help="New directory for private predictions and metrics"
    )
    cli.add_argument(
        "--replay",
        action="store_true",
        help="Use the development cohort instead of the independent check",
    )
    args = cli.parse_args()
    run(args.photos, args.output, REPLAY if args.replay else CONFIRMATION)
