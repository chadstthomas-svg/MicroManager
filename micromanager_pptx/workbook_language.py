"""Workbook request interpretation. Only host-approved terms can select evidence."""

import re
from collections import defaultdict
from typing import Literal

from pydantic import Field

from .audit_rules import Key, Phrase
from .file_intake import Strict
from .governance import Term


class Review(Strict):
    """One local correction. The host authenticates reviewers before ingestion."""

    reference: Key
    tenant: Key
    department: Key
    domain: str
    label: str
    unit: str
    origin: Literal["pivot", "formula"]
    phrase: Phrase
    accepted: bool = Field(strict=True)


RISK = re.compile(
    r"\b(?:including|excluding|without|except|only|instead|not|never|ignore|unless|versus|vs|or|"
    r"change|edit|delete|send|update|replace|after|before|since|until|between|from|during|"
    r"over|under|above|below|minus|plus|less|greater|last|previous|next|current|today|"
    r"yesterday|tomorrow|ytd|qtd|mtd|quarter|month|year|week|q[1-4]|fy\d*|"
    r"january|february|march|april|may|june|july|august|september|october|november|december)\b"
)
PREFIX = re.compile(
    r"^(?:(?:could|can|would|will) you )?(?:please )?"
    r"(?:(?:double[- ]check|cross[- ]check|check|verify|validate|confirm|audit|reconcile|"
    r"tell me|show me|give me|look up|what is|what was|how much was|how many|is|was) )?(?:the |our )?"
)
SUFFIX = re.compile(r" (?:correct|right|accurate|please|for me|for us|on record)$")
SOURCE = re.compile(
    r" (?:in|from|on|according to|using) (?:the )?(pivot table|pivot|formula)$"
)
RANK = re.compile(
    r" (?:in|among|from) (?:the )?(top|bottom) (one|two|three|four|five|six|seven|eight|nine|ten|\d{1,2})(?: list)?$"
)
NAMES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
]


def origin_of(rule, scope):
    if len(rule.add) != 1 or rule.subtract or rule.divisor != 1 or rule.corroborate:
        return None
    return "pivot" if scope.fields[rule.add[0]].pivot else "formula"


def learn_terms(plan, scope, caller, examples):
    """Propose aliases for a new grant, without signing or changing a running job."""
    votes = defaultdict(list)
    for v in examples:
        if (v.tenant, v.department, v.domain) == (
            caller.tenant,
            caller.department,
            plan.domain,
        ):
            votes[v.phrase].append(v)
    result = []
    for phrase, rows in sorted(votes.items()):
        if RISK.search(phrase) or re.search(
            r"\b(and|for|top|bottom|by|hold)\b|\d", phrase
        ):
            continue
        if any(
            re.search(r"\b" + re.escape(r.label.lower()) + r"\b", phrase)
            for r in plan.rules.values()
        ):
            continue
        if (
            len({x.reference for x in rows}) < 2
            or not all(x.accepted for x in rows)
            or len({(x.label, x.unit, x.origin) for x in rows}) != 1
        ):
            continue
        v = rows[0]
        matches = [
            k
            for k, r in plan.rules.items()
            if (r.label, r.unit, origin_of(r, scope)) == (v.label, v.unit, v.origin)
        ]
        if len(matches) == 1:
            result.append(
                Term(
                    phrase=phrase,
                    measure=matches[0],
                    review=min(x.reference for x in rows),
                )
            )
    if len(result) > 64:
        raise ValueError("Too many candidate terms for a single grant")
    return result


def interpret(ticket, scope, claim):
    """Return a local choice, a hold, or None for the existing governed route."""
    plan = ticket.plan
    text = " ".join(claim.request.lower().split()).rstrip("?.!")
    core = SUFFIX.sub("", PREFIX.sub("", text, count=1))
    source = SOURCE.search(core)
    origin = scope.origins.get(claim.id)
    if source:
        if origin != ("formula" if source[1] == "formula" else "pivot"):
            return "hold", "source mismatch"
        core = core[: source.start()]
    if RISK.search(core):
        return "hold", "unsafe qualifier"
    rank = RANK.search(core)
    if rank:
        core = core[: rank.start()]
    noun, separator, where = core.partition(" for ")
    if separator and not where:
        return "hold", "missing condition"
    terms = {r.label.lower(): k for k, r in plan.rules.items()}
    terms.update({v.phrase: v.measure for v in ticket.grant.vocabulary})
    key = terms.get(noun)
    if not key and re.search(
        r"\b(?:top|bottom|and|by|in|with|at|per|for|outside|within|on|to|except|all|each|prior|through|across|before|under|most|least|highest|lowest)\b|\d|[^a-z -]",
        noun,
    ):
        return "hold", "unverified qualifier"
    if not key:
        # An order, invoice or booking does not certify a transfer of funds.
        if re.search(
            r"\b(?:paid|pay|paidout|payments?|paying|disbursed|remitted|settled|collected|refunded|reimbursed|received)\b",
            noun,
        ):
            return "hold", "transaction state unverified"
        if (
            where
            or rank
            or any(re.search(r"\b" + re.escape(t) + r"\b", noun) for t in terms)
        ):
            return "hold", "incomplete measure"
        return None
    rule = plan.rules[key]
    if (
        not origin
        or origin != origin_of(rule, scope)
        or claim.period != plan.period
        or claim.unit != rule.unit
    ):
        return "hold", "scope mismatch"
    probe = scope.fields[rule.add[0]]
    if where:
        members = [
            s.members[0].casefold() for s in probe.filters if len(s.members) == 1
        ]
        parts = [x.strip() for x in re.split(r",\s*(?:and )?| and ", where)]
        if (
            len(members) != len(probe.filters)
            or len(set(members)) != len(members)
            or sorted(parts) != sorted(members)
        ):
            return "hold", "filter mismatch"
    if rank:
        n = int(rank[2]) if rank[2].isdigit() else NAMES.index(rank[2])
        if not probe.rank or (probe.rank.limit, probe.rank.direction) != (n, rank[1]):
            return "hold", "rank mismatch"
    return key, "language" if rule.label.lower() == noun else "vocabulary"


def local_decisions(ticket, scope, initial):
    resolved = []
    for c, decision in zip(ticket.plan.claims, initial.local, strict=True):
        # Existing signed definitions, canonical address checks and holds take priority.
        if decision[0] is not None:
            resolved.append(decision)
            continue
        result = interpret(ticket, scope, c)
        resolved.append(result or decision)
    return resolved
