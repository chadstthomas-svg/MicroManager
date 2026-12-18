"""Bounded, literal and formula checks for signed single-sheet working copies."""

import io
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from pydantic import Field

from .audit_rules import Key
from .file_intake import Hash, Strict
from .governance import Signature, check
from .lifecycle import digest

CELL = r"[A-Z][1-9][0-9]{0,3}"
Address = Annotated[str, Field(pattern="^" + CELL + "$")]
Text = Annotated[str, Field(min_length=1, max_length=96)]
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class Source(Strict):
    field: Key
    label: Text


class Target(Strict):
    measure: Key
    label: Text
    formula: str = Field(min_length=3, max_length=160)


class Recipe(Strict):
    authorization: Hash
    output_root: Hash
    job: Key
    book: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,60}\.xlsx$")
    sha256: Hash
    sheet: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,29}$")
    period_cell: Address
    period_text: Text
    unit_cell: Address
    unit: Text
    inputs: dict[Address, Source] = Field(min_length=1, max_length=64)
    targets: dict[Address, Target] = Field(min_length=1, max_length=16)
    checks: list[Key] = Field(default_factory=list, max_length=8)
    create_copy: bool = False
    withdraw: bool = False


class Permit(Strict):
    recipe: Recipe
    signature: Signature


def terms(expr):
    """Return signed direct references. Never evaluate arbitrary worksheet code."""
    check(isinstance(expr, str) and len(expr) <= 160 and expr.startswith("="))
    body = expr[1:].upper()
    m = re.fullmatch(r"SUM\(([A-Z])([1-9][0-9]{0,3}):\1([1-9][0-9]{0,3})\)", body)
    if m:
        lo, hi = int(m[2]), int(m[3])
        check(0 <= hi - lo < 64)
        return [(m[1] + str(i), 1) for i in range(lo, hi + 1)]
    check(re.fullmatch(CELL + r"(?:[+-]" + CELL + r")*", body))
    return [
        (cell, -1 if op == "-" else 1)
        for op, cell in re.findall("([+-]?)(" + CELL + ")", body)
    ]


def valid_recipe(p, plan):
    check(
        p.period_text.endswith("(" + plan.period + ")")
        and not (p.inputs.keys() & p.targets.keys())
    )
    check(p.book.casefold() not in {s.file.casefold() for s in plan.files})
    check(len({x.field for x in p.inputs.values()}) == len(p.inputs))
    check(
        all(
            x.field in plan.fields and not plan.fields[x.field].ocr
            for x in p.inputs.values()
        )
    )
    expanded = {k: [(x.field, 1)] for k, x in p.inputs.items()}
    # Topological order is derived from explicit dependencies, not JSON order.
    remaining = set(p.targets)
    order = []
    while remaining:
        for addr in sorted(remaining):
            target = p.targets[addr]
            deps = terms(target.formula)
            if any(ref not in expanded for ref, _ in deps):
                continue
            check(target.measure in plan.rules)
            rule = plan.rules[target.measure]
            check(rule.unit == p.unit and rule.divisor == 1 and rule.precision == 0)
            fields = [
                (field, sign * weight)
                for ref, sign in deps
                for field, weight in expanded[ref]
            ]
            check(
                Counter(fields)
                == Counter(
                    [(k, 1) for k in rule.add] + [(k, -1) for k in rule.subtract]
                )
            )
            expanded[addr] = fields
            order.append(addr)
            remaining.remove(addr)
            break
        else:
            raise ValueError("Cyclic or unbound formula")
    return order


@dataclass
class Grid:
    labels: dict
    numbers: dict
    formulas: dict
    layout: dict


def grid(data, sheet):
    """Only static, one-sheet packages with no auxiliary content or active relationships."""
    allowed = {
        "[Content_Types].xml",
        "_rels/.rels",
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
        "xl/theme/theme1.xml",
        "xl/styles.xml",
        "xl/sharedStrings.xml",
        "xl/worksheets/sheet1.xml",
    }
    check(0 < len(data) <= 2 * 1024**2)
    with ZipFile(io.BytesIO(data)) as z:
        check(
            set(z.namelist()) <= allowed and len(set(z.namelist())) == len(z.namelist())
        )
        check(sum(i.file_size for i in z.infolist()) <= 4 * 1024**2)
        parts = {n: ET.fromstring(z.read(n), forbid_dtd=True) for n in z.namelist()}
    for name in ("_rels/.rels", "xl/_rels/workbook.xml.rels"):
        for rel in parts[name]:
            check(
                "TargetMode" not in rel.attrib
                and ".." not in rel.get("Target", "")
                and ":" not in rel.get("Target", "")
            )
    book = parts["xl/workbook.xml"]
    sheets = book.findall(".//" + NS + "sheet")
    check(
        len(sheets) == 1
        and sheets[0].get("name") == sheet
        and sheets[0].get("state", "visible") == "visible"
    )
    check(
        all(
            x.tag in {NS + "sheets", NS + "bookViews", NS + "workbookPr", NS + "calcPr"}
            for x in book
        )
    )
    for x in book.findall(NS + "calcPr"):
        check(x.get("calcMode", "auto") == "auto" and x.get("iterate", "0") == "0")
    strings = []
    if "xl/sharedStrings.xml" in parts:
        strings = [
            "".join(t.text or "" for t in x.iter(NS + "t"))
            for x in parts["xl/sharedStrings.xml"]
        ]
    ws = parts["xl/worksheets/sheet1.xml"]
    check(
        all(
            n.tag
            in {
                NS + x
                for x in (
                    "sheetViews",
                    "dimension",
                    "sheetFormatPr",
                    "cols",
                    "sheetData",
                    "pageMargins",
                )
            }
            for n in ws
        )
    )
    check(
        all(
            n.get("hidden", "0") in ("0", "false")
            and n.get("zeroHeight", "0") in ("0", "false")
            for n in ws.iter()
        )
    )
    numbers = {}
    labels = {}
    formulas = {}
    styles = {}
    for c in ws.iter(NS + "c"):
        key = c.get("r", "")
        check(re.fullmatch(CELL, key) and key not in styles and len(styles) < 2048)
        styles[key] = c.get("s", "0")
        check(len(c.findall(NS + "v")) <= 1 and len(c.findall(NS + "f")) <= 1)
        check(all(x.tag in {NS + "f", NS + "v"} for x in c))
        f = c.find(NS + "f")
        v = c.findtext(NS + "v")
        if f is not None:
            check(not f.attrib and f.text and c.get("t", "n") == "n")
            formulas[key] = "=" + f.text
            terms(formulas[key])
        if v is None:
            continue
        typ = c.get("t", "n")
        if typ in ("s", "str"):
            if typ == "s":
                check(v.isdigit() and int(v) < len(strings))
            labels[key] = strings[int(v)] if typ == "s" else v
        else:
            check(typ == "n" and re.fullmatch(r"-?[0-9]{1,15}(?:\.0+)?", v))
            numbers[key] = int(Decimal(v))
    check(len(styles) == len(list(ws.iter(NS + "c"))))
    layout = {
        "styles": styles,
        "widths": [
            (n.get("min"), n.get("max"), n.get("width")) for n in ws.iter(NS + "col")
        ],
        "heights": [(n.get("r"), n.get("ht")) for n in ws.iter(NS + "row")],
        "styles_hash": digest(ET.tostring(parts["xl/styles.xml"])),
    }
    return Grid(labels, numbers, formulas, layout)


def analyze(p, plan, grid, values):
    order = valid_recipe(p, plan)
    check(
        grid.labels.get(p.period_cell) == p.period_text
        and grid.labels.get(p.unit_cell) == p.unit
    )
    check(grid.formulas.keys() <= p.targets.keys())
    for cell, row in {**p.inputs, **p.targets}.items():
        check(
            cell[0] != "A"
            and grid.labels.get(chr(ord(cell[0]) - 1) + cell[1:]) == row.label
        )
    issues = []
    for name in p.checks:
        if plan.rules[name].calculate(values)[0] is None:
            issues.append(name)
    for addr, item in p.inputs.items():
        value = values.get(item.field)
        if (
            value is None
            or addr not in grid.numbers
            or Decimal(value) != grid.numbers[addr]
        ):
            issues.append(addr)
    steps = []
    for cell in order:
        target = p.targets[cell]
        expected, why = plan.rules[target.measure].calculate(values)
        if why != "evidence" or expected is None:
            issues.append(cell)
        current = grid.formulas.get(cell)
        observed = grid.numbers.get(cell)
        if current is None:
            problem = "missing formula"
        elif Counter(terms(current)) != Counter(terms(target.formula)):
            problem = "wrong references"
        elif expected != observed:
            problem = "result mismatch"
        else:
            problem = "ok"
        steps.append(
            {
                "cell": cell,
                "actual": current,
                "stored": observed,
                "approved": target.formula,
                "expected": None if expected is None else int(expected),
                "problem": problem,
            }
        )
    status = (
        "hold"
        if issues
        else "clean"
        if all(x["problem"] == "ok" for x in steps)
        else "repair"
    )
    return {"status": status, "issues": issues, "steps": steps}


def unchanged(before, after, targets):
    check(before.labels == after.labels and before.layout == after.layout)
    for attr in ("formulas", "numbers"):
        check(
            {k: v for k, v in getattr(before, attr).items() if k not in targets}
            == {k: v for k, v in getattr(after, attr).items() if k not in targets}
        )
