"""Exercise the opt-in MCP using actual Office packages and its isolated worker."""

import io
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from micromanager_pptx import create_server
from micromanager_pptx.brief_route import BriefRequest
from micromanager_pptx.powerpoint_task import powerpoint_task


class ClientRouting(unittest.TestCase):
    def test_route_or_stop(self):
        task = BriefRequest("repair", "brief.json", "old.pptx", "new.pptx")
        for eligible, available in ((False, True), (True, False)):
            self.assertEqual(
                task.route(eligible=eligible, available=available)["route"], "standard"
            )

        def decide(result):
            return task.route(eligible=True, available=True, result=result)

        self.assertEqual(decide(None)["tool"], "powerpoint_task")
        self.assertEqual(
            decide({"status": "unchanged", "writes": 0, "next": "stop"})["route"],
            "stop",
        )
        self.assertEqual(
            decide({"status": "verified", "writes": 0, "next": "stop"})["route"],
            "review",
        )
        self.assertEqual(
            decide({"status": "review", "issues": {"3": ["small_title"]}})["issues"],
            {"3": ["small_title"]},
        )
        self.assertEqual(
            decide(
                {
                    "status": "verified",
                    "writes": 1,
                    "filename": "new.pptx",
                    "sha256": "a" * 64,
                    "next": "stop",
                }
            )["route"],
            "stop",
        )


class CompactRegistration(unittest.IsolatedAsyncioTestCase):
    async def test_profile_local_and_explicit(self):
        with patch.dict(os.environ, MICROMANAGER_CREATE="1"):
            full = {t.name: t for t in await create_server().list_tools()}
            self.assertFalse(full["powerpoint_task"].annotations.readOnlyHint)
            self.assertNotIn(
                "powerpoint_task",
                {t.name for t in await create_server(True).list_tools()},
            )
            tools = await create_server(compact_pptx=True).list_tools()
            self.assertEqual([t.name for t in tools], ["powerpoint_task"])
            self.assertFalse(tools[0].annotations.readOnlyHint)
            self.assertFalse(tools[0].annotations.destructiveHint)
            with self.assertRaises(ValueError):
                create_server(http=True, compact_pptx=True)
        with (
            patch.dict(os.environ, MICROMANAGER_CREATE="0"),
            self.assertRaises(ValueError),
        ):
            create_server(compact_pptx=True)


@unittest.skipUnless(find_spec("pptx") and find_spec("PIL"), "Install the assets extra")
class BriefTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, MICROMANAGER_CREATE="1", MICROMANAGER_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.brief = [
            {"title": "Open the account", "images": ["a.png"]},
            {
                "title": "Record the fee",
                "body": "The fee is 75 dollars.",
                "images": ["b.png"],
            },
            {"title": "Send the receipt", "body": "Archive the receipt."},
        ]
        self.save_brief()
        for name, color in (("a", "teal"), ("b", "orange")):
            Image.new("RGB", (360, 120), color).save(
                self.root / (name + ".png"), compress_level=1
            )

    def save_brief(self):
        (self.root / "Brief.json").write_text(json.dumps(self.brief), encoding="utf8")

    def task(self, action, source=None, filename=None, **kwargs):
        return powerpoint_task(action, "Brief.json", source, filename, True, **kwargs)

    def make(self):
        result = self.task("create", filename="master.pptx")
        self.assertEqual(result["status"], "verified", result)
        self.assertEqual(result["original_images"], 2)
        self.assertNotIn("receipt", json.dumps(result))
        with ZipFile(self.root / "master.pptx") as z:
            return {k: z.read(k) for k in z.namelist()}

    def damage(self, parts):
        with ZipFile(self.root / "faults.pptx", "w", ZIP_DEFLATED) as z:
            for name, value in parts.items():
                z.writestr(name, value)
        return (self.root / "faults.pptx").read_bytes()

    def test_combined_repairs_and_no_repeat(self):
        parts = self.make()
        slide = "ppt/slides/slide2.xml"
        parts[slide] = (
            parts[slide]
            .replace(b"<p:sld ", b'<p:sld show="false" ')
            .replace(b"75 dollars", b"57 dollars")
        )
        del parts["ppt/media/image2.png"]
        original = self.damage(parts)
        report = self.task("verify", "faults.pptx")
        self.assertEqual(
            set(report["issues"]["2"]), {"hidden", "body_mismatch", "missing_image"}
        )
        result = self.task(
            "repair", "faults.pptx", "out.pptx", expected_sha256=report["source_sha256"]
        )
        self.assertEqual(result["rechecked"], [2])
        self.assertEqual(result["reused"], 2)
        self.assertEqual(result["original_images"], 2)
        self.assertEqual(result["writes"], 1)
        self.assertEqual(original, (self.root / "faults.pptx").read_bytes())
        with ZipFile(self.root / "out.pptx") as z:
            self.assertIn(b"75 dollars", z.read(slide))
            for name in [
                "ppt/presentation.xml",
                "ppt/slides/slide1.xml",
                "ppt/slides/slide3.xml",
            ]:
                self.assertEqual(z.read(name), parts[name])
        clean = self.task("repair", "out.pptx", "duplicate.pptx")
        self.assertEqual(clean["status"], "unchanged")
        self.assertEqual(clean["next"], "stop")
        self.assertFalse((self.root / "duplicate.pptx").exists())

    def test_link_repair_does_not_fetch(self):
        parts = self.make()
        name = "ppt/slides/slide1.xml"
        parts[name] = parts[name].replace(b"r:embed=", b"r:link=")
        rel = "ppt/slides/_rels/slide1.xml.rels"
        parts[rel] = parts[rel].replace(
            b'Target="../media/image1.png"',
            b'Target="https://example.invalid/file.png" TargetMode="External"',
        )
        del parts["ppt/media/image1.png"]
        self.damage(parts)
        result = self.task("repair", "faults.pptx", "ok.pptx")
        self.assertEqual(result["fixed"], {"1": ["linked_image"]})
        with ZipFile(self.root / "ok.pptx") as z:
            self.assertNotIn(b"External", z.read(rel))
            self.assertIn(
                (self.root / "a.png").read_bytes(),
                [z.read(p) for p in z.namelist() if p.startswith("ppt/media/")],
            )

    def test_ambiguous_or_unreadable_no_write(self):
        parts = self.make()
        slide = "ppt/slides/slide2.xml"
        for before, after in [
            (b"Record the fee", b"Wrong order"),
            (b'sz="2100"', b'sz="1000"'),
            (b"75 dollars", b"XX"),
        ]:
            damaged = parts[slide].replace(before, after)
            self.assertNotEqual(parts[slide], damaged)
            self.damage({**parts, slide: damaged})
            result = self.task("repair", "faults.pptx", "reject.pptx")
            self.assertEqual(result["status"], "review")
            self.assertFalse((self.root / "reject.pptx").exists())
        parts["ppt/media/image1.png"] = parts["ppt/media/image2.png"]
        self.damage(parts)
        result = self.task("repair", "faults.pptx", "reject.pptx")
        self.assertEqual(result["issues"], {"1": ["different_image"]})
        self.assertEqual(result["writes"], 0)

    def test_reject_stale_unsafe_and_overwrite(self):
        self.make()
        with self.assertRaises(ValueError):
            self.task("create", filename="master.pptx")
        with self.assertRaises(ValueError):
            self.task("repair", "master.pptx", "new.pptx", expected_sha256="0" * 64)
        with self.assertRaises(ValueError):
            self.task("verify", "../master.pptx")
        self.brief[0]["images"] = ["../a.png"]
        self.save_brief()
        with self.assertRaises(ValueError):
            self.task("create", filename="new.pptx")
        self.assertFalse((self.root / "new.pptx").exists())

    def test_original_png_opt_in_is_bounded(self):
        from PIL import Image, PngImagePlugin

        from micromanager_pptx.asset_layout import picture

        bare = (self.root / "a.png").read_bytes()
        self.assertEqual(picture(bare, True), bare)
        self.assertNotEqual(picture(bare), bare)
        self.assertNotIn(b"private", picture(bare + b"private", True))
        buf = io.BytesIO()
        info = PngImagePlugin.PngInfo()
        info.add_text("test", "private")
        Image.new("RGB", (12, 12)).save(buf, format="PNG", pnginfo=info)
        self.assertNotIn(b"private", picture(buf.getvalue(), True))
