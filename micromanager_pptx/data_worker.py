"""Local, bounded checks of native slide objects. Never evaluate workbook formulas."""

import io
import posixpath
import re
from decimal import Decimal, InvalidOperation
from zipfile import ZIP_DEFLATED, ZipFile

from defusedxml import ElementTree as safe
from lxml import etree as xml

if __package__:
    from .asset_repair import M, R, relationships, relfile, require
else:
    from asset_repair import M, R, relationships, relfile, require

C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
BOOK_PARTS = {
    "[Content_Types].xml",
    "_rels/.rels",
    "xl/workbook.xml",
    "xl/_rels/workbook.xml.rels",
    "xl/worksheets/sheet1.xml",
    "xl/theme/theme1.xml",
    "xl/styles.xml",
    "xl/sharedStrings.xml",
    "docProps/app.xml",
    "docProps/core.xml",
}


def element(root, path):
    found = root.findall(path)
    require(len(found) == 1, "Unexpected object structure")
    return found[0]


def target(roots, part, rid, kind):
    rel = relationships(roots[relfile(part)])[rid]
    require(
        rel.get("Type") == R[1:-1] + "/" + kind
        and rel.get("TargetMode", "Internal") == "Internal"
    )
    return posixpath.normpath(
        posixpath.join(posixpath.dirname(part), rel.attrib["Target"])
    ).lstrip("/")


def bindings(roots, files, order):
    charts = {}
    books = set()
    for part in order:
        refs = list(roots[part].iter(C + "chart"))
        if not refs:
            continue
        require(len(refs) == 1, "Multiple charts on a slide")
        plot = target(roots, part, refs[0].attrib[R + "id"], "chart")
        require(re.fullmatch(r"ppt/charts/chart\d+\.xml", plot))
        link = element(roots[plot], C + "externalData")
        book = target(roots, plot, link.attrib[R + "id"], "package")
        require(
            book.startswith("ppt/embeddings/")
            and book.endswith(".xlsx")
            and book not in books
        )
        charts[part] = (plot, book)
        books.add(book)
    require(
        books == {n for n in files if n.startswith("ppt/embeddings/")}
        and {p for p, _ in charts.values()}
        == {n for n in files if n.startswith("ppt/charts/") and n.endswith(".xml")},
        "Unmapped embedded object",
    )
    # Reject references to these workbooks from other drawings or objects.
    packages = [
        node
        for part, r in roots.items()
        if part.endswith(".rels")
        for node in r
        if node.get("Type", "").endswith(("/package", "/oleObject"))
    ]
    require(len(packages) == len(books), "Unexpected package reference")
    return charts


def equal_number(value, wanted):
    try:
        return Decimal(value) == Decimal(str(wanted))
    except (InvalidOperation, TypeError):
        return False


def serialize(root):
    return xml.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def workbook(raw, chart, repair, held=None):
    with ZipFile(io.BytesIO(raw)) as z:
        members = z.infolist()
        require(
            len(raw) <= 2 * M
            and len(members) <= len(BOOK_PARTS)
            and len(set(z.namelist())) == len(members)
            and set(z.namelist()) <= BOOK_PARTS
            and sum(m.file_size for m in members) <= 4 * M
            and not any(m.flag_bits & 1 for m in members),
            "Unsupported embedded workbook",
        )
        entries = {m.filename: z.read(m) for m in members}
    nodes = {}
    for n, b in entries.items():
        safe.fromstring(b, forbid_dtd=True)
        node = xml.fromstring(b, xml.XMLParser(resolve_entities=False, no_network=True))
        nodes[n] = node
        if n.endswith(".rels"):
            require(
                all(
                    v.get("TargetMode", "Internal") == "Internal"
                    and re.fullmatch(r"/?[\w./-]+", v.get("Target", ""))
                    and ".." not in v.get("Target", "")
                    and "//" not in v.get("Target", "")
                    for v in node
                )
            )
    require(b"macroenabled" not in entries["[Content_Types].xml"].lower())
    wb = nodes["xl/workbook.xml"]
    sheet = element(wb, f"{X}sheets/{X}sheet")
    rel = relationships(nodes["xl/_rels/workbook.xml.rels"])[sheet.attrib[R + "id"]]
    require(
        sheet.get("name") == "Sheet1"
        and sheet.get("state", "visible") == "visible"
        and rel.get("Target") in ("worksheets/sheet1.xml", "/xl/worksheets/sheet1.xml")
        and rel.get("Type", "").endswith("/worksheet")
        and wb.find(X + "definedNames") is None
    )
    part = "xl/worksheets/sheet1.xml"
    grid = nodes[part]
    require(
        not list(grid.iter(X + "f"))
        and not list(grid.iter(X + "mergeCell"))
        and not any(e.get("hidden") in ("true", "1") for e in grid.iter()),
        "Formula, merge or hidden data",
    )
    cells = {c.attrib["r"]: c for c in grid.iter(X + "c")}
    require(len(cells) == len(list(grid.iter(X + "c"))))
    strings = [
        element(s, X + "t").text
        for s in nodes["xl/sharedStrings.xml"].findall(X + "si")
    ]
    expected = {"A" + str(i): k for i, k in enumerate(chart["categories"], 2)}
    for j, s in enumerate(chart["series"]):
        col = chr(66 + j)
        expected[col + "1"] = s["name"]
        expected.update({col + str(i): v for i, v in enumerate(s["values"], 2)})
    require(cells.keys() == expected.keys(), "Workbook cell map differs")
    changed = []
    for addr, want in expected.items():
        cell = cells[addr]
        v = element(cell, X + "v")
        if isinstance(want, str):
            require(
                cell.get("t") == "s"
                and v.text.isdigit()
                and strings[int(v.text)] == want,
                "Workbook labels differ",
            )
        else:
            require(cell.get("t", "n") == "n", "Unexpected workbook cell type")
            if held is not None and addr in held:
                # A disputed workbook may already disagree with its chart cache.
                require(
                    v.text and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", v.text),
                    "Invalid held number",
                )
                if held[addr] is None:
                    held[addr] = v.text
                require(held[addr] == v.text, "Held workbook value changed")
                continue
            if not equal_number(v.text, want):
                changed.append("workbook." + addr)
                if repair:
                    v.text = str(want)
    if changed and repair:
        entries[part] = serialize(grid)
        out = io.BytesIO()
        with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
            for name, b in entries.items():
                z.writestr(name, b)
        return changed, out.getvalue()
    return changed, None


def check_cache(root, spec, repair):
    plot = element(root, f"{C}chart/{C}plotArea")
    kind = "barChart" if spec["kind"] == "column" else "lineChart"
    group = element(plot, C + kind)
    require(
        sum(str(n.tag).endswith("Chart") for n in plot) == 1
        and len(list(root.iter(C + "ser"))) == len(spec["series"]),
        "Chart type or series count differs",
    )
    if kind == "barChart":
        require(
            element(group, C + "barDir").get("val") == "col"
            and element(group, C + "grouping").get("val") == "clustered"
        )
    else:
        require(element(group, C + "grouping").get("val") == "standard")
    require(
        len(list(root.iter(C + "f"))) == 3 * len(spec["series"]),
        "Extra chart references",
    )
    findings = []
    for j, (series, want) in enumerate(
        zip(group.findall(C + "ser"), spec["series"], strict=True)
    ):
        require(int(element(series, C + "order").get("val")) == j)
        col = chr(66 + j)
        last = len(spec["categories"]) + 1
        for role, ref, formula, values in (
            ("tx", "str", col + "1", [want["name"]]),
            ("cat", "str", f"A2:A{last}", spec["categories"]),
            ("val", "num", f"{col}2:{col}{last}", want["values"]),
        ):
            node = element(series, f"{C}{role}/{C}{ref}Ref")
            expr = element(node, C + "f").text.replace("$", "")
            require(
                expr in ("Sheet1!" + formula, "'Sheet1'!" + formula),
                "Chart formula range differs",
            )
            cache = element(node, C + ref + "Cache")
            points = cache.findall(C + "pt")
            require(
                len(points)
                == len(values)
                == int(element(cache, C + "ptCount").get("val"))
            )
            for i, (pt, v) in enumerate(zip(points, values, strict=True)):
                require(int(pt.get("idx")) == i)
                cell = element(pt, C + "v")
                if role != "val":
                    require(cell.text == v, "Chart labels differ")
                elif not equal_number(cell.text, v):
                    findings.append(f"chart.{col}{i + 2}")
                    if repair:
                        cell.text = str(v)
    return findings


def check_table(table, expected, repair):
    rows = table.findall(A + "tr")
    require(len(rows) == len(expected), "Table height differs")
    require(
        len(table.findall(f"{A}tblGrid/{A}gridCol")) == len(expected[0]),
        "Table grid differs",
    )
    findings = []
    for i, (tr, row) in enumerate(zip(rows, expected, strict=True)):
        require(len(tr.findall(A + "tc")) == len(row), "Table width differs")
        for j, (tc, want) in enumerate(zip(tr.findall(A + "tc"), row, strict=True)):
            require(
                not any(
                    k in tc.attrib for k in ("gridSpan", "rowSpan", "hMerge", "vMerge")
                )
            )
            node = element(tc, f"{A}txBody/{A}p/{A}r/{A}t")
            style = element(tc, f"{A}txBody/{A}p/{A}r/{A}rPr")
            require(
                int(style.get("sz", "0")) >= 1400, "Table type below 14 pt or inherited"
            )
            require(len(list(tc.iter(A + "t"))) == 1 and not list(tc.iter(A + "br")))
            if node.text != want:
                require(i and j, "Table headers or row identities differ")
                require(
                    len(want) <= len(node.text or ""), "Table edit needs a fit check"
                )
                findings.append(f"table.{chr(65 + j)}{i + 1}")
                if repair:
                    node.text = want
    return findings


def inspect_objects(part, spec, roots, files, charts, edits=None):
    # Even quarantined data must pass structure, relationship and safety checks.
    locked = spec.get("locked", False)
    if locked:
        edits = None
    frames = roots[part].findall(f"{P}cSld/{P}spTree/{P}graphicFrame")
    tables = roots[part].findall(
        f"{P}cSld/{P}spTree/{P}graphicFrame/{A}graphic/{A}graphicData/{A}tbl"
    )
    require(
        len(tables) == int(bool(spec.get("table")))
        and (part in charts) == bool(spec.get("chart"))
        and len(frames) == len(tables) + int(part in charts),
        "Object map differs",
    )
    for frame in frames:
        data = element(frame, f"{A}graphic/{A}graphicData")
        require(
            len(data) == 1 and data[0].tag in (A + "tbl", C + "chart"),
            "Unsupported graphic frame",
        )
    findings = []
    if tables:
        findings.extend(check_table(tables[0], spec["table"], edits is not None))
    if part in charts:
        plot, book = charts[part]
        stale = check_cache(roots[plot], spec["chart"], edits is not None)
        wrong, updated = workbook(
            files[book], spec["chart"], edits is not None, spec.get("held_books")
        )
        findings.extend(stale + wrong)
        if edits is not None:
            if stale:
                edits[plot] = serialize(roots[plot])
            if updated:
                edits[book] = updated
    return [] if locked else findings
