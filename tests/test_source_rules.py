"""Evidence, cross-slide arithmetic and narrative consistency checks."""

import copy
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx.asset_repair import Review
from micromanager_pptx.source_rules import check_relations, headers, narrative, profile
from micromanager_pptx.source_worker import resolve


class RuleChecks(unittest.TestCase):
    def test_aliases_are_unambiguous_and_local(self):
        names = [
            "Numeric value",
            "Reporting period",
            "UOM",
            "Slide title",
            "Row label",
            "Column label",
        ]
        self.assertEqual(
            headers(names, {}),
            ("value", "period", "unit", "report", "category", "series"),
        )
        names[1] = "cycle"
        with self.assertRaises(Review):
            headers(names, {})
        c, _, _ = profile({"unit": "loads", "columns": {"Cycle": "period"}}, "loads")
        self.assertEqual(headers(names, c)[1], "period")
        with self.assertRaises(Review):
            headers(names + ["Period"], c)
        for raw in (
            {"unit": "cases"},
            {"unit": "loads", "columns": {"uom": "category"}},
            {"unit": "loads", "decisions": [{"value": 486}]},
        ):
            with self.assertRaises(Review):
                profile(raw, "loads")

    def test_direction_and_unresolved(self):
        cells = {
            ("east", "sent"): {"value": 1001, "addr": "B2"},
            ("east", "target"): {"value": 1002, "addr": "C2"},
        }

        def result(body):
            return narrative({"body": body}, cells, "loads")["reason"]

        self.assertEqual(result("East sent was 1,001 loads."), "verified")
        self.assertEqual(result("East sent was 1001 boxes."), "unsupported_claim")
        self.assertEqual(result("East sent trailed target by 1 loads."), "verified")
        self.assertEqual(result("East sent exceeded target."), "stale_claim")
        self.assertEqual(result("East sent matched target."), "stale_claim")
        self.assertEqual(result("East sent trailed target by 20 loads."), "stale_claim")
        self.assertEqual(result("Demand rose by 14%."), "unsupported_claim")
        cells["east", "target"]["value"] = None
        self.assertEqual(result("East sent exceeded target."), "unresolved_claim")

    def test_relation_propagation_and_difference(self):
        names = [[k, "East", "Actual"] for k in ["Total", "A", "B", "Delta", "Plan"]]
        total, a, b, delta, plan = names
        items = [
            {"operation": "difference", "target": delta, "terms": [total, plan]},
            {"operation": "sum", "target": total, "terms": [a, b]},
        ]
        data = {
            tuple(s.casefold() for s in name): {"reason": "single", "value": v}
            for name, v in zip(names, [300, 100, 200, 10, 290], strict=True)
        }
        self.assertEqual(check_relations(items, data), {})
        data["a", "east", "actual"]["value"] = 101
        self.assertEqual(
            check_relations(items, data), {1: "dependent", 2: "inconsistent"}
        )
        self.assertTrue(all(item["value"] is None for item in data.values()))
        for changes in [
            {"terms": [a, a]},
            {"operation": "eval"},
            {"target": ["missing", "East", "Actual"]},
        ]:
            with self.assertRaises(Review):
                check_relations([{**items[1], **changes}], data)

    def test_resolve_restricts_updates_in_same_slide(self):
        def slide(title, body=""):
            return {
                "title": title,
                "body": body,
                "table": [["Place", "Actual", "Plan"], ["East", "500", "420"]],
                "chart": None,
            }

        slides = [
            slide("Total", "East actual was 301 loads."),
            slide("A"),
            slide("B"),
            slide("Archive", "East actual was 1 loads."),
        ]
        rule = {
            "target": ["Total", "East", "Actual"],
            "operation": "sum",
            "terms": [["A", "East", "Actual"], ["B", "East", "Actual"]],
        }
        opts = {
            "unit": "loads",
            "period": "May",
            "approved": ["Export.csv"],
            "supporting": [],
            "locked": [],
            "decisions": [],
            "rules": {
                "unit": "loads",
                "protected_titles": ["Archive"],
                "relations": [rule],
            },
        }
        rows = "Period,UOM,Report,Category,Series,Value\n" + "".join(
            f"May,loads,{k},East,{s},{v}\n"
            for k, v in [("Total", 301), ("A", 100), ("B", 200), ("Archive", 600)]
            for s in ["Actual", "Plan"]
        )
        _, issues, _, _, _, audit = resolve(slides, opts, [rows.encode()])
        self.assertEqual(
            issues,
            {"1": {"B2": "relation"}, "2": {"B2": "relation"}, "3": {"B2": "relation"}},
        )
        self.assertEqual(audit["review_claims"][1]["reason"], "unresolved_claim")
        self.assertEqual(
            audit["arithmetic"],
            [
                {
                    "rule": 1,
                    "status": "inconsistent",
                    "target": "1.B2",
                    "operation": "sum",
                    "terms": ["2.B2", "3.B2"],
                }
            ],
        )
        rows = rows.replace("Total,East,Actual,301", "Total,East,Actual,300")
        again = resolve(copy.deepcopy(slides), opts, [rows.encode()])[-1]
        self.assertEqual(again["arithmetic"][0]["status"], "verified")
        self.assertEqual(again["review_relations"], {})
        self.assertNotIn(4, audit["review_claims"])
        self.assertEqual(slides[0]["table"][1], ["East", "500", "301"])
        self.assertEqual(slides[3]["table"][1], ["East", "500", "420"])


@unittest.skipUnless(find_spec("pptx") and find_spec("PIL"), "Install assets")
class LiveRulePackage(unittest.TestCase):
    def test_partial_copy_and_pinned_header_policy(self):
        from pptx import Presentation

        from micromanager_pptx.powerpoint_task import powerpoint_task
        from micromanager_pptx.source_task import reconcile_powerpoint

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                MICROMANAGER_CREATE="1",
                MICROMANAGER_DIR=tmp,
                MICROMANAGER_SOURCE_POLICY="",
                MICROMANAGER_SOURCE_RULES=json.dumps(
                    {"unit": "loads", "columns": {"Cycle": "period"}}
                ),
            ),
        ):
            folder = Path(tmp)
            slides = [
                {"title": "Results"},
                {
                    "title": "Dispatch",
                    "body": "East sent was 301 loads.",
                    "table": [["Place", "Sent"], ["East", "301"], ["West", "305"]],
                },
            ]
            (folder / "a.json").write_text(json.dumps(slides))
            self.assertEqual(
                powerpoint_task("create", "a.json", filename="a.pptx")["status"],
                "verified",
            )
            (folder / "a.csv").write_text(
                "Cycle,UOM,Report,Category,Series,Value\nMay,loads,Dispatch,East,Sent,302\nMay,loads,Dispatch,West,Sent,305\n"
            )

            def refresh(**kw):
                return reconcile_powerpoint(
                    "a.pptx",
                    "May",
                    "loads",
                    ["a.csv"],
                    locked=[],
                    output_pptx="new.pptx",
                    **kw,
                )

            r = refresh()
            self.assertEqual(r["status"], "review", r)
            self.assertEqual(r["writes"], 0)
            self.assertEqual(
                r["review_claims"]["2"], {"reason": "stale_claim", "cells": ["B2"]}
            )
            with (
                patch.dict(os.environ, MICROMANAGER_SOURCE_RULES='{"unit":"loads"}'),
                self.assertRaises(ValueError),
            ):
                refresh(expected_sha256=r["evidence_sha256"])
            result = refresh(expected_sha256=r["evidence_sha256"], partial_copy=True)
            self.assertEqual(result["status"], "partial", result)
            deck = Presentation(folder / "new.pptx")
            self.assertIn(
                slides[1]["body"],
                [sh.text for sh in deck.slides[1].shapes if sh.has_text_frame],
            )
            self.assertEqual(
                next(sh.table for sh in deck.slides[1].shapes if sh.has_table)
                .cell(1, 1)
                .text,
                "302",
            )
