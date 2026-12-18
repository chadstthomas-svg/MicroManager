"""Content-free layout extraction worker. Input bytes only. Never render through Office."""

import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from zipfile import ZipFile

from defusedxml import ElementTree as ET

M = 1024**2
FONT_NAMES = (
    "Arial",
    "Calibri",
    "Cambria",
    "Georgia",
    "Aptos",
    "Aptos Display",
    "Verdana",
    "Segoe UI",
    "Segoe UI Semibold",
    "Times New Roman",
    "Helvetica",
    "Courier New",
    "Trebuchet MS",
    "Tahoma",
    "Garamond",
    "Franklin Gothic Medium",
    "Consolas",
    "Century Gothic",
    "Palatino Linotype",
)


def check(ok):
    if not ok:
        raise ValueError("Layout outside supported limits")


def font(name):
    return name if name in FONT_NAMES else "Arial"


def color(value, default=None):
    return (
        value.upper()
        if isinstance(value, str) and re.fullmatch("[0-9a-fA-F]{6}", value)
        else default
    )


def ink(bg):
    return (
        "182B41"
        if sum(
            int(bg[i : i + 2], 16) * w for i, w in zip((0, 2, 4), (0.299, 0.587, 0.114))
        )
        > 143
        else "FCFAF4"
    )


def text_box(
    x, y, w, h, role="body", size=18, face="Arial", fg="182B41", bold=False, **attrs
):
    return dict(
        x=round(x, 2),
        y=round(y, 2),
        w=round(w, 2),
        h=round(h, 2),
        role=role,
        size=round(min(80, max(8, size)), 1),
        face=font(face),
        fg=fg,
        bold=bool(bold),
        **attrs,
    )


def base_page(w=960, h=540):
    return {
        "width": w,
        "height": h,
        "background": "FFFFFF",
        "slots": [
            text_box(
                w * 0.07,
                h * 0.10,
                w * 0.86,
                h * 0.2,
                "title",
                min(w / 19, 38),
                "Georgia",
                bold=True,
            ),
            text_box(w * 0.07, h * 0.35, w * 0.86, h * 0.55, "body", min(w / 32, 21)),
        ],
    }


def select(seq, page, limit):
    if page:
        check(1 <= page <= len(seq))
        return [seq[page - 1]]
    check(0 < len(seq) <= limit)
    return seq


def deck(data, page):
    from pptx import Presentation
    from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL

    def rgb(obj, default):
        return (
            color(str(obj.rgb), default) if obj.type == MSO_COLOR_TYPE.RGB else default
        )

    def fill(f, default):
        return rgb(f.fore_color, default) if f.type == MSO_FILL.SOLID else default

    p = Presentation(io.BytesIO(data))
    width, height = round(p.slide_width.pt, 2), round(p.slide_height.pt, 2)
    check(72 <= width <= 4000 and 72 <= height <= 4000)
    pages = []
    repeated = {}
    for slide in select(p.slides, page, 30):
        inherited = bool(slide.follow_master_background)
        bg = fill(slide.background.fill, "FFFFFF")
        slots = []
        title = False
        for shape in slide.shapes:
            box = [shape.left, shape.top, shape.width, shape.height]
            if None in box or shape.rotation:
                continue
            x, y, w, h = [v.pt for v in box]
            x, y = max(x, 0), max(y, 0)
            w, h = min(width - x, w), min(height - y, h)
            if min(w, h) < 6:
                continue
            if shape.has_table:
                rows = len(shape.table.rows)
                cols = len(shape.table.columns)
                check(rows <= 40 and cols <= 16)
                tbl = shape.table
                bands = [
                    fill(tbl.cell(r, 0).fill, default)
                    for r, default in zip(
                        range(min(3, rows)), ("143B57", "F0F5F6", "FFFFFF")
                    )
                ]
                slots.append(
                    text_box(
                        x,
                        y,
                        w,
                        h,
                        "table",
                        rows=rows,
                        cols=cols,
                        bands=bands,
                        widths=[v.width.pt for v in tbl.columns],
                        heights=[v.height.pt for v in tbl.rows],
                    )
                )
            elif shape.shape_type in (13, 3, 11) or shape.name in (
                "MM media",
                "MM brand candidate",
            ):
                slot = text_box(x, y, w, h, "media")
                slots.append(slot)
                if shape.name == "MM brand candidate":
                    slot["brand_candidate"] = True
                # Detect repeated small edge marks, excluding galleries and hero artwork.
                # A match is only a hint. Never return the pixels, filename or content hash.
                edge = min(
                    x / width,
                    y / height,
                    (width - x - w) / width,
                    (height - y - h) / height,
                )
                if (
                    shape.shape_type == 13
                    and edge <= 0.08
                    and w * h <= 0.04 * width * height
                ):
                    location = tuple(round(v / 3) for v in (x, y, w, h))
                    key = (hashlib.sha256(shape.image.blob).digest(), location)
                    repeated.setdefault(key, []).append((len(pages), slot))
            elif shape.has_text_frame and shape.text.strip():
                local = fill(shape.fill, None)
                runs = [
                    run
                    for para in shape.text_frame.paragraphs
                    for run in para.runs
                    if run.text.strip()
                ]
                if not runs:
                    continue
                r = runs[0].font
                role = "title" if not title else "body"
                named_folio = shape.name.casefold() in ("folio", "mm folio") and (
                    shape.text.strip().isdecimal() or shape.text.strip() == "[#]"
                )
                if named_folio or (y > height * 0.9 and w < width * 0.17):
                    role = "folio"
                elif role == "title":
                    title = True
                size = r.size.pt if r.size else (32 if role == "title" else 18)
                slots.append(
                    text_box(
                        x,
                        y,
                        w,
                        h,
                        role,
                        size,
                        r.name,
                        rgb(r.color, ink(local or bg)),
                        r.bold,
                        fill=local,
                        align=str(shape.text_frame.paragraphs[0].alignment).split(" ")[
                            0
                        ]
                        if shape.text_frame.paragraphs[0].alignment
                        else "LEFT",
                    )
                )
            elif shape.has_text_frame and fill(shape.fill, None):
                slots.append(text_box(x, y, w, h, "block", fill=fill(shape.fill, None)))
        check(0 < len(slots) <= 120)
        pages.append(
            {
                "width": width,
                "height": height,
                "background": bg,
                "slots": slots,
                "inherited_background": inherited,
            }
        )
    for matches in repeated.values():
        if len({i for i, _ in matches}) >= max(2, (len(pages) + 1) // 2):
            for _, slot in matches:
                slot["brand_candidate"] = True
    return pages


def original_png(data):
    """Only retain a complete PNG stream with known chunks and valid checksums."""
    import zlib

    offset = 8
    allowed = {
        b"IHDR",
        b"IDAT",
        b"PLTE",
        b"tRNS",
        b"gAMA",
        b"sRGB",
        b"cHRM",
        b"pHYs",
        b"caBX",
        b"IEND",
    }
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        end = offset + 8 + size
        if kind not in allowed or end + 4 > len(data):
            return False
        if zlib.crc32(data[offset + 4 : end]) != int.from_bytes(
            data[end : end + 4], "big"
        ):
            return False
        offset = end + 4
        if kind == b"IEND":
            return size == 0 and offset == len(data)
    return False


def picture(data, keep_png=False):
    """Validate static local image inputs and strip container metadata before embedding."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as im:
        check(im.width * im.height <= 12_000_000 and getattr(im, "n_frames", 1) == 1)
        raster = ImageOps.exif_transpose(im).convert("RGBA")
        check(raster.getchannel("A").getbbox() is not None)
        if keep_png and im.format == "PNG" and original_png(data):
            return data
        raster.info.clear()
        buf = io.BytesIO()
        raster.save(buf, format="PNG")
        check(buf.tell() <= 10 * M)
        return buf.getvalue()


def word(data):
    from docx import Document
    from docx.text.paragraph import Paragraph

    d = Document(io.BytesIO(data))
    s = d.sections[0]

    def pt(value, default):
        return value.pt if value is not None else default

    width, height = pt(s.page_width, 612), pt(s.page_height, 792)
    margins = [
        pt(getattr(s, k + "_margin"), 54) for k in ("top", "right", "bottom", "left")
    ]
    check(
        144 <= width <= 2400
        and 144 <= height <= 2400
        and min(margins) >= 0
        and width - sum(margins[1::2]) >= 72
        and height - sum(margins[::2]) >= 72
    )
    slots = []
    for item in d.iter_inner_content():
        if isinstance(item, Paragraph):
            if not item.text.strip():
                if item._p.xpath(".//w:drawing"):
                    slots.append({"role": "media"})
                    check(len(slots) <= 200)
                continue
            style = item.style
            f = next((r.font for r in item.runs if r.text.strip()), style.font)
            role = (
                "title"
                if not slots or style.name.startswith(("Heading", "Title"))
                else "body"
            )
            rgb = f.color.rgb or style.font.color.rgb
            slots.append(
                {
                    "role": role,
                    "face": font(f.name or style.font.name),
                    "size": min(
                        60,
                        max(
                            8,
                            pt(
                                f.size or style.font.size, 24 if role == "title" else 11
                            ),
                        ),
                    ),
                    "fg": color(str(rgb), "182B41"),
                    "bold": bool(f.bold or style.font.bold),
                    "align": str(item.alignment).split(" ")[0],
                }
            )
        else:
            rows, cols = len(item.rows), len(item.columns)
            check(1 <= rows <= 60 and 1 <= cols <= 20)
            slots.append({"role": "table", "rows": rows, "cols": cols})
        check(len(slots) <= 200)
    check(slots)
    return [
        {
            "width": width,
            "height": height,
            "background": "FFFFFF",
            "margins": margins,
            "slots": slots,
        }
    ]


def sheets(data, page):
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(data), keep_links=False)
    result = []
    for ws in select(
        [s for s in book.worksheets if s.sheet_state == "visible"], page, 12
    ):
        check(ws.max_column <= 60 and ws.max_row <= 50000)
        cols = ws.max_column
        check(cols > 0)
        from openpyxl.utils import get_column_letter

        widths = [
            min(80, max(6, ws.column_dimensions[get_column_letter(i)].width or 13))
            for i in range(1, cols + 1)
        ]
        header = ws.cell(1, 1)
        bg = (
            color(str(header.fill.fgColor.rgb)[-6:], "143B57")
            if header.fill.patternType == "solid"
            else "143B57"
        )
        result.append(
            {
                "width": 792,
                "height": 612,
                "background": "FFFFFF",
                "widths": widths,
                "header_color": bg,
                "slots": [
                    {
                        "role": "table",
                        "cols": cols,
                        "rows": max(2, min(100, ws.max_row)),
                        "face": font(header.font.name),
                    }
                ],
            }
        )
    return result


def pdf(data, page):
    import pypdfium2 as pdfium
    from pypdf import PdfReader

    src = PdfReader(io.BytesIO(data), strict=True)
    check(
        not src.is_encrypted
        and not any(
            k in src.root_object
            for k in ("/OpenAction", "/AA", "/Perms", "/Collection")
        )
    )
    result = []
    with pdfium.PdfDocument(data) as doc:
        for idx in select(range(len(doc)), page, 20):
            sheet = doc[idx]
            w, h = sheet.get_size()
            check(144 <= w <= 2400 and 144 <= h <= 2400 and sheet.get_rotation() == 0)
            if "/AcroForm" in src.root_object:
                form = src.root_object["/AcroForm"]
                check(
                    "/XFA" not in form
                    and "/SigFlags" not in form
                    and 0 < len(form["/Fields"]) <= 1200
                )
                slots = []
                fields = src.pages[idx].get("/Annots", [])
                check(0 < len(fields) <= 60)
                for obj in fields:
                    field = obj.get_object()
                    check(
                        field.get("/FT") == "/Tx"
                        and field.get("/Subtype") == "/Widget"
                        and not any(k in field for k in ("/A", "/AA", "/Parent"))
                    )
                    x, b, r, t = map(float, field["/Rect"])
                    check(0 <= x < r <= w + 0.01 and 0 <= b < t <= h + 0.01)
                    slots.append(
                        text_box(
                            x,
                            h - t,
                            r - x,
                            t - b,
                            "title" if not slots else "body",
                            min(16, (t - b) * 0.62),
                        )
                    )
                result.append(
                    {
                        "width": w,
                        "height": h,
                        "background": "FFFFFF",
                        "slots": slots,
                        "method": "form",
                    }
                )
                continue
            text = sheet.get_textpage()
            rects = []
            for n in range(min(1500, text.count_rects())):
                l, b, r, t = text.get_rect(n)
                if 0 <= l < r <= w and 0 <= b < t <= h and r - l > 5:
                    rects.append((l, h - t, r, h - b))
            source = "native"
            if not rects:
                # Project dark pixels into line bands. No text, images or OCR strings leave this worker.
                source = "scan"
                image = (
                    sheet.render(scale=900 / max(w, h), draw_annots=False)
                    .to_pil()
                    .convert("L")
                )
                mask = image.point(lambda p: 255 if p < 140 else 0)
                xproj, yproj = mask.getprojection()
                left = next((n for n, k in enumerate(xproj) if k), 0)
                right = next((n for n in range(mask.width - 1, -1, -1) if xproj[n]), 0)
                start = None
                for n, k in enumerate([*yproj, 0]):
                    if k and start is None:
                        start = n
                    elif not k and start is not None:
                        if 2 <= n - start <= 0.18 * mask.height:
                            rects.append(
                                (
                                    w * left / mask.width,
                                    h * start / mask.height,
                                    w * right / mask.width,
                                    h * n / mask.height,
                                )
                            )
                        start = None
            slots = []
            for x, y, r, b in sorted(rects, key=lambda v: v[1]):
                if slots and y < slots[-1]["y"] + slots[-1]["h"] + 1:
                    continue
                if w - x < 56 or h - y < 10:
                    continue
                height = min(h - y, max(10, b - y + 4))
                slots.append(
                    text_box(
                        x,
                        y,
                        min(w - x - 2, max(r - x, 90)),
                        height,
                        "title" if not slots else "body",
                        min(24, height * 0.7),
                    )
                )
                if len(slots) == 60:
                    break
            if (
                not slots
                and next(
                    sheet.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]), None
                )
                is not None
            ):
                slots.append(text_box(0, 0, w, h, "media"))
            check(slots)
            result.append(
                {
                    "width": w,
                    "height": h,
                    "background": "FFFFFF",
                    "slots": slots,
                    "method": source,
                }
            )
    return result


def substitute(data, old, new):
    buffer = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as z, ZipFile(buffer, "w", compression=8) as out:
        for name in z.namelist():
            raw = z.read(name)
            if name == "[Content_Types].xml":
                check(old.encode() in raw)
                raw = raw.replace(old.encode(), new.encode())
            out.writestr(name, raw)
    return buffer.getvalue()


KINDS = {
    "pptx": "presentationml.presentation",
    "docx": "wordprocessingml.document",
    "xlsx": "spreadsheetml.sheet",
}
NATIVE = {"potx": "pptx", "dotx": "docx", "xltx": "xlsx"}


def switch(data, kind, template):
    normal = KINDS[kind] + ".main+xml"
    alternate = normal.split(".")[0] + ".template.main+xml"
    return (
        substitute(data, normal, alternate)
        if template
        else substitute(data, alternate, normal)
    )


def layout(data, ext, page):
    if ext == "pdf":
        return pdf(data, page)
    if ext == "eml":
        from email.parser import BytesParser
        from email.policy import default

        msg = BytesParser(policy=default).parsebytes(data)
        check(msg["From"] or msg["X-Unsent"] == "1")
        body = msg.get_body(preferencelist=("plain",))
        check(body and page in (0, 1))
        count = max(
            1,
            min(
                12,
                len(
                    [
                        s
                        for s in body.get_content().replace("\r\n", "\n").split("\n\n")
                        if s.strip()
                    ]
                ),
            ),
        )
        return [
            {
                "width": 612,
                "height": 792,
                "background": "FFFFFF",
                "slots": [{"role": "title"}] + [{"role": "body"} for _ in range(count)],
            }
        ]
    with ZipFile(io.BytesIO(data)) as z:
        check(
            len(z.infolist()) <= 5000
            and sum(i.file_size for i in z.infolist()) <= 64 * M
            and len({n.casefold() for n in z.namelist()}) == len(z.infolist())
        )
        for i in z.infolist():
            n = i.filename.lower()
            check(
                i.file_size <= 12 * M
                and not i.flag_bits & 1
                and not n.startswith("/")
                and ".." not in n.split("/")
                and "\\" not in n
            )
            if n.endswith((".xml", ".rels")):
                ET.fromstring(z.read(i), forbid_dtd=True)
    if ext in NATIVE:
        ext = NATIVE[ext]
        data = switch(data, ext, False)
    if ext == "pptx":
        return deck(data, page)
    if ext == "docx":
        check(page in (0, 1))
        return word(data)
    if ext == "xlsx":
        return sheets(data, page)
    raise ValueError("unsupported")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from reader import windows_limit

    if os.name == "nt":
        windows_limit()
    else:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024 * M, 1024 * M))

    # Picture processing is strictly local, including libraries in the worker.
    def deny_network(event, args):
        if event in {
            "socket.connect",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.sendto",
        }:
            raise PermissionError("No network access in the file worker")

    sys.addaudithook(deny_network)
    if sys.argv[1] == "repair-brief":
        from brief_worker import run

        run()
        sys.exit(0)
    if sys.argv[1].startswith("repair-"):
        from asset_repair import run

        run(sys.argv[1][7:])
        sys.exit(0)
    body = sys.stdin.buffer.read(32 * M + 1)
    check(0 < len(body) <= 32 * M)
    if sys.argv[1] == "picture":
        sys.stdout.buffer.write(picture(body, keep_png=sys.argv[2] == "1"))
    elif sys.argv[1].startswith("extract-"):
        from picture_quality import UnsafeFrame, extract

        try:
            encoded = picture(extract(body, sys.argv[1][8:], int(sys.argv[2])))
        except UnsafeFrame:
            sys.exit(23)
        sys.stdout.buffer.write(encoded)
    elif sys.argv[1].startswith(("quality-", "visual-")):
        from picture_quality import quality

        try:
            mode, kind = sys.argv[1].split("-", 1)
            report = quality(body, kind, int(sys.argv[2]), visual=mode == "visual")
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            ArithmeticError,
            RuntimeError,
        ):
            report = {
                "status": "unverified",
                "reason": "Check independent drawing geometry or repair unsupported pictures first.",
            }
        print(json.dumps(report, allow_nan=False))
    elif sys.argv[1].startswith("audit-"):
        from asset_portability import inspect

        print(json.dumps(inspect(body, sys.argv[1][6:])))
    else:
        print(json.dumps(layout(body, sys.argv[1], int(sys.argv[2])), allow_nan=False))
