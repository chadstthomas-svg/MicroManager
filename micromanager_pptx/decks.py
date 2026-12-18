"""Bounded local OOXML checks. Never follow package links or return slide text."""

import os
import re
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from posixpath import normpath
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MIB = 1024**2


def folder():
    root = Path(os.getenv("MICROMANAGER_DIR", "~/MicroManager")).expanduser()
    if (
        not root.is_absolute()
        or root.is_symlink()
        or getattr(root, "is_junction", lambda: False)()
    ):
        raise ValueError("Choose an absolute local MicroManager folder.")
    return root.resolve()


def validate_filename(name):
    if not re.fullmatch(
        r"[^/\\:\x00-\x1f]{1,200}\.pptx", name, re.IGNORECASE
    ) or getattr(os.path, "isreserved", lambda s: Path(s).is_reserved())(name):
        raise ValueError(
            "Use a simple .pptx filename. Call pptx_workspace for permitted inputs."
        )


def grant():
    configured = os.getenv("MICROMANAGER_PPTX_FILE", "")
    expected = os.getenv("MICROMANAGER_PPTX_SHA256", "")
    if (
        configured
        and Path(configured).is_absolute()
        and re.fullmatch("[0-9a-fA-F]{64}", expected)
    ):
        return Path(configured), expected.lower()
    return None, None


def load_bytes(name):
    # Match by lexical path before accessing the filesystem. Never probe an unapproved path.
    root = folder()
    external, expected = grant()
    p = Path(name)
    validate_filename(p.name if p.is_absolute() else name)
    pinned = external is not None and p in (external, Path(external.name))
    if pinned:
        path = external
    elif not p.is_absolute() or p.parent == root:
        path = root / p.name
    else:
        raise ValueError(
            f"File outside the approved scope. Call pptx_workspace. Select the exact file in the launcher or use {root}. Never search settings or copy files on your own."
        )
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_nlink != 1
        or path.resolve().parent != (external.parent.resolve() if pinned else root)
    ):
        raise ValueError(
            f"Deck unavailable. Call pptx_workspace. Use an approved .pptx or a file in {root}."
        )
    with path.open("rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        if size > 64 * MIB:
            raise ValueError("Deck exceeds 64 MiB.")
        data = handle.read(size + 1)
    if len(data) != size:
        raise ValueError("Deck changed during reading.")
    if pinned and sha256(data).hexdigest() != expected:
        raise ValueError(
            "The approved deck changed. Ask for approval of the new version."
        )
    return data


def read_deck(name):
    return parse_bytes(load_bytes(name))


def parse_bytes(data):
    try:
        with ZipFile(BytesIO(data)) as z:
            return parse(z)
    except (
        BadZipFile,
        KeyError,
        ET.ParseError,
        DefusedXmlException,
        RuntimeError,
        EOFError,
    ):
        raise ValueError("Expected a readable, unencrypted PowerPoint .pptx.") from None


def parse(z):
    if len(z.filelist) > 10000 or len(set(z.namelist())) != len(z.filelist):
        raise ValueError("Too many or duplicate parts.")
    remaining = 32 * MIB

    def xml(name):
        nonlocal remaining
        size = z.getinfo(name).file_size
        if size > min(remaining, 4 * MIB):
            raise ValueError("Slide XML exceeds the review budget.")
        remaining -= size
        return ET.fromstring(z.read(name), forbid_dtd=True)

    deck = xml("ppt/presentation.xml")
    ids = deck.findall(f"{P}sldIdLst/{P}sldId")
    if deck.tag != P + "presentation" or not 1 <= len(ids) <= 300:
        raise ValueError("Expected 1–300 slides in standard PowerPoint XML.")
    rels = {
        r.get("Id"): r.get("Target", "")
        for r in xml("ppt/_rels/presentation.xml.rels")
        if r.get("TargetMode", "Internal") == "Internal"
        and r.get("Type", "").endswith("/slide")
    }
    result = {}
    for i, item in enumerate(ids, 1):
        key = item.attrib["id"]
        ref = rels[item.attrib[R + "id"]]
        target = normpath(ref if ref.startswith("/") else "/ppt/" + ref)
        if (
            not key.isdecimal()
            or key in result
            or not re.fullmatch(r"/ppt/slides/slide[0-9]+\.xml", target)
        ):
            raise ValueError("Unsupported slide identity or target.")
        slide = xml(target[1:])
        if slide.tag != P + "sld":
            raise ValueError("Invalid slide part.")
        counts = Counter(el.tag for el in slide.iter())
        text = tuple(t.text or "" for t in slide.iter(A + "t"))
        result[key] = (
            i,
            text,
            {
                "pictures": counts[P + "pic"],
                "tables": counts[A + "tbl"],
                "charts": counts[
                    "{http://schemas.openxmlformats.org/drawingml/2006/chart}chart"
                ],
                "shapes": counts[P + "sp"],
                "hidden": slide.get("show") in ("0", "false"),
            },
        )
    return result


def inspect_pptx(draft: str) -> dict[str, object]:
    """Counts only. Prefer review_pptx for evaluation. Call pptx_workspace for approved paths."""
    return inventory(read_deck(draft))


def inventory(rows):
    return {
        "slides": len(rows),
        "tree_used": False,
        "no_slide_text": [
            i for i, t, _ in rows.values() if not any(s.strip() for s in t)
        ],
        "hidden": [i for i, _, c in rows.values() if c["hidden"]],
        "objects": {
            k: sum(c[k] for _, _, c in rows.values())
            for k in ("pictures", "charts", "tables", "shapes")
        },
    }


def compare_pptx(approved: str, draft: str) -> dict[str, object]:
    """Compare two named local .pptx revisions by slide ID. Flags text, counts, visibility and order. No visual or chart data checks."""
    return compare_rows(read_deck(approved), read_deck(draft))


def compare_rows(before, after):
    changes = []
    for key, (index, text, counts) in after.items():
        if key not in before:
            continue
        prior, old, prev = before[key]
        fields = [k for k in counts if prev[k] != counts[k]]
        if text != old:
            fields.append("text_runs")
        if index != prior:
            fields.append("position")
        if fields:
            changes.append(
                {"draft_slide": index, "approved_slide": prior, "changed": fields}
            )
    return {
        "tree_used": False,
        "approved_count": len(before),
        "draft_count": len(after),
        "removed_from_approved": [v[0] for k, v in before.items() if k not in after],
        "added_in_draft": [v[0] for k, v in after.items() if k not in before],
        "changed": changes,
        "limits": "Structural comparison only. Verify visuals, chart data, and slide identity separately.",
    }
