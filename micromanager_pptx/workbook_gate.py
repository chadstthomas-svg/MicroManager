"""Host-authorized, resumable verification of selected workbook totals."""

import errno
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import Field, model_serializer, model_validator

from . import audit_delivery as audit
from .audit_rules import Key
from .copy_transaction import directory, locked
from .file_intake import Hash, Strict
from .governance import Denied, Routing, Signature, canonical, check, message, workspace
from .governed_delivery import DENIAL, Gate, load_gate
from .lifecycle import digest, snapshot
from .workbook_language import local_decisions


class Dimension(Strict):
    column: str = Field(pattern="^[A-Z]{1,3}$")
    field: str = Field(min_length=1, max_length=120)


class Selection(Dimension):
    members: list[str] = Field(min_length=1, max_length=256)


class Ranking(Dimension):
    limit: int = Field(ge=1, le=50)
    direction: Literal["top", "bottom"]
    area: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,5}:[A-Z]{1,3}[1-9][0-9]{0,5}$")


class Group(Dimension):
    term: Literal[0, 1] = 0
    member: str = Field(min_length=1, max_length=120)


class Probe(Strict):
    sheet: str = Field(min_length=1, max_length=31)
    cell: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,5}$")
    op: Literal[
        "sum",
        "countif",
        "sumifs",
        "max",
        "min",
        "countNums",
        "average",
        "count",
        "countblank",
        "rows",
        "named",
        "get",
        "link",
        "ifratio",
        "getratio",
        "sumifs_difference",
        "ratio",
    ]
    criterion: str = Field(default="", pattern="^[A-Za-z ]{0,64}$")
    column: str = Field(default="", pattern="^(?:[A-Z]{1,3})?$")
    field: str = Field(default="", max_length=120)
    pivot: str = Field(default="", max_length=120)
    name: str = Field(default="", max_length=120)
    inputs: list[Key] = Field(default_factory=list, max_length=2)

    currency: Dimension | None = None
    rank: Ranking | None = None
    filters: list[Selection] = Field(default_factory=list, max_length=4)
    groups: list[Group] = Field(default_factory=list, max_length=4)

    @model_serializer(mode="wrap")
    def serialize(self, handler):
        # Keep earlier unfiltered scope signatures byte-compatible.
        data = handler(self)
        for k in ("filters", "groups", "rank", "currency"):
            if not data.get(k):
                data.pop(k, None)
        return data


class WorkbookScope(Strict):
    authorization: Hash
    journal: Hash
    source: str = Field(min_length=1, max_length=31)
    area: str = Field(pattern=r"^[A-Z]{1,3}1:[A-Z]{1,3}[1-9][0-9]{0,4}$")
    table: str = Field(default="", max_length=120)
    origins: dict[Key, Literal["pivot", "formula"]] = Field(
        default_factory=dict, max_length=8
    )
    fields: dict[Key, Probe] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def valid(self):
        visited = set()
        pending = set(self.fields)
        while pending:
            done = {k for k in pending if set(self.fields[k].inputs) <= visited}
            if not done:
                raise ValueError("Unbound or circular dependency")
            visited.update(done)
            pending -= done
        if len({(p.sheet.casefold(), p.cell) for p in self.fields.values()}) != len(
            self.fields
        ):
            raise ValueError("Ambiguous workbook address")
        for p in self.fields.values():
            count = (
                1
                if p.op in ("link", "get")
                else 2
                if p.op in ("ifratio", "getratio", "ratio", "sumifs_difference")
                else 0
            )
            if count != len(p.inputs) or (not count and not (p.column and p.field)):
                raise ValueError("Invalid workbook inputs")
            if p.op == "sumifs_difference" and not (
                self.table and p.criterion.strip() and p.column and p.field
            ):
                raise ValueError("Missing SUMIFS criterion")
            if p.rank and (not p.pivot or p.op not in ("sum", "count")):
                raise ValueError("Unsupported ranked measure")
            if (p.filters or p.currency) and not p.pivot:
                raise ValueError("Filters require a pivot")
            if p.op in ("countif", "sumifs"):
                if not self.table or len(p.groups) != 1 or p.groups[0].term:
                    raise ValueError("Require one bound table condition")
            elif p.groups:
                if p.op not in ("get", "getratio") or any(
                    g.term >= count for g in p.groups
                ):
                    raise ValueError("Invalid grouped formula")
                if len({(g.term, g.column) for g in p.groups}) != len(p.groups):
                    raise ValueError("Duplicate group")
            if p.pivot and p.op not in (
                "count",
                "sum",
                "average",
                "max",
                "min",
                "countNums",
            ):
                raise ValueError("Unsupported pivot measure")
            if bool(p.name) != (p.op == "named"):
                raise ValueError("Invalid named range")
        return self


class WorkbookPermit(Strict):
    scope: WorkbookScope
    signature: Signature


def run_worker(data, scope):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "LANG"}
    }
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).with_name("book_worker.py"))],
        input=canonical(scope.model_dump()) + b"\n" + data,
        env=env,
        capture_output=True,
        timeout=40,
        check=True,
    )
    results = json.loads(proc.stdout)
    check(isinstance(results, dict) and set(results) == set(scope.fields))
    return results


def checkpoint(path, data):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(canonical(data))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def resume(root, owner, compute, authorize):
    """Checkpoints store commitments only. Recompute from pinned bytes on retry."""
    with locked(root):
        authorize()
        path = root / "progress.json"
        pending = {"owner": owner, "state": "started"}
        prior = None
        if os.path.lexists(path):
            check(path.stat().st_size <= 1024)
            prior = json.loads(snapshot(root, path.name))
            check(isinstance(prior, dict) and prior.get("owner") == owner)
            check(prior == pending or prior.get("state") == "checked")
        else:
            checkpoint(path, pending)
        result = compute()
        complete = {
            "owner": owner,
            "state": "checked",
            "receipt": digest(canonical(result)),
        }
        authorize()
        if prior and prior != pending:
            check(prior == complete)
        else:
            check(snapshot(root, path.name) == canonical(pending))
            checkpoint(path, complete)
        authorize()
        return result


def recoverable(root, owner, compute, authorize):
    """At most one fresh attempt for an OS sharing failure or a worker timeout."""
    for attempt in range(2):
        try:
            return resume(root, owner, compute, authorize)
        except (subprocess.TimeoutExpired, OSError) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                reason = "worker_timeout"
            elif getattr(exc, "winerror", None) in (5, 32, 33) or exc.errno in (
                errno.EAGAIN,
                errno.EBUSY,
            ):
                reason = "resource_busy"
            else:
                raise
            if attempt:
                raise
            authorize()
            time.sleep(0.15)
            # Keep diagnostics local. Neither source values nor exception strings are recorded.
            with locked(root):
                authorize()
                path = root / "retry.json"
                if not os.path.lexists(path):
                    checkpoint(path, {"owner": owner, "reason": reason, "retry": 1})
    raise Denied()


def approved_phrases(plan, scope):
    """Only bind complete affirmative requests with the approved source and unit."""
    table = {}
    for key, rule in plan.rules.items():
        if len(rule.add) != 1 or rule.subtract or rule.corroborate or rule.divisor != 1:
            continue
        origin = "pivot" if scope.fields[rule.add[0]].pivot else "formula"
        noun = "pivot table" if origin == "pivot" else "formula"
        for phrase in (
            "does the " + noun + " show the correct " + rule.label,
            "please verify the " + rule.label + " in the " + noun,
            "is the " + rule.label + " in the " + noun + " correct",
        ):
            table[phrase.casefold()] = (key, origin)
    return {
        text: key
        for claim in plan.claims
        for text in [claim.request.strip().casefold().rstrip("?.!")]
        for key, origin in [table.get(text, (None, None))]
        if key and scope.origins.get(claim.id) == origin
    }


def scoped_route(ticket, scope, bindings):
    """Restrict ambiguous decisions to the independently approved evidence type."""
    plan = ticket.plan
    check(set(scope.origins) <= {c.id for c in plan.claims})
    bindings = {**bindings, **approved_phrases(plan, scope)}
    initial = Routing(ticket, bindings)
    eligible = {}
    for claim, (known, _) in zip(plan.claims, initial.local, strict=True):
        origin = scope.origins.get(claim.id)
        if origin:
            eligible[claim.id] = {
                key
                for key, rule in plan.rules.items()
                if all(
                    bool(scope.fields[x].pivot) == (origin == "pivot")
                    for x in rule.add + rule.subtract
                )
            }
        elif not known:
            # No permission to let a model choose between different sources.
            eligible[claim.id] = set()
    return Routing(
        ticket, bindings, eligible, local=local_decisions(ticket, scope, initial)
    )


@dataclass(frozen=True)
class WorkbookGate(Gate):
    permit: WorkbookPermit
    journal: Path
    _memo: dict = field(default_factory=dict, init=False, compare=False, repr=False)

    def _authorize(self):
        super()._authorize()
        p = self.permit.scope
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.authority)).verify(
                bytes.fromhex(self.permit.signature), message(p)
            )
        except InvalidSignature:
            raise Denied() from None
        directory(self.journal)
        check(
            not self.journal.is_relative_to(self.root)
            and not self.root.is_relative_to(self.journal)
        )
        check(
            workspace(self.journal) == p.journal
            and p.authorization == digest(self.ticket.signature.encode())
        )
        plan = self.ticket.plan
        check(
            len(plan.files) == 1
            and plan.files[0].file.endswith(".xlsx")
            and set(p.fields) == set(plan.fields)
        )
        for k, v in p.fields.items():
            locator = plan.fields[k]
            check(
                v.sheet == locator.sheet and v.cell == locator.cell and not locator.ocr
            )

    def _prepare(self):
        self._authorize()
        plan = self.ticket.plan
        audit._read(self.root, plan.files[0])
        bindings = {}
        for name, r in plan.rules.items():
            if len(r.add) != 1 or r.subtract or r.divisor != 1 or r.corroborate:
                continue
            p = self.permit.scope.fields[r.add[0]]
            for verb in ("audit", "verify", "check"):
                for sheet in {p.sheet, "'" + p.sheet.replace("'", "''") + "'"}:
                    label = f"{verb} {sheet}!{p.cell}".casefold()
                    check(label not in bindings)
                    bindings[label] = name
        self._authorize()
        return scoped_route(self.ticket, self.permit.scope, bindings)

    def _evaluate(self, route, selection):
        self._authorize()
        data = audit._read(self.root, route.plan.files[0])
        token = digest(self.permit.signature.encode())
        if token not in self._memo:
            self._memo[token] = run_worker(data, self.permit.scope)
        results = self._memo[token]
        evidence = {k: v["value"] for k, v in results.items()}
        result = self._receipt(route, evidence, selection)
        result.update(
            version="workbook-v1",
            scope=token,
            checks={k: v["check"] for k, v in results.items()},
        )
        self._authorize()
        return result

    def report(self, selection="{}"):
        try:
            route = self._prepare()
            check(route.bind(selection) == selection)
            owner = digest(canonical([self.permit.signature, selection]))
            return canonical(
                recoverable(
                    self.journal,
                    owner,
                    lambda: self._evaluate(route, selection),
                    self._prepare,
                )
            ).decode()
        except (
            Denied,
            ValueError,
            OSError,
            subprocess.SubprocessError,
            RecursionError,
        ):
            return canonical(DENIAL).decode()

    def verify(self, raw, selection="{}"):
        if raw == canonical(DENIAL).decode():
            return dict(DENIAL)
        try:
            route = self._prepare()
            check(route.bind(selection) == selection)
            expected = self._evaluate(route, selection)
            check(canonical(expected).decode() == raw)
            self._prepare()
            return expected
        except (Denied, ValueError, OSError, subprocess.SubprocessError) as exc:
            raise ValueError("Invalid workbook receipt") from exc


def workbook_server():
    g = load_gate()
    try:
        path = Path(os.environ["MICROMANAGER_WORKBOOK"])
        check(path.is_absolute() and path.is_file() and not path.is_symlink())
        with path.open("rb") as f:
            data = f.read(65537)
        check(len(data) <= 65536)
        gate = WorkbookGate(
            g.ticket,
            g.caller,
            g.root,
            g.authority,
            g.status_file,
            WorkbookPermit.model_validate_json(data),
            Path(os.environ["MICROMANAGER_JOBS"]),
        )
    except (KeyError, Denied, ValueError, OSError):
        raise ValueError("Invalid workbook configuration") from None

    def review(selection: str = "{}") -> str:
        """Inspect selected formulas and saved pivot totals without editing the workbook."""
        return gate.report(selection)

    return audit.read_only_server(review)
