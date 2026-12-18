"""Regression tests for host-only enterprise batches and disclosure limits."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.client_dispatch import codex_files
from micromanager_pptx.lifecycle import Stop, digest
from micromanager_pptx.portfolio_delivery import process, verify_files
from micromanager_pptx.portfolio_intake import Portfolio, bind, packets, resolve


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = {
            "boundary": "Retail review",
            "items": [],
            "facts": [
                {"scope": "East", "metric": "Late orders", "value": 463},
                {"scope": "East", "metric": "New accounts", "value": 217},
            ],
            "metrics": ["Late orders", "New accounts"],
            "share_requests": True,
            "aliases": {"overdue sales": "Late orders"},
        }

    def add(self, *requests, share=True):
        n = len(self.data["items"])
        f = self.root / f"Private{n}.docx"
        f.write_bytes(b"private")
        item = {
            "source": f.name,
            "sha256": digest(f.read_bytes()),
            "scope": "East",
            "requests": list(requests),
            "share": share,
            "output": f"Final{n}.docx",
        }
        self.data["items"].append(item)
        return item

    def plan(self, **options):
        return Portfolio.model_validate({**self.data, **options})

    def test_alias_read_only(self):
        self.add(
            "Please double-check overdue sales.",
            "Fix overdue sales.",
            "Leave new accounts untouched.",
        )
        a, b, c = next(resolve(self.plan(), "{}"))
        self.assertEqual(
            (a.action, a.metric, a.via), ("CHECK", "late orders", "glossary")
        )
        self.assertEqual((b.action, c.action), ("REVIEW", "HOLD"))

    def test_grouping_and_per_file_consent(self):
        self.add("Update late orders.", "Does the sign-up total match?")
        self.add("Check the delayed shipments against the register.")
        self.add("Confirm whether private medical referrals are accurate.", share=False)
        p = self.plan()
        (one,) = packets(p)
        self.assertEqual(one.positions, ((0, 1), (1, 0)))
        for hidden in (
            "463",
            "217",
            "private medical",
            "Private0",
            "East",
            "Update late",
            "Retail review",
            "overdue sales",
        ):
            self.assertNotIn(hidden, one.prompt)
        self.assertFalse(packets(self.plan(share_requests=False)))
        code = bind(p, {one.id: '{"2":1,"1":2}'})
        actions = list(resolve(p, code))
        self.assertEqual([a.action for a in actions[0]], ["UPDATE", "CHECK"])
        self.assertEqual(actions[1][0].metric, "late orders")
        self.assertEqual(actions[2][0].action, "REVIEW")
        with self.assertRaises(ValueError):
            list(resolve(self.plan(boundary="Other reviewer"), code))

    def test_split_and_isolate(self):
        for _ in range(3):
            self.add("Compare the total number of customers who just joined.")
        p = self.plan(packet_limit=2)
        first, last = packets(p)
        code = bind(p, {first.id: "1=1\n1=2", last.id: '{"1":2}'})
        self.assertEqual(
            [x[0].action for x in resolve(p, code)], ["REVIEW", "REVIEW", "CHECK"]
        )

    def test_exact_markdown_envelope(self):
        self.add("Check whether the late shipments agree with the register.")
        p = self.plan()
        (packet,) = packets(p)
        block = '```json\n{"1":1}\n```'
        self.assertNotEqual(bind(p, {packet.id: block}), "{}")
        for v in (
            block + " Done",
            block + block,
            "Explanation\n" + block,
            block.replace("1}", '1,"1":2}'),
        ):
            self.assertEqual(bind(p, {packet.id: v}), "{}")

    def test_invalid_selections(self):
        self.add("Do these numbers agree?", "Does the transaction tally match?")
        p = self.plan()
        key = packets(p)[0].id
        for bad in (
            '{"1":1,"1":1,"2":2}',
            '{"1":1,"2":true}',
            '{"1":1,"2":3}',
            '{"1":1}',
            "1=CHECK/2\n2=1",
            "ID=2\nID=1",
            "1=2\n2=1\ndone",
            '{"1":-1,"2":2}',
            "1=UPDATE/1\n2=1",
        ):
            self.assertEqual(bind(p, {key: bad}), "{}")
        self.assertEqual(
            [i.action for i in next(resolve(p, bind(p, {key: "1=0\n2=1"})))],
            ["REVIEW", "CHECK"],
        )

    def test_conflicting_or_unrecognized_writes(self):
        self.add("Update late orders.", "Keep late orders unchanged.")
        self.add("Update late orders if the manager signs.")
        self.add("Correct late orders and send the report.")
        self.add("Please fix new accounts and late orders.")
        p = self.plan()
        self.assertFalse(packets(p))
        records = verify_files(process(self.root, p), p, self.root)["records"]
        self.assertTrue(
            all(s["status"] == "review" for doc in records for s in doc["steps"])
        )
        self.assertFalse(list(self.root.glob("Final*")))

    def test_departure_verbs_only_allow_comparisons(self):
        self.add(
            "Do trucks that set out early match the figures?",
            "Does the count of loads cleared to leave our facility agree?",
        )
        p = self.plan()
        (packet,) = packets(p)
        self.assertEqual(
            [a.action for a in next(resolve(p, bind(p, {packet.id: '{"1":1,"2":2}'})))],
            ["CHECK", "CHECK"],
        )

    def test_self_contradiction_and_target_substitution(self):
        self.add("Would you compare late orders against the incoming data?")
        p = self.plan()
        (packet,) = packets(p)
        self.assertEqual(
            next(resolve(p, bind(p, {packet.id: '{"1":2}'})))[0].action, "REVIEW"
        )

    def test_reject_alias_collision_and_stale_preflight(self):
        self.add("Correct late orders.")
        second = self.add("Check new accounts.")
        with self.assertRaises(ValueError):
            self.plan(aliases={"late orders": "New accounts"})
        (self.root / second["source"]).write_bytes(b"mutated")
        with self.assertRaises(Stop):
            process(self.root, self.plan())
        self.assertFalse((self.root / "Final0.docx").exists())

    def test_server_replay_and_integrity(self):
        self.add("Leave late orders alone.")
        plan = self.plan()
        with patch.dict(
            os.environ,
            MICROMANAGER_PORTFOLIO=plan.model_dump_json(),
            MICROMANAGER_CREATE="1",
            MICROMANAGER_DIR=str(self.root),
        ):
            os.environ.pop("MICROMANAGER_FILE_PLAN", None)
            tool = create_server(host_files=True)._tool_manager.get_tool(
                "process_files"
            )

            def rpc(method, params):
                self.assertEqual(method, "mcpServer/tool/call")
                return {
                    "content": [
                        {"type": "text", "text": tool.fn(**params["arguments"])}
                    ]
                }

            self.assertEqual(
                codex_files(rpc, "t", plan, self.root),
                codex_files(rpc, "t", plan, self.root),
            )
            (self.root / plan.receipt).write_bytes(b"{}")
            with self.assertRaises(Stop):
                codex_files(rpc, "t", plan, self.root)
            os.environ["MICROMANAGER_FILE_PLAN"] = "{}"
            with self.assertRaises(Stop):
                create_server(host_files=True)

    @unittest.skipUnless(importlib.util.find_spec("docx"), "Install assets")
    def test_atomic_and_no_evidence(self):
        from docx import Document as Word

        for i in range(3):
            item = self.add("Correct late orders.", "Update new accounts.")
            path = self.root / item["source"]
            doc = Word()
            doc.add_paragraph("Late orders: 411")
            doc.add_paragraph("New accounts: 200")
            doc.save(path)
            item["sha256"] = digest(path.read_bytes())
            if i:
                item["scope"] = "West"
                self.data["facts"].append(
                    {"scope": "West", "metric": "Late orders", "value": 441}
                )
                if i == 2:
                    self.data["facts"].extend(
                        {
                            "scope": "West",
                            "metric": "New accounts",
                            "value": v,
                            "only_source": path.name,
                            "only_sha256": item["sha256"],
                        }
                        for v in (350, 351)
                    )
        p = self.plan()
        raw = process(self.root, p)
        rows = verify_files(raw, p, self.root)["records"]
        self.assertEqual(
            [p.text for p in Word(self.root / "Final0.docx").paragraphs],
            ["Late orders: 463", "New accounts: 217"],
        )
        self.assertEqual(
            [r["steps"][1]["reason"] for r in rows[1:]],
            ["no evidence", "conflicting evidence"],
        )
        self.assertEqual(len(list(self.root.glob("Final*"))), 1)
        (self.root / "Final0.docx").write_bytes(b"replaced")
        with self.assertRaises(Stop):
            verify_files(raw, p, self.root)
