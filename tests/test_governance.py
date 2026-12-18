"""Boundaries for the trusted read-only governance profile."""

import json
import os
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from micromanager_pptx import create_server
from micromanager_pptx.audit_rules import Audit
from micromanager_pptx.governance import (
    Caller,
    Grant,
    SignedStatus,
    Status,
    Ticket,
    canonical,
    message,
    sign,
    workspace,
)
from micromanager_pptx.governed_delivery import DENIAL, Gate
from micromanager_pptx.governed_log import GENESIS, record, verify_log
from micromanager_pptx.lifecycle import digest


class Governance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "Private.pdf"
        self.file.write_bytes(b"not parsed in mocked checks")
        self.key = Ed25519PrivateKey.generate()
        self.pub = self.key.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.caller = Caller(
            tenant="east",
            principal="mira",
            department="finance",
            client="codex",
            provider="local",
            region="us",
        )
        self.plan = Audit.model_validate(
            {
                "domain": "Operations",
                "period": "Q2",
                "as_of": datetime.now(UTC).date().isoformat(),
                "files": [
                    {"file": self.file.name, "sha256": digest(self.file.read_bytes())}
                ],
                "fields": {
                    "a": {"file": self.file.name, "anchor": "Nonpublic amount"},
                    "b": {"file": self.file.name, "anchor": "Reserve"},
                },
                "rules": {
                    "net": {"label": "Net income", "unit": "USD", "add": ["a"]},
                    "gross": {
                        "label": "Profit before charges",
                        "unit": "USD",
                        "add": ["a", "b"],
                    },
                },
                "claims": [
                    {
                        "id": "one",
                        "request": "Verify the bottom line.",
                        "proposed": "611",
                        "unit": "USD",
                        "period": "Q2",
                    },
                    {
                        "id": "two",
                        "request": "For private project CodenameDelta which figure precedes charges?",
                        "proposed": "632",
                        "period": "Q2",
                        "unit": "USD",
                    },
                ],
                "share_questions": True,
            }
        )
        self.term = {"phrase": "bottom line", "measure": "net", "review": "review_a"}
        self.policy = {
            "vocabulary": [self.term],
            "export": {
                "labels": {"net": "Net earnings", "gross": "Gross earnings"},
                "questions": {"two": "profit before expenses"},
            },
        }
        self.status = self.root / "state"
        self.g = self.issue()
        mock = patch(
            "micromanager_pptx.audit_delivery.extract",
            return_value={"a": "611", "b": "20"},
        )
        self.worker = mock.start()
        self.addCleanup(mock.stop)

    def issue(self, plan=None, **changes):
        p = plan or self.plan
        g = Grant.model_validate(
            {
                **self.policy,
                "reference": "grant_a",
                "plan": p.fingerprint,
                "read": True,
                "caller": self.caller,
                "workspace": workspace(self.root),
                "start": self.now - 10,
                "end": self.now + 120,
                **changes,
            }
        )
        ticket = Ticket(plan=p, grant=g, signature=sign(g, self.key))
        self.state(g)
        return Gate(ticket, self.caller, self.root, self.pub, self.status)

    def state(self, g, **changes):
        s = Status.model_validate(
            {
                "grant": digest(message(g)),
                "active": True,
                "start": self.now - 30,
                "end": self.now + 120,
                **changes,
            }
        )
        self.status.write_text(
            SignedStatus(state=s, signature=sign(s, self.key)).model_dump_json(),
            encoding="utf8",
        )

    def denied(self, gate):
        self.assertIsNone(gate.question())
        self.assertEqual(gate.bind('{"1":1}'), "{}")
        self.assertEqual(gate.verify(gate.report()), DENIAL)
        self.worker.assert_not_called()

    def test_disclosure_and_exact_vocabulary(self):
        q = self.g.question()
        self.assertIn("profit before expenses", q)
        for private in [
            "CodenameDelta",
            "Private.pdf",
            "611",
            "mira",
            "Reserve",
            "two",
            "bottom line",
            "Q2",
        ]:
            self.assertNotIn(private, q)
        selection = self.g.bind('{"1":2}')
        result = self.g.verify(self.g.report(selection), selection)
        rows = result["records"]
        self.assertEqual(
            [(r["via"], r["status"]) for r in rows],
            [("vocabulary", "match"), ("model", "flag")],
        )
        self.assertEqual(
            {p.name for p in self.root.iterdir()}, {"Private.pdf", "state"}
        )

    def test_each_identity_binding_before_file_read(self):
        with patch(
            "micromanager_pptx.audit_delivery._read", side_effect=AssertionError
        ):
            for k in self.caller.model_dump():
                self.denied(
                    replace(self.g, caller=self.caller.model_copy(update={k: "other"}))
                )
            self.denied(replace(self.g, root=self.root.parent))
            self.denied(replace(self.g, authority="00" * 32))
            self.denied(self.issue(read=False))
            self.denied(self.issue(end=self.now))
            self.denied(self.issue(start=self.now + 60))

    def test_revocation_stale_absent_and_forged_status(self):
        for update in ({"active": False}, {"end": self.now}, {"grant": "f" * 64}):
            self.state(self.g.ticket.grant, **update)
            self.denied(self.g)
        data = json.loads(self.status.read_text(encoding="utf8"))
        data["state"]["grant"] = digest(message(self.g.ticket.grant))
        self.status.write_bytes(canonical(data))
        self.denied(self.g)
        self.status.unlink()
        self.denied(self.g)

    def test_source_or_rule_change_stops_disclosure(self):
        self.file.write_bytes(b"edited")
        self.denied(self.g)
        self.plan.rules.clear()
        self.denied(self.g)

    def test_midflight_revocation_suppresses_reply(self):
        self.assertIsNotNone(self.g.question())
        raw = self.g.report()
        self.state(self.g.ticket.grant, active=False)
        with self.assertRaises(ValueError):
            self.g.verify(raw)
        self.assertEqual(self.g.verify(self.g.report()), DENIAL)
        self.worker.assert_called_once()

    def test_tampered_grant_cannot_issue_a_prompt(self):
        self.g.ticket.grant.export.questions["two"] = "share another phrase"
        self.denied(self.g)

    def test_new_case_and_illegal_extension(self):
        claims = [
            self.plan.claims[0].model_copy(
                update={"request": "Verify bottom line and reserves."}
            ),
            self.plan.claims[1].model_copy(
                update={"request": "Check bottom line excluding tax."}
            ),
        ]
        g = self.issue(plan=self.plan.model_copy(update={"claims": claims}))
        self.assertIsNone(g.question())
        self.assertEqual(
            [r["status"] for r in g.verify(g.report())["records"]], ["review", "review"]
        )
        with self.assertRaises(ValueError):
            self.issue(vocabulary=[self.term, self.term])

    def test_ambiguous_terms_and_bad_export(self):
        self.denied(self.issue(vocabulary=[{**self.term, "phrase": "net income"}]))
        self.denied(self.issue(vocabulary=[{**self.term, "measure": "unknown"}]))
        self.denied(
            self.issue(plan=self.plan.model_copy(update={"share_questions": False}))
        )
        with self.assertRaises(ValueError):
            self.issue(
                export={**self.policy["export"], "questions": {"two": "amount 4321"}}
            )

    def test_local_only_and_untrusted_selection(self):
        g = self.issue(export=None)
        self.assertIsNone(g.question())
        self.assertEqual(g.verify(g.report())["records"][1]["status"], "review")
        self.assertEqual(g.verify(g.report('{"1":1}')), DENIAL)
        for bad in [
            '{"1":true}',
            '{"1":1,"1":2}',
            '{"1":-1}',
            '{"2":1}',
            '{"1":3}',
            "[]",
            None,
        ]:
            self.assertEqual(self.g.bind(bad), "{}")

    def test_quoted_menu_id_only_in_governed_profile(self):
        from micromanager_pptx.audit_rules import parse_choices

        raw = '{"1":"2"}'
        self.assertEqual(parse_choices(raw, [1], 2), {})
        self.assertEqual(self.g.bind(raw), '{"1":2}')
        self.assertEqual(self.g.bind('{"1":"0"}'), '{"1":0}')
        for bad in ("02", "+2", " 2", "2.0", "two", "3", "２", "1e0", "0 "):
            self.assertEqual(self.g.bind(json.dumps({"1": bad})), "{}")
        for invalid in ('{"1":"2","1":"2"}', '{"1":true}', '{"1":2.0}', '{"1":[2]}'):
            self.assertEqual(self.g.bind(invalid), "{}")
        self.assertEqual(self.g.verify(self.g.report(raw)), DENIAL)

    def test_receipt_drift_and_substitution(self):
        d = json.loads(self.g.report())
        d["records"][0]["status"] = "exception"
        with self.assertRaises(ValueError):
            self.g.verify(json.dumps(d))
        raw = self.g.report()
        with self.assertRaises(ValueError):
            self.issue(reference="next").verify(raw)

    def test_grant_does_not_transfer_an_exception(self):
        c = self.plan.claims[0].model_copy(update={"proposed": "610"})
        p = self.plan.model_copy(
            update={"claims": [c, c.model_copy(update={"id": "two"})]}
        )
        p = Audit.model_validate(
            {
                **p.model_dump(),
                "exceptions": [
                    {
                        "claim": "one",
                        "measure": "net",
                        "reference": "once",
                        "period": "Q2",
                        "basis": p.basis("one", "net"),
                        "proposed": "610",
                        "start": p.as_of,
                        "end": p.as_of,
                    }
                ],
            }
        )
        g = self.issue(plan=p, export=None)
        self.assertEqual(
            [r["status"] for r in g.verify(g.report())["records"]],
            ["exception", "flag"],
        )

    def test_minimal_log_and_external_head(self):
        key = Ed25519PrivateKey.generate()
        pub = key.public_key().public_bytes_raw().hex()
        raw = self.g.report()
        a = record(self.g, raw, "{}", 0, GENESIS, self.now + 100, key)
        b = record(self.g, raw, "{}", 0, a.head, self.now + 100, key)
        self.assertEqual(verify_log([a, b], pub, b.head), b.head)
        for private in (
            "mira",
            "Private.pdf",
            "CodenameDelta",
            "profit before",
            "bottom line",
        ):
            self.assertNotIn(private, a.model_dump_json())
        for chain in (
            [a],
            [b, a],
            [a, a, b],
            [a, b.model_copy(update={"signature": a.signature})],
        ):
            with self.assertRaises(ValueError):
                verify_log(chain, pub, b.head)

    def test_exclusive_profile(self):
        with (
            patch.dict(os.environ, {"MICROMANAGER_CREATE": "1"}),
            self.assertRaises(ValueError),
        ):
            create_server(governed_audit=True)
        with self.assertRaises(ValueError):
            create_server(governed_audit=True, audit_files=True)
