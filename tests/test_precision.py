"""Regression tests for blind deblocking, focus protection and timeout recovery."""

import os
import tempfile
import threading
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import precision
from micromanager_pptx import preview_jobs as jobs
from micromanager_pptx.lifecycle import digest
from micromanager_pptx.photo_preview import managed_preview


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(
            os.environ,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_DIR=str(self.root),
            LOCALAPPDATA=temp.name,
        )
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / "Input.docx"
        self.source.write_bytes(b"doc")
        self.args = {
            "prefix": "Trial",
            "source": self.source.name,
            "expected_sha256": digest(b"doc"),
            "policies": [],
        }
        self.output = self.root / "Trial-1.png"
        self.calls = 0

    def run_once(self, **params):
        self.calls += 1
        with self.output.open("xb") as f:
            f.write(b"PNG")
        return {
            "results": [
                {
                    "position": 1,
                    "preview": self.output.name,
                    "preview_sha256": digest(b"PNG"),
                }
            ],
            "writes": 1,
        }

    def submit(self, fn=None, ms=5000):
        return jobs.submit(fn or self.run_once, self.args, ms, "model")

    def test_retry_joins_pending_and_survives_restart(self):
        event = threading.Event()
        self.addCleanup(event.set)

        def delayed(**kw):
            event.wait(10)
            return self.run_once(**kw)

        pending = self.submit(delayed, 1)
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(self.submit(ms=0)["job"], pending["job"])
        event.set()
        result = self.submit()
        self.assertEqual(result["original_writes"], 1)
        self.assertEqual(result["writes"], 0)
        with patch.object(jobs, "_jobs", {}):
            replay = self.submit()
            self.assertEqual(replay["status"], "recovered")
            self.assertEqual(replay["job"], pending["job"])
            self.assertEqual(replay["writes"], 0)
            self.assertEqual(replay["results"], result["results"])
            self.output.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                self.submit()
        self.assertEqual(self.calls, 1)

    def test_no_reuse_for_modified_arguments_or_source(self):
        self.submit()
        with self.assertRaisesRegex(ValueError, "different"):
            jobs.submit(self.run_once, self.args | {"backend": "npu"}, 10, "model")
        self.source.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.submit()
        self.assertEqual(self.calls, 1)

    def test_failure_is_not_approval(self):
        def fail(**kw):
            raise ValueError("failed")

        with self.assertRaisesRegex(ValueError, "failed"):
            self.submit(fail)
        self.assertEqual(self.submit()["writes"], 1)
        with self.assertRaises(ValueError):
            self.submit(ms=21000)

    def test_mcp_uses_bounded_wait(self):
        with patch("micromanager_pptx.photo_preview.preview_photo") as fn:
            managed_preview()
            fn.assert_called_once_with(wait_ms=15000)


@unittest.skipUnless(find_spec("numpy") and find_spec("PIL"), "requires photo extras")
class Precision(unittest.TestCase):
    def test_grid_requires_more_than_a_block_edge(self):
        import numpy as np

        a = np.zeros((65, 65), "f")
        a[:, 24:] = 88
        self.assertIsNone(precision.quantization(a))
        self.assertEqual(precision.seams(a, 18, np.ones((8, 8), bool))[1:], (0, 0))

    def test_blind_verifier_requires_both_evidence_and_head(self):
        import numpy as np

        a = np.full((128, 128, 3), 100, "uint8")
        field = np.zeros((128, 128), "f")
        field[:, 7::8] = 2
        field[:, 8::8] = -2
        a[:, 8::8] = 112
        guard = np.zeros((128, 128), bool)
        guard[:24] = True
        for mult in [0, -1, 1]:
            head = (a + mult * field[:, :, None]).astype("uint8")
            rgb, q = precision.deblock(
                a, head, (guard, ~guard, {}), (field, 80, 80, 18.0)
            )
            self.assertTrue(np.array_equal(a[guard], rgb[guard]))
            self.assertEqual(q["accepted"], mult == 1)

    def test_background_veto_preserves_local_or_uniform_blur(self):
        import numpy as np

        sharp = np.random.default_rng(203).uniform(0, 255, (128, 128)).astype("f")
        mask = np.ones_like(sharp)
        self.assertTrue(precision.mixed_focus(sharp, mask))
        self.assertFalse(precision.mixed_focus(sharp * 0, mask))
        mask[:, :] = 0
        mask[50:80, 50:80] = 1
        self.assertFalse(precision.mixed_focus(sharp, mask))

    def test_spatial_hold_does_not_promote_a_candidate(self):
        import numpy as np

        a = np.zeros((32, 32, 3), "uint8")
        with patch.object(
            precision,
            "selective_restore",
            return_value=(a, {}, {"accepted": True, "reason": "isolated_blur"}),
        ):
            _, _, d = precision.precision_restore(a, (), None, None, (None, None, True))
            self.assertFalse(d["accepted"])
            self.assertEqual(d["reason"], "possible_intentional_focus")
