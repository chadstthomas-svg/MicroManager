"""Exercise approved picture sourcing with deterministic, offline fixtures."""

import hashlib
import io
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server, web_image
from micromanager_pptx.assets import Section, audit_pictures, create_asset, plan_asset

FORMATS = ("pptx", "docx", "pdf")


class Scope(unittest.IsolatedAsyncioTestCase):
    async def test_source_access(self):
        for access, create in (("prompt", "1"), ("", "1"), ("prompt", "0")):
            with patch.dict(
                os.environ,
                MICROMANAGER_IMAGE_HOSTS="",
                MICROMANAGER_IMAGE_ACCESS=access,
                MICROMANAGER_CREATE=create,
            ):
                tools = {t.name: t for t in await create_server().list_tools()}
                self.assertEqual(
                    "source_web_image" in tools, access == "prompt" and create == "1"
                )
                if "source_web_image" in tools:
                    a = tools["source_web_image"].annotations
                    self.assertTrue(a.openWorldHint)
                    self.assertFalse(a.readOnlyHint)
                self.assertNotIn(
                    "source_web_image",
                    {t.name for t in await create_server(True).list_tools()},
                )


@unittest.skipUnless(
    all(find_spec(n) for n in ("PIL", "docx", "pptx", "pypdf", "reportlab")),
    "Install assets",
)
class Sources(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            MICROMANAGER_DIR=tmp.name,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_RENDER="0",
            MICROMANAGER_IMAGE_ACCESS="",
            MICROMANAGER_IMAGE_HOSTS="photos.example.org",
        )
        env.start()
        self.addCleanup(env.stop)
        for name, size, color in [
            ("large", (1100, 760), "salmon"),
            ("same", (1100, 760), "salmon"),
            ("similar", (825, 570), "salmon"),
            ("tiny", (64, 48), "green"),
            ("other", (1024, 820), "purple"),
        ]:
            Image.new("RGB", size, color).save(self.root / (name + ".png"))
        self.big = (self.root / "large.png").read_bytes()
        self.pin = hashlib.sha256(self.big).hexdigest()

    def test_readback_and_recovery_all_formats(self):
        for kind in FORMATS:
            with self.subTest(kind=kind):
                src = "source." + kind
                create_asset(src, [Section(title="Origin", images=["large.png"])])
                wanted = {
                    "subject": "Specimen",
                    "candidates": [
                        {"file": "absent.png"},
                        {"file": "tiny.png"},
                        {"file": src, "picture": 1},
                    ],
                }
                args = (
                    "final." + kind,
                    [Section(title="Verified", image_requests=[wanted])],
                )
                plan = plan_asset(*args)
                self.assertEqual(plan["status"], "ready", plan)
                self.assertEqual(plan["sourcing"]["selected"][0]["candidate"], 3)
                self.assertEqual(
                    plan["sourcing"]["rejected"],
                    {"missing_or_unavailable": 1, "low_resolution": 1},
                )
                result = create_asset(*args, images_sha256=plan["images_sha256"])
                self.assertEqual(result["quality"]["status"], "pass")
                self.assertEqual(result["sourcing"], plan["sourcing"])
                check = audit_pictures(args[0], expected_count=2, min_ppi=500)
                self.assertEqual(check["embedded_shortfall"], 1)
                self.assertEqual(
                    check["quality"]["placements"][0]["flags"], ["low_resolution"]
                )

    def test_ordered_sources_backtrack_and_repeated_logo(self):
        a = {
            "subject": "Scene",
            "candidates": [{"file": "large.png"}, {"file": "other.png"}],
        }
        b = {"subject": "Highlight", "candidates": [{"file": "same.png"}]}
        plan = plan_asset(
            "f.pptx", [Section(image_requests=[a]), Section(image_requests=[b])]
        )
        self.assertEqual([r["candidate"] for r in plan["sourcing"]["selected"]], [2, 1])
        self.assertEqual(plan["sourcing"]["rejected"]["duplicate"], 1)
        b["candidates"] = [{"file": "similar.png"}]
        a["candidates"] = a["candidates"][:1]
        with self.subTest("similar"):
            plan = plan_asset("g.pptx", [Section(image_requests=[a, b])])
            self.assertEqual(plan["status"], "needs_input")
            self.assertIn("possible_duplicate", plan["rejected"])
        b["allow_repeat"] = True
        args = ("intentional.pdf", [Section(image_requests=[a, b])])
        plan = plan_asset(*args)
        result = create_asset(*args, images_sha256=plan["images_sha256"])
        self.assertEqual(result["quality"]["placements"][1]["match"], "similar")

    def test_no_guessing_and_library_integrity(self):
        request = {"subject": "Example", "require_credit": True, "require_pin": True}
        s = Section(title="Example", body="Source credit", image_requests=[request])
        src = self.root / "collection.json"
        library = {
            "Example": [
                {"file": "other.png", "sha256": self.pin, "credit": "Source credit"},
                {"file": "large.png", "credit": "Source credit"},
                {"file": "large.png", "sha256": self.pin, "credit": "Missing credit"},
            ]
        }
        src.write_text(json.dumps(library))
        plan = plan_asset("brief.pdf", [s], image_library=src.name)
        self.assertEqual(plan["status"], "needs_input")
        self.assertEqual(
            set(plan["rejected"]), {"source_changed", "missing_pin", "missing_credit"}
        )
        library["Example"].append(
            {"file": "large.png", "sha256": self.pin, "credit": "Source credit"}
        )
        src.write_text(json.dumps(library))
        plan = plan_asset("brief.pdf", [s], image_library=src.name)
        self.assertNotIn("Source credit", str(plan))
        self.assertTrue(plan["sourcing"]["selected"][0]["pinned"])
        with self.assertRaisesRegex(ValueError, "Preview"):
            create_asset("brief.pdf", [s], image_library=src.name)
        src.write_text(json.dumps(library, indent=2))
        with self.assertRaisesRegex(ValueError, "changed"):
            create_asset(
                "brief.pdf",
                [s],
                image_library=src.name,
                images_sha256=plan["images_sha256"],
            )
        self.assertFalse((self.root / "brief.pdf").exists())
        for bad in ("../x.png", "https://photos.example.org/x.jpg", r"C:\private.png"):
            src.write_text(json.dumps({"Example": [{"file": bad}]}))
            with self.assertRaises(ValueError):
                plan_asset("brief.pdf", [s], image_library=src.name)

    def test_crop_detection_and_no_hidden_pixels(self):
        from pptx import Presentation
        from pptx.util import Inches

        d = Presentation()
        pic = d.slides.add_slide(d.slide_layouts[6]).shapes.add_picture(
            io.BytesIO(self.big), Inches(1), Inches(1), width=Inches(4)
        )
        pic.crop_left = 0.25
        d.save(self.root / "cropped.pptx")
        check = audit_pictures("cropped.pptx", expected_count=1, min_ppi=96)
        self.assertEqual(check["status"], "review")
        self.assertEqual(check["quality"]["placements"][0]["crop_percent"], 25)
        s = Section(
            image_requests=[
                {
                    "subject": "Photo",
                    "candidates": [{"file": "cropped.pptx", "picture": 1}],
                }
            ]
        )
        blocked = plan_asset("no.pptx", [s])
        self.assertEqual(blocked["status"], "needs_input")
        self.assertEqual(blocked["rejected"], {"cropped_or_masked": 1})

    def test_web_candidates_and_provenance(self):
        page = "https://photos.example.org/study?token=secret"
        html = b'<img src="/small.png" alt="Cherry blossom"><img alt="Cherry blossom" src="/large.png?token=secret">'

        def fetch(url, html_flag=False):
            return (
                html
                if html_flag
                else (self.root / "tiny.png").read_bytes()
                if "small" in url
                else self.big,
                url,
            )

        with patch.object(web_image, "fetch", side_effect=fetch):
            imported = web_image.source_web_image(page, "Cherry blossom", "source.png")
            self.assertEqual(imported["matches"], 2)
            self.assertNotIn("secret", str(imported))
            self.assertEqual(imported["download_sha256"], self.pin)
            s = Section(
                image_requests=[
                    {"subject": "Tree", "candidates": [{"file": "source.png"}]}
                ]
            )
            report = plan_asset("sample.pdf", [s])
            record = report["sourcing"]["selected"][0]
            self.assertEqual(record["source"], "web_import")
            self.assertEqual(record["host"], "photos.example.org")
            self.assertNotIn("secret", str(report))
            (self.root / "source.png").write_bytes(
                (self.root / "other.png").read_bytes()
            )
            self.assertEqual(
                plan_asset("sample.pdf", [s])["sourcing"]["selected"][0]["source"],
                "local",
            )
            self.assertEqual(
                web_image.source_web_image(page, "Pine", "missing.png")["writes"], 0
            )
        with patch.object(
            web_image,
            "fetch",
            side_effect=[
                (html, page),
                (self.big, page),
                ((self.root / "other.png").read_bytes(), page),
            ],
        ):
            self.assertEqual(
                web_image.source_web_image(page, "cherry", "ambiguous.png")["writes"], 0
            )
        self.assertFalse((self.root / "ambiguous.png").exists())

    def test_display_target_selects_a_larger_original(self):
        from PIL import Image

        from micromanager_pptx.picture_sources import DisplayTarget

        Image.new("RGB", (2200, 1520), "salmon").save(self.root / "full.png")
        mobile = DisplayTarget(page_width_px=1080, zoom=2)
        request = {
            "subject": "Example",
            "candidates": [{"file": "large.png"}, {"file": "full.png"}],
            "display": mobile.model_dump(),
        }
        for kind in ("docx", "pdf"):
            name = "mobile." + kind
            args = (name, [Section(title="Source size", image_requests=[request])])
            plan = plan_asset(*args)
            self.assertEqual(plan["sourcing"]["selected"][0]["candidate"], 2)
            self.assertEqual(plan["sourcing"]["rejected"]["display_resolution"], 1)
            result = create_asset(*args, images_sha256=plan["images_sha256"])
            self.assertEqual(
                result["quality"]["placements"][0]["display"]["status"], "pass"
            )
            out = audit_pictures(
                name, display=DisplayTarget(page_width_px=1440, zoom=3)
            )
            self.assertEqual(out["status"], "review")
            self.assertIn(
                "display_resolution", out["quality"]["placements"][0]["flags"]
            )
        request["candidates"] = request["candidates"][:1]
        result = plan_asset(
            "blocked.pdf", [Section(title="Example", image_requests=[request])]
        )
        self.assertEqual(result["status"], "needs_input")
        self.assertGreater(result["display_shortfalls"][0]["required_pixels"][0], 1100)

    def test_display_fit_width_and_zoom(self):
        from micromanager_pptx.picture_sources import DisplayTarget

        page = DisplayTarget(page_width_px=1080, zoom=2)
        view = page.measure(600, [300, 150], [1080, 540])
        self.assertEqual(view["status"], "pass")
        self.assertEqual(view["required_pixels"], [1080, 540])
        self.assertEqual(view["max_zoom"], 2)
        self.assertEqual(
            page.measure(600, [300, 150], [1079, 540])["status"], "larger_source_needed"
        )
        self.assertEqual(
            page.measure(None, [300, 150], [1080, 540])["status"], "unverified"
        )
