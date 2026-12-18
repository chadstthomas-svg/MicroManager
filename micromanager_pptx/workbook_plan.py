"""Propose read-only verification plans from pinned workbook structure.

A proposal has no grant, signature, customer vocabulary or authority to send text.
"""

import argparse
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

from openpyxl.utils.cell import get_column_letter, range_boundaries

from .book_worker import (
    NS,
    Hold,
    Package,
    currency_field,
    items,
    member_field,
    need,
    rank_spec,
    saved_filters,
    unique,
)
from .lifecycle import digest, snapshot
from .workbook_gate import WorkbookScope

ADDRESS = r"(?:(?:'((?:''|[^'])+)'|([A-Za-z_][\w.]*))!)?(\$?[A-Z]{1,3}\$?[1-9]\d{0,5})"
GET = r'GETPIVOTDATA\("([^"]+)",(' + ADDRESS + r')((?:,"[^"]+","[^"]+")*)\)'


def location(text, current):
    match = re.fullmatch(ADDRESS, text)
    need(match, "unsupported reference")
    a, b, cell = match.groups()
    return (a.replace("''", "'") if a else b or current, cell.replace("$", ""))


def coordinates(sheet, cell):
    return {"sheet": sheet, "cell": cell}


class Discovery(Package):
    def __init__(self, z):
        super().__init__(z)
        self.tables = {}
        self.pivots = {}
        self.calls = {}
        self.formulas = {}
        self.skipped = []
        for sheet, path in self.sheets.items():
            for part in self.links(path, "table"):
                table = self.xml(part)
                name = table.get("displayName")
                need(name and name not in self.tables, "duplicate table")
                self.tables[name] = (
                    sheet,
                    table.get("ref"),
                    [c.get("name") for c in table.find(NS + "tableColumns")],
                )
        for sheet, path in self.sheets.items():
            for part in self.links(path, "pivotTable"):
                try:
                    self.index(sheet, part)
                except (
                    Hold,
                    ValueError,
                    TypeError,
                    IndexError,
                    KeyError,
                    AttributeError,
                ):
                    self.skipped.append({"sheet": sheet, "reason": "unsupported pivot"})
        need(len(self.pivots) <= 2048, "too many pivot measures")

    def index(self, sheet, part):
        pt = self.xml(part)
        cache = self.xml(self.link(part, "pivotCacheDefinition"))
        source = cache.find(NS + "cacheSource")
        need(source.get("type") == "worksheet", "external cache")
        loc = source.find(NS + "worksheetSource")
        table = loc.get("name", "")
        if table:
            name, area, _ = self.tables[table]
        else:
            name, area = loc.get("sheet"), loc.get("ref")
        need(name in self.sheets and area, "unknown source")
        start, top, end, bottom = range_boundaries(area)
        need(top == 1 and 2 <= bottom <= 50001 and end <= 256)
        first, y, last, final = range_boundaries(pt.find(NS + "location").get("ref"))
        fields = list(pt.find(NS + "dataFields"))
        rank = rank_spec(pt, cache, start)
        filters = saved_filters(pt, cache, start, rank)
        for pos, df in enumerate(fields):
            i = int(df.get("fld"))
            if i + start > end:
                continue
            column = member_field(cache, i, start)
            cell = get_column_letter(last - len(fields) + 1 + pos) + str(final)
            key = sheet, cell
            probe = dict(
                sheet=sheet,
                cell=cell,
                pivot=pt.get("name"),
                op=df.get("subtotal", "sum"),
                filters=filters,
                currency=currency_field(cache, start, df.get("subtotal", "sum")),
                **column,
            )
            candidate = (probe, (name, area, table), cache)
            if rank:
                for row in range(y + 1, final + 1):
                    addr = get_column_letter(last) + str(row)
                    self.pivots.setdefault((sheet, addr), []).append(
                        (dict(probe, cell=addr, rank=rank), candidate[1], cache)
                    )
                continue
            self.pivots.setdefault(key, []).append(candidate)
            for label in {df.get("name"), column["field"]}:
                self.calls.setdefault(
                    (sheet, get_column_letter(first) + str(y), label), []
                ).append(key)

    def expressions(self, sheet):
        if sheet not in self.formulas:
            need(sheet in self.sheets, "hidden worksheet")
            formulas = {}
            for c in items(self.z, self.sheets[sheet], "c"):
                f = c.find(NS + "f")
                if f is not None and f.text and len(f.text) <= 512:
                    need(c.get("r") not in formulas and len(formulas) < 100000)
                    formulas[c.get("r")] = f.text
            self.formulas[sheet] = formulas
        return self.formulas[sheet]

    def propose(self, targets):
        need(0 < len(targets) <= 24)
        requested = {location(v, None): k for k, v in targets.items()}
        need(
            len(requested) == len(targets)
            and all(sheet in self.sheets for sheet, _ in requested),
            "ambiguous targets",
        )
        probes = {}
        areas = set()
        pending = set()

        def resolve(pos):
            if pos not in requested:
                need(len(requested) < 24, "too many dependencies")
                n = len(requested)
                while "dep" + str(n) in requested.values():
                    n += 1
                requested[pos] = "dep" + str(n)
            key = requested[pos]
            if key in probes:
                return key
            need(pos not in pending, "cyclic reference")
            pending.add(pos)
            sheet, cell = pos
            if pos in self.pivots:
                probe, source, _ = unique(self.pivots[pos])
                areas.add(source)
            else:
                expr = self.expressions(sheet).get(cell)
                need(expr, "no visible supported formula or pivot total")
                probe = self.formula(expr, sheet, cell, areas, resolve)
            probes[key] = probe
            pending.remove(pos)
            return key

        for pos in list(requested):
            resolve(pos)
        sheet, area, table = unique(areas)
        scope = WorkbookScope.model_validate(
            {
                "authorization": "0" * 64,
                "journal": "0" * 64,
                "source": sheet,
                "area": area,
                "table": table,
                "fields": probes,
            }
        )
        return scope.model_dump(exclude={"authorization", "journal", "origins"})

    def formula(self, expr, sheet, cell, areas, resolve):
        addr = coordinates(sheet, cell)

        def ref(raw):
            return resolve(location(raw, sheet))

        if expr.startswith("GETPIVOTDATA("):
            parts = re.fullmatch("(" + GET + ")" + r"(?:/(" + GET + "))?", expr)
            # Split only after the closing parenthesis, outside field names.
            need(parts, "unrecognized pivot formula")
            left = re.match(GET, expr)
            terms = [left]
            if left.end() != len(expr):
                terms.append(re.fullmatch(GET, expr[left.end() + 1 :]))
            deps = []
            groups = []
            for j, m in enumerate(terms):
                name, anchor = m[1], location(m[2], sheet)
                target = unique(self.calls.get((*anchor, name), []))
                deps.append(resolve(target))
                _, (_, area, _), cache = unique(self.pivots[target])
                for field, value in re.findall(r',"([^"]+)","([^"]+)"', m[6]):
                    k = unique(
                        i
                        for i, x in enumerate(cache.find(NS + "cacheFields"))
                        if x.get("name") == field
                    )
                    groups.append(
                        dict(
                            member_field(cache, k, range_boundaries(area)[0]),
                            term=j,
                            member=value,
                        )
                    )
            return dict(
                addr,
                op="get" if len(deps) == 1 else "getratio",
                inputs=deps,
                groups=groups,
            )
        if re.fullmatch(ADDRESS, expr):
            return dict(addr, op="link", inputs=[ref(expr)])
        guarded = expr.startswith("IFERROR(") and expr.endswith(",0)")
        bare = expr[8:-3] if guarded else expr
        ratio = re.fullmatch("(" + ADDRESS + ")/(" + ADDRESS + ")", bare)
        if ratio:
            return dict(
                addr,
                op="ifratio" if guarded else "ratio",
                inputs=[ref(ratio[1]), ref(ratio[5])],
            )
        m = re.fullmatch(
            r'(COUNTA|COUNTBLANK|ROWS|SUM|AVERAGE|MAX|MIN|COUNTIF|SUMIFS)\((\w+)\[([^\]]*)\](?:,(\w+)\[([^\]]+)\])?(?:,"([^"]+)")?\)',
            expr,
        )
        need(m, "unsupported formula")
        func, table, field, other, condition, value = m.groups()
        name, area, names = self.tables[table]
        areas.add((name, area, table))

        def col(label):
            index = unique(i for i, x in enumerate(names) if x == label)
            return get_column_letter(range_boundaries(area)[0] + index)

        if not field and func == "ROWS":
            field = names[0]
        groups = []
        if func in ("SUMIFS", "COUNTIF"):
            need(
                value
                and (
                    (func == "SUMIFS" and other == table)
                    or (func == "COUNTIF" and not other)
                )
            )
            groups.append(
                {
                    "column": col(condition or field),
                    "field": condition or field,
                    "member": value,
                }
            )
        else:
            need(not value and not condition)
        return dict(
            addr,
            op="count" if func == "COUNTA" else func.lower(),
            column=col(field),
            field=field,
            groups=groups,
        )


def propose(data, expected_sha256, targets=None):
    """Return a scope draft or inventory for a local administrator. Never signs."""
    need(
        0 < len(data) <= 16 * 1024**2 and digest(data) == expected_sha256,
        "unapproved input",
    )
    with ZipFile(io.BytesIO(data)) as z:
        package = Discovery(z)
        choices = [coordinates(*k) for k, v in package.pivots.items() if len(v) == 1]
        result = {
            "sha256": expected_sha256,
            "pivots": choices,
            "skipped": package.skipped,
        }
        if targets is not None:
            result["scope"] = package.propose(targets)
        return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("sha256")
    cli.add_argument(
        "--targets",
        type=Path,
        help="Local JSON object mapping labels to sheet addresses",
    )
    args = cli.parse_args()
    need(args.file.suffix.lower() == ".xlsx")
    targets = None
    if args.targets:
        targets = json.loads(snapshot(args.targets.parent, args.targets.name))
        need(
            isinstance(targets, dict)
            and all(isinstance(v, str) for v in targets.values())
        )
    print(
        json.dumps(
            propose(snapshot(args.file.parent, args.file.name), args.sha256, targets),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
