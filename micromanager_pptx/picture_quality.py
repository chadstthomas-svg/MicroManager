"""Local checks on the actual picture occurrences, in slide, document or page order."""

import hashlib
import io
import math
import posixpath
from urllib.parse import unquote
from zipfile import ZipFile


def signature(im):
    from PIL import Image

    if im.width * im.height > 12_000_000:
        raise ValueError("Unsupported image size")
    rgba = im.convert("RGBA")
    tiny = rgba.resize((16, 16), Image.Resampling.BOX)
    return (im.size, hashlib.sha256(rgba.tobytes()).digest(), tiny.tobytes())


def duplicate(a, b):
    (w, h), ah, ap = a
    (x, y), bh, bp = b
    if (w, h) == (x, y) and ah == bh:
        return "exact"
    # Approximate comparison only. Avoid confusing unrelated flat colours or line art.
    if abs(w * y / (x * h) - 1) < 0.025 and sum(
        abs(i - j) for i, j in zip(ap, bp, strict=True)
    ) <= 2 * len(ap):
        return "similar"
    return None


def office_draws(raw, kind):
    from lxml import etree as xml
    from PIL import Image

    if __package__:
        from .asset_portability import slide_numbers
    else:
        from asset_portability import slide_numbers
    # inspect() has already checked the ZIP and forbidden DTDs in the drawing parts.
    with ZipFile(io.BytesIO(raw)) as z:

        def read(name):
            return xml.fromstring(
                z.read(name), xml.XMLParser(no_network=True, resolve_entities=False)
            )

        parts = (
            slide_numbers(read, set(z.namelist()))
            if kind == "pptx"
            else {"word/document.xml": 1}
        )
        if kind == "pptx":
            limit = read("ppt/presentation.xml").find("./{*}sldSz")
            page_width = float(limit.get("cx")) / 12700 if limit is not None else None
        else:
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            widths = {
                e.get(ns + "w")
                for e in read("word/document.xml").iterfind(".//{*}sectPr/{*}pgSz")
            }
            page_width = (
                float(next(iter(widths))) / 20
                if len(widths) == 1 and None not in widths
                else None
            )
        for part, index in sorted(parts.items(), key=lambda item: item[1]):
            folder, base = posixpath.split(part)
            relfile = folder + "/_rels/" + base + ".rels"
            rels = (
                {r.get("Id"): r for r in read(relfile)}
                if relfile in z.namelist()
                else {}
            )
            for node in read(part).iterfind(".//{*}pic"):
                blip = node.find("./{*}blipFill/{*}blip")
                if blip is None:
                    continue
                rel = rels.get(
                    blip.get(
                        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
                    )
                )
                if (
                    rel is None
                    or not rel.get("Type", "").endswith("/image")
                    or rel.get("TargetMode", "Internal") != "Internal"
                ):
                    raise ValueError("Unverified resource")
                path = posixpath.normpath(
                    posixpath.join(folder, unquote(rel.get("Target", "")))
                ).lstrip("/")
                if not path.startswith(part.split("/")[0] + "/media/"):
                    raise ValueError("Unsupported image part")
                rect = node.find("./{*}blipFill/{*}srcRect")
                crop = (
                    [0.0] * 4
                    if rect is None
                    else [percent(rect.get(k, "0")) for k in ("l", "t", "r", "b")]
                )
                ext = node.find("./{*}spPr/{*}xfrm/{*}ext")
                if kind == "docx":
                    owner = next(
                        (
                            a
                            for a in node.iterancestors()
                            if a.tag.endswith(("}inline", "}anchor"))
                        ),
                        None,
                    )
                    if owner is not None:
                        ext = owner.find("./{*}extent")
                dims = (
                    tuple(float(ext.get(a)) / 12700 for a in ("cx", "cy"))
                    if ext is not None
                    else None
                )
                if any(a.tag.endswith("}grpSp") for a in node.iterancestors()):
                    dims = None
                shape = node.find("./{*}spPr/{*}prstGeom")
                uncertain = (
                    shape is not None and shape.get("prst") != "rect"
                ) or node.find("./{*}blipFill/{*}tile") is not None
                uncertain |= node.find("./{*}spPr/{*}custGeom") is not None
                fill = node.find("./{*}blipFill/{*}stretch/{*}fillRect")
                uncertain |= fill is not None and any(
                    percent(fill.get(k, "0")) for k in ("l", "t", "r", "b")
                )
                if kind == "pptx":
                    start = node.find("./{*}spPr/{*}xfrm/{*}off")
                    uncertain |= start is None or limit is None
                    if start is not None and limit is not None and dims:
                        uncertain |= any(
                            float(start.get(axis)) < -1
                            or float(start.get(axis)) + d * 12700
                            > float(limit.get("c" + axis)) + 2
                            for axis, d in zip(("x", "y"), dims)
                        )
                with Image.open(
                    io.BytesIO(z.read(path)), formats=["PNG", "JPEG"]
                ) as im:
                    yield (
                        im,
                        dims,
                        crop,
                        uncertain,
                        {
                            "page_width_pt": page_width,
                            **({"slide": index} if kind == "pptx" else {}),
                        },
                    )


def percent(value):
    return float(value[:-1]) / 100 if value.endswith("%") else float(value) / 100000


def pdf_draws(raw):
    from pypdf import PdfReader

    if __package__:
        from .asset_portability import pdf_objects
    else:
        from asset_portability import pdf_objects

    for index, page in enumerate(PdfReader(io.BytesIO(raw), strict=True).pages, 1):
        matrices = []
        clipped = False

        def visitor(op, args, cm, tm, matrices=matrices):
            nonlocal clipped
            if op in (b"W", b"W*"):
                clipped = True
            if op == b"Do":
                matrices.append(tuple(cm))

        page.extract_text(visitor_operand_before=visitor)
        for (status, im), matrix in zip(pdf_objects(page), matrices, strict=True):
            if status != "embedded":
                raise ValueError("Unsupported PDF object")
            a, b, c, d, x, y = matrix
            unit = float(page.get("/UserUnit", 1))
            dims = (math.hypot(a, b) * unit, math.hypot(c, d) * unit)
            box = page.cropbox
            outside = any(
                not (
                    float(box.left) - 0.01 <= px <= float(box.right) + 0.01
                    and float(box.bottom) - 0.01 <= py <= float(box.top) + 0.01
                )
                for px, py in (
                    (x, y),
                    (x + a, y + b),
                    (x + c, y + d),
                    (x + a + c, y + b + d),
                )
            )
            yield (
                im,
                dims,
                [0.0] * 4,
                clipped or outside or abs(a * c + b * d) > 0.01,
                {
                    "page": index,
                    "page_width_pt": float(
                        box.height if page.rotation % 180 else box.width
                    )
                    * unit,
                },
            )


def draws(raw, kind):
    if __package__:
        from .asset_portability import inspect
    else:
        from asset_portability import inspect
    report = inspect(raw, kind)
    if report["status"] == "review" or report["embedded"] > 128:
        raise ValueError("Audit or repair the picture resources first.")
    rows = pdf_draws(raw) if kind == "pdf" else office_draws(raw, kind)
    count = 0
    for row in rows:
        count += 1
        yield row
    if count != report["embedded"]:
        raise ValueError("Unsupported picture location")


class UnsafeFrame(ValueError):
    """The submitted frame does not establish the whole image is visible."""


def extract(raw, kind, number):
    result = None
    for i, (im, dims, crop, uncertain, _) in enumerate(draws(raw, kind), 1):
        if i == number:
            # Never recover hidden pixels from an intentionally cropped picture.
            if (
                any(crop)
                or uncertain
                or not dims
                or not all(math.isfinite(v) and v > 0 for v in dims)
            ):
                raise UnsafeFrame("Review cropped or masked source manually")
            signature(im)
            buf = io.BytesIO()
            im = im.convert("RGBA")
            im.info.clear()
            im.save(buf, format="PNG")
            result = buf.getvalue()
    if not result or len(result) > 10 * 1024**2:
        raise ValueError("No suitable reference picture")
    return result


def quality(raw, kind, minimum, visual=False):
    rows = []
    fingerprints = []
    for i, (im, dims, crop, uncertain, where) in enumerate(draws(raw, kind), 1):
        fp = signature(im)
        flags = []
        row = {"position": i, **where, "pixels": list(im.size), "flags": flags}
        if visual:
            if __package__:
                from .visual_features import appearance
            else:
                from visual_features import appearance
            row["appearance"] = appearance(im)
            if min(im.size) >= 32:
                if __package__:
                    from .artifact_policy import classify, describe
                else:
                    from artifact_policy import classify, describe
                try:
                    row["artifact"] = classify(describe(im))
                except ImportError:
                    # This extra is optional for ordinary read-only picture audits.
                    row["artifact"] = {"defect": "unknown", "support": 0.0}
        for n, other in enumerate(fingerprints, 1):
            match = duplicate(fp, other)
            if match:
                row.update(duplicate_of=n, match=match)
                flags.append("duplicate" if match == "exact" else "possible_duplicate")
                break
        fingerprints.append(fp)
        left, top, right, bottom = crop
        w, h = 1 - left - right, 1 - top - bottom
        if any(crop):
            flags.append("crop")
            row["crop_percent"] = round(
                100 * (1 - max(0, min(1, w)) * max(0, min(1, h))), 2
            )
        if (
            uncertain
            or not dims
            or min(*dims, w, h) <= 0
            or not all(map(math.isfinite, (*dims, w, h)))
        ):
            flags.append("geometry_unverified")
        else:
            px = im.width * w * 72 / dims[0]
            py = im.height * h * 72 / dims[1]
            ppi = min(px, py)
            row.update(ppi=round(ppi, 1), size_pt=[round(v, 4) for v in dims])
            if ppi + 0.01 < minimum:
                flags.append("low_resolution")
            if max(px, py) / ppi > 1.015:
                flags.append("distortion")
        rows.append(row)
    return {
        "status": "review" if any(r["flags"] for r in rows) else "pass",
        "minimum_ppi": minimum,
        "placements": rows,
    }
