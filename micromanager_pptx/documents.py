"""Bounded, local, count-only preflight. No rendering, formula execution, links or message delivery."""

import os
import re
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

from .decks import MIB, inspect_pptx


def inspect_office(filename: str) -> dict[str, object]:
    """Inspect a simple .xlsx, .docx, .eml or .pptx filename under MICROMANAGER_DIR. Returns structure only. No model or network."""
    if not re.fullmatch(
        r"[^/\\:\x00-\x1f]{1,200}\.(?:xlsx|docx|eml|pptx)", filename, re.IGNORECASE
    ) or getattr(os.path, "isreserved", lambda s: Path(s).is_reserved())(filename):
        raise ValueError("Use a simple supported Office filename")
    root = Path(os.getenv("MICROMANAGER_DIR", "~/MicroManager")).expanduser().resolve()
    path = root / filename
    if not path.is_file() or path.is_symlink() or path.resolve().parent != root:
        raise ValueError("File unavailable in review directory")
    suffix = path.suffix.lower()
    if suffix == ".pptx":
        return inspect_pptx(filename)
    if path.stat().st_size > (4 if suffix == ".eml" else 64) * MIB:
        raise ValueError("File exceeds inspection budget")
    if suffix == ".eml":
        message = BytesParser(policy=default).parsebytes(path.read_bytes())
        parts = list(message.walk())
        info = {
            "attachments": sum(
                p.get_content_disposition() == "attachment" for p in parts
            ),
            "html_parts": sum(p.get_content_type() == "text/html" for p in parts),
            "plain_parts": sum(p.get_content_type() == "text/plain" for p in parts),
            "parser_warnings": sum(len(p.defects) for p in parts),
        }
    else:
        try:
            with ZipFile(path) as archive:
                info = inspect_package(archive, suffix)
        except (
            ET.ParseError,
            BadZipFile,
            KeyError,
            DefusedXmlException,
            EOFError,
            RuntimeError,
        ) as exc:
            raise ValueError("Unsupported or damaged Office package") from exc
    return {"format": suffix[1:], "structural_only": True, "writes": 0, **info}


def inspect_package(z, suffix):
    names = z.namelist()
    if len(names) > 10000 or len(set(names)) != len(names):
        raise ValueError("Unexpected ZIP directory")
    budget = 32 * MIB

    def xml(key):
        nonlocal budget
        size = z.getinfo(key).file_size
        if size > min(budget, 8 * MIB):
            raise ValueError("XML exceeds preflight limits")
        budget -= size
        return ET.fromstring(z.read(key), forbid_dtd=True)

    if suffix == ".docx":
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        doc = xml("word/document.xml")
        if doc.tag != w + "document":
            raise ValueError("Expected Word XML")
        return {
            key: sum(1 for _ in doc.iter(w + tag))
            for key, tag in (
                ("paragraphs", "p"),
                ("tables", "tbl"),
                ("tracked_insertions", "ins"),
                ("tracked_deletions", "del"),
                ("comment_anchors", "commentRangeStart"),
            )
        }
    x = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    book = xml("xl/workbook.xml")
    if book.tag != x + "workbook":
        raise ValueError("Expected Excel XML")
    sheets = list(book.iter(x + "sheet"))
    formulas = errors = missing = parts = 0
    for name in names:
        if re.fullmatch("xl/worksheets/sheet[0-9]+[.]xml", name):
            parts += 1
            for cell in xml(name).iter(x + "c"):
                errors += cell.get("t") == "e"
                if cell.find(x + "f") is not None:
                    formulas += 1
                    missing += cell.findtext(x + "v") in (None, "")
    return {
        "sheets": len(sheets),
        "worksheet_parts_scanned": parts,
        "hidden": sum(s.get("state", "visible") != "visible" for s in sheets),
        "formulas": formulas,
        "missing_formula_values": missing,
        "error_cells": errors,
        "recalculated": False,
    }
