"""Read selected evidence from stdin in a short-lived, resource-bounded process."""

import asyncio
import io
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

if __package__:
    from . import reader
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import reader

require = reader.require
# Exclude digits embedded in codes (A320, Q1) and badly grouped thousands.
NUMBER = re.compile(
    r"(?<![\w,.])(?:\(\s*)?[-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:\s*\))?(?![\w]|[,.]\d)"
)


def flat(text):
    return " ".join(
        text.replace("\u2013", "-").replace("\u2019", "'").split()
    ).casefold()


def number(text, query):
    anchor = flat(query["anchor"])
    if query.get("row"):
        rows = [flat(line) for line in text.splitlines()]
        hits = [
            s
            for s in rows
            if s.startswith(anchor + " ")
            and NUMBER.match(s[len(anchor) :].lstrip(" $"))
        ]
        require(len(hits) == 1, "missing or ambiguous row")
        text = hits[0]
    body = flat(text)
    require(anchor and body.count(anchor) == 1, "missing or ambiguous anchor")
    chunk = body.partition(anchor)[2][: query["window"]]
    matches = list(NUMBER.finditer(chunk))
    k = query["index"] - 1
    require(len(matches) > k, "number unavailable")
    end = matches[k].end()
    require(
        end != len(chunk) or len(body.partition(anchor)[2]) == len(chunk), "truncated"
    )
    raw = matches[k][0].replace("−", "-").replace(",", "").replace(" ", "")
    require(raw.startswith("(") == raw.endswith(")"), "ambiguous sign")
    return str(Decimal("-" + raw[1:-1] if raw.startswith("(") else raw))


async def ocr(blob):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(blob)
    await writer.store_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    require(decoder.pixel_width * decoder.pixel_height <= 10000000)
    bmp = await decoder.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_user_profile_languages()
    require(engine is not None)
    return "\n".join(line.text for line in (await engine.recognize_async(bmp)).lines)


def load(data, ext):
    if ext != "pdf":
        with ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            require(
                len(names) <= 4096 and len({n.lower() for n in names}) == len(names)
            )
            require(sum(f.file_size for f in z.infolist()) < 64 * 1024**2)
            require(
                not any(
                    "vbaproject" in n.lower()
                    or "activex/" in n.lower()
                    or "/embeddings/" in n.lower()
                    for n in names
                )
            )
            require(
                all(
                    not f.flag_bits & 1 and f.file_size <= 14 * 1024**2
                    for f in z.infolist()
                )
            )
    if ext == "xlsx":
        from openpyxl import load_workbook

        return load_workbook(
            io.BytesIO(data), read_only=False, keep_links=False, data_only=False
        )
    if ext == "docx":
        from docx import Document

        return Document(io.BytesIO(data))
    if ext == "pptx":
        from pptx import Presentation

        return Presentation(io.BytesIO(data))
    from pypdf import PdfReader

    require(ext == "pdf" and data.startswith(b"%PDF-"))
    pdf = PdfReader(io.BytesIO(data), strict=True)
    require(
        not pdf.is_encrypted
        and len(pdf.pages) <= 150
        and not any(k in pdf.root_object for k in ("/OpenAction", "/AA", "/Collection"))
    )
    # Some static filings carry only a default font and an empty form array.
    if "/AcroForm" in pdf.root_object:
        from pypdf.generic import ArrayObject, DictionaryObject

        form = pdf.root_object["/AcroForm"]
        require(
            isinstance(form, DictionaryObject)
            and set(form) <= {"/Fields", "/DA", "/DR"}
            and "/Fields" in form
            and isinstance(form["/Fields"], ArrayObject)
            and not form["/Fields"],
            "interactive or unknown form",
        )
    for page in pdf.pages:
        require("/AA" not in page)
        if "/Annots" in page:
            require(
                all(a.get_object().get("/Subtype") == "/Link" for a in page["/Annots"]),
                "annotation may change visible evidence",
            )
    return pdf


def field(doc, q, ext, cache):
    page = q["page"]
    if ext == "xlsx":
        sheet = doc[q["sheet"]]
        cell = sheet[q["cell"]]
        require(
            sheet.sheet_state == "visible"
            and not sheet.row_dimensions[cell.row].hidden
            and not any(
                c.hidden and c.min <= cell.column <= c.max
                for c in sheet.column_dimensions.values()
            ),
            "hidden",
        )
        require(
            flat(str(sheet.cell(cell.row, 1).value)) == flat(q["anchor"]), "row label"
        )
        require(
            cell.data_type == "n"
            and type(cell.value) in (float, int)
            and not cell.is_date,
            "not a numeric literal",
        )
        return str(cell.value)
    if page not in cache:
        if ext == "docx":
            cache[page] = doc.paragraphs[page - 1].text
        elif ext == "pdf":
            cache[page] = doc.pages[page - 1].extract_text()
        else:
            slide = doc.slides[page - 1]
            require(slide._element.get("show", "1") in ("1", "true"), "hidden")
            shapes = list(slide.shapes)
            if q["ocr"]:
                require(
                    len(shapes) == 1 and shapes[0].shape_type == 13,
                    "expected a slide image",
                )
                image = shapes[0]
                require(
                    not any(
                        (
                            image.crop_left,
                            image.crop_right,
                            image.crop_bottom,
                            image.crop_top,
                            image.rotation,
                        )
                    ),
                    "cropped or rotated",
                )
                cache[page] = asyncio.run(ocr(image.image.blob))
            else:
                cache[page] = "\n".join(s.text for s in shapes if s.has_text_frame)
        require(len(cache[page]) < 400000)
    return number(cache[page], q)


def main():
    if os.name == "nt":
        reader.windows_limit()
    else:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
    queries = json.loads(sys.stdin.buffer.readline(65536))
    data = sys.stdin.buffer.read(16 * 1024**2 + 1)
    require(0 < len(data) <= 16 * 1024**2)
    ext = sys.argv[1]
    doc = load(data, ext)
    out = {}
    cache = {}
    for key, q in queries.items():
        try:
            out[key] = field(doc, q, ext, cache)
        except (IndexError, ValueError, KeyError, ArithmeticError, reader.Stop):
            out[key] = None
    return out


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except Exception:  # noqa: BLE001 - do not leak text or file content
        print("{}")
