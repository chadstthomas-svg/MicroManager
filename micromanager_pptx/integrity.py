"""Signed, evidence-bound formula previews, verified copies and explicit withdrawal."""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .copy_transaction import (
    directory,
    engine,
    locations,
    read_version,
    transition,
    verify_copy,
)
from .governance import Denied, Routing, canonical, check, message, workspace
from .governed_delivery import Gate, load_gate
from .lifecycle import digest, snapshot
from .reconcile import Permit, analyze, grid, valid_recipe

TOOL = "check_workbook"
URI = "ui://micromanager/integrity.html"
REFUSED = {"status": "blocked", "version": "integrity-v1"}
Action = Literal["preview", "commit", "rollback"]


@dataclass(frozen=True)
class IntegrityGate(Gate):
    permit: Permit
    output: Path

    def _authorize(self):
        super()._authorize()
        p = self.permit.recipe
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.authority)).verify(
                bytes.fromhex(self.permit.signature), message(p)
            )
        except InvalidSignature:
            raise Denied() from None
        check(p.authorization == digest(self.ticket.signature.encode()))
        directory(self.output)
        check(
            workspace(self.output) == p.output_root
            and self.output != self.root
            and not self.output.is_relative_to(self.root)
        )
        valid_recipe(p, self.ticket.plan)

    def original(self):
        self._authorize()
        p = self.permit.recipe
        raw = snapshot(self.root, p.book)
        check(digest(raw) == p.sha256)
        return raw

    def _prepare(self):
        super()._prepare()
        p = self.permit.recipe
        g = grid(self.original(), p.sheet)
        check(
            g.labels.get(p.period_cell) == p.period_text
            and g.labels.get(p.unit_cell) == p.unit
        )
        addresses = {}
        for addr, t in p.targets.items():
            check(
                addr[0] != "A"
                and g.labels.get(chr(ord(addr[0]) - 1) + addr[1:]) == t.label
            )
            for verb in ("check", "verify", "audit"):
                addresses[f"{verb} {p.sheet}!{addr}".casefold()] = t.measure
        self._authorize()
        return Routing(self.ticket, addresses)

    def question(self):
        try:
            return super().question()
        except (BadZipFile, ParseError, KeyError, IndexError):
            return None

    def bind(self, reply):
        try:
            return super().bind(reply)
        except (BadZipFile, ParseError, KeyError, IndexError):
            return "{}"

    def preview(self, selection):
        audit = self.verify(self.report(selection), selection)
        check(audit["status"] == "checked")
        p = self.permit.recipe
        raw = self.original()
        report = analyze(p, self.ticket.plan, grid(raw, p.sheet), audit["evidence"])
        body = {
            "version": "integrity-v1",
            "permit": digest(self.permit.signature.encode()),
            "audit": audit,
            "assessment": report,
        }
        return dict(body, preview=digest(canonical(body)), status="previewed")

    def perform(self, action="preview", selection="{}", preview="", expected=""):
        try:
            result = self.preview(selection)
            if action == "preview":
                return result
            check(action in ("commit", "rollback") and result["preview"] == preview)
            p = self.permit.recipe
            before = result["assessment"]
            check(before["status"] == "repair")
            raw = self.original()

            def verify(data):
                verify_copy(
                    raw, data, p, self.ticket.plan, result["audit"]["evidence"], before
                )

            status, h = transition(
                self.output,
                p,
                preview,
                action,
                expected,
                lambda: engine(raw, p, self.ticket.plan, before),
                verify,
                self._prepare,
            )
            self._prepare()
            return dict(result, status=status, copy=h, probes=len(p.inputs))
        except (
            Denied,
            InvalidSignature,
            ValueError,
            OSError,
            KeyError,
            IndexError,
            ParseError,
            BadZipFile,
            subprocess.SubprocessError,
            ArithmeticError,
        ):
            return dict(REFUSED)

    def accept(self, raw, action, selection, preview="", expected=""):
        result = json.loads(raw)
        if result == REFUSED:
            return dict(REFUSED)
        check(action in ("preview", "commit", "rollback"))
        review = {k: result[k] for k in ("version", "permit", "audit", "assessment")}
        check(
            review["version"] == "integrity-v1"
            and review["permit"] == digest(self.permit.signature.encode())
        )
        audit = self.verify(canonical(review["audit"]).decode(), selection)
        raw_book = self.original()
        p = self.permit.recipe
        before = analyze(
            p, self.ticket.plan, grid(raw_book, p.sheet), audit["evidence"]
        )
        check(before == review["assessment"])
        version = digest(canonical(review))
        wanted = dict(review, preview=version, status="previewed")
        if action != "preview":
            check(preview == version and before["status"] == "repair")
            active, archived, _ = locations(self.output, p)
            rollback = action == "rollback"
            check(p.withdraw if rollback else p.create_copy)
            data = read_version(archived if rollback else active, version)
            check(not (active if rollback else archived).exists())
            verify_copy(raw_book, data, p, self.ticket.plan, audit["evidence"], before)
            if rollback:
                check(expected == digest(data))
            wanted.update(
                status="withdrawn" if rollback else "published",
                copy=digest(data),
                probes=len(p.inputs),
            )
        check(canonical(wanted) == canonical(result))
        self._prepare()
        return wanted


def integrity_server():
    g = load_gate()
    try:
        f = Path(os.environ["MICROMANAGER_PERMIT"])
        check(f.is_absolute() and f.is_file() and not f.is_symlink())
        with f.open("rb") as stream:
            data = stream.read(65537)
        check(len(data) <= 65536)
        gate = IntegrityGate(
            g.ticket,
            g.caller,
            g.root,
            g.authority,
            g.status_file,
            Permit.model_validate_json(data),
            Path(os.environ["MICROMANAGER_OUTPUT"]),
        )
    except (ValueError, OSError, KeyError, Denied):
        raise ValueError("Invalid integrity configuration") from None
    server = FastMCP("MicroManager workbook integrity")

    @server.resource(URI, mime_type="text/html;profile=mcp-app")
    def page() -> str:
        return '<!doctype html><meta charset="utf-8"><title>Workbook integrity</title><p>Verify working copies locally.</p>'

    def review(
        action: Action = "preview",
        selection: str = "{}",
        preview: str = "",
        expected: str = "",
    ) -> str:
        """Preview approved checks, publish a verified copy or withdraw that unchanged copy."""
        return canonical(gate.perform(action, selection, preview, expected)).decode()

    server.add_tool(
        review,
        name=TOOL,
        structured_output=False,
        meta={"ui": {"resourceUri": URI, "visibility": ["app"]}},
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    return server
