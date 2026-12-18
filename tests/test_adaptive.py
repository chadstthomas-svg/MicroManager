"""Level 21–24 permissions, receipts, replay and interruption behavior."""

import asyncio
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.adaptive import adaptive_tool, route, summary
from micromanager_pptx.source_task import evidence_pin

BATCH = "MICROMANAGER_SOURCE_BATCH"


class Adaptive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(
            patch.dict(os.environ, MICROMANAGER_DIR=tmp.name, MICROMANAGER_CREATE="1")
        )
        for name in ("JOB", "POLICY", "RULES"):
            os.environ.pop("MICROMANAGER_SOURCE_" + name, None)
        self.items = [self.item(c) for c in "AB"]
        self.config()
        self.file = self.root / "report.txt"
        self.worker = self.enterContext(patch("micromanager_pptx.source_task._worker"))
        self.worker.side_effect = lambda *a: (
            {"status": "verified", "fixed": {"2": ["chart.C3"]}},
            b"verified",
        )

    def item(self, c):
        name, feed = c + ".pptx", c + ".csv"
        for path in (name, feed):
            (self.root / path).write_bytes(c.encode())
        scope = {
            "approved": [feed],
            "supporting": [],
            "locked": [],
            "unit": "cases",
            "period": c,
        }
        return {
            "job": dict(**scope, input_pptx=name, output_pptx="new" + name),
            "policy": {
                "evidence_sha256": evidence_pin(name, c.encode(), scope, [c.encode()])
            },
        }

    def config(self, receipt="report.txt"):
        os.environ[BATCH] = json.dumps({"items": self.items, "receipt": receipt})

    def test_local_capability(self):
        server = create_server(adaptive_pptx=True)
        tools = asyncio.run(server.list_tools())
        self.assertEqual([t.name for t in tools], ["reconcile_powerpoint"])
        self.assertEqual(tools[0].inputSchema["properties"], {})
        self.assertIsNone(tools[0].outputSchema)
        for flags in ({"http": True}, {"source_pptx": True}):
            with self.assertRaises(ValueError):
                create_server(adaptive_pptx=True, **flags)
        with (
            patch.dict(os.environ, MICROMANAGER_CREATE="0"),
            self.assertRaises(ValueError),
        ):
            create_server(adaptive_pptx=True)
        with (
            patch.dict(os.environ, MICROMANAGER_SOURCE_POLICY="{}"),
            self.assertRaises(ValueError),
        ):
            adaptive_tool()

    def test_no_batch_or_model_selected_scope(self):
        for raw in (
            "",
            "{}",
            '{"items":[]}',
            json.dumps({"items": self.items, "folder": "elsewhere"}),
            json.dumps({"items": [self.item(c) for c in "ABCDE"]}),
        ):
            with patch.dict(os.environ, {BATCH: raw}), self.assertRaises(ValueError):
                adaptive_tool()
        self.items[1]["job"]["output_pptx"] = "NEWa.pptx"
        self.config()
        with self.assertRaises(ValueError):
            adaptive_tool()

    def test_validate_all_destinations_and_evidence_before_writing(self):
        output = self.root / "newB.pptx"
        output.write_bytes(b"prior")
        with self.assertRaises(ValueError):
            adaptive_tool()()
        self.assertEqual(output.read_bytes(), b"prior")
        output.unlink()
        self.config("../report.txt")
        with self.assertRaises(ValueError):
            adaptive_tool()()
        self.config()
        (self.root / "B.csv").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            adaptive_tool()()
        self.worker.assert_not_called()
        self.assertFalse((self.root / "newA.pptx").exists())

    def test_repeated_and_concurrent_calls_are_read_only_after_success(self):
        tool = adaptive_tool()
        with ThreadPoolExecutor(3) as pool:
            replies = list(pool.map(lambda _: tool(), range(3)))
        self.assertEqual(len(set(replies)), 1)
        self.assertEqual(self.worker.call_count, 2)
        self.assertIn("Complete receipt saved as report.txt", replies[0])
        saved = self.file.read_text(encoding="utf8")
        self.assertEqual(saved.count("Slide 2 · chart C3"), 2)
        self.assertEqual(saved.split("\n\n", 1)[0], replies[0])
        for file in ("A.csv", "B.pptx", "newA.pptx", "report.txt"):
            path = self.root / file
            prior = path.read_bytes()
            path.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                tool()
            path.write_bytes(prior)
        self.items[0]["policy"]["decisions"] = [{}]
        self.config()
        with self.assertRaises(ValueError):
            tool()
        self.assertEqual(self.worker.call_count, 2)

    def test_partial_copy_permission_and_review_are_per_job(self):
        self.items[1]["job"]["partial_copy"] = True
        self.config(None)
        self.worker.side_effect = lambda *a: (
            {"status": "partial", "review_cells": {"3": {"B2": "conflict"}}},
            b"valid",
        )
        answer = adaptive_tool()()
        self.assertFalse((self.root / "newA.pptx").exists())
        self.assertTrue((self.root / "newB.pptx").exists())
        self.assertIn("A.pptx · partial · no deck written", answer)
        self.assertEqual(answer.count("B2 (conflict)"), 2)
        self.assertNotIn("Complete receipt saved", answer)
        self.assertFalse(self.file.exists())

    def test_partial_deck_complete_receipt(self):
        self.items[0]["job"]["partial_copy"] = True
        self.config()
        self.worker.side_effect = [
            ({"status": "partial", "review_cells": {"2": {"B2": "conflict"}}}, b"copy"),
            ({"status": "unchanged"}, b""),
        ]
        text = adaptive_tool()()
        self.assertTrue(text.startswith("Complete receipt saved as report.txt"))
        self.assertIn("partial deck", text)
        self.assertIn("1 held cell on slides 2", text)
        self.assertIn("unchanged · no deck written", text)
        self.assertEqual(text, self.file.read_text(encoding="utf8").split("\n\n", 1)[0])

    def test_interrupted_batch_does_not_restart(self):
        self.worker.side_effect = [({"status": "verified"}, b"valid"), OSError("full")]
        tool = adaptive_tool()
        with self.assertRaisesRegex(ValueError, "newA.pptx"):
            tool()
        with self.assertRaisesRegex(ValueError, "Interrupted"):
            tool()
        self.assertEqual(self.worker.call_count, 2)
        self.assertFalse(self.file.exists())

    def test_receipt_failure_must_not_claim_success(self):
        tool = adaptive_tool()
        with (
            patch("micromanager_pptx.adaptive.publish_copy", side_effect=OSError()),
            self.assertRaisesRegex(ValueError, "Receipt unconfirmed"),
        ):
            tool()
        with self.assertRaises(ValueError):
            tool()
        self.assertEqual(self.worker.call_count, 2)
        self.assertFalse(self.file.exists())

    def test_repairs_and_claims_are_different(self):
        text = summary(
            "source.pptx",
            {
                "writes": 1,
                "status": "partial",
                "filename": "saved.pptx",
                "fixed": {"2": ["chart.C2", "workbook.C2"], "6": ["table.B3"]},
                "review_claims": {"2": {}, "5": {}},
                "arithmetic": [{"rule": 1, "status": "inconsistent", "target": "6.B2"}],
            },
        )
        self.assertIn("3 repairs on slides 2, 6", text)
        self.assertIn("claims to review on slides 2, 5", text)
        self.assertIn("rule 1 inconsistent at 6.B2", text)

    def test_routes(self):
        self.assertEqual(route({"status": "verified"}), "done")
        self.assertEqual(route({"status": "unchanged"}), "done")
        self.assertEqual(
            route({"status": "review", "review_cells": {"3": {}}}), "check sources"
        )
        self.assertEqual(
            route({"status": "partial", "review_claims": {"3": {}}}), "review evidence"
        )
        self.assertEqual(
            route({"status": "review", "reason": "malformed"}), "inspect locally"
        )
        self.assertEqual(route({"status": "unexpected"}), "inspect locally")
