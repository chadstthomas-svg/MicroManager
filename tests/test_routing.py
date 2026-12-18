import io
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx.asset_layout import base_page, text_box
from micromanager_pptx.asset_routing import route
from micromanager_pptx.assets import (
    Section,
    _check_slides,
    create_asset,
    create_template,
    plan_asset,
)
from micromanager_pptx.slide_render import dimensions

AVAILABLE = all(
    find_spec(name)
    for name in ("pptx", "PIL", "docx", "openpyxl", "reportlab", "pypdfium2")
)


def table(rows, cols=3):
    page = base_page()
    page["slots"][1]["h"] = 55
    page["slots"].append(text_box(50, 260, 840, 240, "table", rows=rows, cols=cols))
    return page


class RenderTests(unittest.TestCase):
    def test_aspect(self):
        self.assertEqual(dimensions(720, 405), (960, 540))
        self.assertEqual(dimensions(612, 792), (742, 960))
        self.assertEqual(dimensions(720, 540), (960, 720))
        with self.assertRaises(ValueError):
            dimensions(0, 540)


@unittest.skipUnless(AVAILABLE, "Requires assets extra")
class RoutingTests(unittest.TestCase):
    def test_small_table_type_has_a_review_warning(self):
        small = table(5)
        small["slots"][-1]["h"] = 190
        plan, _ = route("pptx", [small], [Section(layout=1, rows=[["X"]] * 5)], {})
        self.assertIn("13.7 pt", str(plan["decisions"][0]["review"]))
        self.assertEqual(plan["status"], "ready")

    def test_cell_order_is_checked_on_its_slide(self):
        from pptx import Presentation

        from micromanager_pptx.asset_writer import write_pages

        section = Section(title="Test", rows=[["A", "B"], ["1", "2"]])
        _, selected = route("pptx", [table(2, 2)], [section], {})
        data = write_pages("pptx", selected)
        _check_slides(data, selected)
        deck = Presentation(io.BytesIO(data))
        cells = deck.slides[0].shapes[-1].table
        cells.cell(1, 0).text, cells.cell(1, 1).text = "2", "1"
        altered = io.BytesIO()
        deck.save(altered)
        with self.assertRaisesRegex(ValueError, "table verification failed on slide 1"):
            _check_slides(altered.getvalue(), selected)

    def test_cover_does_not_expand_over_a_mark(self):
        cover = base_page()
        cover["slots"] = [
            text_box(30, 25, 300, 80, "title"),
            text_box(30, 140, 300, 80),
            text_box(450, 0, 500, 540, "media"),
            text_box(840, 25, 80, 45, "media", brand_candidate=True),
        ]
        _, selected = route("pptx", [cover], [Section(title="Report")], {})
        slot = selected[0][0]["slots"][0]
        self.assertLess(slot["x"] + slot["w"], 840)

    def test_grid_and_pin(self):
        grid = [["A", "B", "C"]] * 4
        sections = [
            Section(title="Orders", rows=grid),
            Section(title="Heading", body="Notes"),
            Section(layout=1, rows=grid),
        ]
        report, pages = route("pptx", [table(5), base_page(), table(4)], sections, {})
        self.assertEqual([d["layout"] for d in report["decisions"]], [3, 2, 1])
        self.assertEqual(len(pages), 3)
        self.assertEqual(report["writes"], 0)
        self.assertNotIn("Orders", str(report))

    def test_bad_section_abstains_for_entire_batch(self):
        report, pages = route(
            "pptx",
            [base_page(), table(4)],
            [Section(title="OK"), Section(rows=[["X"]] * 5)],
            {},
        )
        self.assertFalse(pages)
        self.assertEqual(report["status"], "needs_input")
        self.assertEqual(
            report["decisions"][1]["capacity"]["available_grids"], [(4, 3)]
        )

    def test_no_overflow_or_intrusion(self):
        small = base_page()
        small["slots"][0]["w"] = 76
        small["slots"][0]["h"] = 45
        small["slots"].append(text_box(150, 54, 250, 90, "block"))
        report, _ = route(
            "pptx", [small, base_page()], [Section(title="An operating review")], {}
        )
        self.assertEqual(report["decisions"][0]["layout"], 2)
        report, pages = route(
            "pptx", [small], [Section(title="An operating review", layout=1)], {}
        )
        self.assertFalse(pages)
        self.assertIn("overflow", str(report))

    def test_no_duplicate_tables(self):
        grid = table(4)
        grid["slots"].append(grid["slots"][-1].copy())
        report, pages = route("pptx", [grid], [Section(rows=[["one"]])], {})
        self.assertFalse(pages)
        self.assertEqual(report["status"], "needs_input")

    def test_routing_other_formats(self):
        for kind in ("xlsx", "docx"):
            report, _ = route(
                kind,
                [table(5, 3), table(3, 2)],
                [Section(rows=[["One", "Two"]] * 3)],
                {},
            )
            self.assertEqual(report["decisions"][0]["layout"], 2)
        tiny = base_page()
        tiny["slots"][0]["h"] = 11
        tiny["slots"][0]["w"] = 4
        report, _ = route("pdf", [tiny, base_page()], [Section(title="Long title")], {})
        self.assertEqual(report["decisions"][0]["layout"], 2)

    def test_image_scope_and_consent(self):
        from PIL import Image
        from PIL.PngImagePlugin import PngInfo
        from pptx import Presentation
        from pptx.util import Pt

        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(
                os.environ,
                MICROMANAGER_DIR=d,
                MICROMANAGER_RENDER="0",
                MICROMANAGER_CREATE="1",
            ),
        ):
            root = Path(d)
            info = PngInfo()
            info.add_text("Comment", "TEST_PRIVATE_METADATA")
            for name, color in [("Old.png", "red"), ("Approved.png", "green")]:
                Image.new("RGB", (80, 40), color).save(root / name, pnginfo=info)
            p = Presentation()
            for i in range(3):
                slide = p.slides.add_slide(p.slide_layouts[6])
                slide.shapes.add_picture(
                    str(root / "Old.png"), Pt(5), Pt(5), Pt(40), Pt(20)
                )
                slide.shapes.add_textbox(
                    Pt(50), Pt(100), Pt(300), Pt(90)
                ).text = "SOURCE_PRIVATE_TEXT"
                if i == 2:
                    slide.shapes.add_picture(
                        str(root / "Old.png"), Pt(110), Pt(220), Pt(300), Pt(160)
                    )
            p.save(root / "original.pptx")
            t = create_template("original.pptx", "clean.potx")
            self.assertEqual([l["brand_candidates"] for l in t["layouts"]], [1, 1, 1])
            self.assertEqual([l["media_slots"] for l in t["layouts"]], [0, 0, 1])
            with ZipFile(root / "clean.potx") as z:
                self.assertFalse(any(n.startswith("ppt/media") for n in z.namelist()))
            before = set(root.iterdir())
            preview = plan_asset("new.pptx", [Section(title="New")], "clean.potx")
            self.assertIn("omitted", str(preview))
            self.assertEqual(before, set(root.iterdir()))
            with self.assertRaises(ValueError):
                create_asset("new.pptx", [Section(title="New")], "clean.potx", "0" * 64)
            with self.assertRaises(ValueError):
                create_asset(
                    "new.pptx",
                    [Section(title="New", images=["../Approved.png"])],
                    "clean.potx",
                )
            create_asset(
                "new.pptx",
                [
                    Section(title="New"),
                    Section(
                        title="Next",
                        brand_image="Approved.png",
                        images=["Approved.png"],
                    ),
                ],
                "clean.potx",
                preview["template_sha256"],
            )
            deck = Presentation(root / "new.pptx")
            self.assertEqual(
                [sum(s.shape_type == 13 for s in sl.shapes) for sl in deck.slides],
                [0, 2],
            )
            for s in deck.slides[1].shapes:
                if s.shape_type == 13:
                    self.assertEqual(
                        Image.open(io.BytesIO(s.image.blob)).getpixel((0, 0))[:3],
                        (0, 128, 0),
                    )
                    self.assertNotIn(b"TEST_PRIVATE_METADATA", s.image.blob)
            blocked = create_asset(
                "no.pptx",
                [Section(title="OK"), Section(rows=[["Missing table"]])],
                "clean.potx",
            )
            self.assertEqual(blocked["status"], "needs_input")
            self.assertFalse((root / "no.pptx").exists())
