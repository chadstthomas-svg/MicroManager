"""Bounded, isolated count reader and copy editor. No paths on stdin."""

import base64
import io
import json
import os
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from . import reader as r
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import reader as r

require = r.require
X, W, A, P = r.X, r.W, r.A, r.P
digits = r"(0|[1-9][0-9]{0,8})"


def label(text, key):
    return re.fullmatch(
        "(" + re.escape(key) + r" *: *)" + digits, text, re.IGNORECASE | re.ASCII
    )


def xml(data):
    return r.ET.fromstring(data, forbid_dtd=True)


def sheet_hit(z, key):
    book = xml(z.read("xl/workbook.xml"))
    rels = xml(z.read("xl/_rels/workbook.xml.rels"))
    require(
        not any(t.attrib for t in book.findall(X + "workbookProtection")), "protected"
    )
    strings = []
    if "xl/sharedStrings.xml" in z.namelist():
        strings = [
            "".join(t.text or "" for t in s.iter(X + "t"))
            for s in xml(z.read("xl/sharedStrings.xml")).iter(X + "si")
        ]
    anchors = []
    for item in book.findall(X + "sheets/" + X + "sheet"):
        target = next(
            rel.get("Target") for rel in rels if rel.get("Id") == item.get(r.ID)
        )
        n = target[1:] if target.startswith("/") else "xl/" + target
        sheet = xml(z.read(n))
        for row in sheet.iter(X + "row"):
            for cell in row.findall(X + "c"):
                text = "".join(t.text or "" for t in cell.iter(X + "t"))
                if cell.get("t") == "s":
                    text = strings[int(cell.findtext(X + "v"))]
                if text.strip().rstrip(":").lower() == key:
                    anchors.append((item, n, sheet, row, cell))
    require(len(anchors) == 1, "duplicate" if anchors else "missing")
    item, n, sheet, row, cell = anchors[0]
    require(
        item.get("state", "visible") == "visible"
        and row.get("hidden", "0") in ("0", "false"),
        "hidden",
    )
    require(
        sheet.find(X + "sheetProtection") is None and cell.find(X + "f") is None,
        "protected",
    )
    m = re.fullmatch(r"([A-Y])([1-9][0-9]*)", cell.get("r"))
    require(m, "unsupported")
    col = ord(m[1]) - 64
    for c in sheet.iter(X + "col"):
        if int(c.get("min")) <= col + 1 and int(c.get("max")) >= col:
            require(c.get("hidden", "0") in ("0", "false"), "hidden")
    address = chr(ord(m[1]) + 1) + m[2]
    target = row.find(X + f"c[@r='{address}']")
    require(target is not None, "missing")
    require(target.find(X + "f") is None, "formula")
    value = target.findtext(X + "v", "")
    require(target.get("t", "n") == "n" and re.fullmatch(digits, value), "unsupported")
    # Deliberately narrow. Do not round-trip the workbook through a writer.
    pattern = (
        rb'(<(?:\w+:)?c\b[^>]*\sr="'
        + address.encode()
        + rb'"[^>]*>\s*<(?:\w+:)?v>)'
        + value.encode()
        + rb"(?=</(?:\w+:)?v>)"
    )
    return n, item.get("name") + "!" + address, value, pattern


def prose_hit(z, ext, key):
    hits = []
    count = 0
    ppt = ext == "pptx"
    for n in z.namelist():
        if not (
            re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
            if ppt
            else n == "word/document.xml"
        ):
            continue
        page = xml(z.read(n))
        if not ppt:
            require(
                not any(
                    t.tag
                    in {
                        W + x
                        for x in (
                            "del",
                            "ins",
                            "moveFrom",
                            "moveTo",
                            "fldSimple",
                            "fldChar",
                            "instrText",
                            "vanish",
                            "sdt",
                        )
                    }
                    for t in page.iter()
                ),
                "protected",
            )
            require(
                "word/settings.xml" not in z.namelist()
                or xml(z.read("word/settings.xml")).find(W + "documentProtection")
                is None,
                "protected",
            )
        ns = A if ppt else W
        for i, p in enumerate(page.iter(ns + "p"), 1):
            runs = list(p.iter(ns + "t"))
            value = "".join(t.text or "" for t in runs)
            if re.match(re.escape(key) + r"\s*:", value.strip(), re.IGNORECASE):
                count += 1
            m = label(value, key)
            if m and len(runs) == 1:
                hits.append((n, i, m, page))
    require(count <= 1, "duplicate")
    require(len(hits) == 1, "unsupported" if count else "missing")
    n, i, m, page = hits[0]
    if ppt:
        require(
            page.get("show", "1") in ("1", "true")
            and not any(x.get("hidden", "0") in ("1", "true") for x in page.iter()),
            "hidden",
        )
    pattern = (
        rb"(<(?:\w+:)?t(?:\s[^>]*)?>"
        + re.escape(m[1].encode())
        + rb")"
        + m[2].encode()
        + rb"(?=</(?:\w+:)?t>)"
    )
    return n, n + f" paragraph {i}", m[2], pattern


def office(data, ext, key, new):
    with ZipFile(io.BytesIO(data)) as z:
        for part in z.namelist():
            require(
                not any(
                    w in part.lower()
                    for w in (
                        "vbaproject",
                        "_xmlsignatures",
                        "activex/",
                        "externallinks/",
                        "embeddings/",
                        "connections.xml",
                    )
                ),
                "protected",
            )
            if part.endswith(".rels"):
                require(
                    all(
                        rel.get("TargetMode", "Internal") == "Internal"
                        for rel in xml(z.read(part))
                    ),
                    "protected",
                )
        if ext == "xlsx":
            n, ref, old, pattern = sheet_hit(z, key)
        else:
            n, ref, old, pattern = prose_hit(z, ext, key)
        if new is None or old == new:
            return ref, old, None
        require(len(old) == len(new), "width")
        before = z.read(n)
        after, num = re.subn(pattern, lambda match: match[1] + new.encode(), before)
        require(num == 1, "unsupported")
        out = io.BytesIO()
        with ZipFile(out, "w", compression=ZIP_DEFLATED) as w:
            for name in z.namelist():
                w.writestr(name, after if name == n else z.read(name))
        payload = out.getvalue()
        with ZipFile(io.BytesIO(payload)) as w:
            require(
                w.namelist() == z.namelist()
                and all(
                    w.read(name) == (after if name == n else z.read(name))
                    for name in z.namelist()
                )
            )
        return ref, old, payload


def render_check(before, after, page_id, token, update):
    import pypdfium2 as pdf
    from PIL import ImageChops

    with pdf.PdfDocument(before) as a, pdf.PdfDocument(after) as b:
        require(len(a) == len(b))
        for index in range(len(a)):
            x, y = a[index], b[index]
            width, height = x.get_size()
            require(
                max(width, height) <= 1500
                and (width, height) == y.get_size()
                and x.get_rotation() == y.get_rotation() == 0,
                "unsupported",
            )
            left, right = x.get_textpage(), y.get_textpage()
            t = left.get_text_range()
            expected = t
            if index == page_id:
                require(t.count(token) == 1 and t.isascii(), "unsupported")
                expected = t.replace(token, token[: -len(update)] + update)
            require(right.get_text_range() == expected, "verification")
            diff = ImageChops.difference(
                x.render(scale=2).to_pil().convert("RGB"),
                y.render(scale=2).to_pil().convert("RGB"),
            ).getbbox()
            if index != page_id:
                require(not diff, "verification")
            else:
                start = t.index(token) + len(token) - len(update)
                boxes = [
                    side.get_charbox(i, loose=True)
                    for side in (left, right)
                    for i in range(start, start + len(update))
                ]
                l, d, h, u = zip(*boxes)
                require(
                    diff
                    and diff[0] >= 2 * min(l) - 2
                    and diff[1] >= 2 * (height - max(u)) - 2
                    and diff[2] <= 2 * max(h) + 2
                    and diff[3] <= 2 * (height - min(d)) + 2,
                    "verification",
                )


def pdf_hit(data, ext, key, new):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import TextStringObject

    doc = PdfReader(io.BytesIO(data), strict=True)
    require(
        len(doc.pages) <= 12
        and not any(
            k in doc.root_object for k in ("/Names", "/StructTreeRoot", "/OCProperties")
        ),
        "protected",
    )
    hits = []
    count = 0
    for i, page in enumerate(doc.pages):
        require(
            not any(k in page for k in ("/Annots", "/AA", "/PresSteps"))
            and "/XObject" not in page["/Resources"],
            "protected",
        )
        count += len(
            re.findall(r"(?im)^\s*" + re.escape(key) + r"\s*:", page.extract_text())
        )
        content = page.get_contents()
        font = None
        for j, (operands, op) in enumerate(content.operations):
            if op == b"Tf":
                font = page["/Resources"]["/Font"][operands[0]].get("/BaseFont")
            if (
                op == b"Tj"
                and len(operands) == 1
                and isinstance(operands[0], TextStringObject)
            ):
                m = label(str(operands[0]), key)
                if m:
                    require(
                        font
                        in (
                            "/Helvetica",
                            "/Helvetica-Bold",
                            "/Courier",
                            "/Courier-Bold",
                        ),
                        "unsupported",
                    )
                    hits.append((i, j, m))
    require(count <= 1, "duplicate")
    require(count == len(hits) == 1, "missing" if not count else "unsupported")
    i, j, m = hits[0]
    ref = f"page {i + 1}"
    old = m[2]
    if new is None or new == old:
        return ref, old, None
    require(len(old) == len(new), "width")
    writer = PdfWriter(clone_from=doc)
    page = writer.pages[i]
    content = page.get_contents()
    operations = content.operations
    operations[j] = ([TextStringObject(m[1] + new)], b"Tj")
    content.operations = operations
    page.replace_contents(content)
    output = io.BytesIO()
    writer.write(output)
    payload = output.getvalue()
    render_check(data, payload, i, m[0], new)
    return ref, old, payload


def process(data, ext, key, new):
    require(ext in {"pptx", "docx", "xlsx", "pdf"} and len(data) <= 8 * 1024**2)
    require(new is None or re.fullmatch(digits, new))
    r.read(data, ext)
    scan = pdf_hit if ext == "pdf" else office
    ref, value, updated = scan(data, ext, key, new)
    result = {"ref": ref, "value": int(value)}
    if updated:
        require(len(updated) <= 8 * 1024**2)
        r.read(updated, ext)
        require(scan(updated, ext, key, None) == (ref, new, None), "verification")
        result["copy"] = base64.b64encode(updated).decode()
    return result


if __name__ == "__main__":
    try:
        if os.name == "nt":
            r.windows_limit()
        else:
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (768 * r.M, 768 * r.M))
        reply = process(
            sys.stdin.buffer.read(8 * r.M + 1),
            sys.argv[1],
            sys.argv[2],
            sys.argv[3] or None,
        )
    except r.Stop as exc:
        reply = {"stop": str(exc)}
    except Exception:  # noqa: BLE001 - Never return parser errors or document text
        reply = {"stop": "unsupported"}
    print(json.dumps(reply))
