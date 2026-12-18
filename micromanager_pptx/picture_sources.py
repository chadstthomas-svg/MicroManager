"""Select pictures for an explicit brief. Never scan folders or follow document URLs."""

import io
import json
import re
import struct
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from .decks import folder
from .lifecycle import Stop, digest, snapshot
from .picture_quality import duplicate, signature


class Source(BaseModel):
    """Approved local picture or 1-based drawing in an approved reference. SHA pins the source file, not the recovered pixels."""

    model_config = ConfigDict(extra="forbid", strict=True)
    file: str = Field(min_length=1, max_length=190, pattern=r"^[^/\\:\x00-\x1f]+$")
    picture: int | None = Field(default=None, ge=1, le=128)
    sha256: str | None = Field(default=None, pattern="^[a-fA-F0-9]{64}$")
    credit: str | None = Field(default=None, min_length=1, max_length=280)

    @model_validator(mode="after")
    def valid(self):
        types = (
            (".pptx", ".docx", ".pdf")
            if self.picture
            else (".png", ".jpg", ".jpeg", ".webp")
        )
        if Path(self.file).suffix.lower() not in types or (
            self.credit and not self.credit.strip()
        ):
            raise ValueError(
                "Choose a local image or provide a drawing number for a PPTX, DOCX or PDF."
            )
        return self


class DisplayTarget(BaseModel):
    """Physical pixels occupied by a fitted page or slide, before zoom. Exclude margins and app controls. Do not use CSS pixels."""

    model_config = ConfigDict(extra="forbid", strict=True)
    page_width_px: int = Field(ge=1, le=32000)
    zoom: float = Field(default=1, gt=0, le=32)

    def measure(self, width, dimensions, pixels):
        import math

        if (
            not width
            or not math.isfinite(width)
            or width <= 0
            or not dimensions
            or min(dimensions) <= 0
        ):
            return {"status": "unverified"}
        scale = self.page_width_px / width
        need = [math.ceil(d * scale * self.zoom - 0.001) for d in dimensions]
        fits = all(p >= n for p, n in zip(pixels, need, strict=True))
        maximum = min(p / (scale * d) for p, d in zip(pixels, dimensions, strict=True))
        return {
            **self.model_dump(),
            "status": "pass" if fits else "larger_source_needed",
            "required_pixels": need,
            "max_zoom": round(maximum, 3),
            "target_ppi": round(72 * scale * self.zoom, 1),
        }

    def check(self, row):
        if "crop" in row["flags"] or "geometry_unverified" in row["flags"]:
            return {"status": "unverified"}
        return self.measure(row.get("page_width_pt"), row.get("size_pt"), row["pixels"])


class ImageRequest(BaseModel):
    """One required image. Subject matches an exact approved library entry, or pass ordered approved candidates for that subject."""

    model_config = ConfigDict(extra="forbid", strict=True)
    subject: str = Field(min_length=1, max_length=140, pattern=r"\S")
    candidates: list[Source] = Field(default_factory=list, max_length=16)
    min_ppi: int = Field(default=96, ge=1, le=1200)
    display: DisplayTarget | None = None
    allow_repeat: bool = False
    require_pin: bool = False
    require_credit: bool = False


@dataclass
class Option:
    source: Source
    picture: object
    fingerprint: tuple
    record: dict


class NeedInput(Exception):
    pass


def catalog(filename):
    if not filename:
        return {}, {}
    if not re.fullmatch(r"[^/\\:\x00-\x1f]{1,180}\.json", filename, re.IGNORECASE):
        raise ValueError("Choose an approved local image library JSON.")
    raw = snapshot(folder(), filename)
    if len(raw) > 256 * 1024:
        raise ValueError("Image library exceeds 256 KiB.")

    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError("Duplicate library keys")
        return d

    try:
        entries = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        parsed = TypeAdapter(dict[str, list[Source]]).validate_python(
            entries, strict=True
        )
        if any(not 1 <= len(row) <= 16 for row in parsed.values()):
            raise ValueError("Invalid subject")
    except (ValidationError, ValueError) as exc:
        raise ValueError(
            "Check the library format and approved local filenames."
        ) from exc
    return parsed, {filename: digest(raw)}


def option(src):
    from PIL import Image

    from .asset_routing import Picture
    from .assets import _worker
    from .web_image import receipt

    try:
        data = snapshot(folder(), src.file)
    except (Stop, OSError):
        raise NeedInput("missing_or_unavailable") from None
    sha = digest(data)
    if src.sha256 and src.sha256.lower() != sha:
        raise NeedInput("source_changed")
    if not src.picture and len(data) > 10 * 1024**2:
        raise NeedInput("too_large")
    try:
        ext = (
            "extract-" + Path(src.file).suffix[1:].lower() if src.picture else "picture"
        )
        blob = _worker(data, ext, src.picture or 0)
    except ValueError:
        raise NeedInput("unreadable_or_unsafe") from None
    with Image.open(io.BytesIO(blob), formats=["PNG"]) as im:
        fp = signature(im)
    record = {
        "source": "reference" if src.picture else "local",
        "source_sha256": sha,
        "image_sha256": digest(blob),
        "pinned": bool(src.sha256),
        "credit": "declared" if src.credit else "unknown",
    }
    if src.picture:
        record["drawing"] = src.picture
    elif info := receipt(src.file, sha):
        record.update(source="web_import", **info)
    return Option(src, Picture(blob, *struct.unpack(">II", blob[16:24])), fp, record)


def frame(kind, first, page, slot):
    if kind == "docx":
        if "margins" not in first:
            # python-docx default Letter page with 1.25 inch horizontal margins.
            return 432, 648 * 0.55
        top, right, bottom, left = first["margins"]
        return first["width"] - right - left, (first["height"] - top - bottom) * 0.55
    if kind == "pptx":
        return slot["w"] * first["width"] / page["width"], slot["h"] * first[
            "height"
        ] / page["height"]
    return slot["w"], slot["h"]


def placement(kind, first, page, slot):
    w, h = frame(kind, first, page, slot)
    im = slot["image"]
    scale = min(w / im.width, h / im.height)
    ratio = (im.width / im.height) / (w / h)
    return 72 / scale, round(100 * (1 - min(ratio, 1 / ratio)), 1)


def choose(kind, sections, pages, styles, library):
    """Bounded backtracking prevents the first request consuming the only match for another."""
    from .asset_routing import route

    requested = [
        (i, j, r)
        for i, s in enumerate(sections, 1)
        for j, r in enumerate(s.image_requests, 1)
    ]
    if len(requested) > 32 or any(s.images or s.brand_image for s in sections):
        raise ValueError(
            "Use up to 32 automatic requests per file. Keep explicit images and brand marks in a separate plan."
        )
    entries, hashes = catalog(library)
    reasons = Counter()
    options = []
    cache = {}
    total = 0
    for i, j, r in requested:
        candidates = r.candidates or entries.get(r.subject, [])
        pool = []
        for ordinal, src in enumerate(candidates, 1):
            if r.require_pin and not src.sha256:
                reasons["missing_pin"] += 1
                continue
            if r.require_credit and (
                not src.credit or src.credit not in "\n".join(sections[i - 1].values())
            ):
                reasons["missing_credit"] += 1
                continue
            key = src.file, src.picture, src.sha256, src.credit
            if key not in cache:
                if len(cache) >= 16:
                    raise ValueError("Choose up to 16 distinct candidate sources.")
                try:
                    value = option(src)
                    total += len(value.picture.data)
                    if total > 24 * 1024**2:
                        raise ValueError("Candidate images exceed 24 MiB combined.")
                    cache[key] = value
                except NeedInput as exc:
                    cache[key] = str(exc)
            value = cache[key]
            if isinstance(value, str):
                reasons[value] += 1
            else:
                pool.append((ordinal, value))
        if not pool:
            return (
                {
                    "status": "needs_input",
                    "writes": 0,
                    "section": i,
                    "request": j,
                    "issues": ["No verified candidate for this required image."],
                    "rejected": dict(reasons),
                },
                [],
                {},
            )
        options.append(pool)

    low_resolution = set()
    display_failures = {}
    trials = 0
    steps = 0
    selected = []

    def search(index):
        nonlocal trials, steps
        if index < len(requested):
            for ordinal, value in options[index]:
                steps += 1
                if steps > 512 or trials >= 48:
                    return None
                if not requested[index][2].allow_repeat:
                    match = next(
                        (
                            m
                            for _, v in selected
                            if (m := duplicate(v.fingerprint, value.fingerprint))
                        ),
                        None,
                    )
                    if match:
                        reasons[
                            "duplicate" if match == "exact" else "possible_duplicate"
                        ] += 1
                        continue
                selected.append((ordinal, value))
                found = search(index + 1)
                if found:
                    return found
                selected.pop()
            return None
        trials += 1
        images = {}
        resolved = []
        for i, s in enumerate(sections, 1):
            names = []
            for j in range(1, len(s.image_requests) + 1):
                key = f"{i}-{j}"
                images[key] = selected[len(images)][1].picture
                names.append(key)
            resolved.append(
                s.model_copy(update={"images": names, "image_requests": []})
            )
        plan, chosen = route(kind, pages, resolved, images, styles)
        if plan["status"] != "ready":
            reasons["layout"] += 1
            return None
        slots = [
            (page, slot)
            for page, _ in chosen
            for slot in page["slots"]
            if "image" in slot
        ]
        records = []
        for (page, slot), (i, j, r), (ordinal, v) in zip(
            slots, requested, selected, strict=True
        ):
            ppi, loss = placement(kind, chosen[0][0], page, slot)
            if ppi + 0.01 < r.min_ppi:
                low_resolution.add((i, j, ordinal))
                reasons["low_resolution"] = len(low_resolution)
                return None
            view = {}
            if r.display:
                first = chosen[0][0]
                width = (
                    first["width"]
                    if kind == "pptx"
                    else page["width"]
                    if kind == "pdf"
                    else first["width"]
                    if "margins" in first
                    else 612
                )
                view = r.display.measure(
                    width, [d * 72 / ppi for d in v.fingerprint[0]], v.fingerprint[0]
                )
                if view["status"] != "pass":
                    display_failures[(i, j, ordinal)] = {
                        "section": i,
                        "request": j,
                        "candidate": ordinal,
                        **view,
                    }
                    reasons["display_resolution"] = len(display_failures)
                    return None
            records.append(
                {
                    **({"display": view} if view else {}),
                    "section": i,
                    "request": j,
                    "candidate": ordinal,
                    **v.record,
                    "ppi": round(ppi, 1),
                    "min_ppi": r.min_ppi,
                    "fit": "contain",
                    "crop_if_filled_percent": loss,
                    "repeat_allowed": r.allow_repeat,
                }
            )
        return plan, chosen, records

    result = search(0)
    if not result:
        msg = (
            "Search limit reached. Narrow the approved choices."
            if trials >= 48 or steps > 512
            else "No complete selection meets these picture requirements."
        )
        return (
            {
                "status": "needs_input",
                "writes": 0,
                "issues": [msg],
                **(
                    {"display_shortfalls": list(display_failures.values())[:8]}
                    if display_failures
                    else {}
                ),
                "rejected": dict(reasons),
            },
            [],
            {},
        )
    plan, chosen, records = result
    # Pin the brief, library, chosen source files and exact normalized image content.
    for _, v in selected:
        hashes[v.source.file] = v.record["source_sha256"]
    stamp = digest(
        json.dumps(
            [kind, [s.model_dump() for s in sections], hashes, records], sort_keys=True
        ).encode()
    )
    plan.update(
        images_sha256=stamp,
        approved_images=len({r["image_sha256"] for r in records}),
        sourcing={
            "selected": records,
            "rejected": dict(reasons),
            "limits": "Candidate matches and credits are supplied guidance. Check relevance and usage rights.",
        },
    )
    return plan, chosen, hashes
