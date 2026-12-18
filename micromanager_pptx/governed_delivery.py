"""App-only audit profile. Authority is supplied by the trusted launcher outside the model."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from . import audit_delivery as audit
from .decks import folder
from .governance import Caller, Denied, Routing, Ticket, authenticate, canonical, check
from .lifecycle import digest

DENIAL = {"version": "governed-v1", "status": "denied", "writes": 0}


@dataclass(frozen=True)
class Gate:
    ticket: Ticket
    caller: Caller
    root: Path
    authority: str
    status_file: Path

    def _authorize(self):
        authenticate(
            self.ticket, self.caller, self.root, self.authority, self.status_file
        )

    def _prepare(self):
        self._authorize()
        route = Routing(self.ticket)
        for f in route.plan.files:
            self._authorize()
            audit._read(self.root, f)
        self._authorize()
        return route

    def question(self):
        """Call immediately before sending. None means no model turn is permitted."""
        try:
            return self._prepare().prompt
        except (Denied, ValueError, OSError):
            return None

    def bind(self, reply):
        try:
            return self._prepare().bind(reply)
        except (Denied, ValueError, OSError):
            return "{}"

    def _receipt(self, route, values, selection):
        audit.validate_evidence(route.plan, values)
        return {
            "version": "governed-v1",
            "status": "checked",
            "writes": 0,
            "authorization": digest(self.ticket.signature.encode()),
            "selection": digest(selection.encode()),
            "records": route.evaluate(values, selection),
            "evidence": values,
        }

    def report(self, selection="{}"):
        try:
            route = self._prepare()
            check(selection == route.bind(selection))
            values = {}
            for f in route.plan.files:
                self._authorize()
                queries = {
                    k: v.model_dump()
                    for k, v in route.plan.fields.items()
                    if v.file == f.file
                }
                values.update(audit.extract(audit._read(self.root, f), f.file, queries))
            data = self._receipt(route, values, selection)
            self._prepare()
            return canonical(data).decode()
        except (Denied, ValueError, OSError):
            return canonical(DENIAL).decode()

    def verify(self, raw, selection="{}"):
        if raw == canonical(DENIAL).decode():
            return dict(DENIAL)
        try:
            route = self._prepare()
            data = json.loads(raw)
            expected = self._receipt(route, data["evidence"], selection)
            check(canonical(data) == canonical(expected))
            self._authorize()
            return expected
        except (Denied, ValueError, KeyError, TypeError, OSError, RecursionError):
            raise ValueError("Invalid or unauthorized receipt") from None


def load_gate():
    root = folder()
    try:
        cfg = Path(os.environ["MICROMANAGER_TICKET"])
        check(cfg.is_absolute() and cfg.is_file() and not cfg.is_symlink())
        with cfg.open("rb") as stream:
            data = stream.read(256 * 1024 + 1)
        check(len(data) <= 256 * 1024)
        gate = Gate(
            Ticket.model_validate_json(data),
            Caller.model_validate_json(os.environ["MICROMANAGER_CALLER"]),
            root,
            os.environ["MICROMANAGER_AUTHORITY"],
            Path(os.environ["MICROMANAGER_STATUS"]),
        )
    except (KeyError, ValueError, OSError, Denied):
        raise ValueError("Invalid local governance configuration") from None

    return gate


def governed_server():
    gate = load_gate()

    def governed(selection: str = "{}") -> str:
        """Return a read-only decision under the host's signed policy."""
        return gate.report(selection)

    return audit.read_only_server(governed)
