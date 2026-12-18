"""Isolated brief checker. Only bytes cross this boundary. No filesystem lookups."""

import hashlib
import io
import json
import sys
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from lxml import etree as xml
from PIL import Image

if __package__:
    from .asset_portability import picture_nodes, slide_numbers
    from .asset_repair import (
        M,
        R,
        Review,
        image_path,
        package,
        pixels,
        relationships,
        relfile,
        repair_office,
        require,
    )
    from .data_worker import bindings, inspect_objects
else:
    from asset_portability import picture_nodes, slide_numbers
    from asset_repair import (
        M,
        R,
        Review,
        image_path,
        package,
        pixels,
        relationships,
        relfile,
        repair_office,
        require,
    )
    from data_worker import bindings, inspect_objects

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def bounds(shape, size):
    trans = shape.find(
        P + "xfrm" if shape.tag == P + "graphicFrame" else f"{P}spPr/{A}xfrm"
    )
    require(
        trans is not None
        and not any(int(trans.get(k, "0")) for k in ("rot", "flipH", "flipV"))
    )
    off = trans.find(A + "off")
    ext = trans.find(A + "ext")
    x, y = int(off.get("x")), int(off.get("y"))
    w, h = int(ext.get("cx")), int(ext.get("cy"))
    require(
        0 <= x < x + w <= size[0] + 1 and 0 <= y < y + h <= size[1] + 1,
        "Off-slide object",
    )
    return x, y, x + w, y + h


def validate_frame(pic, box, approved):
    crop = pic.find(f"{P}blipFill/{A}srcRect")
    require(
        crop is None or all(int(v) == 0 for v in crop.attrib.values()),
        "Cropped picture",
    )
    require(pic.find(f"{P}blipFill/{A}stretch/{A}fillRect") is not None)
    with Image.open(io.BytesIO(approved), formats=["PNG"]) as im:
        ratio = (box[2] - box[0]) / (box[3] - box[1])
        require(abs(ratio * im.height / im.width - 1) < 0.015, "Distorted picture")


def same_pixels(data, approved):
    if data == approved:
        return True
    with (
        Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as a,
        Image.open(io.BytesIO(approved), formats=["PNG"]) as b,
    ):
        return getattr(a, "n_frames", 1) == 1 and pixels(a) == pixels(b)


def text_nodes(tree):
    found = []
    for shape in tree.findall(P + "sp"):
        runs = shape.findall(f"{P}txBody/{A}p/{A}r")
        if not runs:
            require(not list(shape.iter(A + "t")))
            continue
        require(
            len(runs) == 1 and len(list(shape.iter(A + "t"))) == 1,
            "Split or complex text",
        )
        run = runs[0]
        node = run.find(A + "t")
        props = run.find(A + "rPr")
        require(
            node is not None and props is not None and props.get("sz"),
            "Unresolved text size",
        )
        found.append((node, int(props.get("sz"))))
    return found


def inspect_slide(part, roots, files, spec, approved, size):
    root = roots[part]
    require(
        root.tag == P + "sld" and root.get("show", "1") in ("0", "1", "true", "false")
    )
    tree = root.find(f"{P}cSld/{P}spTree")
    require(
        tree is not None
        and all(
            o.tag
            in {
                P + k
                for k in ("sp", "pic", "graphicFrame", "nvGrpSpPr", "grpSpPr", "extLst")
            }
            for o in tree
        )
    )
    require(not any(list(root.iter(A + k)) for k in ("fld", "br", "normAutofit")))
    require(not any(n.get("hidden") in ("1", "true") for n in root.iter(P + "cNvPr")))
    text = text_nodes(tree)
    require(
        (
            len(text) in (1, 2)
            if spec.get("preserve_body")
            else len(text) == 1 + bool(spec["body"])
        )
        and text[0][0].text == spec["title"],
        "Slide order, title or fields do not match the brief",
    )
    findings = []
    visibility = spec.get("visibility", "visible")
    hidden = root.get("show") in ("0", "false")
    if hidden and visibility == "visible":
        findings.append("hidden")
    if not hidden and visibility == "hidden":
        findings.append("exposed")
    for i, (node, sz) in enumerate(text):
        if sz < (1700 if i else 2800):
            findings.append("small_body" if i else "small_title")
        if i and not spec.get("preserve_body") and node.text != spec["body"]:
            findings.append("body_mismatch")
    shapes = [
        o
        for o in tree
        if o.tag in (P + "pic", P + "graphicFrame")
        or (o.tag == P + "sp" and list(o.iter(A + "t")))
    ]
    rects = [bounds(o, size) for o in shapes]
    for i, (x, y, r, b) in enumerate(rects):
        require(
            all(r <= u or v <= x or b <= t or d <= y for u, t, v, d in rects[:i]),
            "Overlapping boxes",
        )
    pics = tree.findall(P + "pic")
    nodes = list(picture_nodes(root))
    require(
        len(pics) == len(nodes) == int(approved is not None), "Ambiguous picture count"
    )
    if pics:
        pic = pics[0]
        validate_frame(pic, bounds(pic, size), approved)
        node = pic.find(f"{P}blipFill/{A}blip")
        require(node is nodes[0])
        rid = node.get(R + "embed")
        rels = relationships(roots[relfile(part)])
        if node.get(R + "link") or (
            rid in rels and rels[rid].get("TargetMode") == "External"
        ):
            findings.append("linked_image")
        elif rid not in rels:
            findings.append("missing_image")
        else:
            path = image_path(part, node, roots)
            if not files.get(path):
                findings.append("missing_image")
            elif not same_pixels(files[path], approved):
                findings.append("different_image")
    return findings


def index(roots, count):
    deck = roots["ppt/presentation.xml"]
    ids = deck.findall(f"{P}sldIdLst/{P}sldId")
    require(
        len(ids) == count and len({n.attrib["id"] for n in ids}) == count,
        "Slide count or IDs",
    )
    relationships(roots["ppt/_rels/presentation.xml.rels"])
    order = slide_numbers(roots.__getitem__, roots)
    require(len(order) == count and set(order.values()) == set(range(1, count + 1)))
    dim = deck.find(P + "sldSz")
    size = int(dim.get("cx")), int(dim.get("cy"))
    require(
        size[1] > 0 and abs(size[0] / size[1] - 16 / 9) < 0.002,
        "Expected widescreen slides",
    )
    for key, root in roots.items():
        if key.endswith(".rels"):
            for node in root:
                if node.get("TargetMode", "Internal") != "Internal":
                    require(
                        node.get("Type", "").endswith("/image")
                        and key in {relfile(p) for p in order},
                        "Other external relationship",
                    )
        elif key.startswith("ppt/") and key not in order:
            require(
                not list(picture_nodes(root)), "Additional pictures outside the brief"
            )
    return order, size


def pack(files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for k, v in files.items():
            archive.writestr(k, v)
    return buffer.getvalue()


def safe_edit(node, value):
    # A longer or unrelated replacement requires a layout review.
    import difflib

    old = node.text or ""
    require(
        len(value) <= len(old)
        and len(old) <= 4000
        and difflib.SequenceMatcher(None, old, value, autojunk=False).ratio() >= 0.75,
        "Body change requires layout review",
    )
    node.text = value


def check(header, raw, blobs):
    specs = header["slides"]
    data_slides = any(s.get("chart") or s.get("table") for s in specs)
    files, roots = package(raw, "pptx", chart_books=data_slides)
    order, size = index(roots, len(specs))
    charts = bindings(roots, files, order)
    edits = {} if header["action"] == "repair" else None

    def approved(i):
        n = specs[i - 1]["image"]
        return None if n is None else blobs[n]

    def original_count(parts, xml_roots):
        count = 0
        for part, i in order.items():
            image = specs[i - 1]["image"]
            if image is not None:
                ref = next(picture_nodes(xml_roots[part]))
                actual = parts[image_path(part, ref, xml_roots)]
                count += hashlib.sha256(actual).hexdigest() == header["hashes"][image]
        return count

    changes = {}
    blockers = False
    for part, i in order.items():
        issues = inspect_slide(part, roots, files, specs[i - 1], approved(i), size)
        issues.extend(inspect_objects(part, specs[i - 1], roots, files, charts, edits))
        if issues:
            changes[i] = issues
            blockers |= any(
                x
                not in (
                    "hidden",
                    "exposed",
                    "body_mismatch",
                    "linked_image",
                    "missing_image",
                )
                and not x.startswith(("table.", "chart.", "workbook."))
                for x in issues
            )
    info = {
        "slides": len(order),
        "checked": "order,visibility,copy,type size,boxes,embedded pixels",
        "native_render": False,
    }
    if data_slides:
        info["charts"] = len(charts)
        info["tables"] = sum(bool(s.get("table")) for s in specs)
        info["checked"] += ",table cells,chart cache and workbook"
    if any("visibility" in spec for spec in specs):
        info["preserved_body"] = [
            n for n, s in enumerate(specs, 1) if s.get("preserve_body")
        ]
        info["preserved_visibility"] = [
            n for n, s in enumerate(specs, 1) if s["visibility"] == "preserve"
        ]
        info["unverified_data"] = [n for n, s in enumerate(specs, 1) if s.get("locked")]
        info["checked"] = (
            "specified fields and resolved data only, order, type size, boxes, embedded pixels"
        )
    external = any(
        n.get("TargetMode", "Internal") != "Internal"
        for p, r in roots.items()
        if p.endswith(".rels")
        for n in r
    )
    if not changes:
        require(not external, "Unused external image relationship")
        info["original_images"] = original_count(files, roots)
        clean = header["action"] == "repair"
        return dict(info, status="unchanged" if clean else "verified", next="stop"), b""
    if blockers or header["action"] != "repair":
        return dict(
            info,
            status="review",
            issues=changes,
            next="review_flagged" if blockers else "repair_copy",
        ), b""
    # Preserve the ordered IDs, layouts and unrelated ZIP members. Reuse the
    # bounded picture worker's canonical geometry and relationship checks.
    issues = {}
    replacements = {}
    dirty = set()
    number = 0
    for part in sorted(order):
        i = order[part]
        node = roots[part]
        if list(picture_nodes(node)):
            number += 1
        if i not in changes:
            continue
        for problem in changes[i]:
            if problem == "hidden":
                node.attrib.pop("show")
                dirty.add(part)
            elif problem == "exposed":
                node.set("show", "0")
                dirty.add(part)
            elif problem == "body_mismatch":
                body = text_nodes(node.find(f"{P}cSld/{P}spTree"))[1][0]
                safe_edit(body, specs[i - 1]["body"])
                dirty.add(part)
            elif problem.startswith("table."):
                dirty.add(part)
            elif problem.startswith(("chart.", "workbook.")):
                continue
            else:
                key = f"pic-{number}"
                issues[key] = {"action": "replace"}
                replacements[key] = approved(i)
    for part in dirty:
        files[part] = xml.tostring(
            roots[part], encoding="UTF-8", xml_declaration=True, standalone=True
        )
    result = pack({**files, **edits}) if dirty or edits else raw
    if issues:
        books = {
            name: hashlib.sha256(edits.get(name, files[name])).hexdigest()
            for _, name in charts.values()
        }
        result, _ = repair_office(
            result, "pptx", issues, replacements, None, checked_books=books
        )
    require(len(result) <= 32 * M)
    saved, parsed = package(result, "pptx", chart_books=data_slides)
    require(index(parsed, len(specs)) == (order, size))
    require(bindings(parsed, saved, order) == charts)
    require(
        not any(
            n.get("TargetMode", "Internal") != "Internal"
            for p, r in parsed.items()
            if p.endswith(".rels")
            for n in r
        )
    )
    mutable = {p for p, i in order.items() if i in changes}
    mutable.update(edits)
    mutable.update(
        relfile(p)
        for p in list(mutable)
        if p in order
        if any(x.endswith("_image") for x in changes[order[p]])
    )
    if issues:
        mutable.add("[Content_Types].xml")
    require(all(saved.get(k) == v for k, v in files.items() if k not in mutable))
    for part, i in order.items():
        if i in changes:
            require(
                not inspect_slide(part, parsed, saved, specs[i - 1], approved(i), size)
                and not inspect_objects(part, specs[i - 1], parsed, saved, charts),
                "Repair did not pass verification",
            )
    return dict(
        info,
        original_images=original_count(saved, parsed),
        status="verified",
        fixed=changes,
        rechecked=sorted(changes),
        reused=len(order) - len(changes),
        next="stop",
    ), result


def run():
    stream = sys.stdin.buffer

    def take(n):
        data = stream.read(n)
        require(len(data) == n)
        return data

    try:
        header = json.loads(stream.readline(512 * 1024))
        require(0 < header["size"] <= 32 * M and sum(header["pictures"]) <= 24 * M)
        raw = take(header["size"])
        blobs = [take(n) for n in header["pictures"]]
        if header.get("source_request"):
            if __package__:
                from .source_worker import reconcile
            else:
                from source_worker import reconcile
            report, data = reconcile(header, raw, blobs)
        else:
            report, data = check(header, raw, blobs)
    except Review as exc:
        report, data = (
            {"status": "review", "reason": str(exc), "next": "manual_review"},
            b"",
        )
    except (
        ValueError,
        AttributeError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        ArithmeticError,
        BadZipFile,
        xml.XMLSyntaxError,
        Image.DecompressionBombError,
    ):
        report, data = (
            {
                "status": "review",
                "reason": "Unsupported or invalid package",
                "next": "manual_review",
            },
            b"",
        )
    sys.stdout.buffer.write(json.dumps(report).encode() + b"\n" + data)
