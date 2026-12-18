"""Portability tests use local fixtures and never call the network."""

import os
import socket
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx import create_server
from micromanager_pptx import web_image as web
from micromanager_pptx.asset_layout import base_page, text_box
from micromanager_pptx.asset_routing import route
from micromanager_pptx.assets import Section, audit_pictures, create_asset, plan_asset
from micromanager_pptx.web_image import Candidates, connect, import_web_image, origin


class WebTests(unittest.IsolatedAsyncioTestCase):
    async def test_scope(self):
        with patch.dict(
            os.environ, MICROMANAGER_IMAGE_ACCESS="prompt", MICROMANAGER_CREATE="1"
        ):
            stdio = {t.name: t.annotations for t in await create_server().list_tools()}
            self.assertTrue(stdio["import_web_image"].openWorldHint)
            self.assertFalse(stdio["import_web_image"].readOnlyHint)
            self.assertTrue(stdio["web_image_options"].readOnlyHint)
            self.assertNotIn(
                "import_web_image",
                {t.name for t in await create_server(True).list_tools()},
            )
        with patch.dict(
            os.environ, MICROMANAGER_IMAGE_ACCESS="", MICROMANAGER_IMAGE_HOSTS=""
        ):
            self.assertNotIn(
                "import_web_image", {t.name for t in await create_server().list_tools()}
            )

    def test_origin_consent_and_redirect(self):
        with (
            patch.dict(os.environ, MICROMANAGER_IMAGE_ACCESS="prompt"),
            patch.object(web, "_consented", set()),
            patch.object(web, "_confirm", side_effect=[True, False]) as ask,
        ):
            parser = Candidates("https://example.org/")
            parser.feed(
                '<img src="/x.jpg"><img srcset="https://cdn.example.org/a.webp 2x"><img src="data:,no">'
            )
            self.assertEqual(len(parser.links), 2)
            ask.assert_not_called()
            origin("https://example.org/x", request=True)
            origin("https://example.org/y", request=True)
            with patch.object(web.http.client, "HTTPSConnection") as conn:
                r = conn.return_value.getresponse.return_value
                r.status = 302
                r.getheader.return_value = "https://cdn.example.org/x"
                with self.assertRaisesRegex(ValueError, "not approved"):
                    web.fetch("https://example.org/z")
                self.assertEqual(conn.call_count, 1)
            self.assertEqual(ask.call_count, 2)
            self.assertEqual(web._consented, {"example.org"})

    def test_invalid_sources(self):
        with patch.dict(
            os.environ,
            MICROMANAGER_IMAGE_ACCESS="",
            MICROMANAGER_IMAGE_HOSTS="example.org",
        ):
            for url in [
                "file:///x",
                "http://example.org/x",
                "https://example.org@other.org/",
                "https://example.org:8000",
                "https://user@example.org/",
                "https://example.org.evil.dev",
            ]:
                with self.assertRaises(ValueError):
                    origin(url)
        for host in (
            "127.0.0.1",
            "::1",
            "192.168.1.8",
            "169.254.169.254",
            "::ffff:127.0.0.1",
        ):
            with (
                patch.object(
                    socket,
                    "getaddrinfo",
                    return_value=[(socket.AF_INET, 1, 0, "", (host, 443))],
                ),
                patch.object(socket, "socket") as s,
            ):
                with self.assertRaises(ValueError):
                    connect(("example.org", 443), 5)
                s.assert_not_called()


@unittest.skipUnless(
    all(
        find_spec(n) for n in ("pptx", "docx", "reportlab", "pypdf", "pypdfium2", "PIL")
    ),
    "Install assets",
)
class MediaTests(unittest.TestCase):
    def test_query_stays_local_and_expires(self):
        page = "https://example.org/guide"
        raw = b'<img src="/photo?id=private">'
        with (
            patch.dict(
                os.environ,
                MICROMANAGER_IMAGE_HOSTS="example.org",
                MICROMANAGER_IMAGE_ACCESS="",
            ),
            patch.object(web, "_links", {}),
            patch.object(web, "fetch", return_value=(raw, page)) as fetch,
        ):
            listing = web.web_image_options(page)
            self.assertNotIn("private", str(listing))
            selected = listing["candidates"][0]
            fetch.return_value = (
                (self.root / "b.jpg").read_bytes(),
                "https://example.org/photo?id=private",
            )
            result = import_web_image(
                selected["url"], "new.png", selected["url_sha256"]
            )
            self.assertEqual(result["filename"], "new.png")
            fetch.assert_called_with("https://example.org/photo?id=private")
            fetch.return_value = (b"<html></html>", page)
            web.web_image_options(page)
            with self.assertRaisesRegex(ValueError, "expired"):
                import_web_image(selected["url"], "other.png", selected["url_sha256"])

    def test_image_only_documents(self):
        for ext in ("pdf", "docx", "pptx"):
            res = create_asset("image-only." + ext, [Section(images=["b.jpg"])])
            self.assertEqual(res["pictures"]["embedded"], 1)

    def test_occupied_picture_region(self):
        from micromanager_pptx.asset_routing import Picture

        page = base_page()
        page["slots"].append(text_box(74, 70, 180, 120, "media"))
        s = Section(title="Test", images=["a.png"])
        plan, _ = route("pptx", [page], [s], {"a.png": Picture(b"", 140, 80)})
        self.assertEqual(plan["status"], "needs_input")
        self.assertIn("overlap", str(plan))

    def setUp(self):
        from PIL import Image

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_DIR=tmp.name,
            MICROMANAGER_RENDER="0",
        )
        env.start()
        self.addCleanup(env.stop)
        Image.new("RGBA", (140, 80), (10, 90, 60, 128)).save(self.root / "a.png")
        Image.new("RGB", (90, 160), "orange").save(self.root / "b.jpg")

    def test_embedding_and_repeated_images(self):
        s = Section(title="Test", body="A brief", images=["a.png", "b.jpg", "a.png"])
        for ext in ("pptx", "docx", "pdf"):
            result = create_asset("done." + ext, [s])
            self.assertEqual(result["pictures"]["embedded"], 3)
        for f in ("a.png", "b.jpg"):
            (self.root / f).unlink()
        for ext in ("pptx", "docx", "pdf"):
            self.assertEqual(audit_pictures("done." + ext)["status"], "embedded")

    def test_image_pin_and_html(self):
        s = Section(title="Test", images=["a.png"])
        plan = plan_asset("fresh.docx", [s])
        with self.assertRaisesRegex(ValueError, "Picture set"):
            create_asset(
                "fresh.docx",
                [Section(title="Test", images=["b.jpg"])],
                images_sha256=plan["images_sha256"],
            )
        with (
            patch.object(
                web,
                "fetch",
                return_value=(b"<html>login</html>", "https://example.org/"),
            ),
            self.assertRaises(ValueError),
        ):
            import_web_image("https://example.org/", "login.png")
        self.assertFalse((self.root / "login.png").exists())
        self.assertFalse((self.root / "fresh.docx").exists())

    def test_linked_and_broken(self):
        for ext in ("pptx", "docx"):
            create_asset("a." + ext, [Section(title="Test", images=["a.png"])])
            for action in ("missing", "external"):
                dst = self.root / (action + "." + ext)
                with ZipFile(self.root / ("a." + ext)) as z, ZipFile(dst, "w") as out:
                    for name in z.namelist():
                        if "/media/" in name:
                            continue
                        raw = z.read(name)
                        if action == "external" and name.endswith(".rels"):
                            raw = raw.replace(
                                b'/image" Target="',
                                b'/image" TargetMode="External" Target="https://example.org/',
                            )
                        out.writestr(name, raw)
                with patch.object(socket, "getaddrinfo", side_effect=AssertionError()):
                    r = audit_pictures(dst.name)
                self.assertEqual(r[action], 1)
                self.assertEqual(r["status"], "review")

    def test_grow_only_with_clearance(self):
        page = base_page()
        page["slots"][1]["h"] = 55
        page["slots"].append(text_box(60, 264, 830, 188, "table", rows=5, cols=3))
        s = Section(title="Test", rows=[["A", "B", "C"]] * 5)
        p, chosen = route("pptx", [page], [s], {})
        self.assertIn("taller_table", str(p))
        self.assertGreater(chosen[0][0]["slots"][-1]["h"], 210)
        self.assertEqual(page["slots"][-1]["h"], 188)
        page["slots"].append(text_box(88, 458, 600, 40, "block"))
        p, _ = route("pptx", [page], [s], {})
        self.assertIn("Check readability", str(p))
        self.assertNotIn("taller_table", str(p))

    def test_brand_controls(self):
        s = Section(title="Title", body="Summary")
        approved = {"approved": {"accent": "#101020", "font": "Arial"}}
        prefs = {
            **approved,
            "template": {"font": "Calibri"},
            "explicit": {"accent": "#123456"},
        }
        result = create_asset("good.pptx", [s], brand=prefs)
        self.assertEqual(
            result["brand_sources"], {"accent": "explicit", "font": "approved"}
        )
        with ZipFile(self.root / "good.pptx") as z:
            self.assertIn(b'val="123456"', z.read("ppt/slides/slide1.xml"))
        for brand in (
            {"approved": [["font", "Arial"], ["font", "Georgia"]]},
            {"inferred": {"font": "Arial"}},
            {"approved": {"accent": "#FFFFFF"}},
        ):
            self.assertEqual(
                create_asset("unsafe.pptx", [s], brand=brand)["status"], "needs_input"
            )
        self.assertFalse((self.root / "unsafe.pptx").exists())
        self.assertNotIn("brand_sources", plan_asset("other.pptx", [s]))
