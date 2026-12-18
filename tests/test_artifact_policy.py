"""Candidate selection, scoring and reference vetoes are independent."""

import hashlib
import io
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx.artifact_policy import (
    classify,
    describe,
    gate,
    reference_metrics,
    scores,
    veto,
    weights,
)
from micromanager_pptx.photo_preview import (
    DisplayTarget,
    PreviewPolicy,
    inference,
    preview_photo,
)


class GuardTests(unittest.TestCase):
    def test_reference_cannot_grant_permission(self):
        baseline = {"psnr_db": 35, "ssim": 0.84}
        permit = {"accepted": True, "reason": "predicted_gain"}
        for new in (
            baseline,
            {"psnr_db": 34, "ssim": 0.85},
            {"psnr_db": 36, "ssim": 0.83},
        ):
            self.assertFalse(veto(permit, baseline, new)["accepted"])
        gain = {"psnr_db": 36, "ssim": 0.85}
        self.assertTrue(veto(permit, baseline, gain)["accepted"])
        self.assertFalse(veto({"accepted": False}, baseline, gain)["accepted"])

    def test_fail_closed(self):
        weights.cache_clear()
        with (
            patch.object(Path, "read_bytes", return_value=b"stale"),
            self.assertRaisesRegex(ValueError, "Unverified artifact"),
        ):
            weights()
        weights.cache_clear()
        self.assertEqual(classify([])["defect"], "unknown")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            scores([], [float("nan")])
        for label in ("clean", "unknown"):
            self.assertFalse(gate([0], None, None, {"defect": label}, 0)["accepted"])


@unittest.skipUnless(
    all(find_spec(n) for n in ("numpy", "onnxruntime", "PIL", "pptx")),
    "Install assets and onnx extras",
)
class PixelTests(unittest.TestCase):
    def test_two_candidates(self):
        import numpy as np

        tiles = np.random.default_rng(48).integers(
            0, 256, (3, 132, 132), dtype=np.uint8
        )
        a, b = inference(tiles, 0), inference(tiles, 1)
        self.assertEqual(a.shape, (3, 128, 128))
        self.assertEqual(b.shape, a.shape)
        self.assertFalse(np.array_equal(a, b))
        self.assertLessEqual(np.abs(b).max(), 24)
        self.assertFalse(inference(np.full_like(tiles, 135), 1).any())

    def test_paired_measurement(self):
        import numpy as np

        x = np.zeros((30, 30, 3), np.uint8)
        y = np.full_like(x, 10)
        self.assertEqual(reference_metrics(x, x)["ssim"], 1)
        metrics = reference_metrics(x, y)
        self.assertAlmostEqual(metrics["ssim"], 2.55**2 / (100 + 2.55**2), places=6)
        self.assertAlmostEqual(metrics["psnr_db"], 28.130804, places=5)
        with self.assertRaises(ValueError):
            reference_metrics(x, y[:20])

    def test_small_or_ambiguous_and_no_change(self):
        import numpy as np
        from PIL import Image

        self.assertFalse(describe(Image.new("RGB", (31, 31))))
        base = np.zeros((40, 40, 3), np.uint8)
        features = describe(Image.fromarray(base))
        self.assertEqual(len(features), 27)
        self.assertFalse(
            gate(features, base, base, {"defect": "jpeg", "support": 1}, 1)["accepted"]
        )
        self.assertEqual(
            gate(features, base, base, {"defect": "blur", "support": 0.45}, 0)[
                "reason"
            ],
            "ambiguous_defect",
        )

    def test_negligible_change_independent_of_head_index(self):
        import numpy as np

        base = np.full((64, 64, 3), 100, np.uint8)
        with patch("micromanager_pptx.artifact_policy.scores", return_value=[0, 1]):
            for channel, defect in enumerate(["blur", "jpeg"]):
                label = {"defect": defect, "support": 0.95}
                changed = gate([0.1] * 27, base, base + 2, label, channel)
                same = gate([0.1] * 27, base, base, label, channel)
                self.assertTrue(changed["accepted"])
                self.assertEqual(same["reason"], "negligible_change")

    def test_reference_rejects_before_output(self):
        from PIL import Image
        from pptx import Presentation
        from pptx.util import Inches

        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict(os.environ, MICROMANAGER_CREATE="1", MICROMANAGER_DIR=name),
        ):
            base = Path(name)
            doc = Presentation()
            stream = io.BytesIO()
            Image.new("RGB", (288, 192), (45, 92, 168)).save(stream, "PNG")
            doc.slides.add_slide(doc.slide_layouts[6]).shapes.add_picture(
                stream, 0, 0, width=Inches(4)
            )
            doc.save(str(base / "Demo.pptx"))
            ref = base / "Clean.png"
            Image.new("RGB", (384, 256), (45, 92, 168)).save(ref)
            pin = hashlib.sha256((base / "Demo.pptx").read_bytes()).hexdigest()
            policy = PreviewPolicy(
                position=1,
                kind="photo",
                allow_enhance=True,
                reference={
                    "file": ref.name,
                    "sha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
                },
            )
            artifact = {"defect": "jpeg", "support": 0.95}
            advice = {
                "sha256": pin,
                "recommendations": [
                    {
                        "position": 1,
                        "action": "enhance",
                        "artifact": artifact,
                        "required_pixels": [384, 256],
                    }
                ],
            }

            def run():
                return preview_photo(
                    "Demo.pptx",
                    pin,
                    DisplayTarget(page_width_px=960),
                    [policy],
                    "Test",
                    1,
                )

            with (
                patch(
                    "micromanager_pptx.photo_preview.classify", return_value=artifact
                ),
                patch(
                    "micromanager_pptx.photo_preview.recommend_pictures",
                    return_value=advice,
                ),
                patch(
                    "micromanager_pptx.photo_preview.gate",
                    return_value={"accepted": True, "reason": "predicted_gain"},
                ),
            ):
                result = run()
                self.assertEqual(result["writes"], 0)
                self.assertEqual(result["results"][0]["reason"], "reference_no_gain")
                self.assertNotIn("preview", result["results"][0])
                self.assertFalse((base / "Test-1.png").exists())
                ref.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "Reference changed"):
                    run()
            self.assertEqual(
                pin, hashlib.sha256((base / "Demo.pptx").read_bytes()).hexdigest()
            )
