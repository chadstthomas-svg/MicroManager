"""Small explicit business rules for the isolated source worker. No expression evaluation."""

import re
from decimal import Decimal

if __package__:
    from .asset_repair import require
else:
    from asset_repair import require


FIELDS = ("period", "unit", "report", "category", "series", "value")
# Short list of role names. Never resolve a header using its position or sample values.
ROLES = {
    "reporting period": "period",
    "report period": "period",
    "unit of measure": "unit",
    "uom": "unit",
    "report title": "report",
    "slide title": "report",
    "category label": "category",
    "row label": "category",
    "series name": "series",
    "column label": "series",
    "numeric value": "value",
    "reported value": "value",
}


def label(raw):
    require(
        isinstance(raw, str)
        and raw.strip()
        and len(raw) <= 180
        and not any(ord(c) < 32 for c in raw),
        "Invalid data label",
    )
    return " ".join(raw.casefold().split())


def profile(raw, unit):
    if raw is None:
        return {}, [], set()
    require(
        isinstance(raw, dict)
        and set(raw) <= {"unit", "columns", "relations", "protected_titles"}
        and label(raw.get("unit")) == label(unit),
        "Invalid rules or reporting unit",
    )
    columns = raw.get("columns", {})
    require(isinstance(columns, dict) and len(columns) <= 24, "Invalid header aliases")
    names = {}
    for name, role in columns.items():
        key = label(name)
        require(
            key not in ROLES
            and key not in FIELDS
            and key not in names
            and role in FIELDS,
            "Alias cannot change an existing column role",
        )
        names[key] = role
    protected = raw.get("protected_titles", [])
    require(isinstance(protected, list) and len(protected) <= 30, "Invalid protections")
    equations = raw.get("relations", [])
    require(isinstance(equations, list) and len(equations) <= 32, "Invalid relations")
    return names, equations, {label(t) for t in protected}


def headers(row, aliases):
    keys = tuple(map(label, row))
    names = tuple(aliases.get(key, ROLES.get(key, key)) for key in keys)
    require(
        sorted(names) == sorted(FIELDS),
        "Expected distinct Period, Unit, Report, Category, Series, Value columns",
    )
    return names


def cell(raw):
    require(isinstance(raw, list) and len(raw) == 3, "Use report, category and series")
    return tuple(map(label, raw))


def check_relations(relations, candidates):
    """Check independent evidence before allowing any edits to a related group."""
    edges = []
    blocked = set()
    reasons = {}
    for n, rule in enumerate(relations, 1):
        require(
            isinstance(rule, dict) and set(rule) == {"target", "operation", "terms"},
            "Invalid relation fields",
        )
        op = rule["operation"]
        terms = rule["terms"]
        require(
            isinstance(terms, list)
            and 2 <= len(terms) <= 32
            and (op == "sum" or (op == "difference" and len(terms) == 2)),
            "Invalid arithmetic rule",
        )
        target = cell(rule["target"])
        inputs = list(map(cell, terms))
        group = {target, *inputs}
        require(
            len(group) == 1 + len(inputs) and group <= candidates.keys(),
            "Repeated or missing relation member",
        )
        require(
            all(candidates[k]["reason"] != "locked" for k in group),
            "A relation references a protected snapshot",
        )
        edges.append(group)
        nums = [candidates[k]["value"] for k in inputs]
        actual = candidates[target]["value"]
        if actual is None or None in nums:
            reasons[n] = "unresolved_term"
        elif actual != (sum(nums) if op == "sum" else nums[0] - nums[1]):
            reasons[n] = "inconsistent"
        if n in reasons:
            blocked.update(group)
    # A dependent total cannot substantiate an amount that has itself been held.
    while True:
        size = len(blocked)
        for n, edge in enumerate(edges, 1):
            if edge & blocked:
                blocked.update(edge)
                reasons.setdefault(n, "dependent")
        if size == len(blocked):
            break
    for k in blocked:
        if candidates[k]["value"] is not None:
            candidates[k].update(value=None, reason="relation")
    return reasons


NUMBER = r"(-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,4})?)"
DIRECTION = r"\b(?:exceeded|trailed|above|below|grew|fell|increased|decreased|rose|declined|matched|outpaced)\b"


def narrative(slide, cells, unit):
    """Only a complete literal statement with unambiguous labels can be verified."""
    text = " ".join(slide["body"].casefold().split()).removesuffix(".")
    if not text or not (re.search(r"\d", text) or re.search(DIRECTION, text)):
        return None
    if len(text) > 600:
        return {"reason": "unsupported_claim"}
    matches = []
    for (cat, series), row in cells.items():
        prefix = re.escape(f"{cat} {series}")
        m = re.fullmatch(
            prefix + r" (?:was|is|were|are) " + NUMBER + " " + re.escape(unit), text
        )
        if m:
            claimed = Decimal(m[1].replace(",", ""))
            matches.append(
                ([row], None if row["value"] is None else row["value"] == claimed)
            )
        for verb, sign in (("exceeded", 1), ("trailed", -1), ("matched", 0)):
            phrase = f"{cat} {series} {verb} "
            if not text.startswith(phrase):
                continue
            for (other, name), right in cells.items():
                if other != cat or name == series:
                    continue
                expr = re.escape(phrase + name)
                if sign:
                    expr += r"(?: by " + NUMBER + " " + re.escape(unit) + r")?"
                m = re.fullmatch(expr, text)
                if not m:
                    continue
                ok = None
                if row["value"] is not None and right["value"] is not None:
                    delta = row["value"] - right["value"]
                    ok = delta == 0 if sign == 0 else delta * sign > 0
                    if sign and m[1] is not None:
                        ok = ok and abs(delta) == Decimal(m[1].replace(",", ""))
                matches.append(([row, right], ok))
    if len(matches) != 1:
        return {"reason": "unsupported_claim"}
    refs, ok = matches[0]
    return {
        "reason": "verified"
        if ok
        else "unresolved_claim"
        if ok is None
        else "stale_claim",
        "cells": [x["addr"] for x in refs],
    }
