"""Safety constraints for the opt-in second pass."""

import inspect
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from micromanager_pptx import photo_preview, selective


@unittest.skipUnless(find_spec("numpy") and find_spec("PIL"), "needs photo extras")
class SelectiveTests(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.base = np.full((96, 128, 3), 114, np.uint8)
        self.heads = (self.base + 10, self.base - 10)
        y, x = np.mgrid[:96, :128]
        self.spot = ((x - 48) ** 2 + (y - 42) ** 2 < 21**2).astype("f")
        self.blank = np.zeros_like(self.spot)
        self.guard = x < 38
        self.protect = (self.guard, (~self.guard).astype("f"), {})

    def test_default_and_tiny(self):
        from PIL import Image

        self.assertEqual(
            inspect.signature(photo_preview.preview_photo).parameters["method"].default,
            "regional",
        )
        self.assertIsNone(selective.evidence(Image.new("RGB", (42, 110)), 60, 128))
        self.assertFalse(
            selective.recover(self.base, self.heads, self.protect, None)[1]["accepted"]
        )

    def test_both_heads_respect_boundary(self):
        import numpy as np

        for i, reason in enumerate(("isolated_blur", "jpeg_grid")):
            pair = (self.spot, self.blank)[:: 1 - 2 * i]
            rgb, q = selective.recover(self.base, self.heads, self.protect, pair)
            self.assertTrue(q["accepted"])
            self.assertEqual(q["reason"], reason)
            self.assertTrue(
                np.array_equal(
                    np.any(rgb != self.base, axis=2), (self.spot > 0) & ~self.guard
                )
            )
            self.assertEqual(int(rgb[42, 48, 0]), (121, 110)[i])

    def test_weak_ambiguous_and_no_response(self):
        for maps in [
            (self.spot * 0.1, self.blank),
            (self.spot * 0.25, self.spot),
            (self.blank, self.spot * 0.25),
        ]:
            self.assertFalse(
                selective.recover(self.base, self.heads, self.protect, maps)[1][
                    "accepted"
                ]
            )
        for maps in [(self.spot, self.blank), (self.blank, self.spot)]:
            self.assertFalse(
                selective.recover(self.base, (self.base,) * 2, self.protect, maps)[1][
                    "accepted"
                ]
            )

    def test_hold_deblocking_until_verified(self):
        raw = {"accepted": True, "reason": "jpeg_grid"}
        release = photo_preview.selective_release
        self.assertEqual(
            release(raw, paired=False),
            {"accepted": False, "reason": "jpeg_requires_reference"},
        )
        self.assertTrue(release(raw, paired=True)["accepted"])
        veto = photo_preview.veto(
            raw, {"psnr_db": 25, "ssim": 0.693}, {"psnr_db": 25.01, "ssim": 0.692}
        )
        self.assertFalse(release(veto, paired=True)["accepted"])
        self.assertTrue(
            release(dict(raw, reason="isolated_blur"), paired=False)["accepted"]
        )

    def test_flat_negative_control(self):
        from PIL import Image

        a, b = selective.evidence(Image.fromarray(self.base), 128, 96)
        self.assertFalse(a.any() or b.any())

    def test_first_pass_wins(self):
        info = {"cells": [{"apply": True, "defect": "blur"}] * 3}
        with (
            patch.object(
                selective,
                "local_restore",
                return_value=(self.base, info, {"accepted": True}),
            ),
            patch.object(selective, "recover") as fallback,
        ):
            rgb, _, q = selective.selective_restore(
                self.base, self.heads, None, self.protect, (1 - self.blank, self.blank)
            )
            fallback.assert_not_called()
            self.assertIs(rgb, self.base)
            self.assertTrue(q["accepted"])

    def test_mixed_grid_needs_independent_confirmation(self):
        for defect in ("blur", "mixed"):
            info = {"cells": [{"apply": True, "defect": defect}] * 4}
            with patch.object(
                selective,
                "local_restore",
                return_value=(self.base, info, {"accepted": True}),
            ):
                _, regions, q = selective.selective_restore(
                    self.base, self.heads, None, self.protect, (self.blank, self.blank)
                )
            self.assertFalse(q["accepted"])
            self.assertEqual(q["reason"], "unconfirmed_widespread_blur")
            self.assertFalse(regions["second_pass"]["accepted"])

    def test_texture_survives(self):
        import numpy as np
        from PIL import Image

        y, x = np.mgrid[:128, :128]
        rng = np.random.default_rng(8)
        picture = Image.fromarray(
            np.clip(
                128
                + 50 * np.sin(x * 0.2)
                + 36 * np.cos(y * 0.2)
                + rng.normal(0, 3, x.shape),
                0,
                255,
            ).astype("uint8")
        )
        with patch.object(selective, "scores", return_value=[0, 0, 1, 0]):
            a, b = selective.evidence(picture, 128, 128)
        self.assertLess(float(a.mean()), 0.025)
        self.assertLess(float(b.mean()), 0.045)

    def test_second_pass_reports_changed_regions(self):
        cells = [
            ((i * 64, 0, i * 64 + 64, 96), [], [], "unknown", 0.0) for i in range(2)
        ]
        _rgb, info, q = selective.selective_restore(
            self.base,
            self.heads,
            ((2, 1), cells),
            self.protect,
            (self.spot, self.blank),
        )
        self.assertTrue(q["accepted"])
        self.assertEqual(info["first_pass_applied"], [])
        self.assertEqual(info["applied"], [1, 2])
        self.assertEqual(info["protected_changed"], 0)
        self.assertFalse(
            photo_preview.veto(
                q, {"psnr_db": 28, "ssim": 0.91}, {"psnr_db": 29, "ssim": 0.9}
            )["accepted"]
        )
