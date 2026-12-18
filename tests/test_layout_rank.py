"""Learned scoring must not bypass hard gates or silently override manual choices."""

import copy
import hashlib
import io
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import layout_rank as rank
from micromanager_pptx.asset_layout import base_page, deck
from micromanager_pptx.asset_routing import route
from micromanager_pptx.assets import Section


class LayoutRankTests(unittest.TestCase):
    def test_guard_and_uncertainty(self):
        clean = [0] * len(rank.FEATURES)
        miss = clean.copy()
        miss[10] = 1
        self.assertEqual(rank.choose([clean, miss], [1.0, 9.0], 0), (0, "protected"))
        self.assertEqual(rank.choose([clean, clean], [0.5, 0.52], 0), (0, "uncertain"))
        with self.assertRaises(ValueError):
            rank.choose([clean, clean], [0, float("nan")], 0)

    def test_two_good_grids_beat_bad_default(self):
        bad = [0] * len(rank.FEATURES)
        good = bad.copy()
        good[7] = 1
        spare = bad.copy()
        spare[7] = 0.8
        bad[13] = 1
        self.assertEqual(
            rank.choose([spare, bad, good], [7.1, 4.0, 7.05], 1), (2, "reranked")
        )

    def test_strict_loader(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "ranker.json"
            for weights in (
                [[0]],
                [0] * 15 + [float("nan")],
                [False] * 16,
                [0] * 15 + [45],
            ):
                f.write_text(
                    json.dumps(
                        {
                            "schema": rank.SCHEMA,
                            "features": rank.FEATURES,
                            "weights": weights,
                        }
                    )
                )
                with self.assertRaises(ValueError):
                    rank.read_model(str(f), hashlib.sha256(f.read_bytes()).hexdigest())

    @unittest.skipUnless(find_spec("PIL"), "requires Pillow")
    def test_model_scope_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "ranker.json"
            f.write_text(
                json.dumps(
                    {
                        "schema": rank.SCHEMA,
                        "features": rank.FEATURES,
                        "weights": [4] + [0] * 15,
                    }
                )
            )
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            a, b = base_page(), base_page()
            a["slots"][1].update(size=14, h=320)
            b["slots"][1].update(size=24, h=210)
            s = Section(title="A", body="The test")
            with patch.dict(
                os.environ,
                MICROMANAGER_LAYOUT_MODEL=str(f),
                MICROMANAGER_LAYOUT_MODEL_SHA256=digest,
            ):
                plan, _ = route(
                    "pptx", [a, b], [s, s.model_copy(update={"layout": 1})], {}
                )
                self.assertEqual([d["layout"] for d in plan["decisions"]], [2, 1])
                self.assertNotIn("ranker", plan["decisions"][1])
                self.assertNotIn("The test", str(plan))
                self.assertNotIn("ranker", str(route("docx", [a, b], [s], {})[0]))
                nofit, _ = route("pptx", [a, b], [Section(rows=[["X"]])], {})
                self.assertEqual(nofit["status"], "needs_input")
                f.write_text("{}")
                fallback = route("pptx", [a, b], [s], {})[0]["decisions"][0]
                self.assertEqual(
                    (fallback["layout"], fallback["ranker"]),
                    (1, "invalid_model_using_rules"),
                )

    @unittest.skipUnless(find_spec("PIL"), "requires Pillow")
    def test_omitted_background(self):
        page = base_page()
        page["inherited_background"] = True
        page["slots"][1]["fg"] = "FFFFFF"
        original = copy.deepcopy(page)
        s = Section(title="Quarter", body="Sales")
        result, selected = route(
            "pptx", [page], [s, s.model_copy(update={"layout": 1})], {}
        )
        self.assertIn("contrast", str(result["decisions"][0]))
        self.assertNotEqual(selected[0][0]["slots"][1]["fg"], "FFFFFF")
        self.assertEqual(selected[1][0]["slots"][1]["fg"], "FFFFFF")
        self.assertEqual(page, original)

    @unittest.skipUnless(find_spec("pptx"), "requires python-pptx")
    def test_named_page_number_keeps_neighboring_metric(self):
        from pptx import Presentation
        from pptx.util import Pt

        p = Presentation()
        slide = p.slides.add_slide(p.slide_layouts[6])
        for i, (name, v) in enumerate(
            [("Head", "Review"), ("Folio", "02"), ("Sales", "42"), ("Folio", "Revenue")]
        ):
            shape = slide.shapes.add_textbox(Pt(30), Pt(45 + 55 * i), Pt(120), Pt(40))
            shape.name = name
            shape.text = v
        f = io.BytesIO()
        p.save(f)
        self.assertEqual(
            [s["role"] for s in deck(f.getvalue(), 0)[0]["slots"]],
            ["title", "folio", "body", "body"],
        )
