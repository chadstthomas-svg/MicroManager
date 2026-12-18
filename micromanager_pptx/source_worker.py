"""Offline extraction and per-cell reconciliation for ordinary PowerPoint packages."""

import csv
import io
import re
from collections import Counter
from decimal import Decimal
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile

from defusedxml import ElementTree as safe

if __package__:
    from .asset_portability import picture_nodes
    from .asset_repair import M, image_path, package, require, sha
    from .brief_worker import check, index, text_nodes
    from .data_worker import A, C, P, bindings, element
    from .source_rules import (
        FIELDS,
        cell,
        check_relations,
        headers,
        label,
        narrative,
        profile,
    )
else:
    from asset_portability import picture_nodes
    from asset_repair import M, image_path, package, require, sha
    from brief_worker import check, index, text_nodes
    from data_worker import A, C, P, bindings, element
    from source_rules import (
        FIELDS,
        cell,
        check_relations,
        headers,
        label,
        narrative,
        profile,
    )


def numeric(raw):
    value = str(raw).strip()
    require(
        re.fullmatch(r"-?(?:0|[1-9][0-9]{0,10})(?:\.[0-9]{1,4})?", value),
        "Expected a bounded plain decimal",
    )
    number = Decimal(value)
    require(abs(number) <= 10**10, "Out of range value")
    return number


def sheet_rows(data):
    """Only a small single data sheet of literal values is supported."""
    from openpyxl import load_workbook

    with ZipFile(io.BytesIO(data)) as archive:
        parts = archive.infolist()
        require(
            len(parts) <= 32
            and len({p.filename.casefold() for p in parts}) == len(parts)
            and sum(p.file_size for p in parts) <= 8 * M,
            "Workbook size or duplicate entries",
        )
        require("xl/worksheets/sheet1.xml" in archive.namelist(), "Missing data sheet")
        for p in parts:
            require(
                re.fullmatch(
                    r"(?:docProps/(?:app|core)\.xml|\[Content_Types\]\.xml|_rels/\.rels|xl/(?:_rels/workbook\.xml\.rels|(?:workbook|styles|sharedStrings|theme/theme1|worksheets/sheet1)\.xml))",
                    p.filename,
                ),
                "Workbook must be a plain single-sheet export",
            )
            try:
                root = safe.fromstring(archive.read(p), forbid_dtd=True)
            except ParseError as exc:
                raise ValueError("Invalid worksheet XML") from exc
            for el in root.iter():
                require(
                    el.get("TargetMode", "Internal") == "Internal"
                    and "macroenabled" not in el.get("ContentType", "").lower()
                    and el.tag.split("}")[-1]
                    not in {
                        "f",
                        "mergeCell",
                        "definedName",
                        "externalReference",
                        "hyperlink",
                    }
                    and el.get("hidden", "0") in ("0", "false")
                    and el.get("zeroHeight", "0") in ("0", "false"),
                    "Active, hidden or merged workbook data",
                )
            if p.filename == "xl/worksheets/sheet1.xml":
                rows = root.findall(".//{*}row")
                require(
                    2 <= len(rows) <= 4097
                    and all(
                        r.get("r") == str(i)
                        and [v.get("r") for v in r.findall("{*}c")]
                        == [f"{col}{i}" for col in "ABCDEF"]
                        for i, r in enumerate(rows, 1)
                    ),
                    "Expected a rectangular six-column sheet",
                )
    wb = load_workbook(
        io.BytesIO(data), read_only=True, data_only=False, keep_links=False
    )
    try:
        require(
            len(wb.sheetnames) == 1 and wb.active.sheet_state == "visible",
            "Expected one visible sheet",
        )
        sheet = wb.active
        sheet.reset_dimensions()
        return list(sheet.iter_rows(max_row=len(rows), max_col=6, values_only=True))
    finally:
        wb.close()


def observations(name, data, aliases=None):
    if name.lower().endswith(".xlsx"):
        rows = sheet_rows(data)
    else:
        try:
            rows = list(
                csv.reader(
                    io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
                )
            )
        except csv.Error as exc:
            raise ValueError("CSV syntax") from exc
    require(2 <= len(rows) <= 4097, "Use 1 to 4096 rows")
    names = headers(rows[0], aliases or {})
    seen = set()
    for row in rows[1:]:
        require(len(row) == 6, "Uneven source rows")
        obs = dict(zip(names, row, strict=True))
        key = tuple(label(obs[k]) for k in FIELDS[:-1])
        require(key not in seen, "Duplicate observation in one source")
        seen.add(key)
        yield key, numeric(obs["value"])


def read_chart(root):
    plot = element(root, f"{C}chart/{C}plotArea")
    series = []
    categories = None
    for item in plot.iter(C + "ser"):

        def points(path, item=item):
            return [
                element(pt, C + "v").text for pt in item.findall(f"{C}{path}/.//{C}pt")
            ]

        names = points("tx")
        cats = points("cat")
        require(
            len(names) == 1
            and 2 <= len(cats) <= 8
            and (categories is None or cats == categories),
            "Ambiguous chart labels",
        )
        categories = cats
        vals = [numeric(v) for v in points("val")]
        require(len(vals) == len(cats))
        series.append({"name": names[0], "values": vals})
    require(1 <= len(series) <= 3)
    return {
        "kind": "line" if plot.find(C + "lineChart") is not None else "column",
        "categories": categories,
        "series": series,
    }


def extract(raw):
    files, roots = package(raw, "pptx", chart_books=True)
    count = len(roots["ppt/presentation.xml"].findall(f"{P}sldIdLst/{P}sldId"))
    require(1 <= count <= 30, "Use 1 to 30 slides")
    order, _ = index(roots, count)
    charts = bindings(roots, files, order)
    require(
        not any(
            n.get("TargetMode", "Internal") != "Internal"
            for part, r in roots.items()
            if part.endswith(".rels")
            for n in r
        ),
        "External relationship",
    )
    slides = []
    images = []
    titles = set()
    for part in sorted(order, key=order.get):
        node = roots[part]
        tree = node.find(f"{P}cSld/{P}spTree")
        text = text_nodes(tree)
        require(1 <= len(text) <= 2, "Unsupported text layout")
        title = text[0][0].text
        ident = label(title)
        require(ident not in titles, "Duplicate report title")
        titles.add(ident)
        chart = read_chart(roots[charts[part][0]]) if part in charts else None
        tables = list(tree.iter(A + "tbl"))
        require(len(tables) <= 1)
        table = None
        if tables:
            table = [
                [
                    element(c, f"{A}txBody/{A}p/{A}r/{A}t").text
                    for c in row.findall(A + "tc")
                ]
                for row in tables[0].findall(A + "tr")
            ]
            require(
                2 <= len(table) <= 9
                and 2 <= len(table[0]) <= 6
                and all(len(r) == len(table[0]) for r in table),
                "Invalid table shape",
            )
        pics = list(picture_nodes(node))
        require(len(pics) <= 1)
        image = None
        if pics:
            image = len(images)
            images.append(files[image_path(part, pics[0], roots)])
        slides.append(
            {
                "title": title,
                "body": text[1][0].text if len(text) == 2 else "",
                "visibility": "hidden"
                if node.get("show") in ("0", "false")
                else "visible",
                "image": image,
                "table": table,
                "chart": chart,
            }
        )
    return slides, images


def axes(slide):
    chart, table = slide["chart"], slide["table"]
    if chart:
        cats = list(map(label, chart["categories"]))
        series = [label(s["name"]) for s in chart["series"]]
    if table:
        rows = [label(r[0]) for r in table[1:]]
        cols = list(map(label, table[0][1:]))
        require(
            not chart or (rows == cats and cols == series),
            "Paired labels or order differ",
        )
        cats, series = rows, cols
    require(
        len(set(cats)) == len(cats) and len(set(series)) == len(series),
        "Duplicate data labels",
    )
    return cats, series


def resolve(slides, meta, inputs):
    scope = label(meta["period"]), label(meta["unit"])
    aliases, relations, protected = profile(meta.get("rules"), meta["unit"])
    locked = {label(t) for t in meta["locked"]} | protected
    require(locked <= {label(s["title"]) for s in slides}, "Unmatched locked report")
    sources = meta["approved"] + meta["supporting"]
    trusted = set(meta["approved"])
    evidence = {}
    ignored = 0
    candidates = {}
    for name, data in zip(sources, inputs, strict=True):
        for key, value in observations(name, data, aliases):
            if key[:2] != scope:
                ignored += 1
                continue
            evidence.setdefault(key[2:], {})[name] = value
    corrections = {}
    for note in meta["decisions"]:
        identity = tuple(label(note[k]) for k in ("report", "category", "series"))
        require(
            identity not in corrections and note["file"] in trusted,
            "Duplicate or unapproved correction",
        )
        corrections[identity] = (note["file"], numeric(note["value"]))
    counts = Counter()
    decisions = {}
    issues = {}
    for n, slide in enumerate(slides, 1):
        title = label(slide["title"])
        chart, table = slide["chart"], slide["table"]
        if not (chart or table):
            continue
        categories, names = axes(slide)
        slide["held_books"] = {}
        for i, category in enumerate(categories):
            for j, series in enumerate(names):
                key = title, category, series
                addr = f"{chr(66 + j)}{i + 2}"
                obs = evidence.pop(key, {})
                approved = {k: v for k, v in obs.items() if k in trusted}
                value = None
                via = []
                if title in locked:
                    reason = "locked"
                elif key in corrections:
                    file, want = corrections.pop(key)
                    require(approved.get(file) == want, "Stale correction")
                    reason = "human"
                    via = [file]
                    value = want
                elif not approved:
                    reason = "supporting_only" if obs else "missing"
                elif len(set(approved.values())) != 1:
                    reason = "conflict"
                else:
                    value = next(iter(approved.values()))
                    via = list(approved)
                    reason = "agreed" if len(via) > 1 else "single"
                candidates[key] = {
                    "n": n,
                    "i": i,
                    "j": j,
                    "addr": addr,
                    "value": value,
                    "reason": reason,
                    "via": via,
                }
    require(not corrections, "Unmatched or locked correction")
    require(candidates, "No supported data cells in the deck")
    relation_issues = check_relations(relations, candidates)
    by_slide = {}
    for (_, category, series), row in candidates.items():
        n, i, j, addr = row["n"], row["i"], row["j"], row["addr"]
        slide = slides[n - 1]
        table, chart = slide["table"], slide["chart"]
        value, reason = row["value"], row["reason"]
        counts[reason] += 1
        by_slide.setdefault(n, {})[category, series] = row
        if value is None:
            slide["held_books"][addr] = None
            if reason != "locked":
                issues.setdefault(str(n), {})[addr] = reason
            continue
        decisions[n, addr] = [reason, *[sources.index(k) + 1 for k in row["via"]]]
        if table and numeric(table[i + 1][j + 1]) != value:
            table[i + 1][j + 1] = format(value.normalize(), "f")
        if chart:
            chart["series"][j]["values"][i] = value
    claims = {}
    verified = []
    for n, slide in enumerate(slides, 1):
        if label(slide["title"]) in locked:
            continue
        claim = narrative(slide, by_slide.get(n, {}), scope[1])
        if claim and claim["reason"] == "verified":
            verified.append(n)
        elif claim:
            claims[n] = claim
    audit = {
        "locked_slides": [
            n for n, s in enumerate(slides, 1) if label(s["title"]) in locked
        ]
    }
    if relations:
        audit["relation_count"] = len(relations)
        audit["review_relations"] = relation_issues

        def position(spec):
            candidate = candidates[cell(spec)]
            return f"{candidate['n']}.{candidate['addr']}"

        # Provide both positive and negative results. A cell outside these
        # addresses does not participate in the equation.
        audit["arithmetic"] = [
            {
                "rule": i,
                "status": relation_issues.get(i, "verified"),
                "target": position(rule["target"]),
                "operation": rule["operation"],
                "terms": [position(ref) for ref in rule["terms"]],
            }
            for i, rule in enumerate(relations, 1)
        ]
    if verified:
        audit["verified_claims"] = verified
    if claims:
        audit["review_claims"] = claims
    return counts, issues, decisions, ignored, len(evidence), audit


def reconcile(meta, raw, inputs):
    slides, images = extract(raw)
    counts, issues, decisions, ignored, extra, audit = resolve(slides, meta, inputs)
    needs_review = bool(issues or audit.get("review_claims"))
    allow = meta["action"] == "repair" and (not needs_review or meta["partial_copy"])
    header = {
        "slides": slides,
        "hashes": list(map(sha, images)),
        "action": "repair" if allow else "verify",
    }
    result, output = check(header, raw, images)
    # The deck supplies the design and text to preserve, not independent evidence.
    for field in ("preserved_body", "preserved_visibility", "unverified_data"):
        result.pop(field, None)
    result["checked"] = (
        "preserved deck structure and embedded images, resolved data only"
    )
    result["confidence"] = dict(counts)
    result["out_of_scope_rows"] = ignored
    result["unmapped_keys"] = extra
    result["hidden_slides"] = [
        n for n, s in enumerate(slides, 1) if s["visibility"] == "hidden"
    ]
    result.update(audit)
    result["review_cells"] = issues
    fixed = result.get("fixed", {})
    traces = {}
    for n, items in fixed.items():
        for item in items:
            addr = item.split(".")[-1]
            require((n, addr) in decisions, "Unapproved edit")
            traces.setdefault(n, {})[addr] = decisions[n, addr]
    for (n, addr), trace in decisions.items():
        if trace[0] == "human":
            traces.setdefault(n, {})[addr] = trace
    result["basis"] = traces
    if needs_review:
        result["status"] = (
            "partial" if output and result["status"] == "verified" else "review"
        )
        result["next"] = (
            "review_evidence"
            if audit.get("review_claims") or audit.get("review_relations")
            else "ask_for_sources"
        )
    return result, output
