"""Source profiles must fail closed and keep unresolved observations independent."""

import asyncio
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
from micromanager_pptx.powerpoint_task import powerpoint_task
from micromanager_pptx.source_task import reconcile_powerpoint

HEADER = "Period,Unit,Report,Category,Series,Value\n"


def unpack(raw):
    with ZipFile(io.BytesIO(raw)) as z:
        return {k: z.read(k) for k in z.namelist()}


def pack(parts):
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        for key, value in parts.items():
            z.writestr(key, value)
    return out.getvalue()


class LocalProfile(unittest.TestCase):
    @patch.dict(os.environ, MICROMANAGER_CREATE="1")
    def test_scoped_tool(self):
        server = create_server(source_pptx=True)
        tools = asyncio.run(server.list_tools())
        self.assertEqual([t.name for t in tools], ["reconcile_powerpoint"])
        self.assertNotIn("decisions", tools[0].inputSchema["properties"])
        with self.assertRaises(ValueError):
            create_server(http=True, source_pptx=True)
        with (
            patch.dict(os.environ, MICROMANAGER_CREATE="0"),
            self.assertRaises(ValueError),
        ):
            create_server(source_pptx=True)


@unittest.skipUnless(
    find_spec("openpyxl") and find_spec("pptx") and find_spec("PIL"),
    "Install assets extra",
)
class SourceTask(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        rows = [
            {"title": "Distribution"},
            {
                "title": "North dispatch",
                "chart": {
                    "kind": "line",
                    "categories": ["Dock East", "Dock West"],
                    "series": [
                        {"name": "Actual", "values": [410, 377]},
                        {"name": "Plan", "values": [340, 371]},
                    ],
                },
                "table": [
                    ["Dock", "Actual", "Plan"],
                    ["Dock East", "410", "340"],
                    ["Dock West", "377", "371"],
                ],
            },
            {
                "title": "Signed close",
                "table": [["Dock", "Actual"], ["Dock East", "510"]],
            },
        ]
        with patch.dict(
            os.environ, MICROMANAGER_DIR=temp.name, MICROMANAGER_CREATE="1"
        ):
            (Path(temp.name) / "brief.json").write_text(json.dumps(rows))
            r = powerpoint_task("create", "brief.json", filename="base.pptx")
            if r["status"] != "verified":
                raise AssertionError(r)
            cls.original = (Path(temp.name) / "base.pptx").read_bytes()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ,
            MICROMANAGER_DIR=tmp.name,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_SOURCE_POLICY="",
        )
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name)
        self.deck = self.root / "source.pptx"
        self.deck.write_bytes(self.original)
        self.csv = self.root / "Ops.csv"
        self.csv.write_text(
            HEADER + "April,loads,North dispatch,Dock East,Actual,486\n"
            "April,loads,North dispatch,Dock East,Plan,390\n"
            "April,loads,North dispatch,Dock West,Actual,383\n"
            "April,loads,Signed close,Dock East,Actual,512\n"
            "June,loads,North dispatch,Dock East,Actual,310\n"
            "April,boxes,North dispatch,Dock East,Actual,311\n"
        )
        self.book = self.root / "Finance.xlsx"
        self.workbook()
        self.opts = {
            "input_pptx": "source.pptx",
            "approved": ["Ops.csv", "Finance.xlsx"],
            "period": "April",
            "unit": "loads",
            "locked": ["Signed close"],
        }
        self.output = self.root / "new.pptx"

    def workbook(self, value=468, hidden=False):
        from openpyxl import Workbook

        wb = Workbook()
        grid = wb.active
        grid.append(["series", "Unit", "Category", "PERIOD", "Value", "Report"])
        for category, series, number in [
            ("east", "actual", value),
            ("west", "actual", 333),
            ("east", "plan", 390),
        ]:
            grid.append(
                [
                    series,
                    "loads",
                    "Dock " + category,
                    "April",
                    number,
                    " north  dispatch ",
                ]
            )
        if hidden:
            grid.row_dimensions[2].hidden = True
        wb.save(self.book)
        wb.close()

    def call(self, **kwargs):
        return reconcile_powerpoint(**(self.opts | kwargs))

    def decision(self, pin, value=486):
        os.environ["MICROMANAGER_SOURCE_POLICY"] = json.dumps(
            {
                "evidence_sha256": pin,
                "decisions": [
                    {
                        "file": "Ops.csv",
                        "report": "North dispatch",
                        "category": "Dock East",
                        "series": "Actual",
                        "value": value,
                    }
                ],
            }
        )

    def test_default_and_explicit_partial(self):
        report = self.call(output_pptx="new.pptx")
        self.assertEqual(report["status"], "review", report)
        self.assertEqual(report["writes"], 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(
            report["review_cells"],
            {"2": {"B2": "conflict", "B3": "conflict", "C3": "missing"}},
        )
        self.assertEqual(report["out_of_scope_rows"], 2)
        self.assertEqual(
            report["confidence"],
            {"conflict": 2, "missing": 1, "agreed": 1, "locked": 1},
        )
        self.decision(report["evidence_sha256"])
        result = self.call(
            output_pptx="new.pptx",
            partial_copy=True,
            expected_sha256=report["evidence_sha256"],
        )
        self.assertEqual(result["status"], "partial", result)
        self.assertEqual(
            result["review_cells"], {"2": {"B3": "conflict", "C3": "missing"}}
        )
        self.assertEqual(
            result["basis"], {"2": {"B2": ["human", 1], "C2": ["agreed", 1, 2]}}
        )
        self.assertEqual(
            set(result["fixed"]["2"]),
            {
                f"{k}.{cell}"
                for k in ("chart", "table", "workbook")
                for cell in ("B2", "C2")
            },
        )
        self.assertEqual(self.deck.read_bytes(), self.original)
        with self.assertRaises(ValueError):
            self.call(output_pptx="new.pptx", partial_copy=True)
        with self.assertRaises(ValueError):
            self.call(period="June")
        with self.assertRaises(ValueError):
            self.call(approved=["Finance.xlsx", "Ops.csv"])
        with self.assertRaises(ValueError):
            self.call(locked=[])
        self.csv.write_text(self.csv.read_text().replace("310", "309"))
        with self.assertRaises(ValueError):
            self.call()

    def test_held_book_preserved_independently(self):
        book = "ppt/embeddings/Microsoft_Excel_Sheet1.xlsx"
        sheet = "xl/worksheets/sheet1.xml"
        parts = unpack(self.original)
        entries = unpack(parts[book])
        entries[sheet] = entries[sheet].replace(b">377<", b">499<")
        self.assertIn(b">499<", entries[sheet])
        parts[book] = pack(entries)
        self.deck.write_bytes(pack(parts))
        r = self.call(output_pptx="new.pptx", partial_copy=True)
        self.assertEqual(r["status"], "partial", r)
        self.assertIn(b">499<", unpack(unpack(self.output.read_bytes())[book])[sheet])
        self.assertEqual(set(r["fixed"]["2"]), {"chart.C2", "table.C2", "workbook.C2"})

    def test_supporting_and_unapproved(self):
        r = self.call(
            approved=[],
            supporting=["Ops.csv", "Finance.xlsx"],
            output_pptx="new.pptx",
            partial_copy=True,
        )
        self.assertEqual(r["status"], "review", r)
        self.assertEqual(
            r["confidence"], {"supporting_only": 3, "missing": 1, "locked": 1}
        )
        self.assertFalse(self.output.exists())

    def test_stale_human_value(self):
        self.decision(self.call()["evidence_sha256"], 485)
        self.assertEqual(
            self.call(output_pptx="new.pptx", partial_copy=True)["status"], "review"
        )
        self.assertFalse(self.output.exists())

    def test_unique_source_and_read_only_recheck(self):
        self.csv.write_text(
            self.csv.read_text() + "April,loads,North dispatch,Dock West,Plan,375\n"
        )
        r = self.call(
            approved=["Ops.csv"], supporting=["Finance.xlsx"], output_pptx="new.pptx"
        )
        self.assertEqual(r["status"], "verified", r)
        self.assertEqual(r["confidence"], {"single": 4, "locked": 1})
        self.assertEqual(
            self.call(input_pptx="new.pptx", approved=["Ops.csv"])["status"], "verified"
        )
        self.assertEqual(
            self.call(
                input_pptx="new.pptx", approved=["Ops.csv"], output_pptx="third.pptx"
            )["writes"],
            0,
        )

    def test_ambiguous_or_active_exports(self):
        for value, hidden in [("=400+68", False), (468, True)]:
            self.workbook(value, hidden)
            self.assertEqual(
                self.call(output_pptx="new.pptx", partial_copy=True)["status"], "review"
            )
        self.workbook()
        raw = self.csv.read_text()
        for text in (
            raw + raw.splitlines()[1] + "\n",
            raw.replace("486", "=480+6"),
            raw.replace("loads", ""),
            raw.replace("Unit", "Value"),
        ):
            self.csv.write_text(text)
            self.assertEqual(
                self.call(output_pptx="new.pptx", partial_copy=True)["status"], "review"
            )
            self.assertFalse(self.output.exists())

    def test_scope(self):
        for kw in (
            {"supporting": ["ops.CSV"]},
            {"approved": []},
            {"approved": ["../data.csv"]},
            {"approved": ["bad.xlsm"]},
            {"expected_sha256": "changed"},
            {"output_pptx": "source.pptx"},
        ):
            with self.assertRaises(ValueError):
                self.call(**kw)
        self.assertEqual(self.call(locked=["Typo"])["status"], "review")

    def test_host_protection_survives_client_omission(self):
        with self.assertRaisesRegex(ValueError, "locked"):
            self.call(output_pptx="new.pptx", locked=None)
        policy = {
            "locked": ["Signed close"],
            "evidence_sha256": self.call()["evidence_sha256"],
        }
        os.environ["MICROMANAGER_SOURCE_POLICY"] = json.dumps(policy)
        for i, locked in enumerate((None, [])):
            filename = f"copy{i}.pptx"
            r = self.call(output_pptx=filename, partial_copy=True, locked=locked)
            self.assertEqual(r["status"], "partial", r)
            self.assertEqual(r["locked_slides"], [3])
            self.assertNotIn("3", r["fixed"])
            self.assertNotIn("3", r["review_cells"])
            part = "ppt/slides/slide3.xml"
            self.assertEqual(
                unpack(self.original)[part],
                unpack((self.root / filename).read_bytes())[part],
            )
        with self.assertRaisesRegex(ValueError, "policy"):
            self.call(approved=["Ops.csv"])

    def test_invalid_input_is_actionable(self):
        with self.assertRaisesRegex(ValueError, "input_pptx"):
            self.call(input_pptx="raw")
        with self.assertRaisesRegex(ValueError, "output_pptx"):
            self.call(output_pptx="../copy.pptx")
        with (
            patch.dict(os.environ, MICROMANAGER_SOURCE_POLICY="{}"),
            self.assertRaisesRegex(ValueError, "policy"),
        ):
            self.call()

    def test_preapproved_job_exposes_no_overrides(self):
        pin = self.call()["evidence_sha256"]
        job = {**self.opts, "partial_copy": True, "output_pptx": "new.pptx"}
        os.environ["MICROMANAGER_SOURCE_JOB"] = json.dumps(job)
        with self.assertRaises(ValueError):
            create_server(source_pptx=True)
        os.environ["MICROMANAGER_SOURCE_POLICY"] = json.dumps(
            {"evidence_sha256": pin, "locked": ["Signed close"]}
        )
        server = create_server(source_pptx=True)
        tools = asyncio.run(server.list_tools())
        self.assertEqual([t.name for t in tools], ["reconcile_powerpoint"])
        self.assertFalse(tools[0].inputSchema.get("properties"))
        asyncio.run(server.call_tool("reconcile_powerpoint", {}))
        self.assertTrue(self.output.exists())
        self.assertEqual(self.deck.read_bytes(), self.original)
        os.environ["MICROMANAGER_SOURCE_JOB"] = json.dumps({**job, "decisions": []})
        with self.assertRaises(ValueError):
            create_server(source_pptx=True)
