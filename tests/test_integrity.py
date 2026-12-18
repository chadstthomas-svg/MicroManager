"""Signed reconciliation, publication, crash recovery and withdrawal boundaries."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from micromanager_pptx import create_server
from micromanager_pptx.audit_rules import Audit
from micromanager_pptx.copy_transaction import locations, read_version, transition
from micromanager_pptx.governance import Denied
from micromanager_pptx.lifecycle import digest
from micromanager_pptx.reconcile import (
    Grid,
    Recipe,
    analyze,
    terms,
    unchanged,
    valid_recipe,
)


def setup():
    fields = {
        k: {"file": "Numbers.pdf", "anchor": k} for k in ("sales", "service", "cost")
    }
    plan = Audit.model_validate(
        {
            "domain": "numbers",
            "period": "Q2",
            "as_of": "2026-12-18",
            "files": [{"file": "Numbers.pdf", "sha256": "1" * 64}],
            "fields": fields,
            "rules": {
                "sales": {
                    "label": "Total revenue",
                    "unit": "USD",
                    "add": ["sales", "service"],
                },
                "gross": {
                    "label": "Gross profit",
                    "unit": "USD",
                    "add": ["sales", "service"],
                    "subtract": ["cost"],
                },
            },
            "claims": [
                {
                    "id": "q",
                    "request": "Verify Review!C10.",
                    "proposed": "20",
                    "period": "Q2",
                    "unit": "USD",
                }
            ],
        }
    )
    p = Recipe.model_validate(
        {
            "authorization": "1" * 64,
            "output_root": "2" * 64,
            "job": "abc",
            "book": "Review.xlsx",
            "sha256": "3" * 64,
            "sheet": "Review",
            "unit_cell": "C5",
            "unit": "USD",
            "period_cell": "B2",
            "period_text": "Quarter (Q2)",
            "inputs": {
                f"C{i}": {"label": k, "field": k} for i, k in enumerate(fields, 6)
            },
            "targets": {
                "C10": {"label": "gross", "formula": "=C9-C8", "measure": "gross"},
                "C9": {"label": "total", "formula": "=SUM(C6:C7)", "measure": "sales"},
            },
            "create_copy": True,
            "withdraw": True,
        }
    )
    g = Grid(
        {
            "B2": "Quarter (Q2)",
            "C5": "USD",
            "B6": "sales",
            "B7": "service",
            "B8": "cost",
            "B9": "total",
            "B10": "gross",
        },
        {"C6": 20, "C7": 10, "C8": 10, "C9": 30, "C10": 20},
        {"C9": "=C6+C7", "C10": "=C9-C8"},
        {},
    )
    return plan, p, g, {"sales": "20", "service": "10", "cost": "10"}


class FormulaTests(unittest.TestCase):
    def setUp(self):
        self.plan, self.p, self.grid, self.values = setup()

    def inspect(self):
        return analyze(self.p, self.plan, self.grid, self.values)

    def test_order_and_commutative_equivalence(self):
        self.grid.formulas["C9"] = "=C7+C6"
        self.assertEqual(self.inspect()["status"], "clean")
        self.assertEqual(valid_recipe(self.p, self.plan), ["C9", "C10"])

    def test_same_number_wrong_input(self):
        self.grid.formulas["C9"] = "=C6+C8"
        self.assertEqual(self.inspect()["steps"][0]["problem"], "wrong references")

    def test_stale_cache_and_hardcode(self):
        self.grid.numbers["C10"] = 21
        self.grid.formulas.pop("C9")
        self.assertEqual(
            [s["problem"] for s in self.inspect()["steps"]],
            ["missing formula", "result mismatch"],
        )

    def test_wrong_sign_and_duplicate(self):
        for formula in ("=C6-C7", "=C6+C7+C7-C7", "=SUM(C6:C6)"):
            self.grid.formulas["C9"] = formula
            self.assertEqual(self.inspect()["status"], "repair")

    def test_qualified_measure_collision_requires_approved_pair(self):
        from micromanager_pptx.audit_rules import Audit, _known

        cfg = self.plan.model_dump()
        cfg["rules"]["gross"]["label"] = "Sales excluding freight"
        cfg["rules"]["shipping"] = {"label": "Freight", "add": ["cost"], "unit": "USD"}
        cfg["claims"][0]["request"] = "Check sales excluding freight."
        p = Audit.model_validate(cfg)
        self.assertEqual(_known(p, p.claims[0]), "hold")
        cfg["definitions"] = [
            {
                "subjects": ["sales"],
                "components": ["freight"],
                "including": "sales",
                "excluding": "gross",
            }
        ]
        p = Audit.model_validate(cfg)
        self.assertEqual(_known(p, p.claims[0]), "gross")
        for text in (
            "Do not check sales excluding freight.",
            "Check sales excluding freight and costs.",
            "Check total revenue and freight.",
        ):
            self.assertEqual(
                _known(p, p.claims[0].model_copy(update={"request": text})), "hold"
            )

    def test_unknown_dependency_and_cycle(self):
        for formula in ("=C10-C8", "=C12+C7", "=C6+C8"):
            self.p.targets["C9"] = self.p.targets["C9"].model_copy(
                update={"formula": formula}
            )
            with self.assertRaises((ValueError, Denied)):
                self.inspect()

    def test_reject_outside_grammar(self):
        for text in (
            "=SUM(C6:D7)",
            "=A0",
            "=C1+5",
            "=A1*B2",
            "=SUM(C6:C9999)",
            "=Other!C1",
            "=SUM(C6:C3)",
            "=INDIRECT(A1)",
            "=A1 B2",
        ):
            with self.assertRaises(Denied):
                terms(text)

    def test_mismatch_and_unavailable(self):
        for val in (None, "0", "9"):
            self.values["cost"] = val
            self.assertEqual(self.inspect()["status"], "hold")
        self.values["cost"] = "0"
        self.grid.numbers["C8"] = 0
        self.grid.numbers["C10"] = 30
        self.assertEqual(self.inspect()["status"], "clean")

    def test_label_and_period_and_unapproved_formula(self):
        for address in ("B2", "C5", "B9", "B6"):
            original = self.grid.labels[address]
            self.grid.labels[address] = "other"
            with self.assertRaises(Denied):
                self.inspect()
            self.grid.labels[address] = original
        self.grid.formulas["C6"] = "=C7"
        with self.assertRaises(Denied):
            self.inspect()

    def test_preservation(self):
        for key in ("layout", "labels", "numbers", "formulas"):
            g = setup()[2]
            getattr(g, key)["B6"] = "changed"
            with self.assertRaises(Denied):
                unchanged(self.grid, g, self.p.targets)

    def test_profile_is_explicit(self):
        with (
            patch.dict(os.environ, {"MICROMANAGER_CREATE": "0"}),
            self.assertRaises(ValueError),
        ):
            create_server(integrity=True)
        with self.assertRaises(ValueError):
            create_server(integrity=True, governed_audit=True)


class Versions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.p = setup()[1]
        self.active, self.withdrawn, self.ready = locations(self.root, self.p)
        self.owner = "a" * 64
        self.data = b"complete candidate bytes"
        self.h = digest(self.data)

    def step(self, action="commit", expected="", recheck=lambda: None, make=None):
        return transition(
            self.root,
            self.p,
            self.owner,
            action,
            expected,
            make or (lambda: self.data),
            lambda data: self.assertEqual(data, self.data),
            recheck,
        )

    def test_commit_withdraw_idempotent(self):
        for _ in range(2):
            self.assertEqual(self.step(), ("published", self.h))
        for _ in range(2):
            self.assertEqual(self.step("rollback", self.h), ("withdrawn", self.h))
        self.assertFalse(self.active.exists())
        self.assertEqual(read_version(self.withdrawn, self.owner), self.data)
        with self.assertRaises(Denied):
            self.step()

    def test_withdraw_after_brief_lock(self):
        self.step()
        rename = Path.rename
        blocked = OSError()
        blocked.winerror = 32
        attempts = []

        def locked(src, dst):
            attempts.append(dst)
            if len(attempts) == 1:
                raise blocked
            return rename(src, dst)

        with patch.object(Path, "rename", locked):
            self.assertEqual(self.step("rollback", self.h), ("withdrawn", self.h))
        self.assertEqual(attempts, [self.withdrawn] * 2)

    def test_retry_rejects_edits_and_revocation(self):
        self.step()
        blocked = OSError()
        blocked.winerror = 5
        with patch.object(Path, "rename", side_effect=blocked) as move:

            def revoke():
                if move.called:
                    raise Denied()

            with self.assertRaises(Denied):
                self.step("rollback", self.h, recheck=revoke)
            self.assertEqual(move.call_count, 1)

            def edit():
                if move.call_count > 1:
                    (self.active / "copy.xlsx").write_bytes(b"changed")

            with self.assertRaises(Denied):
                self.step("rollback", self.h, recheck=edit)
            self.assertEqual(move.call_count, 2)
        self.assertEqual((self.active / "copy.xlsx").read_bytes(), b"changed")

    def test_retry_is_bounded(self):
        self.step()
        for code, calls in [(33, 4), (17, 1)]:
            blocked = OSError()
            blocked.winerror = code
            with (
                patch.object(Path, "rename", side_effect=blocked) as move,
                patch("time.sleep"),
            ):
                with self.assertRaises(OSError):
                    self.step("rollback", self.h)
                self.assertEqual(move.call_count, calls)
        self.assertEqual(read_version(self.active, self.owner), self.data)

    def test_wrong_digest_and_user_edit(self):
        self.step()
        with self.assertRaises(Denied):
            self.step("rollback", "0" * 64)
        user = self.active / "copy.xlsx"
        user.write_bytes(b"user revision")
        with self.assertRaises(Denied):
            self.step("rollback", self.h)
        self.assertEqual(user.read_bytes(), b"user revision")

    def test_other_file_survives(self):
        self.active.mkdir()
        file = self.active / "keep"
        file.write_bytes(b"keep")
        with self.assertRaises(Denied):
            self.step()
        self.assertEqual(file.read_bytes(), b"keep")

    def test_missing_permission_and_tampered_owner(self):
        p = self.p
        self.p = p.model_copy(update={"create_copy": False})
        with self.assertRaises(Denied):
            self.step()
        self.p = p
        self.step()
        self.p = p.model_copy(update={"withdraw": False})
        with self.assertRaises(Denied):
            self.step("rollback", self.h)
        self.p = p
        self.owner = "1" * 64
        with self.assertRaises(Denied):
            self.step()

    def test_invalid_candidate_never_visible(self):
        with self.assertRaises(AssertionError):
            self.step(make=lambda: b"incomplete")
        self.assertFalse(self.active.exists())

    def test_revoked_before_publish_then_resume(self):
        def revoke():
            if self.ready.exists():
                raise Denied()

        with self.assertRaises(Denied):
            self.step(recheck=revoke)
        self.assertFalse(self.active.exists())
        self.assertTrue(self.ready.exists())
        self.assertEqual(
            self.step(make=lambda: self.fail("unexpected rebuild")),
            ("published", self.h),
        )

    def test_ambiguous_state_is_preserved(self):
        self.step()
        self.withdrawn.mkdir()
        with self.assertRaises(Denied):
            self.step("rollback", self.h)
        self.assertTrue(self.active.exists())
