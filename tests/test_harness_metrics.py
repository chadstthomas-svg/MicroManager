"""Benchmark counters and no-clobber PowerPoint publication."""

import errno
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks.harness_metrics import summarize, summarize_batch, summarize_local
from micromanager_pptx.lifecycle import publish_copy


class CopyTests(unittest.TestCase):
    def test_no_space_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.pptx"
            with (
                patch(
                    "micromanager_pptx.lifecycle.os.fsync",
                    side_effect=OSError(errno.ENOSPC, "full"),
                ),
                self.assertRaises(OSError),
            ):
                publish_copy(path, b"data", lambda: None)
            self.assertEqual(list(path.parent.iterdir()), [])
            publish_copy(path, b"verified", lambda: None)
            self.assertEqual(path.read_bytes(), b"verified")

    def test_competing_file_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.pptx"
            with self.assertRaises(FileExistsError):
                publish_copy(path, b"data", lambda: path.write_bytes(b"other"))
            self.assertEqual(path.read_bytes(), b"other")
            self.assertEqual(list(path.parent.iterdir()), [path])


class MeterTests(unittest.TestCase):
    def setUp(self):
        self.turn = {
            "usage": {
                "input": 1000,
                "cached": 950,
                "output": 85,
                "raw": {"totalTokens": 1085, "modelRequestCount": 2},
            },
            "calls": ["test"],
            "seconds": 2.0,
            "file": "saved.pptx",
            "file_hash": "first",
            "inputs_unchanged": True,
            "status": "turn.completed",
        }
        self.requests = [
            {"input": 400, "cached": 370, "output": 10},
            {"input": 600, "cached": 580, "output": 75},
        ]

    def test_batch_charges_usage_once_and_distinguishes_retries(self):
        self.turn.update(
            files={"A": "one", "B": "two"}, calls=["first", "second", "second"]
        )
        grades = {
            n: {"sha256": sha, "total": 2, "passed": 2, "fixed": [True]}
            for n, sha in self.turn["files"].items()
        }
        tools = ["first", "second"]
        r = summarize_batch(self.turn, grades, tools, self.requests)
        self.assertEqual(
            [
                r[k]
                for k in ("total", "calls", "duplicates", "decks", "slides", "fixed")
            ],
            [1085, 3, 1, 2, 4, 2],
        )
        self.assertTrue(r["full"])
        with self.assertRaises(ValueError):
            summarize_batch(self.turn, {"A": grades["A"]}, tools)
        self.turn["calls"] = ["second", "other"]
        self.assertFalse(summarize_batch(self.turn, grades, tools)["full"])
        grades["A"]["sha256"] = "wrong"
        with self.assertRaises(ValueError):
            summarize_batch(self.turn, grades, tools)

    def test_local_meter_needs_a_verified_host_trace(self):
        turn = {
            "status": "local.completed",
            "usage": None,
            "answer": None,
            "files": {"a": "one"},
            "file": True,
            "receipt": "sha",
            "seconds": 2,
            "calls": ["mcp__micromanager__reconcile_powerpoint"],
            "inputs_unchanged": True,
        }
        grades = {"a": {"sha256": "one", "passed": 1, "total": 1, "fixed": [True]}}
        events = [
            {"event": "local"},
            {"event": "tool"},
            {"event": "rpc", "method": "mcpServer/tool/call"},
            {"event": "toolend", "status": "completed"},
            {"event": "verified"},
            {"event": "end", "status": "local.completed"},
        ]
        row = summarize_local(turn, grades, events)
        self.assertTrue(row["full"])
        self.assertEqual(row["requests"], 0)
        for bad in (
            events[:-1],
            events[1:],
            [{"event": "prompt"}, *events],
            [],
            [{"event": "usage"}, *events],
        ):
            with self.assertRaises(ValueError):
                summarize_local(turn, grades, bad)
        with self.assertRaises(ValueError):
            summarize_local({**turn, "usage": {}}, grades, events)

    def test_never_double_count(self):
        r = summarize(self.turn, self.requests)
        self.assertEqual(
            [r["uncached"], r["total"], r["requests"], r["calls"]], [50, 1085, 2, 1]
        )
        self.assertTrue(r["reconciled"])
        self.assertFalse(summarize(self.turn)["reconciled"])

    def test_incomplete_or_nonmatching_meters(self):
        for partial in [
            self.requests[:1],
            self.requests * 2,
            [self.requests[0]] * 2,
            [],
        ]:
            with self.assertRaises(ValueError):
                summarize(self.turn, partial)
        with self.assertRaises(ValueError):
            summarize(self.turn, grade={"sha256": "unrelated"})
        self.turn["usage"]["cached"] = 1200
        with self.assertRaises(ValueError):
            summarize(self.turn)
