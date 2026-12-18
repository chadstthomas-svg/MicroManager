"""One local route for reusable, content-free templates and checked new assets."""

import io
import json
import os
import re
import struct
import subprocess
import sys
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
from typing import Annotated, Literal
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .asset_layout import NATIVE, switch
from .decks import folder, grant, load_bytes
from .lifecycle import digest, extract, snapshot
from .picture_sources import DisplayTarget, ImageRequest
from .slides import evaluate, review_pptx

FORMATS = ("pptx", "docx", "xlsx", "pdf", "eml")
TEMPLATES = (*NATIVE, "pdf", "eml")
Brand = dict[str, dict[str, str] | list[list[str]]]


class Section(BaseModel):
    """One slide, document section, PDF page, sheet or email. Omit layout for auto selection or pin a 1-based layout number."""

    model_config = ConfigDict(extra="forbid", strict=True)
    layout: Literal["auto"] | Annotated[int, Field(ge=1, le=30)] = "auto"
    title: str = Field(default="", max_length=180)
    body: str = Field(default="", max_length=4000)
    fields: list[str] = Field(default_factory=list, max_length=120)
    rows: list[list[str]] = Field(default_factory=list, max_length=100)
    images: list[str] = Field(
        default_factory=list,
        max_length=8,
        description="Approved local static PNG, JPEG or WebP filenames for PPTX, DOCX or PDF. Import a web image first. No URLs.",
    )
    image_requests: list[ImageRequest] = Field(
        default_factory=list,
        max_length=8,
        description="Required subjects. Pass approved candidates per request or an approved image_library JSON. Use instead of images.",
    )
    brand_image: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Explicit replacement for one recurring edge mark on this slide. Never inferred from source media.",
    )

    @model_validator(mode="after")
    def valid(self):
        if (
            not any(v.strip() for v in self.values())
            and not self.images
            and not self.image_requests
        ):
            raise ValueError("Provide content")
        if any(not r or len(r) > 60 for r in self.rows):
            raise ValueError("Tables require 1–60 columns")
        for v in self.values():
            if len(v) > 4000 or re.search(r"[\x00-\x09\x0b-\x1f]", v):
                raise ValueError("Use plain text, at most 4,000 characters per value")
        return self

    def values(self):
        return [self.title, self.body, *self.fields, *(v for r in self.rows for v in r)]


def suffix(name):
    ext = Path(name).suffix.lower()[1:]
    if ext not in (*FORMATS, *NATIVE):
        raise ValueError("Use PPTX, PDF, DOCX, XLSX, EML, POTX, DOTX or XLTX.")
    return ext


def source_data(source):
    ext = suffix(source)
    if ext == "pptx":
        data = load_bytes(source)
    else:
        src = Path(source)
        if src.is_absolute():
            if src.parent != folder():
                raise ValueError(
                    "Outside approved folder. Use the local template picker for a different file."
                )
            src = Path(src.name)
        data = snapshot(folder(), str(src))
    if len(data) > 32 * 1024**2:
        raise ValueError("Template inputs are limited to 32 MiB")
    return data


def destination(filename):
    if os.getenv("MICROMANAGER_CREATE") != "1":
        raise ValueError("Creation disabled")
    if not re.fullmatch(r'[^/\\:*?"<>|\x00-\x1f]{1,160}', filename) or getattr(
        os.path, "isreserved", lambda s: Path(s).is_reserved()
    )(filename):
        raise ValueError("Use a simple new filename inside the output folder")
    reserved, _ = grant()
    dest = folder() / filename
    if (
        (reserved and Path(filename) == Path(reserved.name))
        or dest.exists()
        or dest.is_symlink()
    ):
        raise ValueError("Choose a new filename. Existing files are protected.")
    return dest


def _worker(data, ext, page):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "WINDIR",
            "SYSTEMROOT",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "LOCALAPPDATA",
            "SYSTEMDRIVE",
            "LANG",
        }
    }
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("asset_layout.py").resolve()),
                ext,
                str(page),
            ],
            input=data,
            env=env,
            timeout=40,
            capture_output=True,
            check=False,
        )
        if ext.startswith("repair-"):
            header, sep, data = proc.stdout.partition(b"\n")
            if (
                proc.returncode
                or not sep
                or len(header) > 256 * 1024
                or len(data) > 32 * 1024**2
            ):
                raise ValueError(
                    "Could not safely repair or verify this file. No copy written."
                )
            return json.loads(header), data
        if ext.startswith("extract-") and proc.returncode == 23:
            from .picture_sources import NeedInput

            raise NeedInput("cropped_or_masked")
        if ext == "picture" or ext.startswith("extract-"):
            if proc.returncode or not proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(
                    "Choose a visible static PNG, JPEG or WebP of at most 12 megapixels."
                )
            return proc.stdout
        if proc.returncode or len(proc.stdout) > 3 * 1024**2:
            if b"ModuleNotFoundError" in proc.stderr:
                raise ValueError(
                    "Install the assets extra in the local MCP environment"
                )
            raise ValueError(
                "Layout unavailable. Check file type, page range, encryption, supported fields and size limits. Try one page."
            )
        return json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise ValueError("Local layout reader unavailable or timed out") from exc


def layouts(data, ext, page=0):
    if not 0 <= page <= 10000:
        raise ValueError("Choose a positive source page or 0 for all")
    return _worker(data, ext, page)


def describe(pages):
    return [
        {
            "layout": i,
            "slots": len(p["slots"]),
            "text_slots": sum(s["role"] in ("title", "body") for s in p["slots"]),
            "media_slots": sum(
                s["role"] == "media" and not s.get("brand_candidate")
                for s in p["slots"]
            ),
            "brand_candidates": sum(bool(s.get("brand_candidate")) for s in p["slots"]),
            "tables": [
                [s["rows"], s["cols"]] for s in p["slots"] if s["role"] == "table"
            ],
            "method": p.get("method", "document structure"),
        }
        for i, p in enumerate(pages, 1)
    ]


def review_asset(source: str) -> dict[str, object]:
    """Review one approved PPTX, PDF, DOCX, XLSX, EML or native Office template. Returns locations and capacities, never contents. For paired slides use review_pptx."""
    ext = suffix(source)
    if ext == "pptx":
        return review_pptx(source)
    raw = source_data(source)
    pages = layouts(raw, ext)
    report = {
        "sha256": digest(raw),
        "format": ext,
        "layouts": describe(pages),
        "writes": 0,
        "status": "review",
        "limits": "Layout inventory only. No factual, formula, visual or delivery checks.",
    }
    if ext == "eml":
        msg = BytesParser(policy=default).parsebytes(raw)
        report["attachments"] = len(list(msg.iter_attachments()))
        report["unsent"] = msg["X-Unsent"] == "1"
    elif ext == "pdf" and any(p.get("method") == "form" for p in pages):
        report["limits"] = (
            "Text field geometry only. Field values, scripts and signatures not evaluated."
        )
    elif ext != "potx":
        check = switch(raw, NATIVE[ext], False) if ext in NATIVE else raw
        result = extract(check, NATIVE.get(ext, ext))
        report["records"] = len(result["entries"])
        report["limits"] = result["gaps"]
    if raw != source_data(source):
        raise ValueError("Source changed during review")
    return report


def persisted_text(raw, kind):
    if kind == "eml":
        msg = BytesParser(policy=default).parsebytes(raw)
        if (
            msg["X-Unsent"] != "1"
            or any(msg[k] for k in ("From", "To", "Cc", "Bcc"))
            or msg.is_multipart()
        ):
            raise ValueError("Unexpected email envelope")
        return [
            str(msg["Subject"]),
            msg.get_content().replace("\r\n", "\n").rstrip("\n"),
        ]
    if kind == "pdf":
        from pypdf import PdfReader

        return [p.extract_text() for p in PdfReader(io.BytesIO(raw), strict=True).pages]
    entries = []
    with ZipFile(io.BytesIO(raw)) as z:
        if kind == "docx":
            names = ["word/document.xml"]
        else:
            pat = (
                r"ppt/slides/slide(\d+)\.xml"
                if kind == "pptx"
                else r"xl/worksheets/sheet(\d+)\.xml"
            )
            matched = [
                (int(m[1]), n) for n in z.namelist() if (m := re.fullmatch(pat, n))
            ]
            names = [n for _, n in sorted(matched)]
        for name in names:
            node = ET.fromstring(z.read(name), forbid_dtd=True)
            if kind == "xlsx" and node.find(".//{*}f") is not None:
                raise ValueError("Unexpected formula")
            entries.extend(
                t.text for t in node.iter() if t.tag.endswith("}t") and t.text
            )
    return entries


def norm(text):
    return " ".join(text.split())


def verify(raw, ext, sections=None):
    kind = NATIVE.get(ext, ext)
    pages = layouts(raw, ext)
    checks = ["reopened output", "layout structure"]
    if sections is not None:
        values = persisted_text(raw, kind)
        if kind == "xlsx":
            expected = [v for s in sections for row in s.rows for v in row if v]
            if values != expected:
                raise ValueError("Cell values changed after writing")
        else:
            text = norm(" ".join(values))
            for s in sections:
                for value in s.values():
                    if norm(value) and norm(value) not in text:
                        raise ValueError("Written document is missing requested text")
        checks.append("supplied text present")
    elif ext == "pdf":
        if not all(p.get("method") == "form" for p in pages):
            raise ValueError("Expected blank form")
        from pypdf import PdfReader

        if any(f.get("/V") for f in PdfReader(io.BytesIO(raw)).get_fields().values()):
            raise ValueError("Form contains existing values")
        checks.append("empty PDF text fields")
    else:
        texts = persisted_text(raw, kind)
        if not texts or any(
            not re.fullmatch(
                r"\[(?:Title|Subject|Image|Table|#|(?:Column|Text|Paragraph) [0-9]+)\]",
                line,
            )
            for text in texts
            for line in text.splitlines()
            if line
        ):
            raise ValueError("Template contains unexpected text")
        checks.append("placeholder text only")
    return {"checks": checks, "layouts": describe(pages)}


def save_new(path, data, ext, sections=None, source_check=None):
    if len(data) > 32 * 1024**2:
        raise ValueError("Result exceeds size limit")
    verification = verify(data, ext, sections)
    if source_check:
        source_check()
    try:
        with path.open("xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise ValueError("Output already exists") from exc
    saved = snapshot(path.parent, path.name)
    if data != saved:
        raise ValueError("Output changed. Do not rely on this file")
    verification["checks"].append("saved bytes match checked output")
    if source_check:
        source_check()
        verification["checks"].append("source unchanged")
    report = {
        "created": str(path),
        "writes": 1,
        "sha256": digest(saved),
        "status": "review_copy",
        **verification,
        "limits": "Check the layout and facts. No native fidelity guarantee. New templates exclude original wording, notes, formulas, images, attachments and recipients.",
    }
    if ext in ("pptx", "potx"):
        report["review"] = evaluate(
            switch(saved, "pptx", False) if ext == "potx" else saved
        )
        if ext == "potx":
            report["limits"] += (
                " PowerPoint rendering uses a presentation copy of the template."
            )
    return report


def check_version(source, data):
    if source_data(source) != data:
        raise ValueError("Input changed during processing")


def template_bytes(data, ext, filename, page):
    from .asset_writer import write

    target = suffix(filename)
    if target not in TEMPLATES:
        raise ValueError("Use .potx, .dotx, .xltx, .pdf or .eml for template output")
    pages = layouts(data, ext, page)
    kind = NATIVE.get(target, target)
    if kind == "eml" and ext != "eml":
        raise ValueError("For draft templates use a plain email source")
    if kind == "xlsx" and ext not in ("xlsx", "xltx"):
        raise ValueError("Use a spreadsheet source for an Excel template")
    return write(kind, pages)


def create_template(source: str, filename: str, page: int = 0) -> dict[str, object]:
    """Save a reusable design from an approved file only on request. Use .potx, .dotx, .xltx, fillable .pdf or unsent .eml. PDF can become editable Office layouts. Page 0 means all, otherwise a 1-based slide, page or sheet. New name only. Rebuilds generic placeholders without source text or media."""
    path = destination(filename)
    raw = source_data(source)
    data = template_bytes(raw, suffix(source), filename, page)
    return save_new(
        path, data, suffix(filename), source_check=lambda: check_version(source, raw)
    )


def audit_pictures(
    source: str,
    expected_count: int | None = None,
    min_ppi: int | None = None,
    display: DisplayTarget | None = None,
) -> dict[str, object]:
    """Inspect a local PPTX, DOCX or PDF for embedded, external, missing or unverifiable pictures without contacting the network. Use issue IDs and sha256 with repair_pictures. Supply expected_count to detect omissions and min_ppi (e.g. 96) for resolution, crop and duplicate checks. For mobile include display with the actual fitted page_width_px and zoom. See quality separately from link status."""
    ext = suffix(source)
    if ext not in ("pptx", "docx", "pdf"):
        raise ValueError("Choose PPTX, DOCX or PDF")
    raw = source_data(source)
    result = _worker(raw, "audit-" + ext, 0)
    if expected_count is not None:
        if not 0 <= expected_count <= 10000:
            raise ValueError("Check the expected picture count")
        result["expected_count"] = expected_count
        result["embedded_shortfall"] = max(0, expected_count - result["embedded"])
        if expected_count != result["embedded"]:
            result["status"] = "review"
    if min_ppi is not None or display:
        min_ppi = min_ppi if min_ppi is not None else 1
        if not 1 <= min_ppi <= 1200:
            raise ValueError("Choose a resolution of 1–1200 PPI")
        result["quality"] = _worker(raw, "quality-" + ext, min_ppi)
        if display:
            for row in result["quality"].get("placements", []):
                row["display"] = display.check(row)
                if row["display"]["status"] != "pass":
                    row["flags"].append(
                        "display_resolution"
                        if row["display"]["status"] == "larger_source_needed"
                        else "display_unverified"
                    )
                    result["quality"]["status"] = "review"
        if result["quality"]["status"] != "pass":
            result["status"] = "review"
    check_version(source, raw)
    return {**result, "sha256": digest(raw)}


def _local_images(names, *, keep_png=False):
    from .asset_routing import Picture

    images = {}
    hashes = {}
    if len(set(names)) > 16:
        raise ValueError("Use up to 16 unique local images.")
    total = 0
    for name in dict.fromkeys(names):
        if not re.fullmatch(
            r"[^/\\:\x00-\x1f]{1,190}\.(?:png|jpe?g|webp)", name, re.IGNORECASE
        ):
            raise ValueError(
                "Use local PNG, JPEG or WebP filenames. Import a public web image first."
            )
        data = snapshot(folder(), name)
        if len(data) > 10 * 1024**2:
            raise ValueError("Images are limited to 10 MiB each.")
        hashes[name] = digest(data)
        encoded = _worker(data, "picture", int(keep_png))
        total += len(encoded)
        if total > 24 * 1024**2:
            raise ValueError("Images exceed the 24 MiB combined limit.")
        images[name] = Picture(encoded, *struct.unpack(">II", encoded[16:24]))

    return images, hashes


def _prepare(
    filename,
    sections,
    template,
    template_sha256=None,
    images_sha256=None,
    brand=None,
    image_library=None,
):
    from .asset_routing import route

    kind = suffix(filename)
    if kind not in FORMATS or not 1 <= len(sections) <= 30:
        raise ValueError("Choose an asset extension and 1–30 sections")
    if (
        (kind == "eml" and len(sections) != 1)
        or (kind == "xlsx" and len(sections) > 12)
        or (kind == "pdf" and len(sections) > 20)
    ):
        raise ValueError("Use at most one email, 12 worksheets or 20 PDF pages.")
    if sum(len(v) for s in sections for v in s.values()) > 200000:
        raise ValueError("Content exceeds local creation limit")
    if (
        any(len(s.rows) > 40 or any(len(r) > 16 for r in s.rows) for s in sections)
        and kind != "xlsx"
    ):
        raise ValueError("Document tables support up to 40 rows and 16 columns")
    pages = None
    version = None
    if template:
        raw = source_data(template)
        version = digest(raw)
        if template_sha256 is not None and version != template_sha256:
            raise ValueError(
                "Template version changed. Preview the new version before writing."
            )
        pages = layouts(raw, suffix(template))
    elif template_sha256 is not None:
        raise ValueError("A version requires a template.")

    names = [n for s in sections for n in [*s.images, s.brand_image] if n is not None]
    if names and kind not in ("pptx", "docx", "pdf"):
        raise ValueError("Pictures require PPTX, DOCX or PDF.")
    automatic = any(s.image_requests for s in sections)
    if image_library and not automatic:
        raise ValueError("Specify image_requests to use an image library.")
    if automatic and (names or kind not in ("pptx", "docx", "pdf")):
        raise ValueError(
            "Use image_requests alone in PPTX, DOCX or PDF. Do not combine with explicit images."
        )
    images, hashes = _local_images(names)

    def recheck():
        if template:
            check_version(template, raw)
        for name, sha in hashes.items():
            if digest(snapshot(folder(), name)) != sha:
                raise ValueError("Image changed during processing.")

    stamp = digest(
        json.dumps(
            [[hashes[n] for n in [*s.images, s.brand_image] if n] for s in sections]
        ).encode()
    )
    if (
        not automatic
        and images_sha256 is not None
        and (not images or stamp != images_sha256)
    ):
        raise ValueError(
            "Picture set changed. Preview the images again before creating."
        )
    styles = {}
    if brand:
        from .asset_layout import FONT_NAMES
        from .lifecycle import Stop, resolve

        try:
            if kind != "pptx":
                raise Stop("This brand override supports PowerPoint only.")
            styles = resolve(brand)
            if not styles or ("font" in styles and styles["font"][0] not in FONT_NAMES):
                raise Stop("Choose a supported PowerPoint font and/or a hex accent.")
        except Stop as exc:
            return (
                {
                    "status": "needs_input",
                    "writes": 0,
                    "issues": [str(exc)],
                    "decisions": [],
                },
                [],
                None,
            )
    if automatic:
        from .picture_sources import choose

        plan, chosen, hashes = choose(kind, sections, pages, styles, image_library)
        if images_sha256 is not None and plan.get("images_sha256") != images_sha256:
            raise ValueError("Picture set or brief changed. Run plan_asset again.")
    else:
        plan, chosen = route(kind, pages, sections, images, styles)
    if styles:
        plan["brand_sources"] = {k: src for k, (_, src) in styles.items()}
    if version:
        plan["template_sha256"] = version
    if images:
        plan["approved_images"] = len(images)
        plan["images_sha256"] = stamp
    return plan, chosen, recheck if template or hashes else None


def plan_asset(
    filename: str,
    sections: list[Section],
    template: str | None = None,
    brand: Brand | None = None,
    image_library: str | None = None,
) -> dict[str, object]:
    """Preview without writing. For automatic sourcing use sections.image_requests with candidates or a local image_library JSON keyed by subject. Omit layout for auto. Pass returned template_sha256 and images_sha256 into create_asset. Optional ephemeral PPTX brand sources include explicit, approved and template with font and #RRGGBB accent. No text or pictures returned."""
    plan, _, check = _prepare(
        filename, sections, template, brand=brand, image_library=image_library
    )
    if check:
        check()
    return plan


def create_asset(
    filename: str,
    sections: list[Section],
    template: str | None = None,
    template_sha256: str | None = None,
    images_sha256: str | None = None,
    brand: Brand | None = None,
    image_library: str | None = None,
) -> dict[str, object]:
    """Create a NEW PPTX, DOCX, XLSX, PDF or unsent EML. Reuse a template or approved source once. Supply title, body, fields or literal rows. Layout defaults to auto, or pin a 1-based number. Use the same image_requests, image_library and images_sha256 returned by planning for automatic sourcing. A needs_input result writes nothing."""
    from .asset_writer import write_pages

    path = destination(filename)
    plan, chosen, check = _prepare(
        filename,
        sections,
        template,
        template_sha256,
        images_sha256,
        brand,
        image_library,
    )
    if plan["status"] != "ready":
        return plan
    if "sourcing" in plan and not images_sha256:
        raise ValueError(
            "Preview the approved selection with plan_asset and pass images_sha256."
        )
    kind = suffix(filename)
    data = write_pages(kind, chosen)
    if kind == "pptx":
        _check_slides(data, chosen)
    if plan.get("approved_images"):
        from .asset_portability import verify_images

        count = verify_images(data, kind, chosen)
        portability = _worker(data, "audit-" + kind, 0)
        if portability["status"] != "embedded" or portability["embedded"] != count:
            raise ValueError("Could not verify self-contained pictures. Nothing saved.")
    if "sourcing" in plan:
        expected = plan["sourcing"]["selected"]
        quality = _worker(data, "quality-" + kind, min(r["min_ppi"] for r in expected))
        actual = quality.get("placements", [])
        if len(expected) != len(actual):
            raise ValueError(
                "Could not verify the requested image count. No file saved."
            )
        for req, row in zip(expected, actual, strict=True):
            row["required_ppi"] = req["min_ppi"]
            if "display" in req:
                target = req["display"]
                row["display"] = DisplayTarget(
                    page_width_px=target["page_width_px"], zoom=target["zoom"]
                ).check(row)
                if row["display"]["status"] != "pass":
                    raise ValueError(
                        "The saved image does not meet the display target. No file saved."
                    )
            allowed = (
                {"duplicate", "possible_duplicate"} if req["repeat_allowed"] else set()
            )
            if (
                set(row["flags"]) - allowed
                or row.get("ppi", 0) < req["min_ppi"]
                or abs(row["ppi"] - req["ppi"]) > 0.2
            ):
                raise ValueError(
                    "Saved picture quality differs from the preview. No file saved."
                )
    elif plan.get("approved_images"):
        # Retain explicit requests, including intentional repeats, with a review report.
        quality = _worker(data, "quality-" + kind, 96)
    result = save_new(path, data, kind, sections, check)
    if plan.get("approved_images"):
        result["quality"] = quality
    if "sourcing" in plan:
        result["sourcing"] = plan["sourcing"]
        result["checks"].append(
            "required pictures, placement resolution, aspect ratio and crop"
        )
    if kind == "pptx":
        result["checks"].append("text and tables in their assigned slide positions")
    if plan.get("approved_images"):
        result["checks"].append("embedded picture content, count and order")
        result["pictures"] = portability
        result["images_sha256"] = plan["images_sha256"]
    result["decisions"] = plan["decisions"]
    if "brand_sources" in plan:
        result["brand_sources"] = plan["brand_sources"]
    if template:
        result["template_sha256"] = plan["template_sha256"]
    return result


def _check_slides(data, chosen):
    """Check each populated position. Finding the right words somewhere is insufficient."""
    from pptx import Presentation

    from .asset_writer import content, table_data

    deck = Presentation(io.BytesIO(data))
    for n, (slide, (layout, section)) in enumerate(
        zip(deck.slides, chosen, strict=True), 1
    ):
        planned = (
            (slot, text)
            for slot, text in zip(
                layout["slots"], content(layout, section), strict=True
            )
            if slot["role"] != "media" or "image" in slot
        )
        for shape, (slot, text) in zip(slide.shapes, planned, strict=True):
            role = slot["role"]
            if role == "media":
                valid = (
                    shape.shape_type == 13 and shape.image.blob == slot["image"].data
                )
            elif role == "table":
                valid = shape.has_table and [
                    [cell.text for cell in row.cells] for row in shape.table.rows
                ] == table_data(slot, section)
            else:
                expected = str(n) if role == "folio" else text
                valid = shape.has_text_frame and shape.text == expected
            if not valid:
                raise ValueError(f"PowerPoint {role} verification failed on slide {n}.")


def choose_template():
    """Interactive approval of one source and one new local template. No access grant is retained."""
    from tkinter import Tk, filedialog, messagebox

    window = Tk()
    window.withdraw()
    try:
        name = filedialog.askopenfilename(
            parent=window,
            title="Choose a design to reuse",
            filetypes=[
                (
                    "Local document",
                    "*.pptx *.pdf *.docx *.xlsx *.eml *.potx *.dotx *.xltx",
                )
            ],
        )
        if not name:
            return
        path = Path(name)
        ext = suffix(name)
        target = {"pptx": "potx", "docx": "dotx", "xlsx": "xltx"}.get(ext, ext)
        out = Path(
            os.getenv("MICROMANAGER_DIR", str(Path.home() / "MicroManager" / "Created"))
        )
        out.mkdir(exist_ok=True, parents=True)
        choice = filedialog.asksaveasfilename(
            parent=window,
            title="Save a new template without source content",
            initialdir=str(out),
            initialfile=path.stem + "-template." + target,
            defaultextension="." + target,
            filetypes=[
                (e.upper(), "*." + e) for e in dict.fromkeys([target, *TEMPLATES])
            ],
        )
        if not choice:
            return
        raw = snapshot(path.parent, path.name)

        def unchanged():
            if snapshot(path.parent, path.name) != raw:
                raise ValueError("Source changed")

        result = save_new(
            Path(choice),
            template_bytes(raw, ext, choice, 0),
            suffix(choice),
            source_check=unchanged,
        )
        messagebox.showinfo(
            "Template created",
            f"{result['created']}\n\nReview the placeholders before reuse. Pictures and source content were left out.",
            parent=window,
        )
    except (ValueError, OSError, ImportError) as exc:
        messagebox.showerror("Could not create template", str(exc), parent=window)
    finally:
        window.destroy()


def repair_pictures(
    source: str,
    filename: str,
    expected_sha256: str,
    replacements: dict[str, str] | None = None,
    reference: str | None = None,
) -> dict[str, object]:
    """Repair all picture issues in a NEW same-format PPTX, DOCX or PDF. Pass the exact sha256 from audit_pictures. Uses an embedded cache automatically. Otherwise supply an explicitly approved intact reference with matching content and geometry, or replacements mapping audit IDs to approved local image filenames. Never guess, fetch document links or overwrite. needs_input writes nothing."""
    kind = suffix(source)
    if (
        kind not in ("pptx", "docx", "pdf")
        or suffix(filename) != kind
        or (reference and suffix(reference) != kind)
    ):
        raise ValueError("Use the same PPTX, DOCX or PDF extension throughout.")
    path = destination(filename)
    raw = source_data(source)
    if digest(raw) != expected_sha256:
        raise ValueError("Source changed. Repeat audit_pictures and recheck issue IDs.")
    replacements = replacements or {}
    if len(replacements) > 128 or any(
        not re.fullmatch(r"(pic-\d{1,6}|pdf-\d{1,2}-\d{1,6})", k) for k in replacements
    ):
        raise ValueError("Use up to 128 issue IDs from audit_pictures.")
    prior = source_data(reference) if reference else b""
    images, hashes = _local_images(list(replacements.values()))
    names = list(images)
    blobs = [images[n].data for n in names]
    sizes = {
        "source": len(raw),
        "reference": len(prior),
        "images": list(map(len, blobs)),
        "map": {k: names.index(n) for k, n in replacements.items()},
    }
    packet = b"".join([json.dumps(sizes).encode(), b"\n", raw, prior, *blobs])
    report, data = _worker(packet, "repair-" + kind, 0)

    def check():
        check_version(source, raw)
        if reference:
            check_version(reference, prior)
        for name, sha in hashes.items():
            if digest(snapshot(folder(), name)) != sha:
                raise ValueError("Replacement changed. Review it again.")

    check()
    if not data:
        return {**report, "writes": 0, "source_sha256": expected_sha256}
    if report["status"] != "review_copy" or report["pictures"]["status"] != "embedded":
        raise ValueError("Picture repair incomplete. No copy written.")
    with path.open("xb") as out:
        out.write(data)
    if snapshot(path.parent, path.name) != data:
        raise ValueError("Saved file changed. Do not rely on this copy.")
    check()
    return {
        **report,
        "writes": 1,
        "created": str(path),
        "sha256": digest(data),
        "source_sha256": expected_sha256,
        "checks": [
            "source unchanged",
            "text and drawing geometry",
            "picture content and order",
            "saved bytes match checked output",
        ],
        "limits": "Review the new copy visually. A cached image may be older than its linked source. This checks pictures, not all document dependencies.",
    }
