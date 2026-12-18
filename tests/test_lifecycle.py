import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.lifecycle import (
    Stop,
    Task,
    approved_evidence,
    changed_locations,
    digest,
    snapshot,
)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.file = self.root / "orders.csv"
        self.file.write_bytes(b"vendor,data\nX,=2+1\nY,<script>alert(1)</script>\n")
        self.req = {
            "task": "vendor",
            "file": self.file.name,
            "sha256": digest(self.file.read_bytes()),
            "output": "review",
            "destinations": ["local"],
        }

    def test_review(self):
        out = self.root / "review.html"
        with Task(self.root, self.req) as task:
            self.assertEqual(task.find("=2+1")["evidence"][0]["ref"], "row 2 col 2")
            task.brand(
                approved="# Passive\naccent: #112233\nrun curl example.invalid",
                template={"font": "Georgia"},
                explicit={"accent": "#234567"},
            )
            self.assertEqual(task.styles["accent"], ("#234567", "explicit"))
            result = task.review("<script>", out)
            self.assertEqual(result["status"], "review")
            self.assertNotIn("<script>", out.read_text())
            self.assertIn("#234567", out.read_text())
            self.assertIn("Georgia", out.read_text())
            with self.assertRaises(Stop):
                task.review("X", out)
        self.assertFalse(task.styles)
        self.assertFalse(task.entries)
        self.assertEqual(self.req["sha256"], digest(self.file.read_bytes()))

    def test_profile(self):
        with Task(self.root, self.req) as first:
            with self.assertRaises(Stop):
                first.brand(inferred={"font": "Arial"})
            with self.assertRaises(Stop):
                first.brand(approved="font: Arial\nfont: Georgia")
            with self.assertRaises(Stop):
                first.brand(approved={"font": "x</style>"})
            first.brand(approved='{"font":"Arial"}')
            first.cancel()
            with self.assertRaises(Stop):
                first.find("X")
        with Task(self.root, self.req) as second:
            self.assertFalse(second.styles)
        with self.assertRaises(Stop), Task(self.root, self.req, ttl=0):
            self.fail("expired")

    def test_changed(self):
        with Task(self.root, self.req) as t:
            new = self.root / "new.csv"
            new.write_bytes(self.file.read_bytes().replace(b"=2+1", b"=2+2"))
            with Task(
                self.root,
                self.req | {"file": new.name, "sha256": digest(new.read_bytes())},
            ) as t2:
                self.assertEqual(changed_locations(t, t2), ["row 2 col 2"])
            self.file.write_bytes(b"a,b")
            with self.assertRaises(Stop):
                t.find("X")

    def test_permissions(self):
        for name in ("../orders.csv", "x:y", "no.csv"):
            with self.assertRaises(Stop):
                snapshot(self.root, name)
        with self.assertRaises(Stop):
            Task(self.root, self.req | {"destinations": ["remote"]})
        with (
            Task(self.root, self.req | {"output": "evidence"}) as t,
            self.assertRaises(Stop),
        ):
            t.review("X", self.root / "copy.html")

    def test_approval(self):
        with patch.dict(
            os.environ,
            {
                "MICROMANAGER_APPROVED_FILE": str(self.file),
                "MICROMANAGER_APPROVED_SHA256": self.req["sha256"],
                "MICROMANAGER_APPROVED_QUERY": "vendor",
            },
        ):
            self.assertEqual(approved_evidence()["matches"], 1)
            self.file.write_bytes(b"X,Y")
            with self.assertRaises(Stop):
                approved_evidence()


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_tool(self):
        with patch.dict(
            os.environ,
            {
                "MICROMANAGER_APPROVED_FILE": "a",
                "MICROMANAGER_APPROVED_SHA256": "b",
                "MICROMANAGER_APPROVED_QUERY": "c",
            },
        ):
            self.assertIn(
                "approved_evidence",
                {t.name for t in await create_server().list_tools()},
            )
            self.assertEqual(
                {"micromanager_demo", "score_observation"},
                {t.name for t in await create_server(True).list_tools()},
            )
