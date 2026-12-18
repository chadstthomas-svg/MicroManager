"""Bounded offline picture repair worker. Accepts bytes only, never filenames or URLs."""

import hashlib
import io
import json
import posixpath
import re
import sys
from urllib.parse import unquote
from zipfile import ZIP_DEFLATED, ZipFile

from defusedxml import ElementTree as ET
from PIL import Image

if __package__:
    from .asset_portability import inspect, pdf_objects, picture_nodes
else:
    from asset_portability import inspect, pdf_objects, picture_nodes

M = 1024**2
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
ATTRS = (R + "embed", R + "link", R + "id")


class Review(Exception):
    """Fixed, non-content-bearing reason for abstention."""


def require(ok, reason="Unsupported or ambiguous picture structure. Review manually."):
    if not ok:
        raise Review(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pixels(im):
    require(im is not None and im.width * im.height <= 12_000_000)
    rgba = im.convert("RGBA")
    require(rgba.getchannel("A").getbbox() is not None)
    return im.size, sha(rgba.tobytes())


def package(raw, kind, *, chart_books=False):
    from lxml import etree as xml

    prefix = "ppt/" if kind == "pptx" else "word/"
    with ZipFile(io.BytesIO(raw)) as z:
        files = z.infolist()
        require(
            len(files) <= 5000
            and sum(i.file_size for i in files) <= 64 * M
            and len({i.filename.casefold() for i in files}) == len(files)
        )
        data = {}
        for i in files:
            n = i.filename
            require(
                i.file_size <= 12 * M
                and not i.flag_bits & 1
                and not n.startswith("/")
                and "\\" not in n
                and ".." not in n.split("/")
            )
            require(
                not any(
                    x in n.lower() for x in ("_xmlsignatures", "vbaproject", "activex/")
                )
                and (
                    "embeddings/" not in n.lower()
                    or (
                        chart_books
                        and kind == "pptx"
                        and re.fullmatch(r"ppt/embeddings/[\w .-]+\.xlsx", n)
                    )
                ),
                "Signed or active Office content requires manual review.",
            )
            data[n] = z.read(i)
            if n.endswith((".xml", ".rels")):
                ET.fromstring(data[n], forbid_dtd=True)
    require(prefix + ("presentation.xml" if kind == "pptx" else "document.xml") in data)
    require(b"macroenabled" not in data["[Content_Types].xml"].lower())
    # Only parse parts we can change. Preserve other ZIP members verbatim.
    roots = {
        n: xml.fromstring(b, xml.XMLParser(resolve_entities=False, no_network=True))
        for n, b in data.items()
        if n == "[Content_Types].xml"
        or n.endswith(".rels")
        or (n.startswith(prefix) and n.endswith(".xml"))
    }
    return data, roots


def structure(roots):
    """Cover text, drawing order, bounds, cropping, notes and styles without relationship IDs on pictures."""
    from lxml import etree as xml

    result = {}
    for name, root in roots.items():
        if name.endswith(".rels") or name == "[Content_Types].xml":
            continue
        saved = []
        for node in picture_nodes(root):
            for k in ATTRS:
                if k in node.attrib:
                    saved.append((node, k, node.attrib.pop(k)))
        result[name] = sha(xml.tostring(root, method="c14n"))
        for node, k, v in saved:
            node.set(k, v)
    return result


def relfile(part):
    folder, base = posixpath.split(part)
    return folder + "/_rels/" + base + ".rels"


def relationships(root):
    rels = {x.get("Id"): x for x in root if isinstance(x.tag, str)}
    require(len(rels) == len(root) and None not in rels)
    return rels


def image_path(part, node, roots):
    rid = node.get(R + "embed") or node.get(R + "id")
    rel = relationships(roots[relfile(part)])[rid]
    require(
        rel.get("Type", "").endswith("/image")
        and rel.get("TargetMode", "Internal") == "Internal"
    )
    path = posixpath.normpath(
        posixpath.join(posixpath.dirname(part), unquote(rel.get("Target", "")))
    ).lstrip("/")
    require(path.startswith(part.split("/")[0] + "/media/"))
    return path


def raster(data):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as im:
        require(getattr(im, "n_frames", 1) == 1)
        pixels(im)
        return im.format.lower()


def repair_office(raw, kind, issues, provided, reference, *, checked_books=None):
    from lxml import etree as xml

    files, roots = package(raw, kind, chart_books=bool(checked_books))
    if checked_books:
        # Only the approved-brief worker may supply books it has just checked.
        require(kind == "pptx" and reference is None)
        require(
            {k: sha(v) for k, v in files.items() if k.startswith("ppt/embeddings/")}
            == checked_books
        )
    before = structure(roots)
    if reference:
        original, refroots = package(reference, kind)
        require(
            before == structure(refroots),
            "Reference text, layout or picture order differs.",
        )
    types = roots["[Content_Types].xml"]
    changed = set()
    expected = {}
    actions = {}
    number = 0
    for part in sorted(before):
        root = roots[part]
        rname = relfile(part)
        nodes = list(picture_nodes(root))
        if not nodes:
            continue
        refnodes = list(picture_nodes(refroots[part])) if reference else []
        removed = set()
        if rname not in roots:
            roots[rname] = xml.Element(REL + "Relationships", nsmap={None: REL[1:-1]})
        relroot = roots[rname]
        rels = relationships(relroot)
        for index, node in enumerate(nodes):
            number += 1
            key = f"pic-{number}"
            if key not in issues:
                if reference:
                    require(
                        files[image_path(part, node, roots)]
                        == original[image_path(part, refnodes[index], refroots)],
                        "Other pictures differ from the reference.",
                    )
                continue
            require(xml.QName(node).localname in ("blip", "imagedata"))
            require(
                all(
                    k in ATTRS
                    for k in node.attrib
                    if k.endswith(("}embed", "}link", "}id"))
                )
            )
            changed.update((part, rname))
            if issues[key]["action"] == "use_cache" and key not in provided:
                require(node.get(R + "link") and node.get(R + "embed"))
                removed.add(node.attrib.pop(R + "link"))
                blob = files[image_path(part, node, roots)]
                raster(blob)
                actions[key] = "kept_cached_image"
            else:
                if key in provided:
                    blob = provided[key]
                    actions[key] = "approved_replacement"
                else:
                    require(reference)
                    blob = original[image_path(part, refnodes[index], refroots)]
                    actions[key] = "matched_reference"
                ext = raster(blob)
                name = part.split("/")[0] + "/media/mm-" + sha(blob) + "." + ext
                if name in files:
                    require(files[name] == blob)
                else:
                    require(name.casefold() not in {n.casefold() for n in files})
                    files[name] = blob
                    xml.SubElement(
                        types,
                        CT + "Override",
                        PartName="/" + name,
                        ContentType="image/" + ext,
                    )
                    changed.add("[Content_Types].xml")
                new_id = f"rIdMM{number}"
                require(
                    new_id not in rels
                    and not any(
                        new_id == v
                        for n in root.iter()
                        for k, v in n.attrib.items()
                        if k.startswith(R)
                    )
                )
                for k in ATTRS:
                    if k in node.attrib:
                        removed.add(node.attrib.pop(k))
                xml.SubElement(
                    relroot,
                    REL + "Relationship",
                    Id=new_id,
                    Type=R[1:-1] + "/image",
                    Target=posixpath.relpath(name, posixpath.dirname(part)),
                )
                node.set(
                    R + ("id" if xml.QName(node).localname == "imagedata" else "embed"),
                    new_id,
                )
            expected[part, index] = sha(blob)
        used = {v for n in root.iter() for k, v in n.attrib.items() if k.startswith(R)}
        for rid in removed - used:
            if rid in rels:
                require(rels[rid].get("Type", "").endswith("/image"))
                relroot.remove(rels[rid])
    require(actions.keys() == issues.keys())
    for name, root in roots.items():
        if name.endswith(".rels"):
            for r in root:
                if r.get("TargetMode", "").lower() == "external":
                    require(
                        r.get("Type", "").endswith("/hyperlink"),
                        "An unresolved external dependency remains.",
                    )
    for part in changed:
        files[part] = xml.tostring(
            roots[part], encoding="UTF-8", xml_declaration=True, standalone=True
        )
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as out:
        for name, data in files.items():
            out.writestr(name, data)
    result = buf.getvalue()
    saved, parsed = package(result, kind, chart_books=bool(checked_books))
    if checked_books:
        require(
            {k: sha(v) for k, v in saved.items() if k.startswith("ppt/embeddings/")}
            == checked_books
        )
    require(before == structure(parsed), "Office text or drawing geometry changed.")
    for (part, index), digest in expected.items():
        node = list(picture_nodes(parsed[part]))[index]
        require(
            sha(saved[image_path(part, node, parsed)]) == digest,
            "Picture bytes changed.",
        )
    return result, actions


def pdf_stream(writer, im):
    from pypdf.generic import DecodedStreamObject
    from pypdf.generic import NameObject as Name
    from pypdf.generic import NumberObject as Number

    def add(channel):
        stream = DecodedStreamObject()
        stream.set_data(channel.tobytes())
        stream.update(
            {
                Name("/Type"): Name("/XObject"),
                Name("/Subtype"): Name("/Image"),
                Name("/Width"): Number(im.width),
                Name("/Height"): Number(im.height),
                Name("/BitsPerComponent"): Number(8),
                Name("/ColorSpace"): Name(
                    "/DeviceGray" if channel.mode == "L" else "/DeviceRGB"
                ),
            }
        )
        return stream.flate_encode()

    stream = add(im.convert("RGB"))
    alpha = im.convert("RGBA").getchannel("A")
    if alpha.getextrema()[0] < 255:
        stream[Name("/SMask")] = writer._add_object(add(alpha))
    return writer._add_object(stream)


def read_pdf(raw):
    from pypdf import PdfReader

    pdf = PdfReader(io.BytesIO(raw), strict=True)
    require(not pdf.is_encrypted and len(pdf.pages) <= 60)
    require(
        not set(pdf.root_object).intersection(
            ("/AcroForm", "/OpenAction", "/AA", "/Perms", "/Names")
        )
        and b"/ByteRange" not in raw,
        "Signed, interactive or active PDFs require manual review.",
    )
    layout = []
    for page in pdf.pages:
        require(
            not set(page).intersection(("/Annots", "/AA", "/PresSteps")),
            "Annotated or interactive PDFs require manual review.",
        )
        content = page.get_contents()
        layout.append(
            (
                tuple(page.mediabox),
                tuple(page.cropbox),
                page.rotation,
                page.get("/UserUnit", 1),
                sha(content.get_data() if content is not None else b""),
                sha(page.extract_text().encode()),
            )
        )
    return pdf, layout


def repair_pdf(raw, issues, provided, reference):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject
    from pypdf.generic import NameObject as Name

    pdf, layout = read_pdf(raw)
    if reference:
        ref, other = read_pdf(reference)
        require(
            layout == other, "Reference text, page geometry or drawing commands differ."
        )
    writer = PdfWriter(clone_from=pdf)
    expected = []
    actions = {}
    for p, page in enumerate(pdf.pages, 1):
        content = page.get_contents()
        if content is None:
            continue
        draws = [args[0] for args, op in content.operations if op == b"Do"]
        # Copy the dictionaries, since resource names can be shared between pages.
        dest = writer.pages[p - 1]
        resources = (
            DictionaryObject(dest["/Resources"])
            if "/Resources" in dest
            else DictionaryObject()
        )
        objects = (
            DictionaryObject(resources["/XObject"])
            if "/XObject" in resources
            else DictionaryObject()
        )
        changed = {}
        refs = iter(pdf_objects(ref.pages[p - 1])) if reference else None
        for i, (name, (status, im)) in enumerate(
            zip(draws, pdf_objects(page), strict=True), 1
        ):
            key = f"pdf-{p}-{i}"
            if refs:
                code, prior = next(refs)
                require(code == "embedded")
            if key not in issues:
                require(status == "embedded")
                fingerprint = pixels(im)
                if refs:
                    require(
                        fingerprint == pixels(prior),
                        "Other pictures differ from the reference.",
                    )
            else:
                require(
                    name not in objects or objects[name].get("/Subtype") == "/Image",
                    "Nested PDF objects require manual review.",
                )
                if key in provided:
                    im = Image.open(io.BytesIO(provided[key]), formats=["PNG"])
                    actions[key] = "approved_replacement"
                else:
                    require(refs is not None)
                    im = prior
                    actions[key] = "matched_reference"
                fingerprint = pixels(im)
                if name in changed:
                    require(
                        fingerprint == changed[name],
                        "Conflicting images for a shared resource.",
                    )
                else:
                    objects[name] = pdf_stream(writer, im)
                    changed[name] = fingerprint
            expected.append(fingerprint)
        if changed:
            resources[Name("/XObject")] = objects
            dest[Name("/Resources")] = resources
    require(actions.keys() == issues.keys())
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    buf = io.BytesIO()
    writer.write(buf)
    result = buf.getvalue()
    saved, after = read_pdf(result)
    require(layout == after, "PDF drawing commands, page geometry or text changed.")
    actual = [
        pixels(im) if status == "embedded" else None
        for page in saved.pages
        for status, im in pdf_objects(page)
    ]
    require(actual == expected, "Image pixels or drawing order changed.")
    return result, actions


def repair(raw, kind, provided, reference):
    report = inspect(raw, kind)
    if not report["issue_count"]:
        require(not provided and not reference, "No defects match this request.")
        return {"status": "no_change", "pictures": report}, b""
    require(
        report["issue_count"] <= 128
        and all(i["action"] != "manual" for i in report["issues"]),
        "Too many defects or unsupported picture fields. Review manually.",
    )
    issues = {i["id"]: i for i in report["issues"]}
    require(
        provided.keys() <= issues.keys(), "Unknown issue ID. Audit this version again."
    )
    if reference:
        require(
            inspect(reference, kind)["status"] == "embedded",
            "The reference needs self-contained, readable pictures.",
        )
    missing = [
        i
        for i, v in issues.items()
        if i not in provided and not reference and v["action"] != "use_cache"
    ]
    if missing:
        return {
            "status": "needs_input",
            "missing": missing,
            "reason": "Supply approved local pictures by issue ID or an intact matching reference. Links are never followed.",
        }, b""
    if kind == "pdf":
        result, actions = repair_pdf(raw, issues, provided, reference)
    else:
        result, actions = repair_office(raw, kind, issues, provided, reference)
    after = inspect(result, kind)
    require(
        after["status"] == "embedded" and len(result) <= 32 * M,
        "Repaired copy failed its picture audit or size limit.",
    )
    return {"status": "review_copy", "actions": actions, "pictures": after}, result


def run(kind):
    stream = sys.stdin.buffer
    sizes = json.loads(stream.readline(8192))

    def read(n):
        require(0 <= n <= 32 * M)
        data = stream.read(n)
        require(len(data) == n)
        return data

    raw = read(sizes["source"])
    reference = read(sizes["reference"])
    images = [read(n) for n in sizes["images"]]
    provided = {k: images[i] for k, i in sizes["map"].items()}
    try:
        report, result = repair(raw, kind, provided, reference)
    except Review as exc:
        report, result = {"status": "needs_input", "reason": str(exc)}, b""
    sys.stdout.buffer.write(json.dumps(report).encode() + b"\n" + result)
