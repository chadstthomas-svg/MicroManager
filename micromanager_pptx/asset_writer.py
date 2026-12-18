"""Clean-room writers. No source ZIP, media, relationships or instructions enter a writer."""

import io
import math

from .asset_layout import base_page, ink, switch, text_box


def page_for(target, layout):
    if target == "xlsx":
        grid = next(
            (s for s in layout["slots"] if s["role"] == "table"),
            {"role": "table", "cols": 4, "rows": 8},
        )
        return {**layout, "slots": [grid]}
    if target in ("pptx", "pdf") and not all("x" in s for s in layout["slots"]):
        page = base_page(960, 540) if target == "pptx" else base_page(612, 792)
        for dst, src in zip(page["slots"], layout["slots"]):
            for k in ("face", "fg", "bold"):
                if k in src:
                    dst[k] = src[k]
        return page
    return layout


def value(role, n):
    return {
        "title": "[Title]",
        "body": f"[Text {n}]",
        "media": "[Image]",
        "table": "[Table]",
        "folio": "[#]",
    }[role]


def content(page, section):
    slots = page["slots"]
    if section is None:
        return [
            value(s["role"], i + 1) if s["role"] != "block" else ""
            for i, s in enumerate(slots)
        ]
    result = [""] * len(slots)
    usable = [i for i, s in enumerate(slots) if s["role"] in ("title", "body")]
    if not section.title and len(usable) > 1 and slots[usable[0]]["role"] == "title":
        usable = usable[1:]
    values = [x for x in (section.title, section.body) if x] + section.fields
    if len(usable) < len(values):
        raise ValueError(
            f"Layout has {len(usable)} text slots. Choose a different layout or supply fewer fields."
        )
    for idx, text in zip(usable, values):
        result[idx] = text
    if section.rows and sum(s["role"] == "table" for s in slots) != 1:
        raise ValueError("Choose a layout with exactly one table")
    return result


def table_data(slot, section):
    rows, cols = slot["rows"], slot["cols"]
    if section is None:
        return [[f"[Column {i + 1}]" for i in range(cols)]] + [
            [""] * cols for _ in range(rows - 1)
        ]
    if not section.rows:
        return [[""] * cols for _ in range(rows)]
    if len(section.rows) > rows or any(len(r) > cols for r in section.rows):
        raise ValueError("The supplied grid exceeds the template table size")
    return [r + [""] * (cols - len(r)) for r in section.rows] + [
        [""] * cols for _ in range(rows - len(section.rows))
    ]


def table_points(slot):
    return min(16, max(8, slot["h"] / slot["rows"] * 0.36))


def ppt(pages, template):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    p = Presentation()
    for rid, rel in list(p.part.rels.items()):
        if rel.reltype.endswith("/printerSettings"):
            p.part.drop_rel(rid)
    width, height = pages[0][0]["width"], pages[0][0]["height"]
    p.slide_width, p.slide_height = Pt(width), Pt(height)
    for layout, section in pages:
        slide = p.slides.add_slide(p.slide_layouts[6])
        if layout.get("hide_slide"):
            slide._element.set("show", "0")
        bg = layout["background"]
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(bg)
        xscale, yscale = width / layout["width"], height / layout["height"]
        for slot, text in zip(layout["slots"], content(layout, section), strict=True):
            box = [
                Pt(slot[k] * scale)
                for k, scale in zip(
                    ("x", "y", "w", "h"), (xscale, yscale, xscale, yscale)
                )
            ]
            role = slot["role"]
            if role == "table":
                table = slide.shapes.add_table(slot["rows"], slot["cols"], *box).table
                if "widths" in slot:
                    for col, col_width in zip(table.columns, slot["widths"]):
                        col.width = Pt(col_width * xscale)
                    for row, row_height in zip(table.rows, slot["heights"]):
                        row.height = Pt(row_height * yscale)
                for i, row in enumerate(table_data(slot, section)):
                    for j, v in enumerate(row):
                        cell = table.cell(i, j)
                        band = slot.get("bands", ["143B57", "E9F2F5", "FFFFFF"])
                        tint = band[0 if not i else min(1 + (i - 1) % 2, len(band) - 1)]
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = RGBColor.from_string(tint)
                        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                        cell.text = v
                        for para in table.cell(i, j).text_frame.paragraphs:
                            para.font.color.rgb = RGBColor.from_string(ink(tint))
                            para.font.bold = not i or not j
                            para.font.size = Pt(table_points(slot))
                continue
            if role == "media" and not template:
                if "image" not in slot:
                    continue
                image = slot["image"]
                scale = min(box[2] / image.width, box[3] / image.height)
                iw, ih = round(image.width * scale), round(image.height * scale)
                shape = slide.shapes.add_picture(
                    io.BytesIO(image.data),
                    box[0] + (box[2] - iw) // 2,
                    box[1] + (box[3] - ih) // 2,
                    iw,
                    ih,
                )
                shape.name = (
                    "MM approved brand" if slot.get("brand_candidate") else "MM picture"
                )
                continue
            shape = slide.shapes.add_textbox(*box)
            shape.name = (
                "MM brand candidate" if slot.get("brand_candidate") else "MM " + role
            )
            frame = shape.text_frame
            frame.auto_size = None
            frame.word_wrap = True
            frame.margin_bottom = frame.margin_top = frame.margin_left = (
                frame.margin_right
            ) = 0
            frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            color = slot.get("fill")
            if role == "media":
                color = "DCE7EB" if ink(bg) == "182B41" else "284E5B"
                text = "[Image]" if template else ""
            if role == "folio" and not template:
                text = str(len(p.slides))
            if color:
                shape.fill.solid()
                shape.fill.fore_color.rgb = RGBColor.from_string(color)
            if not text:
                continue
            frame.text = text
            for para in frame.paragraphs:
                align = "CENTER" if role == "media" else slot.get("align")
                para.alignment = {
                    "CENTER": PP_ALIGN.CENTER,
                    "RIGHT": PP_ALIGN.RIGHT,
                }.get(align, PP_ALIGN.LEFT)
                for run in para.runs:
                    run.font.size = Pt(min(slot["size"], slot["h"] * 0.72))
                    run.font.name = slot["face"]
                    run.font.bold = slot["bold"]
                    run.font.color.rgb = RGBColor.from_string(
                        ink(color) if role == "media" else slot["fg"]
                    )
        if not template and ("matrix" in layout or "plot" in layout):
            from .data_brief import add_objects

            add_objects(slide, layout, section)
    out = io.BytesIO()
    p.save(out)
    return switch(out.getvalue(), "pptx", True) if template else out.getvalue()


def word(pages, template):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    d = Document()
    first = pages[0][0]
    if "margins" in first:
        sec = d.sections[0]
        sec.page_width, sec.page_height = Pt(first["width"]), Pt(first["height"])
        sec.top_margin, sec.right_margin, sec.bottom_margin, sec.left_margin = map(
            Pt, first["margins"]
        )
    for i, (layout, section) in enumerate(pages):
        if i:
            d.add_page_break()
        for slot, text in zip(layout["slots"], content(layout, section), strict=True):
            role = slot["role"]
            if "image" in slot:
                im = slot["image"]
                sec = d.sections[0]
                span = (sec.page_width - sec.left_margin - sec.right_margin) / 12700
                high = (sec.page_height - sec.top_margin - sec.bottom_margin) / 12700
                scale = min(span / im.width, high * 0.55 / im.height)
                para = d.add_paragraph()
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                para.add_run().add_picture(
                    io.BytesIO(im.data),
                    width=Pt(im.width * scale),
                    height=Pt(im.height * scale),
                )
            elif role == "table":
                grid = table_data(slot, section)
                t = d.add_table(rows=len(grid), cols=len(grid[0]))
                t.style = "Table Grid"
                for row, values in zip(t.rows, grid):
                    for cell, v in zip(row.cells, values):
                        cell.text = v
            elif text:
                para = d.add_paragraph(
                    style="Heading 1" if role == "title" else "Normal"
                )
                para.alignment = {
                    "CENTER": WD_ALIGN_PARAGRAPH.CENTER,
                    "RIGHT": WD_ALIGN_PARAGRAPH.RIGHT,
                }.get(slot.get("align"), WD_ALIGN_PARAGRAPH.LEFT)
                run = para.add_run(text)
                run.bold = slot.get("bold", role == "title")
                run.font.name = slot.get("face", "Arial")
                native = "margins" in layout
                run.font.size = Pt(
                    slot["size"] if native else 24 if role == "title" else 11
                )
                run.font.color.rgb = RGBColor.from_string(
                    slot["fg"] if native else "143B57"
                )
    out = io.BytesIO()
    d.save(out)
    return switch(out.getvalue(), "docx", True) if template else out.getvalue()


def excel(pages, template):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    for idx, (layout, section) in enumerate(pages):
        s = wb.active if not idx else wb.create_sheet()
        s.title = f"Sheet {idx + 1}"
        spec = layout["slots"][0]
        if section and (
            not section.rows or section.title or section.body or section.fields
        ):
            raise ValueError(
                "For spreadsheets supply rows only, including a header row"
            )
        rows = table_data(spec, None) if template else section.rows
        cols = max(map(len, rows))
        if cols > spec["cols"]:
            raise ValueError("Too many columns for this template")
        bg = layout.get("header_color", "143B57")
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row, 1):
                cell = s.cell(i, j, v)
                cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                cell.font = Font(
                    name=spec.get("face", "Calibri"),
                    bold=i == 1,
                    color=ink(bg) if i == 1 else "182B41",
                )
                cell.fill = PatternFill(
                    "solid",
                    fgColor=bg if i == 1 else "E9F2F5" if i % 2 == 0 else "FFFFFF",
                )
        for i in range(1, cols + 1):
            s.column_dimensions[get_column_letter(i)].width = layout.get(
                "widths", [22] * cols
            )[i - 1]
        s.row_dimensions[1].height = 26
        s.freeze_panes = "A2"
    wb.template = template
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def pdf(pages, template):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import ImageReader, simpleSplit
    from reportlab.pdfgen.canvas import Canvas

    out = io.BytesIO()
    c = Canvas(out, pageCompression=1)
    c.setTitle("Reusable form" if template else "Document")
    for index, (layout, section) in enumerate(pages):
        w, h = layout["width"], layout["height"]
        c.setPageSize((w, h))
        c.setFillColor(HexColor("#" + layout["background"]))
        c.rect(0, 0, w, h, fill=1, stroke=0)
        if section and section.rows:
            raise ValueError("PDF output supports text fields only")
        for n, (slot, text) in enumerate(
            zip(layout["slots"], content(layout, section), strict=True)
        ):
            x, y, width, height = [slot[k] for k in ("x", "y", "w", "h")]
            if slot["role"] == "block":
                continue
            if "image" in slot:
                im = slot["image"]
                c.drawImage(
                    ImageReader(io.BytesIO(im.data)),
                    x,
                    h - y - height,
                    width,
                    height,
                    preserveAspectRatio=True,
                    anchor="c",
                    mask="auto",
                )
                continue
            if template:
                c.acroForm.textfield(
                    name=f"page{index + 1}_{slot['role']}_{n + 1}",
                    tooltip=text,
                    x=x,
                    y=h - y - height,
                    width=width,
                    height=height,
                    fontSize=min(16, height * 0.62),
                    fieldFlags="multiline" if height > 32 else "",
                    fillColor=HexColor("#F1F6FA"),
                    borderColor=HexColor("#507890"),
                    borderWidth=0.6,
                )
            elif text:
                face = "Helvetica-Bold" if slot["role"] == "title" else "Helvetica"
                if any(ord(k) > 255 for k in text):
                    raise ValueError("Use basic Latin characters with this PDF writer")
                size = min(slot["size"], height * 0.75)
                lines = simpleSplit(text, face, size, width)
                if len(lines) * size * 1.2 > height or any(
                    c.stringWidth(line, face, size) > width for line in lines
                ):
                    raise ValueError(
                        "Content does not fit the PDF field. Shorten it or choose a larger layout."
                    )
                c.setFillColor(HexColor("#" + slot["fg"]))
                c.setFont(face, size)
                for j, line in enumerate(lines):
                    c.drawString(x, h - y - size * (1 + j * 1.2), line)
        c.showPage()
    c.save()
    return out.getvalue()


def mail(pages, template):
    from email.message import EmailMessage
    from email.policy import SMTP

    msg = EmailMessage(policy=SMTP)
    msg["X-Unsent"] = "1"
    if template:
        msg["Subject"] = "[Subject]"
        count = max(1, sum(s["role"] == "body" for s in pages[0][0]["slots"]))
        msg.set_content("\n\n".join(f"[Paragraph {i + 1}]" for i in range(count)))
    else:
        if len(pages) != 1:
            raise ValueError("One section per email")
        section = pages[0][1]
        if not section.title or not section.body or section.rows:
            raise ValueError("Email needs a subject in title and a plain body")
        msg["Subject"] = section.title
        msg.set_content("\n\n".join([section.body, *section.fields]))
    return msg.as_bytes()


def default_layout(kind, section):
    layout = base_page(612, 792) if kind == "pdf" else base_page()
    layout["fresh"] = True
    if kind == "xlsx":
        layout["slots"] = [{"role": "table", "rows": 100, "cols": 60}]
    elif section.rows and kind in ("pptx", "docx"):
        layout["slots"][1]["h"] = 60
        layout["slots"].append(
            text_box(
                65,
                262,
                830,
                238,
                "table",
                rows=len(section.rows),
                cols=max(map(len, section.rows)),
            )
        )
    return layout


def write(kind, layouts, sections=None):
    if sections is None:
        return write_pages(
            kind, [(page_for(kind, layout), None) for layout in layouts], True
        )
    from .asset_routing import route

    plan, pages = route(kind, layouts, sections, {})
    if plan["status"] != "ready":
        raise ValueError("No compatible layout")
    return write_pages(kind, pages)


def write_pages(kind, pages, template=False):
    if any(
        not math.isfinite(d)
        for page, _ in pages
        for d in (page["width"], page["height"])
    ):
        raise ValueError("Nonfinite layout dimensions")
    return {"pptx": ppt, "docx": word, "xlsx": excel, "pdf": pdf, "eml": mail}[kind](
        pages, template
    )
