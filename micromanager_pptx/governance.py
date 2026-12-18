"""Trusted-host policy for read-only audits. No identity or grant comes from a tool argument."""

import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import Field, model_validator

from .audit_rules import Audit, Key, Phrase, _known, decide, parse_choices
from .file_intake import Hash, Strict
from .lifecycle import digest

Signature = Annotated[str, Field(pattern=r"^[a-f0-9]{128}$")]
PublicText = Annotated[
    str, Field(pattern=r"^[A-Za-z]+(?: [A-Za-z]+)*$", min_length=3, max_length=80)
]


class Caller(Strict):
    tenant: Key
    principal: Key
    department: Key
    client: Key
    provider: Key
    region: Key


class Term(Strict):
    phrase: Phrase
    measure: Key
    review: Key


class Export(Strict):
    """A separately approved vocabulary for outbound text. Never interpolate the raw request."""

    labels: dict[Key, PublicText] = Field(min_length=2, max_length=12)
    questions: dict[Key, PublicText] = Field(min_length=1, max_length=8)


class Grant(Strict):
    reference: Key
    caller: Caller
    workspace: Hash
    plan: Hash
    start: int
    end: int
    read: bool = False
    vocabulary: list[Term] = Field(default_factory=list, max_length=64)
    export: Export | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.start >= self.end or len({a.phrase for a in self.vocabulary}) != len(
            self.vocabulary
        ):
            raise ValueError("Invalid policy window or duplicate term")
        return self


class Status(Strict):
    grant: Hash
    start: int
    end: int
    active: bool


class SignedStatus(Strict):
    state: Status
    signature: Signature


class Ticket(Strict):
    plan: Audit
    grant: Grant
    signature: Signature


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def message(item):
    # Rule order is committed by the audit fingerprint. Export menu order
    # is always derived from that order, never from JSON member order.
    return (
        b"micromanager:governance:v1:"
        + type(item).__name__.encode()
        + b"\0"
        + canonical(item.model_dump())
    )


def sign(item, private_key):
    """For an administrative issuer or separate audit signer only."""
    return private_key.sign(message(item)).hex()


def workspace(root):
    return digest(os.path.normcase(str(Path(root).resolve(strict=True))).encode())


class Denied(Exception):
    """Do not expose authorization or parser details over the client boundary."""


def check(condition):
    if not condition:
        raise Denied()


def authenticate(ticket, caller, root, authority, status_file):
    grant = ticket.grant
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(authority))
        key.verify(bytes.fromhex(ticket.signature), message(grant))
        check(
            grant.read and grant.caller == caller and grant.workspace == workspace(root)
        )
        check(grant.plan == ticket.plan.fingerprint and ticket.plan.route == "adaptive")
        path = Path(status_file)
        check(path.is_absolute() and not path.is_symlink() and path.is_file())
        with path.open("rb") as stream:
            data = stream.read(4097)
        check(len(data) <= 4096)
        current = SignedStatus.model_validate_json(data)
        state = current.state
        key.verify(bytes.fromhex(current.signature), message(state))
        now = int(time.time())
        check(state.grant == digest(message(grant)) and state.active)
        check(grant.start <= now < grant.end and state.start <= now < state.end)
        check(datetime.fromtimestamp(now, UTC).date().isoformat() == ticket.plan.as_of)
    except (
        InvalidSignature,
        ValueError,
        OSError,
        TypeError,
        RuntimeError,
        OverflowError,
    ):
        raise Denied() from None


def _vocabulary(plan, grant):
    terms = {}
    for entry in grant.vocabulary:
        check(entry.measure in plan.rules)
        # Resolve the entire phrase only. A term may never override a canonical
        # measure, compound request, qualifier or explicit hold.
        check(
            not re.search(
                r"\b(?:including|excluding|and|or|without|except|not|instead|versus)\b",
                entry.phrase,
            )
        )
        check(
            not any(
                re.search(r"\b" + re.escape(rule.label.lower()) + r"\b", entry.phrase)
                for rule in plan.rules.values()
            )
        )
        terms[entry.phrase] = entry.measure
    return terms


def _resolve(plan, claim, terms):
    metric = _known(plan, claim)
    if metric:
        return metric, "local"
    text = " ".join(claim.request.lower().split()).rstrip("?.!")
    if re.search(r"\b(?:and|or|without|except|instead|versus)\b", text):
        return "hold", "local"
    match = re.fullmatch(
        r"(?:(?:please )?(?:check|verify|confirm|compare|audit|reconcile|validate) (?:the )?)?([a-z0-9 ]+)",
        text,
    )
    if match:
        candidates = {terms[k] for k in (text, match[1]) if k in terms}
        if len(candidates) > 1:
            return "hold", "local"
        if candidates:
            key = candidates.pop()
            return key, "vocabulary"
    return None, "local"


class Routing:
    """An ephemeral view of a verified ticket. No authority is inferred from a document."""

    def __init__(self, ticket, addresses=None, eligible=None, *, local=None):
        self.plan = plan = ticket.plan
        grant = ticket.grant
        terms = _vocabulary(plan, grant)
        self.local = [_resolve(plan, c, terms) for c in plan.claims]
        if addresses:
            for i, claim in enumerate(plan.claims):
                bound = addresses.get(claim.request.strip().casefold().rstrip("?.!"))
                if (
                    bound
                    and self.local[i][0] is None
                    and claim.unit == plan.rules[bound].unit
                    and claim.period == plan.period
                ):
                    self.local[i] = (bound, "cell")
        if local is not None:
            self.local = local
        # Workbook scopes may require a particular source for each claim.
        self.eligible = eligible or {}
        self.indices = []
        self.menu = []
        self.prompt = None
        export = grant.export
        if not export:
            return
        check(plan.share_questions and set(export.labels) <= set(plan.rules))
        check(set(export.questions) <= {c.id for c in plan.claims})
        check(len({v.lower() for v in export.labels.values()}) == len(export.labels))
        self.menu = [k for k in plan.rules if k in export.labels]
        texts = {}
        for i, (claim, (key, _)) in enumerate(
            zip(plan.claims, self.local, strict=True)
        ):
            if (
                key
                or claim.id not in export.questions
                or claim.period != plan.period
                or claim.proposed is None
            ):
                continue
            if not any(
                plan.rules[k].unit == claim.unit
                and k in self.eligible.get(claim.id, self.menu)
                for k in self.menu
            ):
                continue
            self.indices.append(i)
            texts[str(len(self.indices))] = export.questions[claim.id]
        if not texts:
            return
        if self.eligible:
            self.menu = [
                k
                for k in self.menu
                if any(
                    k in self.eligible.get(plan.claims[i].id, self.menu)
                    and plan.rules[k].unit == plan.claims[i].unit
                    for i in self.indices
                )
            ]
        labels = {str(i): export.labels[k] for i, k in enumerate(self.menu, 1)}
        self.prompt = (
            "Match each request to one measure. Return only a JSON object mapping every request number "
            "to its numeric measure ID or 0 if ambiguous. No tools.\nMeasures "
            + canonical(labels).decode()
            + "\nRequests "
            + canonical(texts).decode()
        )

    def bind(self, reply):
        picks = (
            parse_choices(
                reply, range(1, len(self.indices) + 1), len(self.menu), quoted_ids=True
            )
            if self.prompt
            else {}
        )
        return canonical(picks).decode()

    def evaluate(self, values, selection):
        check(selection == self.bind(selection))
        picks = json.loads(selection)
        choices = self.local.copy()
        for j, i in enumerate(self.indices, 1):
            n = picks.get(str(j))
            choices[i] = (self.menu[n - 1] if n else None, "model")
        rows = []
        for claim, (key, via) in zip(self.plan.claims, choices, strict=True):
            blocked = key == "hold" and via != "local"
            if key == "hold" or (
                claim.id in self.eligible and key not in self.eligible[claim.id]
            ):
                key = None
            row = decide(self.plan, values, claim, key, "local" if blocked else via)
            if blocked:
                row["reason"] = via
            rows.append(row)
        return rows
