"""Regression coverage for signed workbook probes, restart and pinned deployment."""

import json
import os
import tempfile
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from benchmarks import deploy_workbook as deploy
from micromanager_pptx import create_server
from micromanager_pptx.book_worker import (
    NS,
    Book,
    Hold,
    aggregate,
    formula,
    reference,
    same,
)
from micromanager_pptx.governance import Denied
from micromanager_pptx.workbook_gate import WorkbookScope, resume


def source(**fields):
    return WorkbookScope.model_validate(
        {
            "authorization": "a" * 64,
            "journal": "b" * 64,
            "source": "Source",
            "area": "A1:B3",
            "table": "Facts",
            "fields": fields,
        }
    )


def row(**kwargs):
    return {
        "op": "sum",
        "sheet": "Dashboard",
        "cell": "C2",
        "column": "B",
        "field": "Sales",
        "pivot": "",
        **kwargs,
    }


def sample():
    book = Book.__new__(Book)
    book.sheet = "Source"
    book.start = 1
    book.end = 2
    book.last = 3
    book.table = "Facts"
    book.columns = ["Item", "Sales"]
    book.hidden = set()
    book.unsafe = set()
    book.cells = {
        ("Source", "B1"): ("Sales", None),
        ("Source", "B2"): (Decimal(15), None),
        ("Source", "B3"): (Decimal(25), None),
    }
    book.loaded = {"Dashboard", "Source"}
    book.fields = {}
    book.active = set()
    book.done = {}
    book.pivots = {}
    book.reasons = {}
    return book


class Checks(unittest.TestCase):
    def test_signed_dependency_graph(self):
        probes = source(a=row(), b=row(op="link", cell="C3", inputs=["a"]))
        self.assertEqual(probes.fields["b"].inputs, ["a"])
        with self.assertRaises(ValueError):
            source(a=row(op="link", inputs=["a"]))
        with self.assertRaises(ValueError):
            source(a=row(), b=row())
        with self.assertRaises(ValueError):
            source(a=row(op="ratio", inputs=["missing", "a"]))

    def test_same_number_wrong_range(self):
        book = sample()
        book.fields["metric"] = source(a=row()).fields["a"].model_dump()
        book.cells["Dashboard", "C2"] = (Decimal(40), "SUM(Source!B2:B2)")
        self.assertIsNone(book.value("metric"))
        self.assertIn("range", book.reasons["metric"])

    def test_check_full_range_and_stored_value(self):
        for expr, total, expected in (
            ("SUM(Source!$B$2:$B$3)", 40, 40),
            ("SUM(Facts[Sales])", 40, 40),
            ("SUM(Facts[Sales])", 41, None),
            ("SUM(Facts[Revenue])", 40, None),
        ):
            book = sample()
            book.fields["a"] = source(a=row()).fields["a"].model_dump()
            book.cells["Dashboard", "C2"] = (Decimal(total), expr)
            self.assertEqual(book.value("a"), expected)

    def test_named_range(self):
        book = sample()
        book.w = ET.Element(NS + "workbook")
        name = ET.SubElement(book.w, NS + "definedName", name="SalesArea")
        name.text = "Source!$B$2:$B$3"
        probe = source(a=row(op="named", name="SalesArea")).fields["a"].model_dump()
        self.assertEqual(book.calculate("a", probe, "SUM(SalesArea)"), 40)
        name.text = "[Linked.xlsx]Source!B2:B3"
        with self.assertRaises(Hold):
            book.calculate("a", probe, "SUM(SalesArea)")

    def test_collisions_and_unsafe_sources(self):
        for reason in ["hidden", "formula", "wrong heading"]:
            book = sample()
            if reason == "hidden":
                book.hidden.add(("Source", 2))
            elif reason == "formula":
                book.cells["Source", "B2"] = (Decimal(15), "15")
            else:
                book.cells["Source", "B1"] = ("Profit", None)
            with self.assertRaises(Hold):
                book.series(row())

    def test_cross_sheet_chain_and_ratio(self):
        book = sample()
        book.fields = {
            k: v.model_dump()
            for k, v in source(
                sales=row(),
                count=row(op="rows", cell="C3"),
                ratio=row(op="ifratio", cell="C4", inputs=["sales", "count"]),
                final=row(op="link", sheet="Source", cell="A7", inputs=["ratio"]),
            ).fields.items()
        }
        for a, v, f in [
            ("C2", 40, "SUM(Facts[Sales])"),
            ("C3", 2, "ROWS(Facts[])"),
            ("C4", 20, "IFERROR(C2/C3,0)"),
        ]:
            book.cells["Dashboard", a] = (Decimal(v), f)
        book.cells["Source", "A7"] = (Decimal(20), "Dashboard!C4")
        self.assertEqual(book.value("final"), 20)
        self.assertEqual(set(book.reasons.values()), {"verified"})

    def test_unverified_dependency(self):
        book = sample()
        book.fields = {
            k: v.model_dump()
            for k, v in source(
                a=row(), b=row(op="link", cell="C3", inputs=["a"])
            ).fields.items()
        }
        book.cells["Dashboard", "C2"] = (Decimal(41), "SUM(Facts[Sales])")
        book.cells["Dashboard", "C3"] = (Decimal(41), "C2")
        self.assertIsNone(book.value("b"))
        self.assertEqual(book.reasons["b"], "unverified dependency")

    def test_pivot_and_grouped_reference(self):
        book = sample()
        book.fields = {"x": row(cell="B2"), "y": row(cell="D2")}
        book.pivots = {
            "x": ("Q1 Sales", "B2", {"Turnover", "Sales"}),
            "y": ("Q1 Sales", "D2", {"Cost"}),
        }
        book.done = {"x": Decimal(30), "y": Decimal(10)}
        formula_text = "GETPIVOTDATA(\"Sales\",'Q1 Sales'!$B$2)"
        self.assertEqual(
            book.calculate("a", row(op="get", inputs=["x"]), formula_text), 30
        )
        self.assertEqual(
            book.calculate(
                "b",
                row(op="getratio", inputs=["x", "y"]),
                formula_text + "/GETPIVOTDATA(\"Cost\",'Q1 Sales'!$D$2)",
            ),
            3,
        )
        with self.assertRaises(Hold):
            book.calculate(
                "a", row(op="get", inputs=["x"]), formula_text.replace("Sales", "Cost")
            )
        self.assertEqual(reference("Dept's", "A1", "Sheet"), "'Dept''s'!A1")

    def test_dollar_sign_in_field(self):
        with self.assertRaises(Hold):
            formula('GETPIVOTDATA("$A1",A1)', {'GETPIVOTDATA("A1",A1)'})

    def test_reject_filtered_pivot(self):
        book = sample()
        book.sheets = {"Dashboard": "part"}
        book.links = lambda *_: ["pivot"]
        pivot = ET.Element(NS + "pivotTableDefinition", name="Summary")
        ET.SubElement(pivot, NS + "filters")
        book.xml = lambda _p: pivot
        with self.assertRaisesRegex(Hold, "filtered pivot"):
            book.pivot("x", row(pivot="Summary"))

    def test_bounds_and_counts(self):
        self.assertEqual(aggregate("count", [None, 3, 4]), 2)
        self.assertEqual(aggregate("countblank", [None, 3, 4]), 1)
        self.assertEqual(aggregate("average", [Decimal(1), Decimal(2)]), Decimal("1.5"))
        self.assertFalse(same(Decimal("1.0049499"), Decimal("1.0049501")))
        with self.assertRaises(Hold):
            aggregate("sum", [None, Decimal(1)])

    def test_read_only_profile(self):
        with (
            patch.dict(os.environ, {"MICROMANAGER_CREATE": "1"}),
            self.assertRaises(ValueError),
        ):
            create_server(workbook_audit=True)
        with self.assertRaises(ValueError):
            create_server(workbook_audit=True, integrity=True)


class Checkpoints(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.p = self.base / "progress.json"

    def run_job(self, data=1):
        return resume(self.base, "1" * 64, lambda: {"sensitive": data}, lambda: None)

    def test_interrupted_then_recomputed(self):
        with self.assertRaises(TimeoutError):
            resume(
                self.base,
                "1" * 64,
                lambda: (_ for _ in ()).throw(TimeoutError()),
                lambda: None,
            )
        self.assertEqual(json.loads(self.p.read_text())["state"], "started")
        self.assertEqual(self.run_job(), self.run_job())
        self.assertNotIn("sensitive", self.p.read_text())
        with self.assertRaises(Denied):
            self.run_job(2)

    def test_changed_selection(self):
        self.run_job()
        with self.assertRaises(Denied):
            resume(
                self.base, "2" * 64, lambda: self.fail("unexpected run"), lambda: None
            )

    def test_revoked_mid_check(self):
        with self.assertRaises(Denied):
            resume(
                self.base,
                "1" * 64,
                lambda: 1,
                unittest.mock.Mock(side_effect=[None, Denied()]),
            )
        self.assertEqual(json.loads(self.p.read_text())["state"], "started")

    def test_corrupt_checkpoint(self):
        self.p.write_text("bad")
        with self.assertRaises(ValueError):
            self.run_job()

    def test_no_partial_commit(self):
        with (
            patch(
                "micromanager_pptx.workbook_gate.os.replace",
                side_effect=OSError("quota"),
            ),
            self.assertRaises(OSError),
        ):
            self.run_job()
        self.assertFalse(self.p.exists())
        self.assertEqual(self.run_job(), {"sensitive": 1})

    def test_pinned_deployment(self):
        wheel = self.base / "demo.whl"
        with zipfile.ZipFile(wheel, "w") as z:
            z.writestr("micromanager_pptx/__init__.py", b"pass")
        site = self.base / "site"
        package = site / "micromanager_pptx"
        package.mkdir(parents=True)
        init = package / "__init__.py"
        init.write_bytes(b"pass")
        pin = deploy.sha(wheel)
        self.assertEqual(deploy.verify(site, wheel, pin), site)
        with self.assertRaises(ValueError):
            deploy.verify(site, wheel, "0" * 64)
        init.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            deploy.verify(site, wheel, pin)
        init.write_bytes(b"pass")
        (site / "extra.py").write_text("pass")
        with self.assertRaises(ValueError):
            deploy.verify(site, wheel, pin)


class SourceConstraints(unittest.TestCase):
    def route(self, origins, second=False):
        from types import SimpleNamespace

        from micromanager_pptx.audit_rules import Audit
        from micromanager_pptx.governance import Export
        from micromanager_pptx.workbook_gate import scoped_route

        scope = source(first=row(pivot="Summary"), second=row(cell="D2"))
        scope = scope.model_copy(update={"origins": origins})
        claims = [
            {
                "id": "one",
                "request": "Which value should I use?",
                "unit": "USD",
                "period": "Q2",
                "proposed": "40",
            }
        ]
        if second:
            claims.append({**claims[0], "id": "two"})
        plan = Audit.model_validate(
            {
                "domain": "Operations",
                "period": "Q2",
                "as_of": "2026-12-18",
                "files": [{"file": "Reports.xlsx", "sha256": "a" * 64}],
                "fields": {
                    k: {
                        "anchor": "Sales",
                        "file": "Reports.xlsx",
                        "cell": p.cell,
                        "sheet": p.sheet,
                    }
                    for k, p in scope.fields.items()
                },
                "rules": {
                    "first": {"label": "Pivot sales", "unit": "USD", "add": ["first"]},
                    "second": {
                        "label": "Dashboard sales",
                        "unit": "USD",
                        "add": ["second"],
                    },
                },
                "claims": claims,
                "share_questions": True,
            }
        )
        menu = Export(
            labels={"first": "Pivot sales", "second": "Dashboard sales"},
            questions={c["id"]: "Which value" for c in claims},
        )
        return scoped_route(
            SimpleNamespace(
                plan=plan, grant=SimpleNamespace(export=menu, vocabulary=[])
            ),
            scope,
            {},
        )

    def test_reject_wrong_source_even_for_equal_amounts(self):
        route = self.route({"one": "pivot", "two": "formula"}, True)
        self.assertEqual(len(route.menu), 2)
        wrong = route.evaluate({"first": "40", "second": "40"}, '{"1":2,"2":1}')
        self.assertEqual([r["status"] for r in wrong], ["review", "review"])
        right = route.evaluate({"first": "40", "second": "40"}, '{"1":1,"2":2}')
        self.assertEqual([r["status"] for r in right], ["match", "match"])

    def test_narrow_before_disclosure(self):
        route = self.route({"one": "pivot"})
        self.assertNotIn("Dashboard sales", route.prompt)
        self.assertEqual(route.menu, ["first"])
        self.assertIsNone(self.route({}).prompt)
        with self.assertRaises(Denied):
            self.route({"unknown": "formula"})

    def test_sumifs_requires_declared_inputs(self):
        book = sample()
        book.cells.update(
            {
                ("Source", "A1"): ("Item", None),
                ("Source", "A2"): ("Cost", None),
                ("Source", "A3"): ("Receipt", None),
            }
        )
        book.fields = {"x": row(cell="B2"), "y": row(cell="B3")}
        book.done = {"x": Decimal(40), "y": Decimal(40)}
        probe = row(
            op="sumifs_difference",
            inputs=["x", "y"],
            column="A",
            field="Item",
            criterion="Cost",
        )
        text = 'SUM(Facts[Sales]) - SUMIFS(Facts[Sales],Facts[Item],"Cost")'
        self.assertEqual(book.calculate("a", probe, text), Decimal(25))
        with self.assertRaises(Hold):
            book.calculate("a", probe, text.replace("Cost", "Receipt"))
