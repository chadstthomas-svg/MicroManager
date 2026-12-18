"""Enterprise routing and repair checks using original and amended slide packages."""

import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx.brief_route import BriefRequest, select_profile
from micromanager_pptx.enterprise_brief import EnterpriseSlide, plan_enterprise
from micromanager_pptx.powerpoint_task import powerpoint_task


def paired():
    return {
        "title": "Fulfilment",
        "visibility": "visible",
        "chart": {
            "kind": "line",
            "categories": ["May", "June"],
            "series": [{"name": "Total", "values": [153, 214]}],
        },
        "table": [["Month", "Total"], ["May", "153"], ["June", "214"]],
        "comparison": "match",
    }


def document(*slides):
    return {"schema": "enterprise-v1", "slides": list(slides)}


class EnterprisePolicy(unittest.TestCase):
    def test_explicit_scope_and_profiles(self):
        brief = document(paired())
        self.assertEqual(select_profile(brief), "standard")
        self.assertEqual(select_profile(brief, approved=True), "enterprise")
        for bad in (
            {**brief, "partial_copy": "yes"},
            {**brief, "schema": "unfamiliar"},
            document({**paired(), "visibility": False}),
            document({**paired(), "chart": {"kind": "pie"}}),
            document({**paired(), "comparison": "majority"}),
            document({**paired(), "prefer": "cropped"}),
            document({**paired(), "link": "x"}),
            document({"title": "Title", "comparison": "chart"}),
        ):
            self.assertEqual(select_profile(bad, approved=True), "standard")
        self.assertEqual(
            select_profile([paired()], approved=True, all_visible=True), "standard"
        )

    def test_source_authority(self):
        for policy in ("match", "independent", "table", "chart"):
            row = paired()
            row["table"][1][1] = "172"
            row["comparison"] = policy
            slide = EnterpriseSlide.model_validate(row)
            issues = plan_enterprise([slide], "create")
            self.assertEqual(
                issues, {1: ["source_conflict"]} if policy == "match" else {}
            )
            self.assertEqual(slide.table[1][1], "153" if policy == "chart" else "172")
            self.assertEqual(
                slide.chart.series[0].values[0], 172 if policy == "table" else 153
            )

    def test_mismatched_labels_and_units(self):
        for key, cell, value in [
            ("label_conflict", 0, "August"),
            ("numeric_format", 1, "$280"),
            ("numeric_format", 1, "1E-93"),
            ("numeric_format", 1, "3,000"),
        ]:
            row = paired()
            row["comparison"] = "table"
            row["table"][1][cell] = value
            self.assertEqual(
                plan_enterprise([EnterpriseSlide.model_validate(row)], "repair"),
                {1: [key]},
            )

    def test_partial_copy_cannot_end_as_verified(self):
        a = BriefRequest("repair", "B.json", "Old.pptx", "New.pptx")
        result = {
            "status": "partial",
            "writes": 1,
            "filename": "New.pptx",
            "sha256": "abc",
            "next": "stop",
            "issues": {"9": ["source_conflict"]},
        }
        self.assertEqual(
            a.route(eligible=True, available=True, result=result)["route"], "review"
        )


@unittest.skipUnless(find_spec("pptx") and find_spec("PIL"), "Install assets")
class EnterpriseFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, MICROMANAGER_CREATE="1", MICROMANAGER_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.slides = [
            {"title": "Restricted", "body": "Review in April.", "visibility": "hidden"},
            paired(),
            {
                "title": "Threshold",
                "body": "Escalate above 52 orders.",
                "visibility": "visible",
            },
        ]

    def call(self, task, filename=None, partial=False, source=None):
        brief = document(*self.slides)
        brief["partial_copy"] = partial
        path = self.root / "Brief.json"
        path.write_text(json.dumps(brief), encoding="utf8")
        res = powerpoint_task(task, path.name, source, filename)
        if not res["writes"] and filename:
            self.assertFalse((self.root / filename).exists())
        return res

    def create(self):
        self.assertEqual(self.call("create", "Original.pptx")["status"], "verified")

    def test_create_demands_visibility_and_consistent_sources(self):
        self.slides[0].pop("visibility")
        self.slides[1]["table"][1][1] = "289"
        report = self.call("create", "Never.pptx", partial=True)
        self.assertEqual(
            report["issues"], {1: ["visibility_required"], 2: ["source_conflict"]}
        )
        self.assertEqual(report["writes"], 0)

    def test_preserve_omitted_and_repair_both_visibility_directions(self):
        self.create()
        self.slides[0] = {"title": "Restricted"}
        res = self.call("repair", "Untouched.pptx", source="Original.pptx")
        self.assertEqual(res["status"], "unchanged")
        self.assertEqual(res["preserved_visibility"], [1])
        self.slides[0]["visibility"] = "visible"
        self.slides[1]["visibility"] = "hidden"
        res = self.call("repair", "Copy.pptx", source="Original.pptx")
        self.assertEqual(
            res["fixed"], {"1": ["slide_now_visible"], "2": ["slide_now_hidden"]}
        )
        self.assertEqual(self.call("verify", source="Copy.pptx")["status"], "verified")
        with ZipFile(self.root / "Copy.pptx") as z:
            self.assertIn(b"Review in April.", z.read("ppt/slides/slide1.xml"))

    def test_partial_requires_permission_and_preserves_every_disputed_layer(self):
        self.create()
        self.slides[1]["table"][1][1] = "811"
        self.slides[2]["body"] = "Escalate above 25 orders."
        self.assertEqual(
            self.call("repair", "No.pptx", source="Original.pptx")["writes"], 0
        )
        res = self.call("repair", "Partial.pptx", partial=True, source="Original.pptx")
        self.assertEqual(res["issues"], {"2": ["source_conflict"]})
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["fixed"], {"3": ["body_mismatch"]})
        self.assertEqual(res["next"], "review_flagged")
        with (
            ZipFile(self.root / "Partial.pptx") as a,
            ZipFile(self.root / "Original.pptx") as b,
        ):
            self.assertEqual(a.namelist(), b.namelist())
            self.assertEqual(
                [k for k in a.namelist() if a.read(k) != b.read(k)],
                ["ppt/slides/slide3.xml"],
            )
        res = self.call("repair", "Again.pptx", partial=True, source="Partial.pptx")
        self.assertEqual((res["status"], res["writes"]), ("review", 0))

    def test_conflict_coordinates_and_host_opt_in(self):
        self.slides[1]["table"][1][1] = "811"
        for opt in ("", "0", "1"):
            with (
                self.subTest(opt=opt),
                patch.dict(os.environ, MICROMANAGER_REVIEW_VALUES=opt),
            ):
                res = self.call("create", "Never.pptx")
                cell = {"cell": "B2"}
                if opt == "1":
                    cell.update(chart=153, table="811")
                self.assertEqual(
                    res["brief_conflicts"], {"2": {"cells": [cell], "total": 1}}
                )
                adapter = BriefRequest("repair", "Brief.json", "A.pptx", "B.pptx")
                response = adapter.route(
                    eligible=True, available=True, result={**res, "status": "partial"}
                )
                self.assertEqual(response["route"], "review")
                self.assertEqual(response["brief_conflicts"], res["brief_conflicts"])
        self.assertEqual(
            select_profile(
                {**document(*self.slides), "include_values": True}, approved=True
            ),
            "standard",
        )

    def test_same_slide_dispute_and_hidden_flag(self):
        self.create()
        self.slides[1]["visibility"] = "hidden"
        self.slides[1]["table"][1][1] = "812"
        res = self.call("repair", "Draft.pptx", partial=True, source="Original.pptx")
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["fixed"], {"2": ["slide_now_hidden"]})
        self.assertEqual(res["unverified_data"], [2])
        with ZipFile(self.root / "Draft.pptx") as z:
            self.assertIn(b"153", z.read("ppt/slides/slide2.xml"))
            self.assertNotIn(b"812", z.read("ppt/slides/slide2.xml"))

    def test_layout_competition_and_authorized_changes(self):
        self.slides[1]["prefer"] = "stacked"
        self.slides[1]["table"][1][1] = "811"
        self.slides[1]["comparison"] = "table"
        report = self.call("create", "Plan.pptx")
        self.assertEqual(report["layouts"], {2: "stacked"})
        self.slides[1]["comparison"] = "chart"
        res = self.call("repair", "Updated.pptx", source="Plan.pptx")
        self.assertEqual(
            set(res["fixed"]["2"]), {"chart.B2", "workbook.B2", "table.B2"}
        )
        self.assertEqual(
            self.call("verify", source="Updated.pptx")["status"], "verified"
        )
