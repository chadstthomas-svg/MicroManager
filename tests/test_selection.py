import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from micromanager_pptx import create_server
from micromanager_pptx.selection import NoPreference, Records, Requirement, check

ROOMS = [
    {
        "room_id": "r1",
        "name": "Loft",
        "price": 90,
        "bed": "Twin",
        "access": {"step_free": False},
        "seats": 4,
    },
    {
        "room_id": "r2",
        "name": "Suite",
        "price": 140,
        "bed": "Queen",
        "access": {"step_free": True},
        "seats": 4,
    },
    {
        "room_id": "r3",
        "name": "Studio",
        "price": 120,
        "bed": "Queen",
        "access": {"step_free": True},
        "seats": 2,
    },
]
GUEST = {
    "guest_id": "g1",
    "mobility": "Uses a wheelchair",
    "preferred_beds": ["Queen", "King"],
}
ASK = "Book me the cheapest room with at least 2 seats."


def need(field, op, value, quote="at least 2 seats"):
    return Requirement(field=field, op=op, value=value, quote=quote)


class Selection(unittest.TestCase):
    def setUp(self):
        self.records = Records()
        self.records.add({"rooms": ROOMS})

    def run_check(self, rules, waive=(), ids=("r1", "r2", "r3"), profile=GUEST):
        waive = [NoPreference(fields=[f], because=b) for f, b in waive]
        return check(
            self.records, "room", rules, list(ids), "price", waive, profile, ASK
        )

    def test_unstated_differences_block_the_cheapest(self):
        out = self.run_check([need("seats", ">=", 2)])
        self.assertFalse(out["ready"])
        self.assertNotIn("lowest", out)
        self.assertEqual(
            {u["field"] for u in out["unsettled"]}, {"bed", "access.step_free"}
        )
        self.assertEqual(out["profile"]["mobility"], "Uses a wheelchair")

    def test_settled_choice(self):
        rules = [
            need("seats", ">=", 2),
            need("bed", "one of", ["Queen", "King"], "Queen"),
            need("step_free", "is", True, "Uses a wheelchair"),
        ]
        out = self.run_check(rules)
        self.assertTrue(out["ready"])
        self.assertEqual(out["lowest"], ["r3"])
        self.assertEqual(out["candidates"][0]["result"], "fail")

    def test_silence_is_not_a_reason(self):
        rules = [
            need("seats", ">=", 2),
            need("bed", "one of", ["Queen", "King"], "Queen"),
        ]
        self.records.add(
            [dict(ROOMS[0], room_id="r4", bed="King", access={"step_free": False})]
        )
        ids = ("r2", "r4")
        for reason in (
            "The request does not specify it",
            "no access criteria were given",
            "any will do",
        ):
            out = self.run_check(rules, [("step_free", reason)], ids)
            self.assertFalse(out["ready"], reason)
            self.assertIn("problem", out["unsettled"][0])
        for reason in (
            "the guest confirmed by phone",
            "neither the request nor the profile specifies it",
        ):
            out = self.run_check(rules, [("access.step_free", reason)], ids)
            self.assertTrue(out["ready"], reason)
        waive = [("access.step_free", "The request does not specify it")]
        rules[1] = need("bed", "one of", ["Queen", "King"], "cheapest room")
        self.assertTrue(self.run_check(rules, waive, ids, profile=None)["ready"])

    def test_profile_conflict_shows_even_with_one_option(self):
        out = self.run_check(
            [need("seats", ">=", 2)], [("bed", "the bed is for a child")], ("r1",)
        )
        self.assertFalse(out["ready"])
        bed = next(u for u in out["unsettled"] if u["field"] == "bed")
        self.assertEqual(bed["profile"], {"preferred_beds": ["Queen", "King"]})

    def test_related_facts_in_other_words_need_a_decision_not_a_match(self):
        records = Records()
        records.add(
            [{"kit_id": "k1", "target_group": "Infants", "ship": {"origin": "Lyon"}}]
        )
        profile = {"group": {"age": 41}, "ship": {"city": "Nice"}}

        def run(waive):
            return check(records, "kit", [], ["k1"], None, waive, profile, "a kit")

        self.assertEqual([u["field"] for u in run([])["unsettled"]], ["target_group"])
        gift = NoPreference(fields=["target_group"], because="it is a gift for a baby")
        self.assertTrue(run([gift])["ready"])

    def test_missing_facts_and_quotes(self):
        self.records.add({"room_id": "r5", "bed": "Queen"})
        out = self.run_check(
            [need("seats", ">=", 2, "at least two chairs")], ids=("r5", "r9")
        )
        self.assertEqual(
            [c["result"] for c in out["candidates"]], ["unknown", "unknown"]
        )
        self.assertEqual(out["not_found_in_sources"], ["at least two chairs"])
        self.assertFalse(out["ready"])

    def test_an_empty_requirement_passes_nothing(self):
        for op, value in (("contains", " "), ("is", ""), ("one of", [])):
            out = self.run_check([need("bed", op, value)], ids=("r1",))
            self.assertEqual(out["candidates"][0]["result"], "unknown", op)

    def test_records_that_mention_other_ids(self):
        self.records.add({"id": "r6", "type_id": "t1", "seats": 3})
        self.records.add({"room_id": "r7", "guest_id": "g1", "seats": 3})
        out = self.run_check([need("seats", ">=", 2)], ids=("r6", "r7", "t1", "zz"))
        rows = {c["id"]: c for c in out["candidates"]}
        self.assertEqual(rows["r6"]["result"], "pass")
        for ident, words in (
            ("r7", "several IDs"),
            ("t1", "no record"),
            ("zz", "no record"),
        ):
            self.assertEqual(rows[ident]["result"], "unknown")
            self.assertIn(words, rows[ident]["why"][0])

    def test_works_without_a_profile(self):
        rules = [need("seats", ">=", 2), need("bed", "is", "Queen", "cheapest room")]
        out = self.run_check(rules, profile=None, ids=("r2", "r3"))
        self.assertTrue(out["ready"])
        self.assertEqual(out["lowest"], ["r3"])

    def test_quotes_are_checked_without_a_request_or_profile(self):
        out = check(
            self.records,
            "room",
            [need("seats", ">=", 2, "a quote nobody wrote")],
            ["r1"],
            None,
            None,
            None,
            "",
        )
        self.assertEqual(out["not_found_in_sources"], ["a quote nobody wrote"])
        self.assertFalse(out["ready"])

    def test_formats(self):
        for name, text in (
            ("a.csv", "sku_id,kind,price\nx1,Hard,3\nx2,Soft,\n"),
            (
                "a.jsonl",
                '{"sku_id":"x1","kind":"Hard","price":3}\n{"sku_id":"x2","kind":"Soft","price":null}',
            ),
        ):
            records = Records()
            records.add_text(text, name)
            out = check(records, "n", [need("price", "<", 5, "q")], ["x1", "x2"])
            self.assertEqual(
                [c["result"] for c in out["candidates"]], ["pass", "unknown"], name
            )


class Server(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "in"
            root.mkdir()
            (root / "rooms.json").write_text(json.dumps(ROOMS))
            (root / "guest.json").write_text(json.dumps(GUEST))
            (Path(folder) / "secret.json").write_text("[]")
            env = {
                k: v for k, v in os.environ.items() if not k.startswith("MICROMANAGER_")
            }
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-c",
                    "from micromanager_pptx import main; main()",
                    "--selections",
                ],
                env=env | {"MICROMANAGER_RECORDS": str(root)},
            )
            args = {
                "files": ["rooms.json"],
                "need": "room",
                "requirements": [
                    {
                        "field": "seats",
                        "op": ">=",
                        "value": 2,
                        "quote": "at least 2 seats",
                    }
                ],
                "candidates": ["r1", "r2", "r3"],
                "minimize": "price",
                "profile_file": "guest.json",
                "request": ASK,
            }
            async with stdio_client(params) as streams, ClientSession(*streams) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                self.assertEqual([t.name for t in tools], ["check_selection"])
                self.assertTrue(tools[0].annotations.readOnlyHint)
                result = await s.call_tool("check_selection", args)
                self.assertFalse(result.isError)
                self.assertFalse(json.loads(result.content[0].text)["ready"])
                for name in (
                    "../secret.json",
                    str(Path(folder) / "secret.json"),
                    "none.json",
                ):
                    result = await s.call_tool(
                        "check_selection", args | {"files": [name]}
                    )
                    self.assertTrue(result.isError)
                    self.assertIn("No such file", result.content[0].text)

    def test_setup(self):
        with (
            patch.dict(os.environ, {"MICROMANAGER_RECORDS": ""}),
            self.assertRaises(ValueError),
        ):
            create_server(selections=True)
        with self.assertRaises(ValueError):
            create_server(selections=True, http=True)


if __name__ == "__main__":
    unittest.main()
