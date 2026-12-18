"""A requested, unambiguous correction on a new copy. No autonomous edits or delivery."""

import io
import re
from zipfile import ZipFile

from .assets import (
    check_version,
    destination,
    layouts,
    persisted_text,
    source_data,
    suffix,
)
from .lifecycle import digest, snapshot
from .slides import evaluate


def change_package(data, kind, before, after):
    from defusedxml import ElementTree as ET
    from lxml import etree

    part_pattern = {
        "pptx": r"ppt/slides/slide\d+\.xml",
        "xlsx": r"xl/worksheets/sheet\d+\.xml",
        "docx": r"word/document\.xml",
    }[kind]
    tag = {
        "pptx": "{http://schemas.openxmlformats.org/drawingml/2006/main}t",
        "xlsx": "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t",
        "docx": "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t",
    }[kind]
    changed = {}
    with ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            key = name.lower()
            if any(
                token in key
                for token in (
                    "_xmlsignatures/",
                    "vbaproject",
                    "embeddings/",
                    "activex/",
                    "externallinks/",
                )
            ):
                raise ValueError(
                    "Signed, linked, executable or embedded content requires manual review"
                )
            if key.endswith(".rels"):
                rels = ET.fromstring(z.read(name), forbid_dtd=True)
                if any(r.get("TargetMode") == "External" for r in rels):
                    raise ValueError("Linked content requires manual review")
            if not re.fullmatch(part_pattern, name):
                continue
            raw = z.read(name)
            parser = etree.XMLParser(
                resolve_entities=False, no_network=True, load_dtd=False
            )
            root = etree.fromstring(raw, parser)
            if kind == "xlsx" and (
                root.find(".//{*}f") is not None
                or root.find(".//{*}sheetProtection") is not None
            ):
                raise ValueError("Use native Excel for formula or protected workbooks")
            if kind == "docx" and any(
                root.find(".//{*}" + n) is not None
                for n in ("ins", "del", "fldChar", "fldSimple", "sdt")
            ):
                raise ValueError("Revisions and fields require manual review")
            for node in root.iter(tag):
                if node.text != before:
                    continue
                if changed:
                    raise ValueError(
                        "Multiple matching runs. Specify a unique full text run."
                    )
                node.text = after
                changed[name] = etree.tostring(
                    root, encoding="UTF-8", xml_declaration=True, standalone=True
                )
                node.text = before
                restored = etree.fromstring(changed[name], parser)
                expected = [t.text for t in root.iter(tag)]
                expected[expected.index(before)] = after
                if [t.text for t in restored.iter(tag)] != expected:
                    raise ValueError("Correction verification failed")
        if not changed:
            raise ValueError(
                "No unique exact match. Use a full text run or an inline text cell."
            )
        stream = io.BytesIO()
        with ZipFile(stream, "w", compression=8) as out:
            for name in z.namelist():
                out.writestr(name, changed[name] if name in changed else z.read(name))
        with ZipFile(io.BytesIO(stream.getvalue())) as saved:
            if saved.namelist() != z.namelist() or any(
                saved.read(k) != z.read(k) for k in z.namelist() if k not in changed
            ):
                raise ValueError("Unrelated parts changed")
    return stream.getvalue(), next(iter(changed))


def improve_asset(
    source: str, filename: str, before: str, after: str
) -> dict[str, object]:
    """Apply one user-specified correction to a new PPTX, DOCX or simple XLSX copy, or a plain unsent EML draft. Match a unique full text run, inline cell or draft paragraph. No rewriting a PDF. Use create_asset with a PDF template for a newly populated form."""
    from .asset_writer import mail
    from .assets import Section

    dest = destination(filename)
    kind = suffix(source)
    if kind not in ("pptx", "docx", "xlsx", "eml") or suffix(filename) != kind:
        raise ValueError("Choose matching supported extensions and a new filename")
    if before == after or any(
        not v.strip() or len(v) > 4000 or re.search(r"[\x00-\x1f]", v)
        for v in (before, after)
    ):
        raise ValueError("Provide distinct single-line text values")
    data = source_data(source)
    layouts(data, kind)
    if kind == "eml":
        from email.parser import BytesParser
        from email.policy import default

        msg = BytesParser(policy=default).parsebytes(data)
        if (
            any(
                k.lower()
                not in {
                    "x-unsent",
                    "subject",
                    "content-type",
                    "content-transfer-encoding",
                    "mime-version",
                }
                for k, _ in msg.items()
            )
            or msg.get_content_type() != "text/plain"
        ):
            raise ValueError("Only plain unaddressed unsent drafts are supported")
        title, body = persisted_text(data, kind)
        values = [title, *body.split("\n\n")]
        if values.count(before) != 1:
            raise ValueError("Select one unique subject or paragraph")
        values[values.index(before)] = after
        raw = mail(
            [(None, Section(title=values[0], body=values[1], fields=values[2:]))], False
        )
        if persisted_text(raw, kind) != [values[0], "\n\n".join(values[1:])]:
            raise ValueError("Draft verification failed")
        part = "unsent message"
    else:
        raw, part = change_package(data, kind, before, after)
    layouts(raw, kind)
    check_version(source, data)
    with dest.open("xb") as file:
        file.write(raw)
    if snapshot(dest.parent, dest.name) != raw:
        raise ValueError("Saved bytes changed")
    check_version(source, data)
    result = {
        "created": str(dest),
        "sha256": digest(raw),
        "writes": 1,
        "status": "review_copy",
        "changed_part": part,
        "checks": ["one exact replacement", "new copy reopened", "original unchanged"],
        "limits": "Check layout, meaning and dependent values before using the copy. No delivery.",
    }
    if kind == "pptx":
        result["review"] = evaluate(raw)
    return result
