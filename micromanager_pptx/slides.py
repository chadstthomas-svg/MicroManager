"""File-level local review, optionally followed by measured comparison. All findings are advisory."""

import hashlib
import json
import os
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import tostring
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from pydantic import BaseModel, ConfigDict, Field

from .decks import (
    A,
    P,
    R,
    compare_rows,
    folder,
    grant,
    inventory,
    load_bytes,
    parse_bytes,
    validate_filename,
)
from .lifecycle import resolve
from .router import Observation, score


def pptx_workspace() -> dict[str, object]:
    """Discover PowerPoint input scope and creation destination without searching configuration or listing private files."""
    path, _ = grant()
    return {
        "review_folder": str(folder()),
        "approved_deck": str(path) if path else None,
        "create_new_only": os.getenv("MICROMANAGER_CREATE") == "1",
        "native_render_enabled": os.getenv("MICROMANAGER_RENDER") == "1",
        "next": "Call review_pptx with one approved absolute path or filename. Supply approved only for a distinct user-approved revision. Do not search configuration, copy files or fabricate observations.",
    }


def preflight(data):
    # Do not pass active packages, untrusted links or excessive expansion to desktop Office.
    with ZipFile(BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 128 * 1024**2:
            return "expansion_limit"
        types = (
            z.read("[Content_Types].xml")
            if "[Content_Types].xml" in z.namelist()
            else b""
        )
        if (
            b"presentationml.presentation.main+xml" not in types
            or b"macroenabled" in types.lower()
        ):
            return "unsupported_package"
        for info in z.infolist():
            name = info.filename.lower()
            if (
                info.flag_bits & 1
                or ".." in name.split("/")
                or "\\" in name
                or name.startswith("/")
                or any(
                    s in name
                    for s in (
                        "vbaproject",
                        "activex",
                        "embeddings/",
                        "oleobject",
                        "webextensions/",
                        "customui/",
                    )
                )
                or name.endswith((".exe", ".bin", ".dll", ".js"))
            ):
                return "active_or_embedded_content"
            if name.endswith(".rels"):
                if info.file_size > 1024**2:
                    return "relationship_limit"
                for rel in ET.fromstring(z.read(info), forbid_dtd=True):
                    target = rel.get("Target", "")
                    if (
                        rel.get("TargetMode", "Internal") != "Internal"
                        or ":" in target
                        or "\\" in target
                        or target.startswith("//")
                    ):
                        return "external_content"
    return None


def object_map(data):
    with ZipFile(BytesIO(data)) as z:

        def read(n):
            return ET.fromstring(z.read(n), forbid_dtd=True)

        deck = read("ppt/presentation.xml")
        rels = {
            r.get("Id"): r.get("Target")
            for r in read("ppt/_rels/presentation.xml.rels")
        }
        result = {}
        for s in deck.findall(P + "sldIdLst/" + P + "sldId"):
            name = rels[s.attrib[R + "id"]]
            path = name.lstrip("/") if name.startswith("/") else "ppt/" + name
            if not re.fullmatch(r"ppt/slides/slide[0-9]+\.xml", path):
                return {}
            shapes = {}
            for node in read(path).findall(P + "cSld/" + P + "spTree/*"):
                ident = node.find(".//" + P + "cNvPr")
                if ident is None:
                    continue
                kind = None
                if node.tag == P + "sp" and node.find(".//" + A + "t") is not None:
                    kind = "text"
                elif node.tag == P + "pic":
                    kind = "picture"
                elif node.find(".//" + A + "tbl") is not None:
                    kind = "table"
                elif (
                    node.find(
                        ".//{http://schemas.openxmlformats.org/drawingml/2006/chart}chart"
                    )
                    is not None
                ):
                    kind = "chart"
                shapes[ident.get("id")] = (
                    kind,
                    hashlib.sha256(tostring(node)).digest(),
                )
            result[s.attrib["id"]] = shapes
        return result


def native(draft, rows, approved=None):
    if os.getenv("MICROMANAGER_RENDER") != "1":
        return {
            "status": "unavailable",
            "reason": "Native rendering is disabled. Launcher can enable MICROMANAGER_RENDER=1 for trusted local files.",
        }
    if sys.platform != "win32" or len(rows) > 60:
        return {
            "status": "unavailable",
            "reason": "Windows PowerPoint and at most 60 slides required.",
        }
    try:
        with TemporaryDirectory(prefix="mm-render-") as tmp:
            base = Path(tmp)
            for label, data in (("draft", draft), ("approved", approved)):
                if data is not None:
                    reason = preflight(data)
                    if reason:
                        return {"status": "skipped", "reason": reason, "input": label}
                    (base / (label + ".pptx")).write_bytes(data)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("slide_render.py").resolve()),
                ],
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                timeout=45,
                capture_output=True,
                check=False,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if proc.returncode:
                return {
                    "status": "unavailable",
                    "reason": "Check local PowerPoint and slide dependencies. No visual pass.",
                }
            items = json.loads(proc.stdout)
            if set(items) != set(rows) or any(
                items[k]["slide"] != v[0] for k, v in rows.items()
            ):
                return {
                    "status": "unavailable",
                    "reason": "Rendered slide identities differ",
                }
            if not items:
                return {"status": "unavailable", "reason": "No slides rendered"}
            width, height = next(iter(items.values()))["pixels"]
            result = {
                "status": "measured",
                "renderer": f"Windows PowerPoint {width}x{height}",
                "rendered": len(items),
                "repeat_render_stable": sum(x["stable"] for x in items.values()),
                "text_boxes_checked": sum(x["text_boxes"] for x in items.values()),
                "findings": [
                    {k: v for k, v in x.items() if k != "delta"}
                    for x in items.values()
                    if x["flags"] or x["uniform"] or not x["stable"]
                ],
            }
            if approved is not None:
                before, after = object_map(approved), object_map(draft)
                diffs = []
                for key, item in items.items():
                    delta = item.get("delta")
                    if not delta or not delta["changed_pixels"]:
                        continue
                    old, new = before.get(key, {}), after.get(key, {})
                    changes = [
                        j for j in old.keys() | new.keys() if old.get(j) != new.get(j)
                    ]
                    kind = (
                        new[changes[0]][0]
                        if len(changes) == 1
                        and changes[0] in new
                        and changes[0] in old
                        and old[changes[0]][0] == new[changes[0]][0]
                        else None
                    )
                    decision = {
                        "tree_used": False,
                        "reason": "Unstable render or no unambiguous changed object",
                    }
                    if item["pixels"] != [960, 540]:
                        decision["reason"] = (
                            "Observer scoring requires a 960x540 render."
                        )
                    elif kind and delta["stable"]:
                        decision = measured_score(base, key, kind, delta)
                    diffs.append(
                        {"slide": item["slide"], **delta, "decision": decision}
                    )
                result["compared"] = sum("delta" in x for x in items.values())
                result["changes"] = diffs
            return result
    except (OSError, ValueError, KeyError, ET.ParseError, subprocess.TimeoutExpired):
        return {
            "status": "unavailable",
            "reason": "Native inspection failed or timed out. Structural results only.",
        }


def measured_score(base, key, kind, delta):
    if not os.getenv("MICROMANAGER_OBSERVER"):
        return {"tree_used": False, "reason": "Local visual observer unavailable"}
    try:
        from .slide_observer import measure

        wide, detail = measure(base, key)
        observation = Observation(
            kind=kind,
            has_source=True,
            moving=False,
            changed_pixels=delta["changed_pixels"],
            region=delta["region"],
            ncs1=wide,
            ncs2=detail,
        )
        return {
            **score(observation),
            "kind": kind,
            "observer": "CPU, wide and detail",
            "wide": wide,
            "detail": detail,
        }
    except Exception:  # noqa: BLE001 - preserve measured delta if an optional provider fails
        return {
            "tree_used": False,
            "reason": "Could not verify local observer or router",
        }


def evaluate(data, prior=None):
    rows = parse_bytes(data)
    comparison = {
        "status": "not_requested",
        "reason": "No approved revision. Single-file checks still apply.",
    }
    if prior is not None:
        if prior == data:
            comparison = {
                "status": "identical_input",
                "reason": "Same bytes. No independent baseline.",
            }
            prior = None
        else:
            before = parse_bytes(prior)
            comparison = {"status": "compared", **compare_rows(before, rows)}
            if len(before) > 60:
                prior = None
                comparison["visual_gap"] = "Approved file exceeds native slide limit"
    visual = native(data, rows, prior)
    slides = {x["slide"] for x in visual.get("findings", [])}
    slides.update(x["slide"] for x in visual.get("changes", []))
    slides.update(x["draft_slide"] for x in comparison.get("changed", []))
    slides.update(comparison.get("added_in_draft", []))
    counts = inventory(rows)
    slides.update(counts["hidden"] + counts["no_slide_text"])
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "inventory": counts,
        "comparison": comparison,
        "visual": visual,
        "tree_used": any(x["decision"]["tree_used"] for x in visual.get("changes", [])),
        "review_slides": sorted(slides),
        "edit_authorized": False,
        "limits": "Screening only. No factual, design or accessibility certification. Native fit checks cover unrotated top-level text boxes. Tree requires an approved revision, stable change and measured observer inputs.",
    }


def review_pptx(draft: str, approved: str | None = None) -> dict[str, object]:
    """Start here to evaluate a PowerPoint. One authorized path or filename is enough. Automatically inspect and, when enabled, render and check fit. Only supply approved for a trusted distinct baseline. Never invent measurements."""
    data = load_bytes(draft)
    prior = load_bytes(approved) if approved else None
    result = evaluate(data, prior)
    if data != load_bytes(draft) or (approved and prior != load_bytes(approved)):
        raise ValueError("Input changed during review. Recheck the approved versions.")
    return result


class Slide(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=90)
    body: str = Field(min_length=1, max_length=360)
    highlight: str = Field(default="", max_length=28)


def create_pptx(
    filename: str, slides: list[Slide], accent: str = "#80E4CD", font: str = "Georgia"
) -> dict[str, object]:
    """Create a NEW editable 16:9 text presentation from supplied slide copy. Optional highlight is a short fact. Automatically reopen, verify text and run review_pptx. No overwrite, upload or implicit approval."""
    if os.getenv("MICROMANAGER_CREATE") != "1":
        raise ValueError("Creation disabled")
    validate_filename(filename)
    external, _ = grant()
    if external and Path(filename) == Path(external.name):
        raise ValueError("Reserved input name")
    dest = folder() / filename
    if dest.exists() or dest.is_symlink():
        raise ValueError("Choose a new filename. Nothing overwritten.")
    if not 1 <= len(slides) <= 30:
        raise ValueError("Supply 1–30 slides")
    styles = resolve({"explicit": {"accent": accent, "font": font}})
    try:
        from .slide_writer import build

        data, expected = build(slides, styles)
    except ImportError as exc:
        raise ValueError("Install the slides extra to create presentations") from exc

    def verify(raw):
        parsed = parse_bytes(raw)
        if [list(x[1]) for x in parsed.values()] != expected:
            raise ValueError("Saved content does not match supplied text")

    verify(data)
    try:
        with dest.open("xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise ValueError("Choose a new filename. Nothing overwritten.") from exc
    saved = load_bytes(filename)
    if saved != data:
        raise ValueError("Saved bytes changed. Do not rely on this copy.")
    verify(saved)
    audit = evaluate(saved)
    if load_bytes(filename) != saved:
        raise ValueError("Result changed during verification")
    return {
        "created": str(dest),
        "writes": 1,
        "verified": ["saved bytes", "slide count", "ordered text runs"],
        "status": "review_copy"
        if audit["review_slides"] or audit["visual"]["status"] != "measured"
        else "screened",
        "review": audit,
    }
