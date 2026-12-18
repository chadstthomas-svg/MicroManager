"""Evidence, source constraints, parser boundaries and restart behavior."""

import errno
import json
import subprocess
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from micromanager_pptx.book_worker import (
    NS,
    STRICT_NS,
    Book,
    Hold,
    match_records,
    normalize,
    saved_filters,
)
from micromanager_pptx.governance import Denied
from micromanager_pptx.workbook_gate import Probe, WorkbookScope, recoverable
from micromanager_pptx.workbook_plan import Discovery, location, propose


def node(parent, tag, **kw):
    return ET.SubElement(parent, NS + tag, **kw)


def selection():
    cache = ET.Element(NS + "pivotCacheDefinition")
    fields = node(cache, "cacheFields")
    values = node(node(fields, "cacheField", name="Unit"), "sharedItems")
    for name in ["North", "South", "West"]:
        node(values, "s", v=name)
    table = ET.Element(NS + "pivotTableDefinition")
    f = node(node(table, "pivotFields"), "pivotField")
    items = node(f, "items")
    for index in ("1", "0", "2"):
        node(items, "item", x=index)
    node(items, "item", t="default")
    return cache, table, items


class Filters(unittest.TestCase):
    def test_hidden_indexes_are_not_shared_item_positions(self):
        cache, table, items = selection()
        items[0].set("h", "1")
        self.assertEqual(
            saved_filters(table, cache, 2),
            [{"column": "B", "field": "Unit", "members": ["North", "West"]}],
        )

    def test_explicit_page_index(self):
        cache, table, _ = selection()
        node(node(table, "pageFields"), "pageField", fld="0", item="0")
        self.assertEqual(saved_filters(table, cache, 1)[0]["members"], ["South"])

    def test_multiple_page_items(self):
        cache, table, items = selection()
        items[1].set("h", "true")
        items[2].set("h", "1")
        node(node(table, "pageFields"), "pageField", fld="0")
        self.assertEqual(saved_filters(table, cache, 1)[0]["members"], ["South"])

    def test_reject_ambiguous_or_incomplete_filter(self):
        for problem in [
            "collision",
            "negative",
            "empty",
            "missing",
            "ranked",
            "mixed",
            "duplicate",
        ]:
            with self.subTest(problem=problem), self.assertRaises(Hold):
                cache, table, items = selection()
                items[1].set("h", "1")
                if problem == "collision":
                    cache[0][0][0][1].set("v", "north")
                if problem == "negative":
                    items[2].set("x", "-1")
                if problem == "empty":
                    items[2].set("h", "1")
                    items[0].set("h", "1")
                if problem == "missing":
                    items.remove(items[0])
                if problem == "ranked":
                    node(table, "filters")
                if problem == "mixed":
                    node(node(table, "pageFields"), "pageField", fld="0", item="0")
                if problem == "duplicate":
                    items[2].set("x", "1")
                saved_filters(table, cache, 1)

    def test_filter_row_order_must_match(self):
        match_records(["East", "West"], ["East", "West"])
        with self.assertRaises(Hold):
            match_records(["East", "West"], ["West", "East"])

    def test_strict_namespace_leaves_values_alone(self):
        key = "{http://purl.oclc.org/ooxml/officeDocument/relationships}id"
        entry = ET.Element(STRICT_NS + "sheet", {key: "rId9", "name": STRICT_NS})
        normalize(entry)
        self.assertEqual(entry.tag, NS + "sheet")
        self.assertEqual(entry.get("name"), STRICT_NS)

    def test_cache_grouping_and_aggregate(self):
        cache, _, _ = selection()
        b = Book.__new__(Book)
        b.start = 1
        b.pivots = {"amount": ("Summary", "A1", {"Sales"})}
        b.facts = {
            "amount": (
                "cache",
                cache,
                [Decimal(2), Decimal(4), Decimal(8)],
                [1, 2],
                {0},
                "sum",
            )
        }
        b.series = lambda _: (0, ["South", "North", "South"])
        b.records = lambda *_: {0: ["South", "North", "South"]}
        p = {
            "inputs": ["amount", "amount"],
            "sheet": "Summary",
            "groups": [{"field": "Unit", "member": "South", "term": 0}],
        }
        expr = 'GETPIVOTDATA("Sales",$A$1,"Unit","South")/GETPIVOTDATA("Sales",$A$1)'
        self.assertEqual(b.grouped(p, expr), Decimal(8) / 12)
        with self.assertRaises(Hold):
            b.grouped(p, expr.replace("South", "North"))
        b.records = lambda *_: {0: ["North", "South", "South"]}
        with self.assertRaises(Hold):
            b.grouped(p, expr)


class Planning(unittest.TestCase):
    def test_pin_before_parsing(self):
        with self.assertRaisesRegex(Hold, "unapproved input"):
            propose(b"invalid", "0" * 64)

    def test_dont_break_older_signatures(self):
        q = Probe(sheet="A", cell="C2", op="link", inputs=["sales"])
        self.assertNotIn("groups", q.model_dump())
        self.assertNotIn("filters", q.model_dump())

    def test_quoted_sheet(self):
        self.assertEqual(
            location("'Team''s numbers'!$C$5", None), ("Team's numbers", "C5")
        )
        with self.assertRaises(Hold):
            location("[Other.xlsx]Sheet1!C5", None)

    def test_auto_link_chain(self):
        c = Discovery.__new__(Discovery)
        c.tables = {"Products": ("Records", "A1:B20", ["Line", "Revenue"])}
        c.sheets = {"Results": "sheet1", "Other": "sheet2"}
        c.pivots = {}
        c.formulas = {
            "Results": {
                "A1": "IFERROR(B1/C1,0)",
                "B1": "Other!D4",
                "C1": "COUNTA(Products[Line])",
            },
            "Other": {"D4": "SUM(Products[Revenue])"},
        }
        plan = c.propose({"result": "Results!A1"})
        self.assertEqual(plan["area"], "A1:B20")
        self.assertEqual(len(plan["fields"]), 4)
        self.assertEqual(plan["fields"]["result"]["op"], "ifratio")
        self.assertNotIn("authorization", plan)
        c.formulas["Other"]["D4"] = "Results!A1"
        with self.assertRaises(Hold):
            c.propose({"result": "Results!A1"})

    def test_conditional_formulas(self):
        c = Discovery.__new__(Discovery)
        c.tables = {"Inputs": ("Source", "A1:B20", ["Team", "Units"])}
        a = c.formula(
            'SUMIFS(Inputs[Units],Inputs[Team],"Ops")', "Summary", "D1", set(), None
        )
        self.assertEqual(a["column"], "B")
        self.assertEqual(a["groups"][0]["column"], "A")
        b = Book.__new__(Book)
        b.table = "Inputs"
        b.series = lambda p: (
            0,
            ["Ops", "Field", "Ops"]
            if p["column"] == "A"
            else [Decimal(4), Decimal(9), Decimal(1)],
        )
        self.assertEqual(
            b.conditional(a, 'SUMIFS(Inputs[Units],Inputs[Team],"Ops")'), 5
        )
        with self.assertRaises(Hold):
            b.conditional(a, 'SUMIFS(Inputs[Units],Inputs[Team],"Field")')

    def test_group_requires_term(self):
        with self.assertRaises(ValueError):
            WorkbookScope.model_validate(
                {
                    "source": "Records",
                    "area": "A1:B6",
                    "journal": "f" * 64,
                    "authorization": "e" * 64,
                    "fields": {
                        "p": {
                            "cell": "A2",
                            "sheet": "Summary",
                            "column": "B",
                            "field": "Units",
                            "op": "sum",
                            "pivot": "Totals",
                        },
                        "g": {
                            "cell": "D1",
                            "sheet": "Summary",
                            "inputs": ["p"],
                            "op": "get",
                            "groups": [
                                {
                                    "column": "A",
                                    "field": "Team",
                                    "member": "X",
                                    "term": 1,
                                }
                            ],
                        },
                    },
                }
            )


class Retry(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.owner = "c" * 64

    def call(self, fn, check=lambda: None):
        with patch("micromanager_pptx.workbook_gate.time.sleep"):
            return recoverable(self.root, self.owner, fn, check)

    def test_timeout_then_success(self):
        compute = Mock(
            side_effect=[subprocess.TimeoutExpired("secret", 40), {"redacted": 123}]
        )
        self.assertEqual(self.call(compute), {"redacted": 123})
        log = (self.root / "retry.json").read_text()
        self.assertEqual(json.loads(log)["reason"], "worker_timeout")
        self.assertNotIn("secret", log)
        self.assertNotIn("123", log)
        self.assertEqual(compute.call_count, 2)

    def test_failure_bounded(self):
        for error, maximum in [
            (OSError(errno.EBUSY, "busy"), 2),
            (OSError(errno.ENOSPC, "disk"), 1),
            (Denied(), 1),
            (ValueError(), 1),
        ]:
            compute = Mock(side_effect=error)
            with self.assertRaises(type(error)):
                self.call(compute)
            self.assertEqual(compute.call_count, maximum)

    def test_deny_replay_after_revocation(self):
        compute = Mock(side_effect=subprocess.TimeoutExpired("worker", 40))
        check = Mock(side_effect=[None, Denied()])
        with self.assertRaises(Denied):
            self.call(compute, check)
        self.assertEqual(compute.call_count, 1)
        self.assertFalse((self.root / "retry.json").exists())
