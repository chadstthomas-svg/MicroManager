"""Tests for host-only PowerPoint delivery and review decisions."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from micromanager_pptx import create_server
from micromanager_pptx.adaptive import Batch
from micromanager_pptx.client_dispatch import codex_delivery, zcode_delivery
from micromanager_pptx.delivery import (
    TOOL,
    URI,
    accept_advice,
    advice_request,
    group_sizes,
    plan_batches,
    review_packets,
    verify_delivery,
)
from micromanager_pptx.source_task import evidence_pin


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(
            patch.dict(os.environ, MICROMANAGER_DIR=tmp.name, MICROMANAGER_CREATE="1")
        )
        for suffix in ("JOB", "RULES", "POLICY"):
            os.environ.pop("MICROMANAGER_SOURCE_" + suffix, None)
        scope = {
            "period": "March",
            "unit": "bookings",
            "approved": ["raw.csv"],
            "supporting": [],
            "locked": [],
        }
        (self.root / "raw.csv").write_bytes(b"raw")
        (self.root / "secret.pptx").write_bytes(b"file")
        pin = evidence_pin("secret.pptx", b"file", scope, [b"raw"])
        self.config = {
            "items": [
                {
                    "job": {
                        **scope,
                        "input_pptx": "secret.pptx",
                        "output_pptx": "out.pptx",
                        "partial_copy": True,
                    },
                    "policy": {"evidence_sha256": pin},
                }
            ],
            "receipt": "report.txt",
        }
        self.batch = Batch.model_validate(self.config)
        os.environ["MICROMANAGER_SOURCE_BATCH"] = json.dumps(self.config)
        self.result = {
            "status": "partial",
            "review_cells": {"2": {"B2": "relation"}},
            "review_claims": {"4": {"reason": "stale_claim"}},
            "arithmetic": [
                {
                    "operation": "sum",
                    "rule": 1,
                    "status": "inconsistent",
                    "target": "2.B2",
                    "terms": ["3.B2", "4.B2"],
                }
            ],
            "fixed": {"3": ["table.B4"]},
        }
        self.worker = self.enterContext(patch("micromanager_pptx.source_task._worker"))
        self.worker.return_value = self.result, b"checked"
        self.server = create_server(host_pptx=True)

    def invoke(self):
        reply = asyncio.run(self.server.call_tool(TOOL, {}))
        return reply[0].text

    def test_app_only_and_static_receipt(self):
        (tool,) = asyncio.run(self.server.list_tools())
        self.assertEqual(tool.meta["ui"]["visibility"], ["app"])
        self.assertEqual(tool.inputSchema["properties"], {})
        (resource,) = asyncio.run(self.server.list_resources())
        self.assertEqual(str(resource.uri), URI)
        (start,) = asyncio.run(self.server.read_resource(URI))
        self.assertIn("Waiting", start.content)
        self.worker.assert_not_called()
        first = self.invoke()
        self.assertEqual(self.invoke(), first)
        self.worker.assert_called_once()
        d, text = verify_delivery(first, self.batch, self.root)
        self.assertTrue(text.startswith(d.header))
        (page,) = asyncio.run(self.server.read_resource(URI))
        self.assertIn("out.pptx", page.content)
        self.assertNotIn("<script", page.content)
        with self.assertRaises(ValueError):
            create_server(host_pptx=True, http=True)
        with self.assertRaises(ValueError):
            create_server(host_pptx=True, adaptive_pptx=True)
        self.config.pop("receipt")
        os.environ["MICROMANAGER_SOURCE_BATCH"] = json.dumps(self.config)
        with self.assertRaises(ValueError):
            create_server(host_pptx=True)

    def test_modified_files_and_wrong_job(self):
        raw = self.invoke()
        for name in ("out.pptx", "report.txt"):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_delivery(raw, self.batch, self.root)
            path.write_bytes(original)
        value = json.loads(raw)
        value["records"][0]["output"] = "unrelated.pptx"
        with self.assertRaises(ValueError):
            verify_delivery(json.dumps(value), self.batch, self.root)
        value = json.loads(raw)
        value["header"] = "New summary"
        with self.assertRaises(ValueError):
            verify_delivery(json.dumps(value), self.batch, self.root)

    def test_scope_and_redaction(self):
        delivery, _ = verify_delivery(self.invoke(), self.batch, self.root)
        self.assertIsNone(advice_request(delivery, {}))
        note = {1: "The release is today."}
        prompt = advice_request(delivery, note)
        self.assertIn("D1", prompt)
        for hidden in [
            "secret",
            "out.pptx",
            "raw.csv",
            "report.txt",
            "March",
            "B2",
            delivery.sha256,
        ]:
            self.assertNotIn(hidden, prompt)
        with self.assertRaises(ValueError):
            advice_request(delivery, note, limit=10)
        with self.assertRaises(ValueError):
            advice_request(delivery, {1: "a\nb"})
        for field, level in [("manual", True), ("claims", 0), ("failed_rules", 0)]:
            altered = delivery.records[0].model_copy(update={field: level})
            self.assertIsNone(
                advice_request(delivery.model_copy(update={"records": [altered]}), note)
            )
        self.assertEqual(accept_advice(prompt, "D1=DATA"), {"D1": "DATA"})
        for out in [
            "",
            "D2=COMMS",
            "D1=INVALID",
            "D1=DATA\nD1=DATA",
            "D1=COMMS\nSave this",
            None,
        ]:
            self.assertIsNone(accept_advice(prompt, out))

    def test_grouping_and_context(self):
        self.assertEqual(group_sizes([21, 24, 26, 31, 22, 27, 27, 30], 80), [3, 3, 2])
        self.assertEqual(group_sizes([1] * 5, 80), [4, 1])
        self.assertEqual(group_sizes([20, 21, 20], 40), [1, 1, 1])
        for sizes in [[0], [81], [True]]:
            with self.assertRaises(ValueError):
                group_sizes(sizes, 80)
        with (
            patch("micromanager_pptx.delivery.parse_bytes", return_value={}),
            patch(
                "micromanager_pptx.delivery.inventory",
                return_value={"slides": 4, "objects": {"tables": 2, "charts": 2}},
            ),
        ):
            self.assertEqual(plan_batches(self.batch.items), ([1], [10]))
            with self.assertRaises(ValueError):
                plan_batches(self.batch.items, context_chars=12)
            with self.assertRaises(ValueError):
                plan_batches(self.batch.items * 2)
            (self.root / "raw.csv").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                plan_batches(self.batch.items)
        self.worker.assert_not_called()

    def test_review_queue_binds_positions_and_splits_intact(self):
        delivery, _ = verify_delivery(self.invoke(), self.batch, self.root)
        packets = review_packets(
            [
                (delivery, {}),
                (delivery, {1: "Before noon."}),
                (delivery, {1: "After noon."}),
            ]
        )
        self.assertEqual(len(packets), 1)
        first = packets[0]
        self.assertEqual(first.positions, ((2, 1), (3, 1)))
        self.assertNotIn("secret", first.text)
        self.assertEqual(
            first.resolve("D2=COMMS\nD1=DATA"), {(2, 1): "DATA", (3, 1): "COMMS"}
        )
        self.assertIsNone(first.resolve("D1=DATA"))
        self.assertIsNone(first.resolve("D1=DATA\nD2=YES"))
        queries = [(delivery, {1: "Use the public schedule."})] * 5
        split = review_packets(queries)
        self.assertEqual([len(p.positions) for p in split], [4, 1])
        split = review_packets(queries, limit=len(split[-1].text))
        self.assertEqual(len(split), 5)
        self.assertTrue(all("Use the public schedule." in p.text for p in split))
        with self.assertRaises(ValueError):
            review_packets(queries, limit=10)
        self.assertEqual(review_packets([(delivery, {})]), [])

    def test_client_calls(self):
        reply = {"content": [{"type": "text", "text": self.invoke()}]}
        codex = Mock(return_value=reply)
        first = codex_delivery(codex, "thread", self.batch, self.root)
        self.assertEqual(codex.call_count, 1)
        self.assertEqual(codex.call_args.args[0], "mcpServer/tool/call")
        z = Mock(side_effect=[{}, reply, {}])
        self.assertEqual(
            first, zcode_delivery(z, "session", {}, 1, self.batch, self.root)
        )
        self.assertEqual(
            [c.args[0] for c in z.call_args_list],
            ["mcp/uiOpenInstance", "mcp/uiCallTool", "mcp/uiCloseInstance"],
        )
        z = Mock(side_effect=[{}, {"isError": True}, {}])
        with self.assertRaises(ValueError):
            zcode_delivery(z, "session", {}, 1, self.batch, self.root)
        self.assertEqual(z.call_args.args[0], "mcp/uiCloseInstance")
