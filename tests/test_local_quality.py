"""Reference-free inference and exact protection boundaries."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import local_quality as quality
from micromanager_pptx import photo_preview as preview


class Model(unittest.TestCase):
    def test_digest(self):
        quality.weights.cache_clear()
        with (
            patch.object(Path, "read_bytes", return_value=b"untrusted"),
            self.assertRaisesRegex(ValueError, "digest"),
        ):
            quality.weights()
        self.assertEqual(len(quality.weights()["defect"]), 24)
        self.assertEqual(len(quality.weights()["gain"]), 24)


@unittest.skipUnless(
    all(find_spec(n) for n in ("numpy", "PIL", "onnxruntime")),
    "Requires assets and onnx",
)
class Local(unittest.TestCase):
    def test_two_heads_match_single(self):
        import numpy as np

        tiles = np.random.default_rng(234).integers(
            0, 256, (3, 132, 132), dtype=np.uint8
        )
        combined = preview.inference(tiles, None)
        for i in (0, 1):
            self.assertTrue(np.array_equal(combined[:, i], preview.inference(tiles, i)))

    def test_small_or_ambiguous(self):
        import numpy as np
        from PIL import Image

        base = np.full((16, 16, 3), 128, np.uint8)
        where = quality.locate(Image.fromarray(base), 16, 16)
        self.assertEqual(where[1][0][3], "unknown")
        with (
            patch.dict("sys.modules", {"cv2": None}),
            patch("importlib.util.find_spec", return_value=None),
        ):
            masked = preview.protection(base, [])
        rgb, _, decision = quality.local_restore(
            base, (base + 8, base - 8), where, masked
        )
        self.assertTrue(np.array_equal(rgb, base))
        self.assertFalse(decision["accepted"])
        with self.assertRaises(ValueError):
            quality.local_restore(base, (base[:8], base), where, masked)

    def test_regions_and_seams(self):
        import numpy as np

        base = np.full((128, 384, 3), 100, np.uint8)
        mask = np.zeros((128, 384), bool)
        mask[:24, 28:120] = True
        protected = (mask, (~mask).astype("f"), {})
        cells = [
            ((i * 128, 0, (i + 1) * 128, 128), [0.0] * 27, [0.0] * 42, label, 1.0)
            for i, label in enumerate(["blur", "clean", "jpeg"])
        ]
        with patch.object(
            quality,
            "scores",
            side_effect=lambda trees, row: (
                [1.0] if trees is not quality.weights()["gain"] else [0.0, 1.0]
            ),
        ):
            x, info, decision = quality.local_restore(
                base, (base + 8, base - 8), ((3, 1), cells), protected
            )
        self.assertTrue(decision["accepted"])
        self.assertEqual(info["applied"], [1, 3])
        self.assertTrue(np.array_equal(x[mask], base[mask]))
        self.assertTrue(np.array_equal(x[:, 128:256], base[:, 128:256]))
        self.assertEqual((x[60, 10, 0], x[60, 370, 0]), (108, 92))
        self.assertLess(int(x[60, 127, 0]) - 100, 3)

    def test_weak_vote_holds(self):
        import numpy as np

        base = np.full((128, 128, 3), 100, np.uint8)
        mask = np.zeros((128, 128), bool)
        cells = [((0, 0, 128, 128), [0.0] * 27, [0.0] * 42, "blur", 1.0)]
        with patch.object(quality, "scores", return_value=[0.7, 0.3]):
            x, _, v = quality.local_restore(
                base, (base + 5, base), ((1, 1), cells), (mask, ~mask, {})
            )
        self.assertFalse(v["accepted"])
        self.assertTrue(np.array_equal(base, x))


class UnpairedTests(unittest.TestCase):
    def check_labels(self, labels):
        cells = [{"defect": name, "apply": name != "clean"} for name in labels]
        return quality.require_support(
            {"accepted": True, "reason": "predicted_gain"}, {"cells": cells}
        )

    def test_unpaired_needs_independent_evidence(self):
        self.assertFalse(self.check_labels(["jpeg"] * 6)["accepted"])
        self.assertFalse(
            self.check_labels(["blur", "blur"] + ["clean"] * 4)["accepted"]
        )
        self.assertFalse(self.check_labels(["blur"])["accepted"])
        self.assertTrue(
            self.check_labels(["blur", "blur", "mixed"] + ["clean"] * 3)["accepted"]
        )
        self.assertEqual(
            quality.require_support({"accepted": False, "reason": "held"}, {}),
            {"accepted": False, "reason": "held"},
        )
