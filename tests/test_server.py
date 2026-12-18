import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import ValidationError

from micromanager_pptx import create_server
from micromanager_pptx.decks import A, P, R, compare_pptx, inspect_pptx
from micromanager_pptx.router import Observation, example, load_model, score, verify

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "micromanager_pptx/example.json").read_text())


def deck(path, word):
    with ZipFile(path, "w") as z:
        z.writestr(
            "ppt/presentation.xml",
            f'<presentation xmlns="{P[1:-1]}" xmlns:r="{R[1:-1]}"><sldIdLst><sldId id="256" r:id="rId1"/></sldIdLst></presentation>',
        )
        z.writestr(
            "ppt/_rels/presentation.xml.rels",
            f'<Relationships><Relationship Id="rId1" Type="{R[1:-1]}/slide" Target="slides/slide1.xml"/></Relationships>',
        )
        z.writestr(
            "ppt/slides/slide1.xml",
            f'<sld xmlns="{P[1:-1]}"><t xmlns="{A[1:-1]}">{word}</t></sld>',
        )


class Checks(unittest.TestCase):
    def test_input(self):
        for delta in [
            {"region": [1, 0, 0, 1]},
            {"moving": "false"},
            {"changed_pixels": -1},
            {"ncs1": dict(DATA["ncs1"], score=2)},
            {"other": 1},
        ]:
            with self.assertRaises(ValidationError):
                Observation.model_validate(DATA | delta)
        with self.assertRaises(ValueError):
            verify(b"{}")

    def test_rules(self):
        for field, expected in [
            ({"has_source": False}, "defer"),
            ({"moving": True}, "abstain"),
        ]:
            vote = score(Observation.model_validate(DATA | field))
            self.assertFalse(vote["tree_used"])
            self.assertEqual(vote["vote"], expected)

    def test_files(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, MICROMANAGER_DIR=d),
        ):
            deck(Path(d) / "a.pptx", "hello")
            deck(Path(d) / "b.pptx", "secret")
            result = compare_pptx("a.pptx", "b.pptx")
            self.assertEqual(result["changed"][0]["changed"], ["text_runs"])
            self.assertNotIn("secret", str(result))
            self.assertFalse(inspect_pptx("a.pptx")["tree_used"])
            for bad in ["../a.pptx", "..\\a.pptx", "/a.pptx", "c:a.pptx", "a.pptm"]:
                with self.assertRaises(ValueError):
                    inspect_pptx(bad)
            with ZipFile(Path(d) / "evil.pptx", "w") as z:
                z.writestr(
                    "ppt/presentation.xml", '<!DOCTYPE s [<!ENTITY x "abc">]><s>&x;</s>'
                )
            with self.assertRaises(ValueError):
                inspect_pptx("evil.pptx")

    def test_cache(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict(os.environ, {"MICROMANAGER_MODEL": "", "HF_HUB_OFFLINE": "1"}),
            patch("pathlib.Path.home", return_value=Path(d)),
            self.assertRaisesRegex(ValueError, "Offline"),
        ):
            load_model()

    def test_demo(self):
        result = example()
        self.assertEqual(result["vote"], "repair")
        self.assertAlmostEqual(result["leaf_support"], 0.99845679)
        self.assertEqual(result["next_step"], "review")
        self.assertFalse(result["edit_authorized"])


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_remote_tools(self):
        names = {t.name for t in await create_server(True).list_tools()}
        self.assertEqual(names, {"score_observation", "micromanager_demo"})

    async def test_stdio(self):
        with tempfile.TemporaryDirectory() as d:
            deck(Path(d) / "a.pptx", "example")
            env = {"MICROMANAGER_DIR": d}
            if os.getenv("MICROMANAGER_MODEL"):
                env["MICROMANAGER_MODEL"] = os.environ["MICROMANAGER_MODEL"]
            params = StdioServerParameters(
                command=sys.executable, args=[str(ROOT / "launch.py")], env=env
            )
            async with stdio_client(params) as pipes, ClientSession(*pipes) as client:
                await client.initialize()
                self.assertEqual(
                    {t.name for t in (await client.list_tools()).tools},
                    {
                        "micromanager_demo",
                        "score_observation",
                        "review_asset",
                        "audit_pictures",
                        "recommend_pictures",
                        "plan_asset",
                        "pptx_workspace",
                        "review_pptx",
                        "inspect_pptx",
                        "compare_pptx",
                        "runtime_info",
                        "review_policy",
                        "score_batch",
                        "inspect_office",
                    },
                )
                for name, args, field, want in [
                    ("micromanager_demo", {}, "next_step", "review"),
                    ("score_observation", {"observation": DATA}, "vote", "repair"),
                    ("inspect_pptx", {"draft": "a.pptx"}, "slides", 1),
                    (
                        "compare_pptx",
                        {"approved": "a.pptx", "draft": "a.pptx"},
                        "changed",
                        [],
                    ),
                ]:
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.isError, result.content)
                    self.assertEqual(result.structuredContent[field], want)
