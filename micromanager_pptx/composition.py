"""Geometry for fresh assets and conservative changes to an automatic layout."""

import math

from .asset_layout import text_box
from .asset_writer import table_points
from .layout_rank import overlaps


def grid(images, x, y, w, h):
    """Try row counts and maximize the area of the smallest contained picture."""

    def arrange(cols):
        rows = math.ceil(len(images) / cols)
        cw, ch = (w + 12) / cols - 12, (h + 12) / rows - 12
        if min(cw, ch) < 36:
            return -1, []
        rects = []
        areas = []
        for i, im in enumerate(images):
            row, col = divmod(i, cols)
            count = min(cols, len(images) - row * cols)
            left = x + (cols - count) * (cw + 12) / 2 + col * (cw + 12)
            scale = min(cw / im.width, ch / im.height)
            iw, ih = im.width * scale, im.height * scale
            areas.append(iw * ih)
            rects.append(
                text_box(
                    left + (cw - iw) / 2,
                    y + row * (ch + 12) + (ch - ih) / 2,
                    iw,
                    ih,
                    "media",
                )
            )
        return min(areas), rects

    return max((arrange(c) for c in range(1, len(images) + 1)), key=lambda v: v[0])[1]


def reserve(page, kind, section, images):
    slots = page["slots"]
    pictures = [images[name] for name in section.images]
    if kind == "docx":
        slots[:] = [s for s in slots if s["role"] != "media"]
        slots.extend(text_box(0, 0, 400, 260, "media") for _ in pictures)
        return
    if any(s["role"] == "media" for s in slots):
        return
    w, h = page["width"], page["height"]
    if page.get("fresh"):
        slots[0].update(y=40, h=60, size=30)
        slots[1].update(y=109, h=75, size=16)
        top = 198 if section.body or section.fields else 112 if section.title else 36
    else:
        top = max((s["y"] + s["h"] for s in slots), default=0) + 14
    slots.extend(grid(pictures, 0.07 * w, top, 0.86 * w, h - top - 32))


def expand_table(page, slot):
    """Grow downward to 16 pt with a 12 pt gap from every object below it."""
    target = min(page["height"] - 24, slot["y"] + slot["rows"] * 16 / 0.36)
    for s in page["slots"]:
        if s is slot or s["x"] >= slot["x"] + slot["w"] or s["x"] + s["w"] <= slot["x"]:
            continue
        if s["y"] >= slot["y"]:
            target = min(target, s["y"] - 12)
    new_h = target - slot["y"]
    if new_h <= slot["h"] + 1:
        return False
    grown = {**slot, "h": new_h}
    if table_points(grown) < 15 or any(
        overlaps(grown, s) for s in page["slots"] if s is not slot
    ):
        return False
    if "heights" in slot:
        grown["heights"] = [new_h * a / sum(slot["heights"]) for a in slot["heights"]]
    slot.update(grown)
    return True


def composition_warning(page, contents):
    occupied = [
        s
        for s, v in zip(page["slots"], contents, strict=True)
        if v or s["role"] in ("table", "folio") or "image" in s
    ]
    if any(overlaps(a, b) for i, a in enumerate(occupied) for b in occupied[i + 1 :]):
        return "Occupied regions overlap. Review the layout before sharing."
    return None
