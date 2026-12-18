"""Minimal editable text layout. No file paths, URLs or template code from the caller."""

import unicodedata
from io import BytesIO

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Pt


def build(slides, styles):
    deck = Presentation()
    for rid, rel in list(deck.part.rels.items()):
        if rel.reltype.endswith("/printerSettings"):
            deck.part.drop_rel(rid)
    deck.slide_width, deck.slide_height = Pt(960), Pt(540)
    accent = styles["accent"][0][1:]
    title_font = styles["font"][0]
    expected = []
    for i, spec in enumerate(slides):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor.from_string("08172D")
        runs = []

        def add(name, text, y, height, size, font, color, slide=slide, runs=runs):
            text = unicodedata.normalize("NFC", text)
            if any(unicodedata.category(c) == "Cc" and c != "\n" for c in text):
                raise ValueError("Use plain slide copy without control characters")
            box = slide.shapes.add_textbox(Pt(64), Pt(y), Pt(832), Pt(height))
            box.name = name
            frame = box.text_frame
            frame.auto_size = None
            frame.word_wrap = True
            frame.vertical_anchor = MSO_ANCHOR.TOP
            frame.margin_left = frame.margin_right = frame.margin_top = (
                frame.margin_bottom
            ) = 0
            for n, line in enumerate(text.split("\n")):
                paragraph = frame.add_paragraph() if n else frame.paragraphs[0]
                paragraph.space_after = Pt(0)
                if line:
                    run = paragraph.add_run()
                    run.text = line
                    runs.append(line)
                    run.font.name = font
                    run.font.size = Pt(size)
                    run.font.color.rgb = RGBColor.from_string(color)

        add(
            "Title",
            spec.title,
            50,
            116,
            42 if len(spec.title) < 60 else 34,
            title_font,
            "FFF4DE",
        )
        if spec.highlight:
            add(
                "Highlight",
                spec.highlight,
                177,
                90,
                56 if len(spec.highlight) < 18 else 40,
                "Segoe UI",
                accent,
            )
        top = 280 if spec.highlight else 182
        add(
            "Body",
            spec.body,
            top,
            474 - top,
            23 if len(spec.body) < 220 else 19,
            "Segoe UI",
            "DBE9F8",
        )
        add(
            "Folio",
            f"{i + 1:02}   /   {len(slides):02}",
            486,
            30,
            15,
            "Segoe UI",
            accent,
        )
        expected.append(runs)
    out = BytesIO()
    deck.save(out)
    return out.getvalue(), expected
