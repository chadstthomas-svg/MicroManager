"""Bounded read-only checks of declared measures. No Excel execution or refresh."""

import io
import json
import posixpath
import re
import sys
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import PurePosixPath

from defusedxml import ElementTree as ET
from openpyxl.utils.cell import (
    column_index_from_string,
    get_column_letter,
    range_boundaries,
)

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
ZERO = Decimal(0)


class Hold(ValueError):
    pass


def need(condition, reason="unsupported structure"):
    if not condition:
        raise Hold(reason)


def number(v):
    need(
        isinstance(v, str)
        and re.fullmatch(r"-?\d{1,18}(?:\.\d{1,22})?(?:[Ee][+-]?\d{1,2})?", v),
        "not numeric",
    )
    n = Decimal(v)
    need(abs(n) < 10**17)
    return n


def same(a, b):
    return abs(a - b) <= Decimal("0.000001") and a.quantize(
        Decimal(".0001"), rounding=ROUND_HALF_UP
    ) == b.quantize(Decimal(".0001"), rounding=ROUND_HALF_UP)


def unique(items):
    rows = list(items)
    need(len(rows) == 1, "missing or ambiguous reference")
    return rows[0]


def aggregate(op, values):
    if op == "count":
        return Decimal(sum(x is not None for x in values))
    if op == "countblank":
        return Decimal(sum(x is None for x in values))
    need(
        op in ("sum", "average", "max", "min", "countNums")
        and all(isinstance(x, Decimal) for x in values),
        "missing numeric input",
    )
    if op in ("min", "max", "countNums"):
        return {"min": min, "max": max, "countNums": lambda v: Decimal(len(v))}[op](
            values
        )
    return sum(values, ZERO) / (len(values) if op == "average" else 1)


def reference(sheet, addr, current):
    if current == sheet:
        return addr
    name = (
        sheet
        if re.fullmatch(r"[A-Za-z_][\w.]*", sheet)
        else "'" + sheet.replace("'", "''") + "'"
    )
    return name + "!" + addr


def formula(text, options):
    # Only remove absolute-reference markers from coordinates, never from captions.
    need(text and len(text) <= 512, "missing formula")

    def clean(t):
        parts = re.split(r"""("(?:[^"]|"")*"|'(?:[^']|'')*')""", t)
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"\$?([A-Z]{1,3})\$?([0-9]+)", r"\1\2", parts[i])
        return "".join(parts)

    need(clean(text) in options, "unexpected formula or range")


STRICT_NS = "{http://purl.oclc.org/ooxml/spreadsheetml/main}"
STRICT_REL = "http://purl.oclc.org/ooxml/officeDocument/relationships"


def normalize(el):
    # Translate only strict OOXML element and relationship identifiers, not cell data.
    if el.tag.startswith(STRICT_NS):
        el.tag = NS + el.tag[len(STRICT_NS) :]
        rid = "{" + STRICT_REL + "}id"
        if rid in el.attrib:
            need(RID not in el.attrib)
            el.set(RID, el.attrib.pop(rid))
    elif el.tag.endswith("}Relationship"):
        v = el.get("Type", "")
        if v.startswith(STRICT_REL + "/"):
            el.set("Type", REL + v[len(STRICT_REL) + 1 :])


def nodes(stream):
    for _, el in ET.iterparse(stream, events=("end",), forbid_dtd=True):
        normalize(el)
        yield el


def items(z, path, kind):
    with z.open(path) as f:
        for el in nodes(f):
            if el.tag == NS + kind:
                yield el
                el.clear()


def member_field(cache, index, start):
    fields = cache.find(NS + "cacheFields")
    need(0 <= index < len(fields), "invalid filter index")
    node = fields[index]
    need(
        node.get("formula") is None and node.find(NS + "fieldGroup") is None,
        "derived filter",
    )
    return {"column": get_column_letter(index + start), "field": node.get("name")}


def currency_field(cache, start, op):
    if op in ("count", "countNums"):
        return None
    fields = cache.find(NS + "cacheFields")
    matches = [
        i
        for i, f in enumerate(fields)
        if re.sub(r"[^a-z]", "", f.get("name", "").lower())
        in (
            "currency",
            "currencycode",
            "isocurrency",
            "isocurrencycode",
            "transactioncurrency",
            "localcurrency",
            "ccy",
        )
    ]
    if not matches:
        return None
    return member_field(cache, unique(matches), start)


def verify_currency(values, mask):
    codes = {values[j] for j in mask}
    need(len(codes) == 1, "mixed currencies need review")
    code = next(iter(codes))
    need(isinstance(code, str) and re.fullmatch("[A-Z]{3}", code), "unknown currency")


def rank_spec(pt, cache, start):
    """Support one top/bottom item count, one measure, and a flat row axis."""
    entries = pt.findall(NS + "filters")
    if not entries:
        return None
    f = unique(unique(entries))
    need(
        f.tag == NS + "filter"
        and f.get("type") == "count"
        and f.get("iMeasureFld") == "0"
        and "iMeasureHier" not in f.attrib,
        "unsupported ranking",
    )
    auto = unique(f)
    column = unique(auto)
    top = unique(column)
    need(
        auto.tag == NS + "autoFilter"
        and column.tag == NS + "filterColumn"
        and column.get("colId") == "0"
        and top.tag == NS + "top10"
        and not len(top)
        and top.get("percent", "0") in ("0", "false")
        and top.get("top", "1") in ("0", "1", "true", "false"),
        "unsupported ranking",
    )
    limit = top.get("val", "")
    need(limit.isdigit() and 1 <= int(limit) <= 50, "unsupported rank size")
    i = int(f.get("fld"))
    axis = unique(pt.find(NS + "rowFields"))
    loc = pt.find(NS + "location")
    x, y, right, last = range_boundaries(loc.get("ref"))
    need(
        axis.get("x") == str(i)
        and pt.find(NS + "colFields") is None
        and len(pt.find(NS + "dataFields")) == 1
        and right == x + 1
        and loc.get("firstDataRow") == "1"
        and loc.get("firstDataCol") == "1"
        and pt.get("rowGrandTotals", "1") in ("0", "false")
        and 1 <= last - y <= 100
        and len(pt.find(NS + "rowItems")) == last - y
        and all(r.get("t", "data") == "data" for r in pt.find(NS + "rowItems")),
        "unsupported ranked layout",
    )
    return dict(
        member_field(cache, i, start),
        limit=int(limit),
        direction="bottom" if top.get("top") in ("0", "false") else "top",
        area=loc.get("ref"),
    )


def ranked_rows(spec, groups, measures, mask, op, displayed):
    """Recompute the full set, including every boundary tie, before trusting a cell."""
    totals = {}
    labels = {}
    for j in mask:
        label = groups[j]
        need(
            isinstance(label, str)
            and label.strip()
            and labels.setdefault(label.casefold(), label) == label,
            "ambiguous rank label",
        )
        totals.setdefault(label, []).append(measures[j])
    amounts = {k: aggregate(op, v) for k, v in totals.items()}
    need(
        len(amounts) >= spec["limit"]
        and all(isinstance(v, Decimal) for v in amounts.values())
    )
    descending = spec["direction"] == "top"
    boundary = sorted(amounts.values(), reverse=descending)[spec["limit"] - 1]
    expected = {
        k: v
        for k, v in amounts.items()
        if (v >= boundary if descending else v <= boundary)
    }
    need(
        len(displayed) == len(expected) and {k for k, _ in displayed} == set(expected),
        "rank membership differs",
    )
    need(
        all(isinstance(v, Decimal) and same(expected[k], v) for k, v in displayed),
        "rank amount differs",
    )
    return [expected[k] for k, _ in displayed]


def saved_filters(pt, cache, start, rank=None):
    """Resolve Excel page and item indexes through the cache, never the rendered labels."""
    need(rank_spec(pt, cache, start) == rank, "filter differs from approval")
    pages = {}
    for x in pt.findall(NS + "pageFields/" + NS + "pageField"):
        i = int(x.get("fld"))
        need(i not in pages)
        pages[i] = x.get("item")
    fields = pt.find(NS + "pivotFields")
    need(fields is not None and all(0 <= i < len(fields) for i in pages))
    out = []
    for i, f in enumerate(fields):
        items = f.findall(NS + "items/" + NS + "item")
        hidden = any(x.get("h") in ("1", "true") for x in items)
        if not hidden and i not in pages:
            continue
        need(len(out) < 4 and len(items) <= 260, "large filter")
        spec = member_field(cache, i, start)
        shared = cache.find(NS + "cacheFields")[i].find(NS + "sharedItems")
        need(shared is not None and len(shared) > 0, "filter labels missing")
        labels = [x.get("v") for x in shared if x.tag == NS + "s"]
        need(
            len(labels) == len(shared)
            and all(labels)
            and len({x.casefold() for x in labels}) == len(labels),
            "ambiguous filter labels",
        )
        selected = pages.get(i)
        if selected is not None:
            need(
                not hidden and selected.isdigit() and int(selected) < len(items),
                "conflicting filter modes",
            )
        seen = set()
        allowed = []
        for pos, item in enumerate(items):
            if item.get("t", "data") == "default":
                continue
            need(
                item.get("x", "").isdigit() and item.get("t", "data") == "data",
                "unsupported filter item",
            )
            j = int(item.get("x"))
            need(
                j < len(labels)
                and j not in seen
                and item.get("m", "0") in ("0", "false"),
                "invalid filter item",
            )
            seen.add(j)
            if item.get("h", "0") in ("0", "false") and (
                selected is None or int(selected) == pos
            ):
                allowed.append(labels[j])
        need(len(seen) == len(labels) and allowed, "incomplete filter")
        out.append(dict(spec, members=sorted(allowed)))
    return out


def match_records(rows, recorded):
    need(
        len(recorded) == len(rows)
        and all(
            a == b
            or (
                isinstance(a, Decimal)
                and isinstance(b, Decimal)
                and abs(a - b) < Decimal("0.000000001")
            )
            for a, b in zip(rows, recorded)
        ),
        "cache disagrees with source",
    )


class Package:
    def __init__(self, z):
        self.z = z
        names = z.namelist()
        need(0 < len(names) <= 2048 and len(set(names)) == len(names))
        need(sum(i.file_size for i in z.infolist()) <= 96 * 1024**2)
        need(
            not any(
                n.lower().endswith("vbaproject.bin")
                or n.startswith("xl/externalLinks/")
                for n in names
            )
        )
        self.book = "xl/workbook.xml"
        self.w = self.xml(self.book)
        self.sheets = {}
        for sheet in self.w.find(NS + "sheets"):
            name = sheet.get("name")
            need(name not in self.sheets)
            if sheet.get("state", "visible") == "visible":
                self.sheets[name] = self.link(self.book, "worksheet", sheet.get(RID))

    def xml(self, path):
        need(self.z.getinfo(path).file_size <= 5 * 1024**2)
        root = ET.fromstring(self.z.read(path), forbid_dtd=True)
        for x in root.iter():
            normalize(x)
        return root

    def links(self, part, kind, rid=None):
        base = PurePosixPath(part)
        path = (base.parent / "_rels" / (base.name + ".rels")).as_posix()
        if path not in self.z.namelist():
            return
        for r in self.xml(path):
            if r.get("Type") == REL + kind and (rid is None or r.get("Id") == rid):
                target = r.get("Target", "")
                need(
                    target
                    and ":" not in target
                    and "\\" not in target
                    and r.get("TargetMode", "Internal") == "Internal"
                )
                member = posixpath.normpath(
                    posixpath.join(str(base.parent), target)
                ).lstrip("/")
                need(member.startswith("xl/") and member in self.z.namelist())
                yield member

    def link(self, part, kind, rid=None):
        return unique(self.links(part, kind, rid))


class Book(Package):
    def __init__(self, z, scope):
        super().__init__(z)
        self.scope = scope
        self.fields = scope["fields"]
        self.sheet = scope["source"]
        self.table = scope["table"]
        self.start, top, self.end, self.last = range_boundaries(scope["area"])
        need(
            top == 1 and 2 <= self.last <= 50001 and 1 <= self.start <= self.end <= 256
        )
        need(self.sheet in self.sheets, "source not visible")
        if self.table:
            t = unique(
                x
                for x in (
                    self.xml(p) for p in self.links(self.sheets[self.sheet], "table")
                )
                if x.get("displayName") == self.table
            )
            need(
                t.get("ref") == scope["area"]
                and t.get("totalsRowCount", "0") == "0"
                and t.get("headerRowCount", "1") == "1",
                "table range changed",
            )
            self.columns = [x.get("name") for x in t.find(NS + "tableColumns")]
        self.strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            for s in items(z, "xl/sharedStrings.xml", "si"):
                self.strings.append("".join(t.text or "" for t in s.iter(NS + "t")))
                need(len(self.strings) <= 400000)
        self.cells = {}
        self.hidden = set()
        self.unsafe = set()
        self.loaded = set()
        self.cache = {}
        self.pivots = {}
        self.done = {}
        self.reasons = {}
        self.active = set()
        self.cols = {p["column"] for p in self.fields.values() if p["column"]}
        self.facts = {}
        self.cols.update(
            p["currency"]["column"] for p in self.fields.values() if p.get("currency")
        )
        self.cols.update(
            p["rank"]["column"] for p in self.fields.values() if p.get("rank")
        )
        self.cols.update(
            x["column"]
            for v in self.fields.values()
            for k in ("filters", "groups")
            for x in v.get(k, [])
        )
        self.read(self.sheet)

    def read(self, sheet):
        if sheet in self.loaded:
            return
        need(sheet in self.sheets, "sheet not visible")
        addresses = {p["cell"] for p in self.fields.values() if p["sheet"] == sheet}
        for probe in self.fields.values():
            if probe["sheet"] == sheet and probe.get("rank"):
                left, head, right, end = range_boundaries(probe["rank"]["area"])
                need(right == left + 1 and 1 <= end - head <= 100)
                addresses.update(
                    get_column_letter(c) + str(r)
                    for r in range(head + 1, end + 1)
                    for c in (left, right)
                )
        selected = {
            column_index_from_string(re.match(r"[A-Z]+", a)[0]) for a in addresses
        }
        if sheet == self.sheet:
            selected.update(column_index_from_string(c) for c in self.cols)
        hidden = set()
        seen = 0
        with self.z.open(self.sheets[sheet]) as f:
            for el in nodes(f):
                if el.tag == NS + "col" and el.get("hidden") in ("1", "true"):
                    hidden.update(
                        i
                        for i in selected
                        if int(el.get("min")) <= i <= int(el.get("max"))
                    )
                if el.tag == NS + "sheetFormatPr" and el.get("zeroHeight") in (
                    "1",
                    "true",
                ):
                    self.unsafe.add(sheet)
                if el.tag != NS + "row":
                    continue
                row = int(el.get("r"))
                seen += len(el)
                need(seen <= 1300000)
                if el.get("hidden") in ("1", "true"):
                    self.hidden.add((sheet, row))
                for cell in el.iter(NS + "c"):
                    addr = cell.get("r")
                    col = addr.rstrip("0123456789")
                    if addr not in addresses and not (
                        sheet == self.sheet and col in self.cols and row <= self.last
                    ):
                        continue
                    need(addr == col + str(row) and (sheet, addr) not in self.cells)
                    value = cell.findtext(NS + "v")
                    exp = cell.find(NS + "f")
                    kind = cell.get("t", "n")
                    if kind == "s":
                        need(value and value.isdigit())
                        value = self.strings[int(value)]
                    elif kind == "n" and value is not None:
                        value = number(value)
                    else:
                        need(value is None or kind == "str", "unsupported cell")
                        need(kind != "inlineStr")
                    self.cells[sheet, addr] = (
                        value,
                        None if exp is None else (exp.text or ""),
                    )
                el.clear()
        if hidden:
            self.unsafe.add(sheet)
        self.loaded.add(sheet)

    def series(self, p):
        col = p["column"]
        idx = column_index_from_string(col) - self.start
        need(0 <= idx <= self.end - self.start and self.sheet not in self.unsafe)
        need(
            self.cells.get((self.sheet, col + "1")) == (p["field"], None),
            "source heading changed",
        )
        if self.table:
            need(self.columns[idx] == p["field"])
        data = []
        for row in range(2, self.last + 1):
            need((self.sheet, row) not in self.hidden, "hidden source rows")
            value, f = self.cells.get((self.sheet, col + str(row)), (None, None))
            need(f is None, "computed source needs review")
            data.append(value)
        return idx, data

    def records(self, part, cache):
        if part not in self.cache:
            path = self.link(part, "pivotCacheRecords")
            fields = cache.find(NS + "cacheFields")
            shared = {}
            values = {}
            for col in self.cols:
                i = column_index_from_string(col) - self.start
                need(0 <= i < len(fields))
                node = fields[i].find(NS + "sharedItems")
                shared[i] = list(node) if node is not None else []
                values[i] = []
            for r in items(self.z, path, "r"):
                for i, targets in values.items():
                    n = r[i]
                    if n.tag == NS + "x":
                        need(n.get("v", "").isdigit())
                        n = shared[i][int(n.get("v"))]
                    val = n.get("v")
                    targets.append(number(val) if n.tag == NS + "n" else val)
                    need(len(targets) <= 50000)
            self.cache[part] = values
        return self.cache[part]

    def pivot(self, key, p):
        sheet = p["sheet"]
        path = unique(
            path
            for path in self.links(self.sheets[sheet], "pivotTable")
            if self.xml(path).get("name") == p["pivot"]
        )
        pt = self.xml(path)
        rank = p.get("rank")
        need(rank or pt.find(NS + "filters") is None, "filtered pivot")
        if not rank and pt.find(NS + "rowFields") is not None:
            need(pt.get("colGrandTotals", "1") not in ("0", "false"))
            need(pt.get("rowGrandTotals", "1") not in ("0", "false"))
        cell = pt.find(NS + "location").get("ref")
        start, top, last, bottom = range_boundaries(cell)
        if not rank and pt.find(NS + "rowFields") is None:
            need(bottom == top + 1, "not a scalar pivot")
        idx, rows = self.series(p)
        part = self.link(path, "pivotCacheDefinition")
        cache = self.xml(part)
        source = cache.find(NS + "cacheSource")
        need(source.get("type") == "worksheet", "external cache")
        fields = list(pt.find(NS + "dataFields"))
        pos, df = unique(
            (j, x)
            for j, x in enumerate(fields)
            if int(x.get("fld")) == idx and x.get("subtotal", "sum") == p["op"]
        )
        need(
            df.get("showDataAs", "normal") == "normal"
            and df.get("numFmtId", "0").isdigit()
        )
        need(
            pt.get("dataOnRows", "0") in ("0", "false")
            and (
                pt.find(NS + "colFields") is None
                or all(c.get("x") == "-2" for c in pt.find(NS + "colFields"))
            ),
            "unsupported pivot layout",
        )
        if rank:
            c, r, _, _ = range_boundaries(p["cell"])
            need(c == last and top < r <= bottom, "outside ranked evidence")
        else:
            need(
                p["cell"]
                == get_column_letter(last - len(fields) + 1 + pos) + str(bottom),
                "not a grand total",
            )
        ptr = unique(
            v
            for v in self.w.iter(NS + "pivotCache")
            if v.get("cacheId") == pt.get("cacheId")
        )
        need(self.link(self.book, "pivotCacheDefinition", ptr.get(RID)) == part)
        src = source.find(NS + "worksheetSource")
        if src.get("name"):
            need(self.table and src.get("name") == self.table, "different source table")
        else:
            need(
                src.get("sheet") == self.sheet and src.get("ref") == self.scope["area"],
                "different source range",
            )
        need(int(cache.get("recordCount")) == len(rows), "row count changed")
        item = cache.find(NS + "cacheFields")[idx]
        need(
            item.get("name") == p["field"] and item.get("formula") is None,
            "different measure",
        )
        filters = saved_filters(pt, cache, self.start, rank)
        need(filters == p.get("filters", []), "filter differs from approval")
        records = self.records(part, cache)
        match_records(rows, records[idx])
        mask = list(range(len(rows)))
        for spec in filters:
            i, col = self.series(spec)
            match_records(col, records[i])
            need(all(isinstance(v, str) for v in col), "non-text filter")
            mask = [j for j in mask if col[j] in spec["members"]]
        need(mask, "empty selection")
        currency = currency_field(cache, self.start, p["op"])
        need(currency == p.get("currency"), "unapproved currency field")
        if currency:
            i, codes = self.series(currency)
            match_records(codes, records[i])
            verify_currency(codes, mask)
        if rank:
            i, labels = self.series(rank)
            match_records(labels, records[i])
            displayed = []
            for y in range(top + 1, bottom + 1):
                need((sheet, y) not in self.hidden, "hidden rank member")
                pair = []
                for col in (start, last):
                    v, expr = self.cells[sheet, get_column_letter(col) + str(y)]
                    need(expr is None, "computed rank display")
                    pair.append(v)
                displayed.append(pair)
            values = ranked_rows(rank, labels, rows, mask, p["op"], displayed)
            return values[r - top - 1]
        axes = {int(x.get("x")) for x in pt.findall(NS + "rowFields/" + NS + "field")}
        self.facts[key] = (part, cache, rows, mask, axes, p["op"])
        self.pivots[key] = (
            sheet,
            get_column_letter(start) + str(top),
            {df.get("name"), p["field"]},
        )
        return aggregate(p["op"], [rows[i] for i in mask])

    def get_forms(self, key, sheet):
        name, addr, labels = self.pivots[key]
        return {
            'GETPIVOTDATA("' + v + '",' + reference(name, addr, sheet) + ")"
            for v in labels
            if v and '"' not in v
        }

    def selected_rows(self, key, conditions):
        part, cache, rows, mask, axes, op = self.facts[key]
        suffix = ""
        for spec in conditions:
            i, data = self.series(spec)
            need(
                i in axes
                and member_field(cache, i, self.start)["field"] == spec["field"],
                "unbound group",
            )
            match_records(data, self.records(part, cache)[i])
            name = spec["field"]
            value = spec["member"]
            need(
                '"' not in name + value and all(isinstance(v, str) for v in data),
                "non-text group",
            )
            need(
                {v for v in data if v.casefold() == value.casefold()} == {value},
                "ambiguous group",
            )
            mask = [j for j in mask if data[j] == value]
            suffix += ',"' + name + '","' + value + '"'
        need(mask, "empty group")
        return suffix, aggregate(op, [rows[j] for j in mask])

    def grouped(self, p, text):
        terms = []
        values = []
        for pos, key in enumerate(p["inputs"]):
            where = [x for x in p["groups"] if x["term"] == pos]
            suffix, value = self.selected_rows(key, where)
            terms.append(
                {t[:-1] + suffix + ")" for t in self.get_forms(key, p["sheet"])}
            )
            values.append(value)
        if len(terms) == 1:
            formula(text, terms[0])
            return values[0]
        formula(text, {a + "/" + b for a in terms[0] for b in terms[1]})
        need(values[1] != 0, "undefined ratio")
        return values[0] / values[1]

    def conditional(self, p, text):
        need(self.table)
        info = p["groups"][0]
        _, data = self.series(info)
        value = info["member"]
        need(
            all(isinstance(x, str) and x.isascii() for x in data)
            and value.isascii()
            and re.fullmatch("[A-Za-z0-9 -]+", value),
            "unsupported criteria",
        )
        ref = self.table + "[" + info["field"] + "]"
        test = ref + ',"' + value + '"'
        selected = [i for i, x in enumerate(data) if x.lower() == value.lower()]
        if p["op"] == "countif":
            formula(text, {"COUNTIF(" + test + ")"})
            return Decimal(len(selected))
        _, numbers = self.series(p)
        formula(text, {"SUMIFS(" + self.table + "[" + p["field"] + "]," + test + ")"})
        return aggregate("sum", [numbers[i] for i in selected])

    def calculate(self, key, p, text):
        sheet = p["sheet"]
        deps = p["inputs"]
        op = p["op"]
        if op in ("countif", "sumifs"):
            return self.conditional(p, text)
        if p["pivot"]:
            need(not deps and text is None, "pivot cell is a formula")
            return self.pivot(key, p)
        if op in ("sum", "count", "countblank", "rows", "average", "max", "min"):
            need(not deps)
            _, data = self.series(p)
            col = p["column"]
            func = "COUNTA" if op == "count" else op.upper()
            ref = reference(self.sheet, col + "2:" + col + str(self.last), sheet)
            options = {func + "(" + ref + ")"}
            if self.table:
                options.add(func + "(" + self.table + "[" + p["field"] + "])")
                if op == "rows":
                    options.add("ROWS(" + self.table + "[])")
            formula(text, options)
            return Decimal(len(data)) if op == "rows" else aggregate(op, data)
        if op == "named":
            need(not deps and p["name"])
            _, data = self.series(p)
            col = p["column"]
            name = unique(
                n for n in self.w.iter(NS + "definedName") if n.get("name") == p["name"]
            )
            need(
                name.get("localSheetId") is None
                and name.get("hidden", "0") in ("0", "false")
            )
            formula(
                name.text,
                {reference(self.sheet, col + "2:" + col + str(self.last), "")},
            )
            formula(text, {"SUM(" + p["name"] + ")"})
            return aggregate("sum", data)
        need(len(deps) == (1 if op in ("get", "link") else 2))
        numbers = [self.value(k) for k in deps]
        need(None not in numbers, "unverified dependency")
        if p.get("groups"):
            return self.grouped(p, text)
        refs = [
            reference(self.fields[x]["sheet"], self.fields[x]["cell"], sheet)
            for x in deps
        ]
        if op == "sumifs_difference":
            first, second = (self.fields[k] for k in deps)
            need(self.table and first["op"] == second["op"] == "sum")
            need(
                all(
                    "]" not in v["field"] and "[" not in v["field"]
                    for v in (first, second, p)
                )
            )
            _, categories = self.series(p)
            _, amounts = self.series(second)
            need(all(isinstance(c, str) and c.isascii() for c in categories))

            def field(v):
                return self.table + "[" + v["field"] + "]"

            a = "SUM(" + field(first) + ")"
            b = (
                "SUMIFS("
                + field(second)
                + ","
                + field(p)
                + ',"'
                + p["criterion"]
                + '")'
            )
            formula(
                text,
                {
                    a + left + "-" + right + b
                    for left in ("", " ", "  ")
                    for right in ("", " ", "  ")
                },
            )
            return numbers[0] - sum(
                (
                    v
                    for c, v in zip(categories, amounts, strict=True)
                    if c.lower() == p["criterion"].lower()
                ),
                ZERO,
            )
        if op == "get":
            formula(text, self.get_forms(deps[0], sheet))
            return numbers[0]
        if op == "link":
            formula(text, {refs[0]})
            return numbers[0]
        if op == "getratio":
            expressions = {
                a + "/" + b
                for a in self.get_forms(deps[0], sheet)
                for b in self.get_forms(deps[1], sheet)
            }
        elif op == "ifratio":
            expressions = {"IFERROR(" + "/".join(refs) + ",0)"}
        elif op == "ratio":
            expressions = {"/".join(refs)}
        else:
            raise Hold("unsupported calculation")
        formula(text, expressions)
        need(numbers[1] != 0, "undefined ratio")
        return numbers[0] / numbers[1]

    def value(self, key):
        if key in self.done:
            return self.done[key]
        need(key not in self.active, "cycle")
        self.active.add(key)
        result = None
        try:
            p = self.fields[key]
            sheet = p["sheet"]
            self.read(sheet)
            need(
                sheet not in self.unsafe
                and (sheet, range_boundaries(p["cell"])[1]) not in self.hidden,
                "hidden result",
            )
            stored, text = self.cells[sheet, p["cell"]]
            value = self.calculate(key, p, text)
            need(
                isinstance(stored, Decimal) and same(stored, value),
                "saved result differs",
            )
            result = value
            self.reasons[key] = "verified"
        except Hold as e:
            self.reasons[key] = str(e)
        except (
            KeyError,
            ValueError,
            IndexError,
            TypeError,
            AttributeError,
            ArithmeticError,
        ):
            self.reasons[key] = "unsupported evidence"
        finally:
            self.active.remove(key)
        self.done[key] = result
        return result


def inspect(raw, scope):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        x = Book(z, scope)
        for k in x.fields:
            x.value(k)
        return {
            k: {
                "value": format(
                    v.quantize(Decimal(".0000000001"), rounding=ROUND_HALF_UP), "f"
                )
                if v is not None
                else None,
                "check": x.reasons[k],
            }
            for k, v in x.done.items()
        }


if __name__ == "__main__":
    plan = json.loads(sys.stdin.buffer.readline(131072))
    data = sys.stdin.buffer.read(16 * 1024**2 + 1)
    need(len(data) <= 16 * 1024**2)
    print(json.dumps(inspect(data, plan)))
