"""Read-only picture recommendations and non-overridable acceptance gates."""

import hashlib
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.assets import Section, create_asset
from micromanager_pptx.picture_sources import DisplayTarget
from micromanager_pptx.visual_actions import (
    PicturePolicy,
    recommend_pictures,
    score,
    weights,
)
from micromanager_pptx.visual_features import safe_action, vector


class ToolScope(unittest.IsolatedAsyncioTestCase):
    async def test_advisory_only(self):
        with patch.dict(os.environ, MICROMANAGER_CREATE="0"):
            tools = {t.name: t for t in await create_server().list_tools()}
            self.assertTrue(tools["recommend_pictures"].annotations.readOnlyHint)
            self.assertFalse(tools["recommend_pictures"].annotations.openWorldHint)
            self.assertNotIn(
                "recommend_pictures",
                [t.name for t in await create_server(True).list_tools()],
            )

    def test_guardrails(self):
        def forced(
            action,
            ratio=0.75,
            alt=0,
            shrink=0.2,
            photo=False,
            enhance=False,
            unsafe=False,
            dup=False,
        ):
            x = vector(
                [900, 600], [0.2] * 8, ratio, alt, shrink, enhance, photo, unsafe, dup
            )
            logits = [0] * 5
            logits[action] = 6
            return safe_action(logits, x)["action"]

        self.assertEqual(forced(0), "flag")
        self.assertEqual(forced(0, ratio=1), "keep")
        self.assertEqual(forced(1), "flag")
        self.assertEqual(forced(1, alt=1.1), "replace")
        self.assertEqual(forced(2), "flag")
        self.assertEqual(forced(2, ratio=0.9), "resize")
        self.assertEqual(forced(3, enhance=True), "flag")
        self.assertEqual(forced(3, enhance=True, photo=True), "enhance")
        self.assertEqual(forced(3, enhance=True, photo=True, ratio=0.4), "flag")
        for action in range(4):
            self.assertEqual(forced(action, ratio=1, alt=1, unsafe=True), "flag")
            self.assertEqual(forced(action, ratio=1, alt=1, dup=True), "flag")
        with self.assertRaises(ValueError):
            PicturePolicy(position=1, kind="graphic", allow_enhance=True)
        with self.assertRaises(ValueError):
            PicturePolicy(position=1, alternative={"file": "other.png"})
        self.assertEqual(
            safe_action([1, 0.99, 0, 0, 0], [1] * 5 + [0] * 11)["action"], "flag"
        )
        with self.assertRaises(ValueError):
            safe_action([float("nan")] * 5, [0.5] * 16)

    def test_frozen_model(self):
        self.assertEqual(len(weights()), 3)
        self.assertEqual(len(score([0.5] * 16)), 5)
        with self.assertRaises(ValueError):
            score([0.5] * 15)
        weights.cache_clear()
        with (
            patch.object(Path, "read_bytes", return_value=b"stale"),
            self.assertRaisesRegex(ValueError, "Unverified"),
        ):
            weights()
        weights.cache_clear()


@unittest.skipUnless(
    all(find_spec(m) for m in ("PIL", "docx", "reportlab", "pypdf", "pptx")),
    "Install assets",
)
class Review(unittest.TestCase):
    def test_originals_unchanged(self):
        from PIL import Image, ImageDraw

        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(
                os.environ,
                MICROMANAGER_DIR=d,
                MICROMANAGER_CREATE="1",
                MICROMANAGER_RENDER="0",
            ),
        ):
            img = Image.new("RGB", (900, 600), "white")
            g = ImageDraw.Draw(img)
            for i in range(10, 900, 30):
                g.line((i, 2, i, 600), fill="navy", width=5)
            img.save(Path(d) / "grid.png")
            small = DisplayTarget(page_width_px=720)
            big = DisplayTarget(page_width_px=1440, zoom=3)
            for kind in ("docx", "pdf", "pptx"):
                name = "test." + kind
                create_asset(name, [Section(title="A grid", images=["grid.png"])])
                before = (Path(d) / name).read_bytes()
                result = recommend_pictures(name, [small, big], expected_count=1)
                self.assertEqual(result["writes"], 0)
                self.assertEqual(len(result["recommendations"]), 2)
                self.assertEqual(result["recommendations"][1]["action"], "flag")
                self.assertEqual(result["sha256"], hashlib.sha256(before).hexdigest())
                self.assertNotIn("appearance", str(result))
                self.assertEqual(
                    recommend_pictures(name, [small], expected_count=2)["action"],
                    "flag",
                )
                policy = PicturePolicy(
                    position=1, alternative={"file": "grid.png", "sha256": "0" * 64}
                )
                self.assertEqual(
                    recommend_pictures(name, [small], [policy])["action"], "flag"
                )
                self.assertEqual((Path(d) / name).read_bytes(), before)
            self.assertEqual(len(list(Path(d).iterdir())), 4)
