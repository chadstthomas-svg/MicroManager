"""Checks for local device routing and protected photo previews."""

import io
import sys
import types
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import photo_preview as preview
from micromanager_pptx.region_policy import (
    ProtectedBox,
    adapt,
    choose_backend,
    protection,
    strengths,
)


class ConfigTests(unittest.TestCase):
    def test_normalized_boxes_and_logo(self):
        for left, right in ((0.6, 0.2), (0.1, 0.1), (-0.5, 0.6), (0.5, 1.1)):
            with self.assertRaises(ValueError):
                ProtectedBox(kind="face", left=left, right=right, top=0.0, bottom=1.0)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            preview.PreviewPolicy(position=1, protected_logo={"file": "mark.png"})

    def test_cold_warm_and_volume(self):
        profile = {
            "median": {
                "1": {"cpu": 3, "npu": 1},
                "6": {"cpu": 13, "npu": 2, "dual": 30},
            },
            "setup": {"cpu": 20, "npu": 2200, "dual": 5000},
        }
        self.assertEqual(choose_backend(profile, 6, 1, set())[0], "cpu")
        self.assertEqual(choose_backend(profile, 6, 1, {"cpu", "npu"})[0], "npu")
        self.assertEqual(choose_backend(profile, 6, 220, {"cpu"})[0], "npu")
        self.assertEqual(choose_backend(profile, 3, 1, {"cpu"})[1]["cpu"], 7)
        self.assertNotIn("dual", choose_backend(profile, 1, 1, set())[1])

    def test_automatic_fallback_is_reported(self):
        stub = types.ModuleType("micromanager_pptx._photo_lab")
        stub.auto_device = lambda *args: ("npu", {"basis": "calibrated"})

        def fail(*args):
            raise RuntimeError("device stopped")

        stub.accelerate = fail
        with (
            patch.dict(sys.modules, {stub.__name__: stub}),
            patch.object(preview, "inference", return_value=[]),
            patch.object(preview, "render", return_value=b"ok"),
        ):
            data, dev, route = preview.raw_preview("auto", 1, None, [1], 0)
            self.assertEqual((data, dev, route["failed_device"]), (b"ok", "cpu", "npu"))
            with self.assertRaises(RuntimeError):
                preview.raw_preview("npu", 1, None, [1], 0)
        with (
            patch.dict(sys.modules, {stub.__name__: None}),
            patch.object(preview, "inference", return_value=[]),
            patch.object(preview, "render", return_value=b"ok"),
        ):
            self.assertEqual(
                preview.raw_preview("auto", 1, None, [1], 0)[2]["basis"],
                "no_local_calibration",
            )

    def test_weights_pinned(self):
        strengths.cache_clear()
        with (
            patch.object(Path, "read_bytes", return_value=b"[]"),
            self.assertRaisesRegex(ValueError, "Unverified"),
        ):
            strengths()
        self.assertEqual(len(strengths()), 16)


@unittest.skipUnless(
    find_spec("numpy") and find_spec("PIL"), "Requires image dependencies"
)
class RegionTests(unittest.TestCase):
    def test_protected_pixels_and_blending(self):
        import numpy as np
        from PIL import Image

        base = np.ones((128, 256, 3), np.uint8) * 50
        boxes = [
            ProtectedBox(kind="text", left=0.25, top=0.25, right=0.75, bottom=0.75)
        ]
        with (
            patch.dict(sys.modules, {"cv2": None}),
            patch("importlib.util.find_spec", return_value=None),
        ):
            masks = protection(base, boxes)
        self.assertEqual(masks[2]["protected_pixels"], 128 * 64)
        for c in (0, 1):
            result, info = adapt(base, base + 14, Image.fromarray(base), c, masks)
            self.assertEqual(info["protected_changed"], 0)
            self.assertTrue(np.all(result[32:96, 64:192] == 50))
            if not c:
                self.assertTrue(50 < result[64, 63, 0] < 64)
                self.assertEqual(result[64, 0, 0], 64)

    @unittest.skipUnless(find_spec("cv2"), "Requires observer extra")
    def test_logo_repeat_and_fail_closed(self):
        import numpy as np
        from PIL import Image

        rgb = np.random.default_rng(286).integers(0, 255, (22, 32, 3), dtype=np.uint8)
        stream = io.BytesIO()
        Image.fromarray(rgb).save(stream, format="PNG")
        blank = np.zeros((128, 256, 3), np.uint8)
        with self.assertRaisesRegex(ValueError, "not located"):
            protection(blank, [], stream.getvalue())
        for offset in (10, 100):
            blank[14:36, offset : offset + 32] = rgb
        masks = protection(blank, [], stream.getvalue())
        self.assertGreaterEqual(masks[2]["boxes"]["logo"], 2)
        for offset in (10, 100):
            self.assertTrue(masks[0][14:36, offset : offset + 32].all())

    def test_paired_retry_does_not_bypass_checks(self):
        import numpy as np
        from PIL import Image

        base = np.ones((128, 128, 3), np.uint8) * 100
        photo = Image.fromarray(base)
        truth = base + 5
        mask = np.zeros(base.shape[:2], bool)
        mask[:32] = True
        protected = (mask, (~mask).astype("f"), {})
        args = ([], {"defect": "jpeg"}, base, truth.copy(), photo, protected)
        truth[mask] = base[mask]
        before = preview.reference_metrics(truth, base)
        with patch.object(preview, "gate", return_value={"accepted": True}):
            self.assertIsNone(preview.paired_retry(*args, None, before))
            self.assertIsNone(
                preview.paired_retry(*args, base, preview.reference_metrics(base, base))
            )
            x, info, decision = preview.paired_retry(*args, truth, before)
            self.assertTrue(np.array_equal(x[mask], base[mask]))
            self.assertEqual(info["protected_changed"], 0)
            self.assertTrue(decision["accepted"])
        with patch.object(preview, "gate", return_value={"accepted": False}):
            self.assertIsNone(preview.paired_retry(*args, truth, before))
