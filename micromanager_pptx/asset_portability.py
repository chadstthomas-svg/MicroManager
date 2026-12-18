"""Read picture references without resolving any external links."""

import io
import posixpath
import re
from urllib.parse import unquote
from zipfile import ZipFile

from defusedxml import ElementTree as ET


def picture_nodes(root):
    return (
        n
        for n in root.iter()
        if isinstance(n.tag, str)
        and n.tag.split("}")[-1] in ("blip", "svgBlip", "imagedata")
    )


def location(part, slides):
    if part in slides:
        return {"slide": slides[part]}
    match = re.fullmatch(
        r"word/(document|header|footer|endnotes|footnotes)([0-9]{0,5})\.xml", part
    )
    if match:
        return {"section": match[1] + match[2]}
    return {"section": "other drawing part"}


def slide_numbers(xml, names):
    # An internal part number can be different from its displayed slide number.
    rels = "ppt/_rels/presentation.xml.rels"
    if "ppt/presentation.xml" not in names or rels not in names:
        return {}
    paths = {
        n.get("Id"): posixpath.normpath(
            posixpath.join("ppt", unquote(n.get("Target", "")))
        ).lstrip("/")
        for n in xml(rels)
        if n.get("Type", "").endswith("/slide")
    }
    ids = xml("ppt/presentation.xml").findall("./{*}sldIdLst/{*}sldId")
    return {
        paths[rid]: i
        for i, node in enumerate(ids, 1)
        if (
            rid := node.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
        )
        in paths
    }


def office(raw, kind, issues):
    from PIL import Image

    counts = {"embedded": 0, "external": 0, "missing": 0, "unverified": 0}
    cache = {}
    with ZipFile(io.BytesIO(raw)) as z:
        members = z.infolist()
        if (
            len(members) > 5000
            or sum(x.file_size for x in members) > 64 * 1024**2
            or any(x.file_size > 12 * 1024**2 for x in members)
        ):
            raise ValueError("Office package exceeds inspection limits")
        names = set(z.namelist())
        if len(names) != len(members):
            raise ValueError("Duplicate members")

        def xml(path):
            return ET.fromstring(z.read(path), forbid_dtd=True)

        prefix = "ppt/" if kind == "pptx" else "word/"
        slides = slide_numbers(xml, names) if kind == "pptx" else {}
        number = 0
        for part in sorted(names):
            if not part.startswith(prefix) or not part.endswith(".xml"):
                continue
            folder, name = posixpath.split(part)
            relfile = folder + "/_rels/" + name + ".rels"
            rels = {r.get("Id"): r for r in xml(relfile)} if relfile in names else {}
            root = xml(part)
            fields = "".join(
                [
                    n.get(
                        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}instr",
                        "",
                    )
                    + (n.text or "" if n.tag.endswith("}instrText") else "")
                    for n in root.iter()
                ]
            )
            if "INCLUDEPICTURE" in fields.upper():
                counts["external"] += 1
                issues.append(
                    {
                        "action": "manual",
                        "reason": "INCLUDEPICTURE field",
                        **location(part, slides),
                    }
                )
            for index, node in enumerate(picture_nodes(root)):
                number += 1
                tag = node.tag.split("}")[-1]
                before = counts.copy()
                legacy = tag == "imagedata" and any(
                    k.split("}")[-1] in ("src", "href", "relid") for k in node.attrib
                )
                if legacy:
                    counts["external"] += 1
                ids = [
                    (k.split("}")[-1], v)
                    for k, v in node.attrib.items()
                    if k.endswith(("}embed", "}link", "}id"))
                ]
                if not ids:
                    counts["missing"] += 1
                for attr, rid in ids:
                    rel = rels.get(rid)
                    if attr == "link" or (
                        rel is not None
                        and rel.get("TargetMode", "").lower() == "external"
                    ):
                        counts["external"] += 1
                        continue
                    if rel is None or not rel.get("Type", "").endswith("/image"):
                        counts["missing"] += 1
                        continue
                    path = posixpath.normpath(
                        posixpath.join(folder, unquote(rel.get("Target", "")))
                    ).lstrip("/")
                    if path not in names or not z.getinfo(path).file_size:
                        counts["missing"] += 1
                        continue
                    if path not in cache:
                        try:
                            with Image.open(
                                io.BytesIO(z.read(path)), formats=["PNG", "JPEG"]
                            ) as im:
                                if im.width * im.height > 12000000:
                                    raise ValueError("Too large")
                                im.load()
                                if getattr(im, "n_frames", 1) != 1 or (
                                    "A" in im.getbands()
                                    and im.getchannel("A").getbbox() is None
                                ):
                                    raise ValueError("Invisible or animated image")
                                cache[path] = "embedded"
                        except (OSError, ValueError, Image.DecompressionBombError):
                            cache[path] = "unverified"
                    counts[cache[path]] += 1
                problems = [
                    k
                    for k in ("external", "missing", "unverified")
                    if counts[k] > before[k]
                ]
                if problems:
                    action = (
                        "use_cache"
                        if counts["embedded"] > before["embedded"]
                        else "supply_image"
                    )
                    if legacy or tag == "svgBlip":
                        action = "manual"
                    issues.append(
                        {
                            "id": f"pic-{number}",
                            **location(part, slides),
                            "position": index + 1,
                            "reason": ",".join(problems),
                            "action": action,
                        }
                    )
    return counts


def pdf_objects(page):
    contents = page.get_contents()
    if contents is None:
        return
    resources = page.get("/Resources", {})
    resource = resources.get_object() if hasattr(resources, "get_object") else resources
    objects = resource.get("/XObject", {})
    if hasattr(objects, "get_object"):
        objects = objects.get_object()
    for args, op in contents.operations:
        if op == b"INLINE IMAGE":
            yield "unverified", None
        if op != b"Do":
            continue
        if not args or args[0] not in objects:
            yield "missing", None
            continue
        item = objects[args[0]].get_object()
        if (
            "/F" in item
            or "/Ref" in item
            or any(
                k in item
                and hasattr(item[k], "keys")
                and ("/F" in item[k] or "/Ref" in item[k])
                for k in ("/SMask", "/Mask")
            )
        ):
            yield "external", None
        elif item.get("/Subtype") != "/Image":
            yield "unverified", None
        else:
            try:
                img = page.images[str(args[0])].image
                if img is None or img.width * img.height > 12_000_000:
                    raise ValueError("Undecodable")
                img.load()
                yield "embedded", img
            except (
                OSError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                NotImplementedError,
            ):
                yield "unverified", None


def inspect(raw, kind):
    issues = []
    if kind == "pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(raw), strict=True)
        if pdf.is_encrypted or len(pdf.pages) > 60:
            raise ValueError("PDF unavailable")
        counts = {"embedded": 0, "external": 0, "missing": 0, "unverified": 0}
        for p, page in enumerate(pdf.pages, 1):
            for index, (status, _) in enumerate(pdf_objects(page), 1):
                counts[status] += 1
                if status != "embedded":
                    issues.append(
                        {
                            "id": f"pdf-{p}-{index}",
                            "page": p,
                            "position": index,
                            "reason": status,
                            "action": "supply_image"
                            if status != "unverified"
                            else "check_object",
                        }
                    )
    else:
        counts = office(raw, kind, issues)
    status = (
        "review"
        if any(counts[k] for k in ("external", "missing", "unverified"))
        else "embedded"
        if counts["embedded"]
        else "no_pictures_detected"
    )
    return {
        "status": status,
        "issues": issues[:128],
        "issue_count": len(issues),
        **counts,
        "writes": 0,
        "scope": "Office drawing references or direct PDF image draws. No remote content fetched. Check appearance and unsupported objects separately.",
    }


def verify_images(raw, kind, chosen):
    expected = [
        [s["image"].data for s in page["slots"] if "image" in s] for page, _ in chosen
    ]
    if kind == "docx":
        from docx import Document

        doc = Document(io.BytesIO(raw))
        actual = [
            doc.part.related_parts[
                i._inline.graphic.graphicData.pic.blipFill.blip.embed
            ].blob
            for i in doc.inline_shapes
        ]
        if actual != [b for row in expected for b in row]:
            raise ValueError("Word picture order or bytes changed")
    if kind == "pdf":
        from PIL import Image
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(raw), strict=True)
        for page, row in zip(pdf.pages, expected, strict=True):
            for (status, img), encoded in zip(pdf_objects(page), row, strict=True):
                with Image.open(io.BytesIO(encoded)) as src:
                    if (
                        status != "embedded"
                        or img.size != src.size
                        or img.convert("RGBA").tobytes()
                        != src.convert("RGBA").tobytes()
                    ):
                        raise ValueError("PDF picture order or pixels changed")
    return sum(map(len, expected))
