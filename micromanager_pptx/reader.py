"""Bounded reader subprocess. Takes bytes on stdin. Never opens a document path."""

import asyncio
import csv
import hashlib
import io
import json
import os
import re
import sys
from email.parser import BytesParser
from email.policy import default
from zipfile import ZipFile

from defusedxml import ElementTree as ET

M = 1024**2
LIMIT = 200000
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class Stop(Exception):
    pass


def require(test, why="Invalid or unsupported document structure"):
    if not test:
        raise Stop(why)


def ocr(data, index):
    require(sys.platform == "win32", "Scan requires local Windows OCR")
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(data) as doc:
        page = doc[index]
        w, h = page.get_size()
        require(0 < w <= 5000 and 0 < h <= 5000)
        scale = min(3, 3000 / max(w, h))
        buf = io.BytesIO()
        page.render(scale=scale, draw_annots=False).to_pil().save(buf, "PNG")
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    async def scan():
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(buf.getvalue())
        await writer.store_async()
        writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        engine = OcrEngine.try_create_from_user_profile_languages()
        require(engine is not None, "Install a local OCR language")
        result = await engine.recognize_async(bitmap)
        return [
            {
                "text": line.text,
                "x": line.words[0].bounding_rect.x,
                "y": line.words[0].bounding_rect.y,
            }
            for line in result.lines
            if line.words
        ]

    lines = asyncio.run(scan())
    require(lines, "No legible OCR lines")
    return lines


def read(data, ext):
    entries = []
    gaps = set()
    remaining = 6 * M

    def put(ref, text, kind="native"):
        nonlocal remaining
        text = str(text).strip()
        if not text:
            return
        remaining -= len(text) + len(ref)
        require(
            remaining >= 0 and len(entries) < LIMIT and len(text) <= 65536,
            "Evidence limit exceeded",
        )
        entries.append([ref, text, kind])

    if ext in ("ppt", "doc", "xls", "msg"):
        require(data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")))
        raise Stop(
            "Legacy container requires a trusted local reader. Item type unverified"
        )
    if ext == "rtf":
        require(data.startswith(b"{\\rtf"))
        raise Stop("RTF requires a trusted local reader")
    if ext == "pdf":
        require(data.startswith(b"%PDF-"))
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(data), strict=True)
        require(not pdf.is_encrypted, "Encrypted PDF needs authorized local access")
        root = pdf.root_object
        require(
            not any(
                k in root
                for k in ["/AcroForm", "/Perms", "/OpenAction", "/AA", "/Collection"]
            ),
            "Form, signed or active PDF needs separate verification",
        )
        require(0 < len(pdf.pages) <= 150, "PDF page limit")
        scans = 0
        for i, page in enumerate(pdf.pages):
            ref = f"page {i + 1}"
            text = page.extract_text().strip()
            if text:
                put(ref, text)
                if "/XObject" in page.get("/Resources", {}).get_object():
                    gaps.add("Page images may contain additional evidence")
            else:
                scans += 1
                require(scans <= 8, "Scan limit")
                gaps.add("Windows OCR requires visual confirmation")
                for line in ocr(data, i):
                    put(
                        f"{ref} px {int(line['x'])},{int(line['y'])}",
                        line["text"],
                        "ocr",
                    )
        gaps.add("Appearance and signatures unchecked")
    elif ext in ("csv", "tsv"):
        require(b"\0" not in data)
        rows = csv.reader(
            io.StringIO(data.decode("utf-8-sig"), newline=""),
            delimiter="," if ext == "csv" else "\t",
            strict=True,
        )
        for i, row in enumerate(rows, 1):
            require(
                1 < len(row) <= 16384 and i <= LIMIT, "Expected bounded delimited rows"
            )
            for j, value in enumerate(row, 1):
                put(f"row {i} col {j}", value, "literal")
        gaps.add("Literal values only. No recalculation")
    elif ext == "eml":
        require(len(data) <= 4 * M)
        msg = BytesParser(policy=default).parsebytes(data)
        require(msg["From"] and not msg.defects)
        for key in ("From", "To", "Cc", "Subject", "Date"):
            if msg[key]:
                put(key, msg[key], "header")
        body = msg.get_body(preferencelist=("plain",))
        require(body and not body.defects, "Plain email body unavailable")
        for i, line in enumerate(body.get_content().splitlines(), 1):
            put(
                f"body line {i}",
                line,
                "quoted" if line.lstrip().startswith(">") else "body",
            )
        for i, part in enumerate(msg.walk()):
            require(i < 100 and not part.defects)
            if part.get_filename() or part.get_content_disposition() == "attachment":
                payload = part.get_payload(decode=True)
                require(payload is not None, "Nested messages require review")
                put(f"attachment {i}", hashlib.sha256(payload).hexdigest(), "hash")
        gaps.add("Sender, quoted material, attachments and alternate bodies unverified")
    else:
        require(data.startswith(b"PK\x03\x04"))
        with ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            require(
                len(names) <= 5000 and len({n.casefold() for n in names}) == len(names)
            )
            require(sum(p.file_size for p in z.infolist()) <= 64 * M, "Expansion limit")
            for p in z.infolist():
                require(
                    not (p.flag_bits & 1)
                    and not p.filename.startswith("/")
                    and "\\" not in p.filename
                    and ".." not in p.filename.split("/")
                )

            def xml(n):
                require(z.getinfo(n).file_size <= 12 * M, "XML part limit")
                return ET.fromstring(z.read(n), forbid_dtd=True)

            if ext in ("ods", "odt"):
                require(z.getinfo("mimetype").file_size < 128)
                require(
                    z.read("mimetype")
                    == b"application/vnd.oasis.opendocument."
                    + (b"text" if ext == "odt" else b"spreadsheet")
                )
                raise Stop("OpenDocument conversion not verified")
            types = {
                t.get("PartName"): t.get("ContentType")
                for t in xml("[Content_Types].xml")
            }
            if ext == "xlsb":
                require("/xl/workbook.bin" in types)
                raise Stop("Binary sheet reader unavailable")
            family, main = {
                "ppt": ("presentationml", "ppt/presentation.xml"),
                "pps": ("presentationml", "ppt/presentation.xml"),
                "pot": ("presentationml", "ppt/presentation.xml"),
                "doc": ("wordprocessingml", "word/document.xml"),
                "dot": ("wordprocessingml", "word/document.xml"),
                "xls": ("spreadsheetml", "xl/workbook.xml"),
            }[ext[:3]]
            kind = {"ppsx": "slideshow", "potx": "template", "dotx": "template"}.get(
                ext,
                {"ppt": "presentation", "doc": "document", "xls": "sheet"}.get(ext[:3]),
            )
            if ext.endswith("m"):
                expected = (
                    "application/vnd.ms-"
                    + {
                        "pptm": "powerpoint.presentation",
                        "docm": "word.document",
                        "xlsm": "excel.sheet",
                    }[ext]
                    + ".macroEnabled.main+xml"
                )
            else:
                expected = (
                    "application/vnd.openxmlformats-officedocument."
                    + family
                    + "."
                    + kind
                    + ".main+xml"
                )
            require(
                types.get("/" + main) == expected, "Package type and extension differ"
            )
            doc = xml(main)
            gaps.add("Layout, links, macros and embedded content unchecked")
            if main.startswith("word"):
                require(doc.tag == W + "document")
                for i, p in enumerate(doc.iter(W + "p"), 1):
                    put(
                        f"paragraph {i}", "".join(t.text or "" for t in p.iter(W + "t"))
                    )
                gaps.add("Body only. Fields, revisions and pagination unverified")
            else:
                folder = main.split("/")[0]
                rels = xml(folder + "/_rels/" + main.split("/")[1] + ".rels")
                targets = {
                    r.get("Id"): r.get("Target", "")
                    for r in rels
                    if r.get("TargetMode", "Internal") == "Internal"
                }

                def target(item, pattern):
                    n = targets[item.get(ID)]
                    name = n[1:] if n.startswith("/") else folder + "/" + n
                    require(re.fullmatch(pattern, name))
                    return xml(name)

                if folder == "ppt":
                    require(doc.tag == P + "presentation")
                    for i, item in enumerate(
                        doc.findall(P + "sldIdLst/" + P + "sldId"), 1
                    ):
                        slide = target(item, r"ppt/slides/slide\d+\.xml")
                        require(slide.tag == P + "sld")
                        for j, shape in enumerate(slide.iter(P + "sp"), 1):
                            put(
                                f"slide {i} shape {j}"
                                + (
                                    " hidden"
                                    if slide.get("show") in ("0", "false")
                                    else ""
                                ),
                                "\n".join(
                                    "".join(t.text or "" for t in p.iter(A + "t"))
                                    for p in shape.iter(A + "p")
                                ),
                            )
                    gaps.add(
                        "Slide shapes only. Charts, notes, tables and masters unchecked"
                    )
                else:
                    require(doc.tag == X + "workbook")
                    strings = []
                    if "xl/sharedStrings.xml" in names:
                        strings = [
                            "".join(t.text or "" for t in s.iter(X + "t"))
                            for s in xml("xl/sharedStrings.xml").iter(X + "si")
                        ]
                    for i, item in enumerate(
                        doc.findall(X + "sheets/" + X + "sheet"), 1
                    ):
                        sheet = target(item, r"xl/worksheets/sheet\d+\.xml")
                        require(sheet.tag == X + "worksheet")
                        seen = set()
                        for cell in sheet.iter(X + "c"):
                            address = cell.get("r", "")
                            require(
                                re.fullmatch("[A-Z]{1,3}[1-9][0-9]{0,6}", address)
                                and address not in seen
                            )
                            seen.add(address)
                            ref = f"sheet {i} {address}"
                            value = cell.findtext(X + "v", "")
                            if cell.find(X + "f") is not None:
                                put(ref, "=" + cell.findtext(X + "f", ""), "formula")
                            elif cell.get("t") == "s":
                                require(value.isdecimal())
                                put(ref, strings[int(value)])
                            elif cell.get("t") == "inlineStr":
                                put(
                                    ref,
                                    "".join(t.text or "" for t in cell.iter(X + "t")),
                                )
                            else:
                                put(ref, value, cell.get("t", "number"))
                    gaps.add(
                        "All sheets. Styles, hidden state, dependencies and pivots unchecked. Formulas unevaluated"
                    )
    require(entries, "No supported evidence")
    return {"entries": entries, "gaps": sorted(gaps)}


def windows_limit():
    """Restrict committed memory in this short-lived process before parsing input."""
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [
            ("process_time", c.c_longlong),
            ("job_time", c.c_longlong),
            ("flags", w.DWORD),
            ("min_ws", c.c_size_t),
            ("max_ws", c.c_size_t),
            ("active", w.DWORD),
            ("affinity", c.c_size_t),
            ("priority", w.DWORD),
            ("scheduling", w.DWORD),
        ]

    class Extended(c.Structure):
        _fields_ = [
            ("basic", Basic),
            ("io", c.c_ulonglong * 6),
            ("process_memory", c.c_size_t),
            ("job_memory", c.c_size_t),
            ("peak_process", c.c_size_t),
            ("peak_job", c.c_size_t),
        ]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.GetCurrentProcess.restype = w.HANDLE
    job = kernel.CreateJobObjectW(None, None)
    require(job, "Cannot create reader job")
    limits = Extended()
    limits.basic.flags = 0x100
    limits.process_memory = 768 * M
    require(
        kernel.SetInformationJobObject(
            w.HANDLE(job), 9, c.byref(limits), c.sizeof(limits)
        )
        and kernel.AssignProcessToJobObject(
            w.HANDLE(job), w.HANDLE(kernel.GetCurrentProcess())
        ),
        "Cannot constrain reader",
    )


if __name__ == "__main__":
    try:
        if os.name == "nt":
            windows_limit()
        if os.name == "posix":
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (768 * M, 768 * M))
        data = sys.stdin.buffer.read(32 * M + 1)
        require(0 < len(data) <= 32 * M, "File size limit")
        result = read(data, sys.argv[1])
    except Stop as error:
        result = {"stop": str(error)}
    except ImportError:
        result = {"stop": "Install the optional local reader dependencies"}
    except Exception:  # noqa: BLE001 - do not expose parser diagnostics or input text
        result = {"stop": "Malformed document or reader failure"}
    print(json.dumps(result, ensure_ascii=True))
