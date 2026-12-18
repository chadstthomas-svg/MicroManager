"""Coverage for adaptive routing, editable charts and independent data defects."""

import io
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from micromanager_pptx.brief_route import select_profile
from micromanager_pptx.powerpoint_task import powerpoint_task


def table():
    return [
        ["Period", "Open", "Closed"],
        ["April", "145", "129"],
        ["May", "228", "176"],
    ]


def chart():
    return {
        "kind": "line",
        "categories": ["April", "May"],
        "series": [
            {"name": "Open", "values": [145, 228]},
            {"name": "Closed", "values": [129, 176]},
        ],
    }


def unpack(blob):
    with ZipFile(io.BytesIO(blob)) as archive:
        return {k: archive.read(k) for k in archive.namelist()}


def packed(items):
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for key, value in items.items():
            archive.writestr(key, value)
    return stream.getvalue()


class Profiles(unittest.TestCase):
    def test_staircase(self):
        def level(rows):
            return select_profile(rows, approved=True, all_visible=True)

        title = {"title": "Summary"}
        self.assertEqual(select_profile([title]), "standard")
        self.assertEqual(level([title]), "simple")
        self.assertEqual(level([{**title, "table": table()}]), "table")
        self.assertEqual(level([{**title, "chart": chart()}]), "chart")
        self.assertEqual(
            level([{**title, "chart": chart(), "table": table()}]), "mixed"
        )
        for bad in (
            {"chart": {**chart(), "kind": "pie"}},
            {"table": [["a", "b"], ["c"]]},
            {"chart": chart(), "images": ["X.png"]},
            {"animation": "fly"},
        ):
            self.assertEqual(level([{**title, **bad}]), "standard")


@unittest.skipUnless(find_spec("pptx") and find_spec("PIL"), "Install the assets extra")
class DataSlides(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(
            os.environ, MICROMANAGER_CREATE="1", MICROMANAGER_DIR=str(self.root)
        )
        env.start()
        self.addCleanup(env.stop)
        self.rows = [
            {"title": "Service review", "body": "Service volumes by month"},
            {"title": "Open and closed", "chart": chart(), "table": table()},
            {"title": "Monthly comparison", "chart": {**chart(), "kind": "column"}},
        ]
        self.write()
        self.assertEqual(
            powerpoint_task("create", "b.json", filename="original.pptx")["status"],
            "verified",
        )
        self.original = unpack((self.root / "original.pptx").read_bytes())
        self.book = "ppt/embeddings/Microsoft_Excel_Sheet1.xlsx"
        self.plot = "ppt/charts/chart1.xml"
        self.slide = "ppt/slides/slide2.xml"
        self.sheet = "xl/worksheets/sheet1.xml"

    def write(self):
        (self.root / "b.json").write_text(json.dumps(self.rows), encoding="utf8")

    def attempt(self, parts, name="out.pptx"):
        source = packed(parts)
        (self.root / "draft.pptx").write_bytes(source)
        report = powerpoint_task("repair", "b.json", "draft.pptx", name)
        self.assertEqual(source, (self.root / "draft.pptx").read_bytes())
        return report

    def test_repairs_layers_in_a_single_slide(self):
        bad = self.original.copy()
        wb = unpack(bad[self.book])
        wb[self.sheet] = wb[self.sheet].replace(b">176<", b">810<")
        bad[self.book] = packed(wb)
        bad[self.plot] = bad[self.plot].replace(b">145.0<", b">113<")
        self.assertNotEqual(bad[self.plot], self.original[self.plot])
        bad[self.slide] = (
            bad[self.slide]
            .replace(b">228<", b">201<")
            .replace(b"<p:sld ", b'<p:sld show="0" ')
        )
        r = self.attempt(bad)
        self.assertEqual(r["status"], "verified", r)
        self.assertEqual(
            set(r["fixed"]["2"]), {"hidden", "table.B3", "chart.B2", "workbook.C3"}
        )
        self.assertEqual(r["rechecked"], [2])
        self.assertEqual(r["reused"], 2)
        actual = unpack((self.root / "out.pptx").read_bytes())
        for k in set(actual) - {self.book, self.plot, self.slide}:
            self.assertEqual(actual[k], self.original[k])
        self.assertIn(b">176.0<", unpack(actual[self.book])[self.sheet])
        self.assertIn(b">145.0<", actual[self.plot])
        self.assertIn(b">228<", actual[self.slide])
        self.assertEqual(
            powerpoint_task("verify", "b.json", "out.pptx")["status"], "verified"
        )

    def test_book_only_and_clean_copy(self):
        wb = unpack(self.original[self.book])
        wb[self.sheet] = wb[self.sheet].replace(b">145<", b">911<")
        report = self.attempt({**self.original, self.book: packed(wb)})
        self.assertEqual(report["fixed"], {"2": ["workbook.B2"]})
        self.assertEqual(
            unpack((self.root / "out.pptx").read_bytes())[self.plot],
            self.original[self.plot],
        )
        self.assertEqual(
            self.attempt(self.original, "clean.pptx")["status"], "unchanged"
        )
        self.assertFalse((self.root / "clean.pptx").exists())

    def test_picture_repair_preserves_verified_books(self):
        from PIL import Image

        Image.new("RGB", (480, 160), "teal").save(self.root / "cover.png")
        self.rows[0]["images"] = ["cover.png"]
        self.write()
        result = powerpoint_task("create", "b.json", filename="image.pptx")
        self.assertEqual(result["status"], "verified")
        parts = unpack((self.root / "image.pptx").read_bytes())
        del parts["ppt/media/image1.png"]
        parts[self.plot] = parts[self.plot].replace(b">145.0<", b">900<")
        result = self.attempt(parts)
        self.assertEqual(result["fixed"], {"1": ["missing_image"], "2": ["chart.B2"]})
        self.assertEqual(result["rechecked"], [1, 2])
        updated = unpack((self.root / "out.pptx").read_bytes())
        self.assertEqual(updated[self.book], parts[self.book])

    def test_small_table_text_requires_review(self):
        import re

        changed = re.sub(rb'sz="1[4-8]00"', b'sz="900"', self.original[self.slide])
        self.assertNotEqual(changed, self.original[self.slide])
        result = self.attempt({**self.original, self.slide: changed})
        self.assertEqual(result["status"], "review")
        self.assertFalse((self.root / "out.pptx").exists())

    def test_preserve_ambiguous_objects(self):
        for key, before, after in [
            (self.slide, b">Period<", b">Site<"),
            (self.plot, b"$B$2", b"$B$3"),
            (self.plot, b">April<", b">June<"),
            (self.plot, b"lineChart", b"areaChart"),
        ]:
            value = self.original[key].replace(before, after)
            self.assertNotEqual(value, self.original[key])
            result = self.attempt({**self.original, key: value})
            self.assertEqual(result["status"], "review")
            self.assertFalse((self.root / "out.pptx").exists())

    def test_reject_unknown_packages_or_active_workbooks(self):
        wb = unpack(self.original[self.book])
        for workbook in [
            {**wb, "xl/vbaProject.bin": b"blocked"},
            {
                **wb,
                self.sheet: wb[self.sheet].replace(b"<v>145", b"<f>SUM(1)</f><v>145"),
            },
            {**wb, "extra.xml": b"<extra/>"},
        ]:
            result = self.attempt({**self.original, self.book: packed(workbook)})
            self.assertEqual(result["status"], "review")
        for file in ["ppt/embeddings/other.xlsx", "ppt/embeddings/other.bin"]:
            self.assertEqual(
                self.attempt({**self.original, file: packed(wb)})["status"], "review"
            )
        self.assertFalse((self.root / "out.pptx").exists())

    def test_no_silent_downscale_or_invalid_chart(self):
        self.rows[1]["table"][1][1] = "W" * 48
        self.write()
        result = powerpoint_task("create", "b.json", filename="small.pptx")
        self.assertEqual(result["status"], "review")
        self.assertFalse((self.root / "small.pptx").exists())
        for bad in ([1], [1, float("nan")], [2, 1e99]):
            self.rows[1]["chart"]["series"][0]["values"] = bad
            self.write()
            with self.assertRaises(ValueError):
                powerpoint_task("create", "b.json", filename="small.pptx")
