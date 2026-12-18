"""Reproduce the CPU study with local DIV2K validation files. No downloads."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from selective_audit import generate, png

from micromanager_pptx.local_quality import locate
from micromanager_pptx.photo_preview import (
    heads,
    inference,
    pixels,
    prepare,
    reference_metrics,
    selective_release,
)
from micromanager_pptx.precision import detect, precision_restore
from micromanager_pptx.region_policy import protection
from micromanager_pptx.selective import evidence, selective_restore

PHOTOS = [
    "0810.png",
    "0868.png",
    "0880.png",
    "0888.png",
    "0821.png",
    "0873.png",
    "0884.png",
    "0882.png",
    "0848.png",
    "0856.png",
    "0812.png",
    "0894.png",
    "0853.png",
    "0887.png",
    "0886.png",
    "0840.png",
    "0836.png",
    "0876.png",
    "0829.png",
    "0835.png",
    "0885.png",
    "0847.png",
    "0841.png",
    "0861.png",
]


def predict(data):
    native = Image.open(io.BytesIO(data)).convert("RGB")
    base, tiles = prepare(data, (384, 256))
    pair = heads(base, inference(tiles, None))
    protected = protection(base, [])
    where = locate(native, 384, 256)
    previous, _, first = selective_restore(
        base, pair, where, protected, evidence(native, 384, 256)
    )
    now, regions, second = precision_restore(
        base, pair, where, protected, detect(native, 384, 256)
    )
    for image in [previous, now]:
        if not np.array_equal(image[protected[0]], base[protected[0]]):
            raise RuntimeError("Changed protected pixels")
    return {
        "selective": selective_release(first, paired=False),
        "precision": selective_release(second, paired=False),
        "regions": regions,
    }, {"base": base, "selective": previous, "precision": now}


def run(folder, output, files):
    output.mkdir(parents=True, exist_ok=False)
    keys = list(generate(folder, output, files))
    rows = {}
    for key in keys:
        row, images = predict((output / f"{key}.png").read_bytes())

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
            if effect in ("curve", "island", "streak"):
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
                decision["changed"] = int(changed.sum())
                decision["outside"] = int((changed & ~region).sum())
    (output / "scores.json").write_text(json.dumps(rows, indent=2))
    for method in ("selective", "precision"):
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
    args = cli.parse_args()
    run(args.photos, args.output, PHOTOS)
