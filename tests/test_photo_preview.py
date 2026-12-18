"""Photo previews must be opt-in, non-destructive and reproducible."""

import hashlib
import io
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.photo_preview import (
    DisplayTarget,
    PicturePolicy,
    cpu,
    inference,
    prepare,
    preview_photo,
    render,
)
from micromanager_pptx.visual_features import safe_action, vector


class Safety(unittest.IsolatedAsyncioTestCase):
    async def test_local_opt_in(self):
        for enabled in ("0", "1"):
            with patch.dict(os.environ, MICROMANAGER_CREATE=enabled):
                tools = {t.name: t for t in await create_server().list_tools()}
                self.assertEqual("preview_photo" in tools, enabled == "1")
                if enabled == "1":
                    self.assertFalse(tools["preview_photo"].annotations.readOnlyHint)
                    self.assertFalse(tools["preview_photo"].annotations.openWorldHint)
                self.assertNotIn(
                    "preview_photo",
                    {t.name for t in await create_server(True).list_tools()},
                )

    def test_prefer_resize(self):
        def decision(ratio, budget=0.20, unsafe=False, dup=False, approved=True, gap=6):
            x = vector(
                [600, 400], [0.2] * 8, ratio, 0, budget, approved, True, unsafe, dup
            )
            return safe_action([0, 0, 0, gap, 0], x)

        result = decision(0.8)
        self.assertEqual(
            (result["action"], result["basis"]), ("resize", "resize_first")
        )
        self.assertEqual(decision(0.82)["action"], "resize")
        self.assertEqual(decision(0.79)["action"], "enhance")
        self.assertEqual(decision(0.9, budget=0)["action"], "enhance")
        for params in (
            {"dup": True},
            {"unsafe": True},
            {"approved": False},
            {"gap": 0.2},
        ):
            self.assertEqual(decision(0.9, **params)["action"], "flag")
        self.assertEqual(decision(0.64)["action"], "flag")

    def test_consent_and_names(self):
        for prefix, allow in (("../out", True), ("output", False)):
            with self.assertRaises(ValueError):
                preview_photo(
                    "a.docx",
                    "0" * 64,
                    DisplayTarget(page_width_px=1000),
                    [PicturePolicy(position=1, kind="photo", allow_enhance=allow)],
                    prefix,
                    1,
                )


@unittest.skipUnless(
    all(find_spec(n) for n in ("PIL", "onnxruntime", "numpy", "pptx")),
    "Install assets and onnx extras",
)
class Pixels(unittest.TestCase):
    def test_alignment_and_boundaries(self):
        import numpy as np
        from PIL import Image

        a = np.random.default_rng(12).integers(0, 256, (130, 205, 3), dtype=np.uint8)
        buf = io.BytesIO()
        Image.fromarray(a).save(buf, format="PNG")
        base, tiles = prepare(buf.getvalue(), (205, 130))
        self.assertEqual(tiles.shape, (4, 132, 132))
        results = inference(tiles)
        decoded = np.asarray(Image.open(io.BytesIO(render(base, results))))
        self.assertEqual(decoded.shape, a.shape)
        self.assertLessEqual(np.abs(decoded.astype("i") - a).max(), 24)
        self.assertTrue(
            np.array_equal(
                np.asarray(
                    Image.open(io.BytesIO(render(base, np.zeros_like(results))))
                ),
                a,
            )
        )
        # Shift tile boundaries and ensure no visible seams at an internal edge.
        shift = np.pad(a, ((9, 9), (9, 9), (0, 0)), mode="reflect")
        buf = io.BytesIO()
        Image.fromarray(shift).save(buf, format="PNG")
        base, tiles = prepare(buf.getvalue(), (223, 148))
        shifted = np.asarray(Image.open(io.BytesIO(render(base, inference(tiles)))))
        self.assertLessEqual(np.abs(shifted[9:-9, 9:-9].astype("i") - decoded).max(), 1)
        self.assertFalse(inference(np.full((1, 132, 132), 193, np.uint8)).any())
        with self.assertRaisesRegex(ValueError, "Transparent"):
            buf = io.BytesIO()
            Image.new("RGBA", (30, 30), (1, 0, 0, 0)).save(buf, format="PNG")
            prepare(buf.getvalue(), (50, 50))

    def test_pin(self):
        cpu.cache_clear()
        with (
            patch.object(Path, "read_bytes", return_value=b"invalid"),
            self.assertRaisesRegex(ValueError, "digest"),
        ):
            cpu()
        cpu.cache_clear()

    def test_original_and_new_file(self):
        from PIL import Image
        from pptx import Presentation
        from pptx.util import Inches

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, MICROMANAGER_DIR=tmp, MICROMANAGER_CREATE="1"),
        ):
            folder = Path(tmp)
            stream = io.BytesIO()
            Image.new("RGB", (288, 192), (30, 110, 45)).save(stream, format="PNG")
            deck = Presentation()
            deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_picture(
                stream, 0, 0, width=Inches(4)
            )
            path = folder / "Photo.pptx"
            deck.save(str(path))
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            args = {
                "source": path.name,
                "expected_sha256": sha,
                "display": DisplayTarget(page_width_px=960),
                "policies": [
                    PicturePolicy(position=1, kind="photo", allow_enhance=True)
                ],
                "prefix": "Detail",
                "expected_count": 1,
            }
            with self.assertRaisesRegex(ValueError, "Choose one device"):
                preview_photo(**args, compare=True, backend="npu")
            with self.assertRaisesRegex(ValueError, "changed"):
                preview_photo(**(args | {"expected_sha256": "0" * 64}))
            with patch(
                "micromanager_pptx.visual_actions.assess",
                return_value=([{"action": "enhance", "basis": "model"}], {}),
            ):
                self.assertEqual(
                    preview_photo(**(args | {"expected_count": 2}))["writes"], 0
                )
                self.assertEqual(
                    preview_photo(
                        **(args | {"display": DisplayTarget(page_width_px=820)})
                    )["writes"],
                    0,
                )
                result = preview_photo(**args)
                self.assertEqual(result["writes"], 0)
                self.assertFalse((folder / "Detail-1.png").exists())
                # Isolate output protection from the learned classifier on this constant fixture.
                artifact = {"defect": "jpeg", "support": 0.97}
                advice = {
                    "sha256": sha,
                    "recommendations": [
                        {
                            "action": "enhance",
                            "artifact": artifact,
                            "position": 1,
                            "required_pixels": [384, 256],
                        }
                    ],
                }
                with (
                    patch(
                        "micromanager_pptx.photo_preview.classify",
                        return_value=artifact,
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
                    result = preview_photo(**args)
                self.assertEqual(result["writes"], 1)
                with Image.open(folder / "Detail-1.png") as im:
                    self.assertEqual(im.size, (384, 256))
                with self.assertRaises(ValueError):
                    preview_photo(**args)
            self.assertEqual(sha, hashlib.sha256(path.read_bytes()).hexdigest())
