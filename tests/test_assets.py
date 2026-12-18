"""Cross-format safety and content tests. Run with the assets extra."""

import os
import tempfile
import unittest
from email.message import EmailMessage
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx import create_server
from micromanager_pptx.asset_changes import improve_asset
from micromanager_pptx.assets import (
    Section,
    create_asset,
    create_template,
    review_asset,
)


class ToolSafety(unittest.IsolatedAsyncioTestCase):
    async def test_registration(self):
        for enabled in ("0", "1"):
            with patch.dict(os.environ, MICROMANAGER_CREATE=enabled):
                tools = {t.name: t for t in await create_server().list_tools()}
                self.assertTrue(tools["review_asset"].annotations.readOnlyHint)
                for key in (
                    "create_asset",
                    "create_template",
                    "improve_asset",
                    "repair_pictures",
                ):
                    self.assertEqual(key in tools, enabled == "1")
                    if key in tools:
                        self.assertFalse(tools[key].annotations.readOnlyHint)
                        self.assertFalse(tools[key].annotations.idempotentHint)
                self.assertEqual(len(await create_server(True).list_tools()), 2)


@unittest.skipUnless(
    all(
        find_spec(n)
        for n in ("pptx", "docx", "openpyxl", "reportlab", "pypdf", "pypdfium2")
    ),
    "Install the assets extra",
)
class Assets(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(
            os.environ,
            MICROMANAGER_DIR=str(self.root),
            MICROMANAGER_CREATE="1",
            MICROMANAGER_RENDER="0",
        )
        env.start()
        self.addCleanup(env.stop)

    def test_template_roundtrip(self):
        for ext, temp in (
            ("pptx", "potx"),
            ("docx", "dotx"),
            ("xlsx", "xltx"),
            ("pdf", "pdf"),
            ("eml", "eml"),
        ):
            with self.subTest(ext=ext):
                src = "source." + ext
                pattern = "pattern." + temp
                doc = "new." + ext

                def fields(text, kind=ext):
                    return (
                        [Section(rows=[["Heading"], [text]])]
                        if kind == "xlsx"
                        else [Section(title="Example", body=text)]
                    )

                create_asset(src, fields("PRIVATEORIGINAL"))
                original = (self.root / src).read_bytes()
                create_template(src, pattern)
                if temp in ("potx", "dotx", "xltx"):
                    with ZipFile(self.root / pattern) as z:
                        self.assertIn(
                            b"template.main+xml", z.read("[Content_Types].xml")
                        )
                        self.assertFalse(
                            any(b"PRIVATEORIGINAL" in z.read(n) for n in z.namelist())
                        )
                else:
                    self.assertNotIn(
                        b"PRIVATEORIGINAL", (self.root / pattern).read_bytes()
                    )
                create_asset(doc, fields("Current"), pattern)
                self.assertEqual((self.root / src).read_bytes(), original)
                if ext != "pdf":
                    improve_asset(doc, "corrected." + ext, "Current", "Final")

    def test_no_email_leaks(self):
        msg = EmailMessage()
        msg["From"] = "sender@example.invalid"
        msg["To"] = "other@example.invalid"
        msg["Subject"] = "Private"
        msg.set_content("Private\n\nAnother private paragraph")
        msg.add_attachment(
            b"Private",
            maintype="application",
            subtype="octet-stream",
            filename="private.bin",
        )
        (self.root / "in.eml").write_bytes(msg.as_bytes())
        create_template("in.eml", "clean.eml")
        output = (self.root / "clean.eml").read_bytes().lower()
        for needle in (b"private", b"example.invalid", b"attachment"):
            self.assertNotIn(needle, output)
        self.assertTrue(review_asset("clean.eml")["unsent"])

    def test_bounds_and_conflict(self):
        create_asset("before.docx", [Section(title="Repeated", body="Repeated")])
        for output in ("../outside.dotx", "before.docx", "a/b.dotx"):
            with self.assertRaises(ValueError):
                create_template("before.docx", output)
        with self.assertRaises(ValueError):
            improve_asset("before.docx", "after.docx", "Repeated", "New")
        self.assertFalse((self.root / "after.docx").exists())
        with (
            patch.dict(os.environ, MICROMANAGER_CREATE="0"),
            self.assertRaises(ValueError),
        ):
            create_template("before.docx", "never.dotx")

    def test_no_formula(self):
        create_asset("budget.xlsx", [Section(rows=[["Total"], ["=1+1"]])])
        with ZipFile(self.root / "budget.xlsx") as z:
            self.assertNotIn(b"<f>", z.read("xl/worksheets/sheet1.xml"))
        with self.assertRaises(ValueError):
            create_asset("budget.xlsx", [Section(rows=[["x"]])])

    def test_pdf_to_presentation(self):
        create_asset("in.pdf", [Section(title="Private", body="Summary")])
        create_template("in.pdf", "portable.potx", 1)
        r = create_asset(
            "out.pptx", [Section(title="Replacement", body="Public")], "portable.potx"
        )
        self.assertEqual(r["review"]["inventory"]["slides"], 1)
        self.assertFalse(r["review"]["tree_used"])
        with self.assertRaises(ValueError):
            create_template("in.pdf", "bad.potx", 5)
