"""Optional, isolated native PowerPoint inspection of trusted, preflighted snapshots."""

import json
from pathlib import Path


def dimensions(width, height):
    """Keep the aspect ratio of the source, including portrait PDF conversions."""
    if min(width, height) <= 0:
        raise ValueError("Invalid slide size")
    scale = 960 / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def visible_bounds(text):
    """PowerPoint's paragraph range can include space after the last glyph."""
    count = text.Length
    r = text.Characters(1, count) if count else text
    x, y = r.BoundLeft, r.BoundTop
    return x, y, x + r.BoundWidth, y + r.BoundHeight


def render(root, role):
    from PIL import Image, ImageChops
    from win32com.client import Dispatch

    app = Dispatch("PowerPoint.Application")
    deck = app.Presentations.Open(
        str(root / (role + ".pptx")), ReadOnly=True, Untitled=True, WithWindow=False
    )
    try:
        width, height = deck.PageSetup.SlideWidth, deck.PageSetup.SlideHeight
        pixels = dimensions(width, height)
        slides = {}
        for i in range(1, deck.Slides.Count + 1):
            slide = deck.Slides(i)
            key = str(slide.SlideID)
            target = root / f"{role}-{key}.png"
            slide.Export(str(target), "PNG", *pixels)
            slide.Export(str(root / f"stable-{key}.png"), "PNG", *pixels)
            with Image.open(target) as a, Image.open(root / f"stable-{key}.png") as b:
                a, b = a.convert("RGB"), b.convert("RGB")
                if a.size != pixels or b.size != a.size:
                    raise ValueError("Unexpected render size")
                stable = ImageChops.difference(a, b).getbbox() is None
                blank = all(hi - lo <= 1 for lo, hi in a.getextrema())
            problems = []
            checked = 0
            for shape in slide.Shapes:
                if (
                    not shape.HasTextFrame
                    or not shape.TextFrame.HasText
                    or shape.Rotation
                ):
                    continue
                checked += 1
                x, y, right, bottom = visible_bounds(shape.TextFrame.TextRange)
                code = None
                if min(x, y) < -2 or right > width + 2 or bottom > height + 2:
                    code = "text_outside_slide"
                elif (
                    bottom > shape.Top + shape.Height + 3
                    or right > shape.Left + shape.Width + 3
                    or x < shape.Left - 3
                    or y < shape.Top - 3
                ):
                    code = "check_text_fit"
                if code:
                    problems.append({"shape": shape.Id, "code": code})
            slides[key] = {
                "slide": i,
                "pixels": pixels,
                "stable": stable,
                "uniform": blank,
                "text_boxes": checked,
                "flags": problems[:20],
            }
        return slides
    finally:
        deck.Close()


def main():
    root = Path.cwd()
    prior = render(root, "approved") if (root / "approved.pptx").exists() else {}
    current = render(root, "draft")
    if prior:
        from PIL import Image, ImageChops

        for key in prior.keys() & current.keys():
            with (
                Image.open(root / f"approved-{key}.png") as left,
                Image.open(root / f"draft-{key}.png") as right,
            ):
                if left.size != right.size:
                    current[key]["flags"].append(
                        {"code": "different_render_dimensions"}
                    )
                    continue
                width, height = right.size
                diff = ImageChops.difference(left.convert("RGB"), right.convert("RGB"))
                r, g, b = diff.split()
                mask = ImageChops.lighter(ImageChops.lighter(r, g), b)
                box = mask.getbbox()
                current[key]["delta"] = {
                    "changed_pixels": width * height - mask.histogram()[0],
                    "stable": prior[key]["stable"] and current[key]["stable"],
                    "region": [
                        round(v / (width if i % 2 == 0 else height), 7)
                        for i, v in enumerate(box)
                    ]
                    if box
                    else None,
                }
    print(json.dumps(current))


if __name__ == "__main__":
    main()
