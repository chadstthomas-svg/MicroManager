import json
import os
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from micromanager_pptx.backends import capabilities, policy_review, select
from micromanager_pptx.documents import inspect_office
from micromanager_pptx.hub import PINS, REVISIONS, artifact, catalog
from micromanager_pptx.router import Observation
from micromanager_pptx.suite import score_batch


class Local(unittest.TestCase):
    def test_published_revisions(self):
        self.assertEqual(set(REVISIONS), {"XLSX", "DOCX", "Outlook", "Office", "PPTX"})
        self.assertEqual(set(catalog()), set(REVISIONS))
        for pack, revision in REVISIONS.items():
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            if pack != "PPTX":
                self.assertIn("example.json", PINS[pack])

    def test_download_verify_and_offline_reuse(self):
        data = b"example"
        with (
            TemporaryDirectory() as tmp,
            patch("pathlib.Path.home", return_value=Path(tmp)),
            patch.dict(os.environ, MICROMANAGER_HOME="", HF_HUB_OFFLINE="0"),
            patch.dict(PINS["DOCX"], {"example.json": sha256(data).hexdigest()}),
            patch(
                "micromanager_pptx.hub.urlopen",
                side_effect=[BytesIO(b"bad"), BytesIO(data)],
            ) as request,
        ):
            with self.assertRaisesRegex(ValueError, "checksum"):
                artifact("DOCX", "example.json")
            self.assertEqual(artifact("DOCX", "example.json"), data)
            self.assertIn(
                "/resolve/" + REVISIONS["DOCX"] + "/", request.call_args.args[0]
            )
            os.environ["HF_HUB_OFFLINE"] = "1"
            self.assertEqual(artifact("DOCX", "example.json"), data)
            self.assertEqual(request.call_count, 2)

    def test_offline(self):
        with (
            TemporaryDirectory() as path,
            patch.dict(os.environ, MICROMANAGER_HOME=path, HF_HUB_OFFLINE="1"),
        ):
            with self.assertRaises(ValueError):
                artifact("DOCX", "Router.json")
            Path(path, "Router.json").write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "digest"):
                artifact("DOCX", "Router.json")
            with self.assertRaises(ValueError):
                artifact("PPTX", "../test")
        self.assertNotIn("AzureExecutionProvider", capabilities()["providers"])

    def test_files(self):
        with (
            TemporaryDirectory() as path,
            patch.dict(os.environ, MICROMANAGER_DIR=path),
        ):
            with ZipFile(Path(path, "input.docx"), "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<document xmlns="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><body><p>secret</p><tbl/><ins/></body></document>',
                )
            info = inspect_office("input.docx")
            self.assertEqual(info["tables"], 1)
            self.assertEqual(info["tracked_insertions"], 1)
            with ZipFile(Path(path, "input.xlsx"), "w") as z:
                schema = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                z.writestr(
                    "xl/workbook.xml",
                    f'<workbook xmlns="{schema}"><sheets><sheet state="hidden"/></sheets></workbook>',
                )
                z.writestr(
                    "xl/worksheets/sheet1.xml",
                    f'<worksheet xmlns="{schema}"><c><f>1+1</f></c></worksheet>',
                )
            self.assertEqual(inspect_office("input.xlsx")["missing_formula_values"], 1)
            Path(path, "note.eml").write_text("Subject: secret\n\nsecret")
            self.assertNotIn("secret", str(inspect_office("note.eml")))
            for bad in [
                "../input.docx",
                "x.xlsm",
                "x.msg",
                "/input.xlsx",
                "D:note.eml",
            ]:
                with self.assertRaises(ValueError):
                    inspect_office(bad)

    def test_no_inputs_no_fetch(self):
        with self.assertRaises(ValueError):
            score_batch([])
        obj = json.loads(Path("micromanager_pptx/example.json").read_text())
        with patch("micromanager_pptx.router.load_model", side_effect=AssertionError):
            responses = score_batch(
                [
                    Observation(**(obj | {"moving": True})),
                    Observation(**(obj | {"has_source": False})),
                ],
                "onnx",
            )
        self.assertEqual(responses["runtime"], "guards")

    @unittest.skipUnless(
        os.getenv("MICROMANAGER_TEST_PACKS"), "Local policy packs required"
    )
    def test_packs(self):
        home = Path(os.environ["MICROMANAGER_TEST_PACKS"])
        for pack in ["DOCX", "XLSX", "Outlook", "Office"]:
            with (
                self.subTest(pack=pack),
                patch.dict(os.environ, MICROMANAGER_HOME=str(home), HF_HUB_OFFLINE="1"),
            ):
                payload = json.loads(
                    (home / ("MicroManager-" + pack) / "example.json").read_text()
                )
                answer = policy_review(**payload, runtime="json")
                self.assertEqual(
                    [o["action"] for o in answer["orders"].values()],
                    ["propose", "propose", "keep"],
                )
                payload["orders"][0]["statuses"].clear()
                self.assertEqual(
                    policy_review(**payload, runtime="json")["orders"]["P00"]["action"],
                    "inspect",
                )
        select.cache_clear()
