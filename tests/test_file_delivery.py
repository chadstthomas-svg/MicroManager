"""End-to-end checks for the opt-in local file host."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.client_dispatch import codex_files, zcode_files
from micromanager_pptx.file_delivery import process, verify_files
from micromanager_pptx.file_intake import FilePlan, decisions, parse_reply, question
from micromanager_pptx.lifecycle import Stop, digest

ASSETS = all(
    importlib.util.find_spec(name)
    for name in ("pptx", "openpyxl", "docx", "reportlab", "pypdf", "pypdfium2")
)


class FileTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.fact = {"scope": "June retail", "metric": "Open orders", "value": 321}
        self.data = {"items": [], "facts": [self.fact]}

    def add(self, name="Brief.docx", text="Please update open orders.", raw=b"x"):
        if raw:
            (self.root / name).write_bytes(raw)
        item = {
            "source": name,
            "output": "New-" + name,
            "scope": "June retail",
            "request": text,
            "sha256": digest((self.root / name).read_bytes()),
        }
        self.data["items"].append(item)
        return item

    def plan(self, **opts):
        return FilePlan.model_validate({**self.data, **opts})

    def run_plan(self, reply="", **opts):
        p = self.plan(**opts)
        raw = process(self.root, p, reply)
        return verify_files(raw, p, self.root, reply)["records"]

    def test_local_and_disclosure(self):
        self.add()
        self.add("Terms.pdf", "Do not touch open orders.")
        self.add("Shop.xlsx", "How many orders are still waiting, does it agree?")
        self.assertIsNone(question(self.plan()))
        self.assertEqual(
            [i[0] for i in decisions(self.plan())], ["UPDATE", "HOLD", "REVIEW"]
        )
        p = self.plan(share_requests=True)
        q = question(p)
        self.assertIn("still waiting", q)
        for secret in (
            "Terms.pdf",
            "321",
            "Please update",
            "June retail",
            "Do not touch",
        ):
            self.assertNotIn(secret, q)
        self.assertEqual(
            list(decisions(p, "3=CHECK/1"))[-1], ("CHECK", "open orders", "model")
        )

    def test_model_cannot_turn_negation_or_condition_into_permission(self):
        it = self.add()
        for request in (
            "Only update open orders if Pat agrees.",
            "Do not update open orders.",
            "Replace open orders with 555.",
            "Update open orders and close this case.",
            "Don't touch open orders.",
            "Update open orders. Send the file.",
            "Update open orders twice.",
            "Fix open orders and open orders.",
        ):
            it["request"] = request
            p = self.plan(share_requests=True)
            self.assertNotEqual(next(decisions(p, "1=UPDATE/1"))[0], "UPDATE")

    def test_zero_extra_partial_wrong_key_and_duplicate_choices(self):
        self.add()
        self.add("Numbers.pdf")
        self.data["facts"].append({**self.fact, "metric": "Returns"})
        p = self.plan(share_requests=True, route="model")
        for answer in (
            "1=UPDATE/1",
            "1=UPDATE/1\n1=UPDATE/1",
            "1=UPDATE/1\n2=UPDATE/1\nReady",
            "1=UPDATE/1\n2=UPDATE/3",
            "",
        ):
            self.assertFalse(parse_reply(p, answer))
        self.assertEqual(
            [i[0] for i in decisions(p, "1=UPDATE/2\n2=UPDATE/0")], ["REVIEW", "REVIEW"]
        )
        self.assertEqual(
            [i[0] for i in decisions(p, "1=UPDATE/1\n2=UPDATE/1")], ["UPDATE", "UPDATE"]
        )

    def test_optional_request_prefix_keeps_exact_ids(self):
        self.add()
        p = self.plan(route="model", share_requests=True)
        self.assertEqual(parse_reply(p, "request1=CHECK/1"), {1: ("CHECK", 1)})
        for bad in (
            "request1=CHECK/1\n1=CHECK/1",
            "request2=CHECK/1",
            "note request1=CHECK/1",
            "request1=CHECK/1!",
        ):
            self.assertFalse(parse_reply(p, bad))

    def test_no_write_without_destination(self):
        self.add().pop("output")
        self.assertEqual(self.run_plan()[0]["reason"], "no output permission")

    def test_bad_names_and_duplicate_destinations(self):
        item = self.add()
        for output in (
            "../escape.docx",
            "/abs.docx",
            "Brief.docx",
            "brief.docx",
            "a.pptx",
            "N:off.docx",
        ):
            item["output"] = output
            with self.assertRaises(ValueError):
                self.plan()

    def test_preflight_before_first_publication(self):
        self.add()
        b = self.add("Other.docx")
        (self.root / b["output"]).write_bytes(b"leave me")
        with self.assertRaises(Stop):
            self.run_plan()
        self.assertFalse((self.root / "New-Brief.docx").exists())
        self.assertEqual((self.root / b["output"]).read_bytes(), b"leave me")
        b["output"] = "Fresh.docx"
        (self.root / b["source"]).write_bytes(b"changed")
        with self.assertRaises(Stop):
            self.run_plan()

    def test_approval_and_host_boundaries(self):
        self.add(text="Leave open orders alone.")
        with patch.dict(
            os.environ,
            MICROMANAGER_FILE_PLAN=self.plan().model_dump_json(),
            MICROMANAGER_DIR=str(self.root),
            MICROMANAGER_CREATE="0",
        ):
            with self.assertRaises(ValueError):
                create_server(host_files=True)
            os.environ["MICROMANAGER_CREATE"] = "1"
            for other in (
                "http",
                "host_pptx",
                "adaptive_pptx",
                "source_pptx",
                "compact_pptx",
            ):
                with self.assertRaises(ValueError):
                    create_server(host_files=True, **{other: True})
            server = create_server(host_files=True)
            tool = server._tool_manager.get_tool("process_files")
            self.assertEqual(tool.meta["ui"]["visibility"], ["app"])
            raw = tool.fn()
            self.assertEqual(raw, tool.fn())
            with self.assertRaises(Stop):
                tool.fn("1=UPDATE/1")

    def test_adapters_and_tamper(self):
        self.add(text="Leave open orders alone.")
        p = self.plan()
        raw = process(self.root, p)
        methods = []

        def rpc(method, params):
            methods.append(method)
            if method.endswith(("CallTool", "tool/call")):
                self.assertEqual(
                    params.get("tool", params.get("toolName")), "process_files"
                )
                return {"content": [{"type": "text", "text": raw}]}
            return {}

        self.assertEqual(
            codex_files(rpc, "t", p, self.root),
            zcode_files(rpc, "s", {}, 9, p, self.root),
        )
        (self.root / p.receipt).write_bytes(b"{}")
        with self.assertRaises(Stop):
            zcode_files(rpc, "s", {}, 9, p, self.root)
        self.assertEqual(methods[-1], "mcp/uiCloseInstance")

    def test_one_file_only(self):
        a = self.add()
        self.add("Other.docx")
        self.fact.update(only_sha256=a["sha256"])
        with self.assertRaises(ValueError):
            self.plan()
        self.fact.update(only_source=a["source"])
        with patch(
            "micromanager_pptx.file_delivery.inspect",
            return_value={"value": 321, "ref": "a"},
        ):
            first, second = self.run_plan()
        self.assertEqual(first["status"], "match")
        self.assertEqual(second["reason"], "no evidence")
        self.assertFalse(second["reused"])

    def test_never_cache_conflicts_or_cross_scope(self):
        self.add()
        self.add("Copy.docx")["scope"] = "July retail"
        self.add("Same.docx")
        self.data["facts"] += [
            {**self.fact, "scope": "July retail", "value": v} for v in (321, 322)
        ]
        with patch(
            "micromanager_pptx.file_delivery.inspect",
            return_value={"value": 321, "ref": "a"},
        ) as worker:
            a, b, c = self.run_plan()
        self.assertEqual(worker.call_count, 2)
        self.assertFalse(a["reused"])
        self.assertTrue(c["reused"])
        self.assertEqual(b["reason"], "conflicting evidence")

    @unittest.skipUnless(ASSETS, "Install assets")
    def test_four_formats_and_unchanged_sources(self):
        from docx import Document
        from openpyxl import Workbook
        from pptx import Presentation
        from reportlab.pdfgen import canvas

        label = "Open orders: 227"
        doc = Document()
        doc.add_paragraph(label)
        doc.save(self.root / "Note.docx")
        p = Presentation()
        slide = p.slides.add_slide(p.slide_layouts[6])
        slide.shapes.add_textbox(0, 0, 4600000, 800000).text = label
        p.save(self.root / "Show.pptx")
        w = Workbook()
        w.active.append(["Open orders", 227])
        w.save(self.root / "Book.xlsx")
        c = canvas.Canvas(str(self.root / "Proof.pdf"))
        c.drawString(80, 500, label)
        c.save()
        for n in ("Show.pptx", "Note.docx", "Book.xlsx", "Proof.pdf"):
            self.add(n, raw=None)
        plan = self.plan()
        raw = process(self.root, plan)
        rows = verify_files(raw, plan, self.root)["records"]
        self.assertEqual([r["status"] for r in rows], ["corrected"] * 4)
        self.assertEqual([r["reused"] for r in rows], [False, True, True, True])
        (self.root / "New-Show.pptx").write_bytes(b"tampered")
        with self.assertRaises(Stop):
            verify_files(raw, plan, self.root)

    @unittest.skipUnless(ASSETS, "Install assets")
    def test_excel_refusals(self):
        from openpyxl import Workbook

        for case in ("formula", "hidden", "duplicate", "protected", "width"):
            w = Workbook()
            w.active.append(
                ["Open orders", {"formula": "=1+1", "width": 22}.get(case, 456)]
            )
            if case == "hidden":
                w.active.row_dimensions[1].hidden = True
            if case == "duplicate":
                w.active.append(["Open orders", 489])
            if case == "protected":
                w.active.protection.sheet = True
            w.save(self.root / (case + ".xlsx"))
            self.add(case + ".xlsx", raw=None)
        self.assertEqual(
            [rec["reason"] for rec in self.run_plan()],
            ["formula", "hidden", "duplicate", "protected", "width"],
        )
        self.assertFalse(list(self.root.glob("New-*")))
