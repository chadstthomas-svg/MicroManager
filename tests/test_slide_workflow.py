import hashlib
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx import create_server
from micromanager_pptx.decks import load_bytes
from micromanager_pptx.slides import (
    Slide,
    create_pptx,
    pptx_workspace,
    preflight,
    review_pptx,
)


class Scope(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "output"
        self.out.mkdir()
        self.entry = self.root / "Pinned.pptx"
        self.entry.write_bytes(b"approved")
        env = patch.dict(
            os.environ,
            MICROMANAGER_DIR=str(self.out),
            MICROMANAGER_CREATE="1",
            MICROMANAGER_RENDER="0",
            MICROMANAGER_PPTX_FILE=str(self.entry),
            MICROMANAGER_PPTX_SHA256=hashlib.sha256(b"approved").hexdigest(),
        )
        env.start()
        self.addCleanup(env.stop)

    async def test_opt_in(self):
        tools = {t.name: t for t in await create_server().list_tools()}
        self.assertFalse(tools["create_pptx"].annotations.readOnlyHint)
        self.assertFalse(tools["create_pptx"].annotations.idempotentHint)
        self.assertTrue(tools["review_pptx"].annotations.readOnlyHint)
        self.assertEqual(
            {t.name for t in await create_server(True).list_tools()},
            {"micromanager_demo", "score_observation"},
        )
        with patch.dict(os.environ, MICROMANAGER_CREATE="0"):
            self.assertNotIn(
                "create_pptx", {t.name for t in await create_server().list_tools()}
            )
            with self.assertRaises(ValueError):
                create_pptx("test.pptx", [])

    def test_pinned(self):
        self.assertEqual(pptx_workspace()["approved_deck"], str(self.entry))
        for path in (self.entry.name, str(self.entry)):
            self.assertEqual(load_bytes(path), b"approved")
        for path in (
            "../Pinned.pptx",
            "unapproved.pptx",
            str(self.root / "other.pptx"),
            "file:x.pptx",
        ):
            with self.assertRaises(ValueError):
                load_bytes(path)
        self.entry.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "changed"):
            load_bytes(str(self.entry))

    @unittest.skipUnless(find_spec("pptx"), "Install the slides extra")
    def test_create(self):
        spec = [Slide(title="Review", body="One\nTwo", highlight="3")]
        for name in ("../a.pptx", "Pinned.pptx", str(self.out / "absolute.pptx")):
            with self.assertRaises(ValueError):
                create_pptx(name, spec)
        r = create_pptx("a.pptx", spec)
        self.assertEqual(r["status"], "review_copy")
        self.assertEqual(r["review"]["inventory"]["slides"], 1)
        data = (self.out / "a.pptx").read_bytes()
        self.assertIsNone(preflight(data))
        with self.assertRaises(ValueError):
            create_pptx("a.pptx", spec)
        self.assertEqual(data, (self.out / "a.pptx").read_bytes())
        self.assertFalse(review_pptx("a.pptx")["tree_used"])
        self.assertEqual(
            review_pptx(r["created"], "a.pptx")["comparison"]["status"],
            "identical_input",
        )
        create_pptx("b.pptx", [Slide(title="Other", body="One")])
        self.assertEqual(review_pptx("b.pptx", "a.pptx")["review_slides"], [1])
        with ZipFile(self.out / "a.pptx", "a") as z:
            z.writestr(
                "ppt/new.rels",
                '<Relationships><Relationship TargetMode="External" Target="file:///never"/></Relationships>',
            )
        self.assertEqual(
            preflight((self.out / "a.pptx").read_bytes()), "external_content"
        )
