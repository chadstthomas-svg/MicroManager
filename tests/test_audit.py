"""Read-only evidence, decision, disclosure and exception boundary tests."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.audit_delivery import report, verify
from micromanager_pptx.audit_rules import (
    Audit,
    bind,
    evaluate,
    parse,
    pending,
    question,
)
from micromanager_pptx.audit_worker import load, number
from micromanager_pptx.client_dispatch import codex_audit, zcode_audit
from micromanager_pptx.lifecycle import digest
from micromanager_pptx.reader import Stop


class AuditTests(unittest.TestCase):
    def test_empty_form_resources_only(self):
        from pypdf import PdfWriter
        from pypdf.generic import (
            ArrayObject,
            DictionaryObject,
            NameObject,
            TextStringObject,
        )

        def sample(field=False, extra=None, widget=False):
            pdf = PdfWriter()
            page = pdf.add_blank_page(200, 200)
            form = DictionaryObject()
            form[NameObject("/DA")] = TextStringObject("/Helv 0 Tf 0 g")
            form[NameObject("/DR")] = DictionaryObject()
            form[NameObject("/Fields")] = ArrayObject(
                [DictionaryObject()] if field else []
            )
            if extra:
                form[NameObject(extra)] = ArrayObject()
            pdf.root_object[NameObject("/AcroForm")] = form
            if widget:
                annotation = DictionaryObject(
                    {NameObject("/Subtype"): NameObject("/Widget")}
                )
                page[NameObject("/Annots")] = ArrayObject([annotation])
            stream = io.BytesIO()
            pdf.write(stream)
            return stream.getvalue()

        self.assertEqual(len(load(sample(), "pdf").pages), 1)
        for blob in (
            sample(True),
            sample(extra="/XFA"),
            sample(extra="/CO"),
            sample(widget=True),
        ):
            with self.assertRaises(Stop):
                load(blob, "pdf")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "Private.pdf"
        self.path.write_bytes(b"invalid pdf")
        self.entry = {"file": self.path.name, "sha256": digest(self.path.read_bytes())}
        self.claim = {
            "id": "q1",
            "request": "Check operating earnings.",
            "period": "Q1",
            "unit": "USD",
            "proposed": "800",
        }
        self.data = {
            "files": [self.entry],
            "as_of": "2026-02-04",
            "domain": "West",
            "period": "Q1",
            "claims": [self.claim],
            "fields": {
                k: {"file": self.path.name, "anchor": "internal " + k}
                for k in ("net", "gains", "loss")
            },
            "rules": {
                "earnings": {
                    "label": "Operating earnings",
                    "unit": "USD",
                    "add": ["net"],
                    "subtract": ["gains", "loss"],
                },
                "net": {"label": "Net income", "unit": "USD", "add": ["net"]},
            },
        }
        self.values = {"net": "900", "gains": "201", "loss": "-101"}

    def plan(self, **args):
        return Audit.model_validate({**self.data, **args})

    def grant(self, **extra):
        return {
            "reference": "approved",
            "claim": "q1",
            "measure": "earnings",
            "period": "Q1",
            "proposed": self.claim["proposed"],
            "basis": self.plan().basis("q1", "earnings"),
            "start": "2026-01-01",
            "end": "2026-02-04",
            **extra,
        }

    def test_qualified_subject_is_scoped_and_must_be_complete(self):
        d = {
            "subjects": ["profit"],
            "components": ["special items"],
            "including": "net",
            "excluding": "earnings",
        }
        self.data["definitions"] = [d]
        for request, expected in [
            ("Does profit including special items agree?", "net"),
            ("Check the profit excluding special items.", "earnings"),
            ("Verify turnover including special items.", None),
            ("Check profit including special items and rent.", None),
            ("Verify profit including special items excluding rent.", None),
            ("Do not check profit including special items.", None),
        ]:
            self.claim["request"] = request
            plan = self.plan(share_questions=True)
            self.assertIsNone(question(plan))
            row = evaluate(plan, self.values, "{}")[0]
            self.assertEqual(row["measure"], expected)
            if expected is None:
                self.assertEqual(row["status"], "review")
        for invalid in [
            [d, d],
            [dict(d, including="earnings")],
            [dict(d, excluding="unlisted")],
        ]:
            with self.assertRaises(ValueError):
                self.plan(definitions=invalid)

    def test_qualifier_overrides_no_human_decision(self):
        d = {
            "subjects": ["profit"],
            "components": ["special items"],
            "including": "net",
            "excluding": "earnings",
        }
        self.claim["request"] = "Does profit including special items agree?"
        self.assertEqual(
            evaluate(self.plan(share_questions=True), self.values, "{}")[0]["status"],
            "review",
        )
        self.data["definitions"] = [d]
        plan = self.plan(route="grouped", share_questions=True)
        self.assertEqual(evaluate(plan, self.values, '{"1":1}')[0]["status"], "review")
        self.assertEqual(evaluate(plan, self.values, '{"1":2}')[0]["status"], "flag")
        self.claim["request"] = "Check profit excluding special items."
        self.claim["proposed"] = "801"
        grant = self.grant()
        d["components"].append("adjustments")
        self.assertEqual(
            evaluate(self.plan(exceptions=[grant]), self.values, "{}")[0]["status"],
            "flag",
        )

    def test_accounting_and_period_scope(self):
        self.assertEqual(evaluate(self.plan(), self.values, "{}")[0]["status"], "match")
        for changed in ({"unit": "EUR"}, {"period": "FY"}, {"proposed": None}):
            row = evaluate(
                self.plan(claims=[{**self.claim, **changed}]), self.values, "{}"
            )[0]
            self.assertEqual(row["status"], "review")
        self.assertEqual(
            evaluate(self.plan(), {**self.values, "loss": None}, "{}")[0]["status"],
            "review",
        )

    def test_grant_single_scope_expiry_and_change(self):
        self.claim["proposed"] = "801"
        grant = self.grant()
        self.data["claims"].append({**self.claim, "id": "q2"})
        self.assertEqual(
            [
                r["status"]
                for r in evaluate(self.plan(exceptions=[grant]), self.values, "{}")
            ],
            ["exception", "flag"],
        )
        for edit in (
            {"revoked": True},
            {"basis": "a" * 64},
            {"period": "Q2"},
            {"end": "2026-01-30"},
            {"proposed": "802"},
        ):
            self.assertEqual(
                evaluate(self.plan(exceptions=[{**grant, **edit}]), self.values, "{}")[
                    0
                ]["status"],
                "flag",
            )
        self.assertEqual(
            evaluate(self.plan(exceptions=[grant, grant]), self.values, "{}")[0][
                "status"
            ],
            "review",
        )
        self.data["rules"]["earnings"]["subtract"] = ["gains"]
        self.assertEqual(
            evaluate(self.plan(exceptions=[grant]), self.values, "{}")[0]["status"],
            "flag",
        )

    def test_no_cross_domain_or_file_replay(self):
        self.claim["proposed"] = "799"
        grant = self.grant()
        for change in (
            {"domain": "South"},
            {"files": [{**self.entry, "sha256": "1" * 64}]},
        ):
            self.assertEqual(
                evaluate(self.plan(exceptions=[grant], **change), self.values, "{}")[0][
                    "status"
                ],
                "flag",
            )

    def test_evidence_bound_ocr_and_rounding(self):
        self.data["files"].append({"file": "Slides.pptx", "sha256": "0" * 64})
        self.data["fields"]["slide"] = {
            "file": "Slides.pptx",
            "page": 2,
            "ocr": True,
            "anchor": "Income",
        }
        self.data["rules"]["earnings"].update(
            divisor=1000, precision=1, corroborate="slide"
        )
        self.claim["proposed"] = "0.9"
        for slide, want in (("0.9", "match"), ("0.8", "review"), (None, "review")):
            row = evaluate(
                self.plan(), {**self.values, "net": "950", "slide": slide}, "{}"
            )[0]
            self.assertEqual(row["status"], want)
        self.data["rules"]["earnings"].update(add=["slide"])
        with self.assertRaises(ValueError):
            self.plan()

    def test_row_precision_and_repeated_anchors(self):
        query = {"row": True, "anchor": "Rail", "window": 80, "index": 1}
        self.assertEqual(
            number("Rail was profitable.\nRail   $ (1,205) 2,401", query), "-1205"
        )
        with self.assertRaises(Stop):
            number("Rail 12\nRail 13", query)
        with self.assertRaises(Stop):
            number("Rail 12345", {**query, "window": 3})

    def test_model_cannot_supply_an_exception_or_override_a_known_metric(self):
        p = self.plan(route="grouped", share_questions=True)
        for reply in (
            '{"1":"exception"}',
            '{"1":1,"1":2}',
            '{"1":true}',
            '{"1":3}',
            '{"2":1}',
            '{"1":1} extra',
            "[1]",
        ):
            self.assertFalse(parse(p, reply))
        self.assertEqual(
            evaluate(p, self.values, bind(p, '{"1":2}'))[0]["status"], "review"
        )
        self.assertEqual(
            evaluate(p, self.values, bind(p, '{"1":1}'))[0]["status"], "match"
        )
        with self.assertRaises(ValueError):
            evaluate(p, self.values, '{"1":"match"}')

    def test_disclosure_and_packet(self):
        self.data["claims"].append(
            {**self.claim, "id": "q2", "request": "Is the bottom line right?"}
        )
        self.assertIsNone(question(self.plan()))
        p = self.plan(share_questions=True)
        self.assertEqual(pending(p), [2])
        prompt = question(p)
        for secret in (
            "Private.pdf",
            "800",
            "Q1",
            "internal",
            "West",
            self.entry["sha256"],
            "Check operating earnings.",
        ):
            self.assertNotIn(secret, prompt)
        self.assertEqual(parse(p, '```json\n{"2":2}\n```'), {"2": 2})

    def test_invalid_permissions_and_tools(self):
        with patch.dict(
            os.environ,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_DIR=str(self.root),
            MICROMANAGER_AUDIT=self.plan().model_dump_json(),
        ):
            with self.assertRaises(ValueError):
                create_server(audit_files=True)
            os.environ["MICROMANAGER_CREATE"] = "0"
            for option in ("http", "host_files", "source_pptx", "host_pptx"):
                with self.assertRaises(ValueError):
                    create_server(audit_files=True, **{option: True})
            m = create_server(audit_files=True)._tool_manager
            self.assertEqual([t.name for t in m.list_tools()], ["audit_files"])
            self.assertTrue(m.get_tool("audit_files").annotations.readOnlyHint)

    def test_malformed_input_and_no_writes(self):
        p = self.plan()
        data = verify(report(self.root, p), p, self.root)
        self.assertEqual(data["writes"], 0)
        self.assertEqual(data["records"][0]["status"], "review")
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), b"invalid pdf")

    def test_adapters_and_tampering(self):
        p = self.plan()
        with patch(
            "micromanager_pptx.audit_delivery.extract", return_value=self.values
        ):
            raw = report(self.root, p)

        def rpc(method, params):
            if method.endswith(("CallTool", "tool/call")):
                self.assertEqual(
                    params.get("tool", params.get("toolName")), "audit_files"
                )
                return {"content": [{"type": "text", "text": raw}]}
            return {}

        self.assertEqual(
            codex_audit(rpc, "t", p, self.root),
            zcode_audit(rpc, "s", {}, 2, p, self.root),
        )
        fake = json.loads(raw)
        fake["records"][0]["status"] = "exception"
        with self.assertRaises(ValueError):
            verify(json.dumps(fake), p, self.root)
        self.path.write_bytes(b"drift")
        with self.assertRaises(ValueError):
            verify(raw, p, self.root)
