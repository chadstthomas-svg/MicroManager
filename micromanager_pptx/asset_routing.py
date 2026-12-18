"""Per-request layout decisions. No customer examples, text, or brand assets are cached."""

import math
import os
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .asset_writer import content, default_layout, page_for, table_points


@dataclass(frozen=True)
class Picture:
    data: bytes
    width: int
    height: int


# Only font names from the bounded layout reader reach this mapping.
WINDOWS_FONTS = {
    "Arial": ("arial", "arialbd"),
    "Georgia": ("georgia", "georgiab"),
    "Calibri": ("calibri", "calibrib"),
    "Segoe UI": ("segoeui", "segoeuib"),
    "Times New Roman": ("times", "timesbd"),
    "Cambria": ("cambria", "cambriab"),
    "Verdana": ("verdana", "verdanab"),
    "Tahoma": ("tahoma", "tahomabd"),
    "Consolas": ("consola", "consolab"),
}


@lru_cache(maxsize=64)
def metric_font(name, bold):
    from PIL import ImageFont

    if os.name == "nt" and name in WINDOWS_FONTS:
        file = (
            Path(os.environ["SystemRoot"])
            / "Fonts"
            / (WINDOWS_FONTS[name][int(bold)] + ".ttf")
        )
        if file.is_file():
            return ImageFont.truetype(
                str(file), 100, layout_engine=ImageFont.Layout.BASIC
            ), False
    return ImageFont.load_default(size=100), True


def ppt_fit(text, width, height, size, face, bold, metrics):
    """Greedy line wrapping in slide points with room for native font differences."""
    if not text:
        return 0.0, False
    f, approx = metric_font(face, bold)
    lines = 0
    if width <= 0 or height <= 0:
        return math.inf, approx

    def measure(word):
        key = (face, bold, word)
        if key not in metrics:
            metrics[key] = f.getlength(word) / 100
        return metrics[key] * size

    for paragraph in text.split("\n"):
        lines += 1
        line = 0
        for word in paragraph.split():
            length = measure(word)
            if length > width:
                return math.inf, approx
            space = measure(" ") if line else 0
            if line + space + length > width:
                lines += 1
                line = length
            else:
                line += space + length
    return lines * size * 1.2 / height, approx


def table_fit(grid, slot, metrics):
    widths = slot.get("widths") or [slot["w"] / slot["cols"]] * slot["cols"]
    heights = slot.get("heights") or [slot["h"] / slot["rows"]] * slot["rows"]
    size = table_points(slot)
    for i, row in enumerate(grid):
        for j, val in enumerate(row):
            ratio, _ = ppt_fit(
                val,
                widths[j] - 15,
                heights[i] - 7,
                size,
                "Calibri",
                not i or not j,
                metrics,
            )
            if ratio > 1:
                return False
    return True


def pdf_fit(text, slot):
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfbase.pdfmetrics import stringWidth

    face = "Helvetica-Bold" if slot["role"] == "title" else "Helvetica"
    size = min(slot["size"], slot["h"] * 0.75)
    lines = simpleSplit(text, face, size, slot["w"])
    return len(lines) * size * 1.2 <= slot["h"] and all(
        stringWidth(line, face, size) <= slot["w"] for line in lines
    )


def adapt_cover(layout):
    # A split cover with no image can retain its typography on the same background.
    slots = layout["slots"]
    text = [s for s in slots if s["role"] in ("title", "body")]
    media = [s for s in slots if s["role"] == "media" and not s.get("brand_candidate")]
    if (
        len(text) != 2
        or len(media) != 1
        or any(s["role"] in ("table", "block") for s in slots)
    ):
        return False
    image = media[0]
    if image["h"] < 0.65 * layout["height"] or not all(
        s["x"] + s["w"] <= image["x"] + 1 for s in text
    ):
        return False
    slots.remove(image)
    for slot in text:
        limit = right_limit(slot, slots, layout["width"])
        slot["w"] = max(slot["w"], min(limit, layout["width"] - 2 * slot["x"]))
    return True


def right_limit(slot, slots, width):
    """Only use empty horizontal space to the right of a left-aligned run."""
    if slot.get("fill") or slot.get("align", "LEFT") != "LEFT":
        return slot["w"]
    limit = width - max(10, width * 0.04)
    for other in slots:
        if other is slot or other["x"] + other["w"] <= slot["x"]:
            continue
        if other["y"] < slot["y"] + slot["h"] and other["y"] + other["h"] > slot["y"]:
            limit = min(limit, other["x"] - 6)
    return max(slot["w"], limit - slot["x"])


def candidate(kind, source, section, images, metrics, styles=None):
    from .composition import composition_warning, expand_table, reserve

    page = page_for(kind, source)
    slots = [s.copy() for s in page["slots"]]
    page = {**page, "slots": slots}
    auto = section.layout == "auto"
    notes = []
    adaptation = None
    score = 0.0
    grids = [s for s in slots if s["role"] == "table"]
    if section.brand_image and kind != "pptx":
        return "Brand positions require a PowerPoint layout."
    if section.images:
        if kind not in ("pptx", "pdf", "docx"):
            return "Pictures require PowerPoint, Word or PDF."
        if kind == "docx" or kind == "pdf" or (page.get("fresh") and not grids):
            reserve(page, kind, section, images)
        elif page.get("fresh") and grids:
            return "Use separate slides for a new grid and pictures."
    if kind == "eml":
        if (
            not section.title
            or not section.body
            or section.rows
            or "\n" in section.title
        ):
            return "Supply a single-line subject and a plain body without a table."
        return 0, page, "draft", [], None
    if kind == "xlsx" and (
        not section.rows or section.title or section.body or section.fields
    ):
        return "Supply rows only, including a header."
    if section.rows:
        if kind == "pdf":
            return "PDF output only accepts text fields."
        if len(grids) != 1:
            return "Choose a template with a single table."
        grid = grids[0]
        extra_cols = grid["cols"] - max(map(len, section.rows))
        extra_rows = grid["rows"] - len(section.rows)
        if extra_cols < 0 or (kind != "xlsx" and extra_rows < 0):
            return "Table exceeds layout capacity."
        score += 10 * extra_cols + abs(extra_rows)
        if (
            kind == "pptx"
            and auto
            and table_points(grid) < 15
            and expand_table(page, grid)
        ):
            adaptation = "taller_table"
        if kind == "pptx" and not table_fit(section.rows, grid, metrics):
            return "Table text may overflow. Shorten cells or choose a larger grid."
        if kind == "pptx" and table_points(grid) < 15:
            notes.append(
                f"Table text is {table_points(grid):.1f} pt. Check readability or choose a taller grid."
            )
        if kind == "xlsx":
            return score, page, "worksheet", [], None
    elif grids:
        if auto and kind == "pptx":
            return "A table layout requires rows."
        notes.append("Table left empty.")
        score += 80
    brand = [s for s in slots if s.get("brand_candidate")]
    if section.brand_image:
        if len(brand) != 1:
            return "A supplied brand image requires exactly one candidate position."
        brand[0]["image"] = images[section.brand_image]
    elif brand:
        notes.append(
            "Possible recurring brand mark omitted. Provide brand_image to replace it."
        )
    if kind == "pptx" and not section.images and auto and adapt_cover(page):
        adaptation = "expanded_text_cover"
    if kind == "pptx" and auto and page.get("inherited_background"):
        from .asset_layout import ink
        from .layout_rank import contrast

        # Imported masters are not copied. Only adjust transparent text that
        # disappeared against the replacement background. Preserve filled boxes.
        unfilled = [
            s
            for s in slots
            if s["role"] in ("title", "body", "folio") and not s.get("fill")
        ]
        if any(contrast(s, page) < 1.3 for s in unfilled):
            for slot in unfilled:
                if contrast(slot, page) < 4.5:
                    slot["fg"] = ink(page["background"])
            notes.append(
                "Adjusted text contrast after omitting an inherited background. Review colors."
            )
    if styles:
        from .layout_rank import contrast

        for s in slots:
            if s["role"] in ("title", "body", "folio") and "font" in styles:
                s["face"] = styles["font"][0]
            if s["role"] == "title" and "accent" in styles:
                s["fg"] = styles["accent"][0][1:].upper()
                if contrast(s, page) < 4.5:
                    return "The approved title color is too close to the background. Choose another layout or accent."
    media = [s for s in slots if s["role"] == "media" and not s.get("brand_candidate")]
    if len(section.images) > len(media):
        return "Too few picture positions."
    if kind == "pptx" and len(media) > len(section.images):
        if auto:
            return "A picture layout needs one image per position."
        notes.append("Unused picture positions omitted.")
    for slot, name in zip(media, section.images):
        image = images[name]
        slot["image"] = image
        ratio = (image.width / image.height) / (slot["w"] / slot["h"])
        score += 5 * (1 - min(ratio, 1 / ratio))
    try:
        contents = content(page, section)
    except ValueError:
        return "Too few text positions for the requested fields."
    usage = 0
    for slot, text in zip(slots, contents, strict=True):
        if slot["role"] not in ("title", "body"):
            continue
        if not text:
            score += 5
            continue
        if kind == "pptx":
            # Give illustrated summaries the largest legible body that still fits.
            if page.get("fresh") and section.images and slot["role"] == "body":
                for size in (21, 19, 17):
                    if (
                        ppt_fit(
                            text,
                            slot["w"],
                            slot["h"],
                            size,
                            slot["face"],
                            slot["bold"],
                            metrics,
                        )[0]
                        <= 1
                    ):
                        slot["size"] = size
                        break
            ratio, approx = ppt_fit(
                text,
                slot["w"],
                slot["h"],
                min(slot["size"], slot["h"] * 0.72),
                slot["face"],
                slot["bold"],
                metrics,
            )
            if ratio > 1 and auto:
                wider = right_limit(slot, slots, page["width"])
                if wider > slot["w"]:
                    slot["w"] = wider
                    ratio, approx = ppt_fit(
                        text,
                        wider,
                        slot["h"],
                        min(slot["size"], slot["h"] * 0.72),
                        slot["face"],
                        slot["bold"],
                        metrics,
                    )
                    adaptation = "widened_text"
                    score += 2
            if ratio > 1:
                return "Text may overflow. Shorten it or choose larger text boxes."
            usage = max(usage, ratio)
            if approx and "Fallback font metrics." not in notes:
                notes.append("Fallback font metrics.")
        if kind == "pdf":
            if any(ord(c) > 255 for c in text):
                return "PDF writer needs basic Latin text."
            if not pdf_fit(text, slot):
                return "Text does not fit the available PDF fields."
    if page.get("method") == "scan":
        notes.append("Inferred scan regions need visual confirmation.")
        score += 1
    if kind in ("pptx", "pdf"):
        warning = composition_warning(page, contents)
        if warning:
            if auto and any("image" in s for s in slots):
                return warning
            notes.append(warning)
            score += 20
    category = (
        "grid"
        if section.rows
        else "illustrated"
        if section.images
        else "cover"
        if adaptation == "expanded_text_cover"
        else "fields"
        if section.fields
        else "text"
    )
    return score + usage, page, category, notes, adaptation


def capacity(choices, section):
    grids = [
        (s["rows"], s["cols"])
        for p in choices
        for s in p["slots"]
        if s["role"] == "table"
    ]
    if section.rows:
        return {
            "requested_grid": [len(section.rows), max(map(len, section.rows))],
            "available_grids": sorted(set(grids))[:12],
        }
    return {
        "max_text_slots": max(
            (
                sum(s["role"] in ("title", "body") for s in page["slots"])
                for page in choices
            ),
            default=0,
        ),
        "available_picture_counts": sorted(
            {
                sum(
                    s["role"] == "media" and not s.get("brand_candidate")
                    for s in p["slots"]
                )
                for p in choices
            }
        ),
    }


def route(kind, layouts, sections, images, styles=None):
    """Return a content-free plan and the exact layouts used to write it."""
    from . import layout_rank

    weights = layout_rank.configured() if kind == "pptx" and layouts else None
    metrics = {}
    routes = []
    selected = []
    for i, section in enumerate(sections, 1):
        choices = layouts or [default_layout(kind, section)]
        automatic = section.layout == "auto"
        valid = []
        considered = []
        reasons = Counter()
        for index, page in enumerate(choices, 1):
            if not automatic and index != section.layout:
                continue
            considered.append(page_for(kind, page))
            res = candidate(kind, page, section, images, metrics, styles)
            if isinstance(res, str):
                reasons[res] += 1
            else:
                penalty, ready, role, notes, adaptation = res
                valid.append((penalty, index, ready, role, notes, adaptation))
        decision = {"section": i, "mode": "auto" if automatic else "explicit"}
        if not valid:
            if section.rows and len(reasons) > 1:
                reasons.pop("Choose a template with a single table.", None)
            decision.update(
                layout=None,
                issues=[msg for msg, _ in reasons.most_common(4)]
                or ["Layout number is outside the template."],
            )
            if considered:
                decision["capacity"] = capacity(considered, section)
        else:
            best = min(range(len(valid)), key=lambda i: (valid[i][0], valid[i][1]))
            if automatic and weights is not None and len(valid) > 1:
                if weights:
                    xs = [layout_rank.features(v[2], section) for v in valid]
                    scores = [layout_rank.score(x, weights) for x in xs]
                    best, decision["ranker"] = layout_rank.choose(xs, scores, best)
                else:
                    decision["ranker"] = "invalid_model_using_rules"
            _, index, page, role, notes, adaptation = valid[best]
            decision.update(layout=index, match=role)
            if notes:
                decision["review"] = notes
            if adaptation:
                decision["adaptation"] = adaptation
            if len(valid) > 1 and automatic:
                decision["alternatives"] = len(valid) - 1
            selected.append((page, section))
        routes.append(decision)
    complete = len(selected) == len(sections)
    return {
        "status": "ready" if complete else "needs_input",
        "writes": 0,
        "decisions": routes,
    }, selected if complete else []
