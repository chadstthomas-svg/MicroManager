"""Per-region residual strength, protected pixels and measured device selection."""

import asyncio
import functools
import hashlib
import io
import json
import math
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .artifact_policy import candidate_features, describe, scores

PIN = "490e5f3a9b65df914bd00b1b0a027340433924285bace3896af3911ba0dd9f3d"


class ProtectedBox(BaseModel):
    """Normalized left, top, right, bottom edges within the visible photograph."""

    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["text", "logo", "face", "other"]
    left: float = Field(ge=0, lt=1)
    top: float = Field(ge=0, lt=1)
    right: float = Field(gt=0, le=1)
    bottom: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def check(self):
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("Protected regions need positive width and height")
        return self


@functools.lru_cache(maxsize=1)
def strengths():
    data = Path(__file__).with_name("region_strength.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Unverified regional model")
    return json.loads(data)


def choose_backend(profile, n, expected, warm):
    """Estimate total cost for same-sized previews, counting startup at most once."""
    rows = profile["median"]
    sizes = sorted(map(int, rows))
    hi = next(k for k in sizes if k >= n)
    lo = max(k for k in sizes if k <= n)
    mix = 0 if lo == hi else (n - lo) / (hi - lo)
    costs = {}
    for key, value in rows[str(lo)].items():
        if key not in ("cpu", "npu", "gpu", "ncs1", "ncs2", "dual"):
            continue
        if key == "dual" and n < 2:
            continue
        estimate = value * (1 - mix) + mix * rows[str(hi)][key]
        total = estimate * expected + (0 if key in warm else profile["setup"][key])
        if math.isfinite(total) and total > 0:
            costs[key] = round(total, 3)
    return min(costs, key=costs.get), costs


_observer = threading.local()
_ocr_workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="local-ocr")


def _text_mask(base):
    from PIL import Image
    from winrt.windows.graphics.imaging import (
        BitmapAlphaMode,
        BitmapPixelFormat,
        SoftwareBitmap,
    )
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    async def rectangles():
        engine = getattr(_observer, "ocr", None)
        if engine is None:
            engine = OcrEngine.try_create_from_user_profile_languages()
            if engine is None:
                raise RuntimeError("No local OCR language")
            _observer.ocr = engine
        height, width = base.shape[:2]
        with (
            DataWriter() as writer,
            SoftwareBitmap(
                BitmapPixelFormat.BGRA8, width, height, BitmapAlphaMode.IGNORE
            ) as bitmap,
        ):
            writer.write_bytes(
                Image.fromarray(base).convert("RGBA").tobytes("raw", "BGRA")
            )
            bitmap.copy_from_buffer(writer.detach_buffer())
            result = await engine.recognize_async(bitmap)
            return [
                (r.x, r.y, r.width, r.height)
                for line in result.lines
                for word in line.words
                if len(word.text.strip()) >= 2
                for r in (word.bounding_rect,)
            ]

    try:
        return asyncio.run(asyncio.wait_for(rectangles(), timeout=8))
    except (RuntimeError, TimeoutError, OSError):
        _observer.ocr = None
        raise


def _start_text(base):
    from importlib.util import find_spec

    try:
        if find_spec("winrt.windows.media.ocr"):
            return _ocr_workers.submit(_text_mask, base)
    except (ImportError, ValueError, RuntimeError):
        pass
    return None


def protection(base, boxes, logo=None):
    import numpy as np
    from PIL import Image, ImageFilter

    text_future = _start_text(base)
    h, w = base.shape[:2]
    keep = np.zeros((h, w), dtype=np.uint8)
    counts = {"manual": len(boxes), "text": 0, "face": 0, "logo": 0}
    available = []

    def cover(x, y, r, b, margin=0):
        keep[
            max(0, math.floor(y) - margin) : min(h, math.ceil(b) + margin),
            max(0, math.floor(x) - margin) : min(w, math.ceil(r) + margin),
        ] = 255

    for box in boxes:
        cover(box.left * w, box.top * h, box.right * w, box.bottom * h)
    try:
        import cv2
    except ImportError:
        cv2 = None
    if cv2 is not None:
        try:
            grey = cv2.cvtColor(base, cv2.COLOR_RGB2GRAY)
            detector = getattr(_observer, "face", None)
            if detector is None:
                detector = cv2.CascadeClassifier(
                    str(
                        Path(cv2.data.haarcascades)
                        / "haarcascade_frontalface_default.xml"
                    )
                )
                _observer.face = detector
            if not detector.empty():
                for x, y, a, b in detector.detectMultiScale(
                    grey, scaleFactor=1.1, minNeighbors=5, minSize=(26, 26)
                ):
                    cover(int(x), int(y), int(x + a), int(y + b), int(0.1 * a))
                    counts["face"] += 1
                available.append("face")
        except (cv2.error, AttributeError):
            pass
    if logo:
        if cv2 is None:
            raise ValueError(
                "Logo matching needs the local observer extra or an explicit box"
            )
        with Image.open(io.BytesIO(logo), formats=["PNG"]) as mark:
            if mark.convert("RGBA").getchannel("A").getextrema() != (255, 255):
                raise ValueError("Use an opaque logo sample or a protected box")
            mark.thumbnail((512, 512))
            template = np.asarray(mark.convert("RGB"))
        th, tw = template.shape[:2]
        if min(th, tw) < 8 or np.max(np.std(template, axis=(0, 1))) < 10:
            raise ValueError("Logo template lacks identifying detail")
        # Preserve all plausible occurrences, including intentional repeats.
        for scale in (1.0, 0.5, 0.75, 1.25, 4 / 3, 1.5, 2.0, 3.0):
            a, b = round(tw * scale), round(th * scale)
            if a > w or b > h or min(a, b) < 8:
                continue
            small = cv2.resize(template, (a, b))
            match = cv2.matchTemplate(base, small, cv2.TM_CCOEFF_NORMED)
            candidates = np.argwhere(
                (match >= 0.82)
                & (match == cv2.dilate(match, np.ones((5, 5), np.uint8)))
            )
            if len(candidates) > 32:
                raise ValueError(
                    "Ambiguous logo template. Supply protected boxes instead."
                )
            for y, x in candidates:
                cover(x, y, x + a, y + b, 3)
                counts["logo"] += 1
        if not counts["logo"]:
            raise ValueError("Logo not located. Supply its protected box.")
        available.append("logo")
    try:
        if text_future is not None:
            words = text_future.result(timeout=10)
            for x, y, a, b in words:
                cover(x, y, x + a, y + b, 3)
                counts["text"] += 1
            available.append("text")
    except (
        ImportError,
        OSError,
        RuntimeError,
        TimeoutError,
        AttributeError,
        TypeError,
    ):
        if text_future is not None:
            text_future.cancel()
    mask = keep > 0
    softened = np.asarray(Image.fromarray(keep).filter(ImageFilter.GaussianBlur(3)))
    fade = 1.0 - np.maximum(keep, softened).astype("f") / 255
    return (
        mask,
        fade,
        {"detectors": available, "boxes": counts, "protected_pixels": int(mask.sum())},
    )


def adapt(base, full, native, channel, protection_map):
    """Apply varying strength to JPEG corrections. Preserve the standard resize inside every mask."""
    import numpy as np
    from PIL import Image

    mask, fade, report = protection_map
    h, w = base.shape[:2]
    gain = np.ones((max(1, round(h / 128)), max(1, round(w / 128))), dtype="f")
    ny, nx = gain.shape
    if channel == 1:
        for i in range(ny):
            for j in range(nx):
                top, bottom = round(h * i / ny), round(h * (i + 1) / ny)
                left, right = round(w * j / nx), round(w * (j + 1) / nx)
                box = (
                    max(0, int(left * native.width / w) // 8 * 8),
                    max(0, int(top * native.height / h) // 8 * 8),
                    math.ceil(right * native.width / w),
                    math.ceil(bottom * native.height / h),
                )
                signals = describe(native.crop(box))
                if signals:
                    patch = np.s_[top:bottom, left:right]
                    row = candidate_features(base[patch], full[patch], signals, channel)
                    gain[i, j] = np.clip(scores(strengths(), row)[0], 0, 1)
                else:
                    gain[i, j] = 0.0
    strength = (
        np.asarray(Image.fromarray(gain).resize((w, h), Image.Resampling.BILINEAR))
        * fade
    )
    result = (
        np.rint(base.astype("f") + (full.astype("f") - base) * strength[..., None])
        .clip(0, 255)
        .astype("uint8")
    )
    if not np.array_equal(result[mask], base[mask]):
        raise ValueError("Protected pixel changed")
    return result, {
        **report,
        "grid": [nx, ny],
        "strength_min": round(float(gain.min()), 4),
        "strength_max": round(float(gain.max()), 4),
        "strength_mean": round(float(gain.mean()), 4),
        "protected_changed": 0,
    }
