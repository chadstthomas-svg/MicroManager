"""Corrupt generated documents without opening an external resource."""

import io
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from micromanager_pptx.assets import (
    Section,
    audit_pictures,
    create_asset,
    repair_pictures,
)

URL = "https://images.example.invalid/cannot-fetch.png"
FORMATS = ("pptx", "docx", "pdf")


def damage(raw, kind, mode):
    buf = io.BytesIO()
    if kind == "pdf":
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject, TextStringObject

        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(raw)))
        objects = writer.pages[0]["/Resources"]["/XObject"]
        name = next(iter(objects))
        if mode == "missing":
            del objects[name]
        elif mode == "linked":
            stream = DecodedStreamObject()
            stream.set_data(b"")
            for k in (
                "/Type",
                "/Subtype",
                "/Width",
                "/Height",
                "/ColorSpace",
                "/BitsPerComponent",
            ):
                stream[NameObject(k)] = objects[name][k]
            stream[NameObject("/F")] = TextStringObject(URL)
            objects[name] = writer._add_object(stream)
        elif mode == "signed":
            writer.root_object[NameObject("/Perms")] = NameObject("/DocMDP")
            del objects[name]
        writer.compress_identical_objects(
            remove_duplicates=False, remove_unreferenced=True
        )
        writer.write(buf)
    else:
        from lxml import etree as xml

        from micromanager_pptx.asset_repair import REL, R, image_path, relfile

        part = "ppt/slides/slide1.xml" if kind == "pptx" else "word/document.xml"
        with ZipFile(io.BytesIO(raw)) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        root = xml.fromstring(parts[part])
        node = root.find(".//{*}blip")
        rels = xml.fromstring(parts[relfile(part)])
        target = image_path(part, node, {relfile(part): rels})
        if mode == "corrupt":
            parts[target] = b"bad pixels"
        elif mode != "cache":
            del parts[target]
        if mode == "signed":
            parts["_xmlsignatures/sig1.xml"] = b"<signature/>"
        if mode in ("cache", "linked"):
            if mode == "cache":
                rel = xml.SubElement(
                    rels, REL + "Relationship", Type=R[1:-1] + "/image", Id="rIdCache"
                )
            else:
                rid = node.attrib.pop(R + "embed")
                rel = next(r for r in rels if r.get("Id") == rid)
            rel.set("TargetMode", "External")
            rel.set("Target", URL)
            node.set(R + "link", rel.get("Id"))
            parts[relfile(part)] = xml.tostring(rels)
            parts[part] = xml.tostring(root)
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
            for name, data in parts.items():
                z.writestr(name, data)
    return buf.getvalue()


@unittest.skipUnless(
    all(find_spec(n) for n in ("pptx", "docx", "reportlab", "pypdf", "PIL")),
    "Install assets",
)
class Repairs(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(
            os.environ,
            MICROMANAGER_DIR=temp.name,
            MICROMANAGER_CREATE="1",
            MICROMANAGER_RENDER="0",
        )
        env.start()
        self.addCleanup(env.stop)
        Image.new("RGBA", (80, 40), (0, 105, 75, 195)).save(self.root / "image.png")

    def prepare(self, kind, mode):
        src = "original." + kind
        if not (self.root / src).exists():
            create_asset(
                src,
                [Section(title="Original", body="Some words", images=["image.png"])],
            )
        inp = mode + "." + kind
        raw = damage((self.root / src).read_bytes(), kind, mode)
        (self.root / inp).write_bytes(raw)
        report = audit_pictures(inp)
        self.assertEqual(report["status"], "review")
        self.assertNotIn(URL, str(report))
        self.assertEqual(report["issue_count"], 1)
        return inp, report["sha256"], report["issues"][0]["id"]

    def test_recovery_and_preservation(self):
        for kind in FORMATS:
            modes = ["missing", "linked"] + (
                [] if kind == "pdf" else ["cache", "corrupt"]
            )
            for mode in modes:
                with self.subTest(kind=kind, mode=mode):
                    src, sha, key = self.prepare(kind, mode)
                    out = "recovered-" + src
                    opts = {}
                    if mode == "missing":
                        opts["reference"] = "original." + kind
                    elif mode != "cache":
                        opts["replacements"] = {key: "image.png"}
                    result = repair_pictures(src, out, sha, **opts)
                    self.assertEqual(result["status"], "review_copy", result)
                    self.assertEqual(result["pictures"]["embedded"], 1)
                    self.assertEqual(audit_pictures(src)["sha256"], sha)
                    self.assertEqual(audit_pictures(out)["issue_count"], 0)
                    if kind == "pdf":
                        self.assertNotIn(URL.encode(), (self.root / out).read_bytes())
                    else:
                        with ZipFile(self.root / out) as z:
                            self.assertFalse(
                                any(
                                    URL.encode() in z.read(n)
                                    for n in z.namelist()
                                    if n.endswith(".rels")
                                )
                            )

    def test_no_unapproved_or_partial_writes(self):
        for kind in FORMATS:
            src, sha, key = self.prepare(kind, "linked")
            out = "recovered." + kind
            create_asset(
                "other." + kind, [Section(title="Not the same", images=["image.png"])]
            )
            for opts in (
                {},
                {"reference": "other." + kind},
                {"replacements": {"pic-999": "image.png"}},
            ):
                self.assertEqual(repair_pictures(src, out, sha, **opts)["writes"], 0)
            for bad in (URL, "../image.png"):
                with self.assertRaises(ValueError):
                    repair_pictures(src, out, sha, {key: bad})
            for dest, pin in ((src, sha), (out, "0" * 64), ("../" + out, sha)):
                with self.assertRaises(ValueError):
                    repair_pictures(src, dest, pin)
            src, sha, key = self.prepare(kind, "signed")
            self.assertEqual(
                repair_pictures(src, out, sha, {key: "image.png"})["writes"], 0
            )
            self.assertFalse((self.root / out).exists())

    def test_clean_copy_is_noop(self):
        create_asset("a.pdf", [Section(title="No pictures")])
        report = audit_pictures("a.pdf")
        self.assertEqual(
            repair_pictures("a.pdf", "b.pdf", report["sha256"])["status"], "no_change"
        )
        self.assertFalse((self.root / "b.pdf").exists())

    def test_partial_mapping_and_shared_image_relationship(self):
        from lxml import etree as xml
        from PIL import Image

        from micromanager_pptx.asset_repair import REL, R, relfile

        part = "word/document.xml"
        create_asset("healthy.docx", [Section(title="Mixed", images=["image.png"] * 3)])
        with ZipFile(self.root / "healthy.docx") as z:
            parts = {n: z.read(n) for n in z.namelist()}
        root = xml.fromstring(parts[part])
        nodes = root.findall(".//{*}blip")
        self.assertEqual(len({node.get(R + "embed") for node in nodes}), 1)
        rels = xml.fromstring(parts[relfile(part)])
        xml.SubElement(
            rels,
            REL + "Relationship",
            Id="rIdBroken",
            Type=R[1:-1] + "/image",
            TargetMode="External",
            Target=URL,
        )
        del nodes[0].attrib[R + "embed"]
        nodes[0].set(R + "link", "rIdBroken")
        nodes[1].set(R + "embed", "rIdMissing")
        parts[part] = xml.tostring(root)
        parts[relfile(part)] = xml.tostring(rels)
        with ZipFile(self.root / "mixed.docx", "w") as z:
            for name, data in parts.items():
                z.writestr(name, data)
        report = audit_pictures("mixed.docx")
        self.assertEqual([i["id"] for i in report["issues"]], ["pic-1", "pic-2"])
        self.assertEqual(report["issues"][0]["section"], "document")
        args = ("mixed.docx", "fixed.docx", report["sha256"])
        result = repair_pictures(*args, {"pic-1": "image.png"})
        self.assertEqual(result["missing"], ["pic-2"])
        self.assertFalse((self.root / "fixed.docx").exists())
        Image.new("RGB", (80, 40), "orange").save(self.root / "other.png")
        result = repair_pictures(*args, {"pic-1": "other.png", "pic-2": "image.png"})
        self.assertEqual(result["pictures"]["embedded"], 3)
        from docx import Document

        doc = Document(self.root / "fixed.docx")
        colors = []
        for shape in doc.inline_shapes:
            rid = shape._inline.graphic.graphicData.pic.blipFill.blip.embed
            with Image.open(io.BytesIO(doc.part.related_parts[rid].blob)) as im:
                colors.append(im.convert("RGBA").getpixel((0, 0)))
        self.assertEqual(
            colors, [(255, 165, 0, 255), (0, 105, 75, 195), (0, 105, 75, 195)]
        )

    def test_multiple_pages_preserve_healthy_draws(self):
        from PIL import Image

        Image.new("RGB", (80, 40), "orange").save(self.root / "other.png")
        for kind in ("pptx", "pdf"):
            original = "multi." + kind
            create_asset(
                original,
                [
                    Section(title=t, images=[n])
                    for t, n in [("First", "image.png"), ("Second", "other.png")]
                ],
            )
            source = "bad." + kind
            (self.root / source).write_bytes(
                damage((self.root / original).read_bytes(), kind, "missing")
            )
            report = audit_pictures(source)
            self.assertEqual(
                report["issues"][0]["slide" if kind == "pptx" else "page"], 1
            )
            result = repair_pictures(
                source, "good." + kind, report["sha256"], reference=original
            )
            self.assertEqual(result["pictures"]["embedded"], 2)

    def test_defer_unsupported_fields_and_nested_pdf(self):
        from docx import Document
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from reportlab.pdfgen.canvas import Canvas

        doc = Document()
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), ' INCLUDEPICTURE "' + URL + '" ')
        doc.add_paragraph()._p.append(field)
        doc.save(self.root / "field.docx")
        canvas = Canvas(str(self.root / "field.pdf"))
        canvas.beginForm("art")
        canvas.drawImage(str(self.root / "image.png"), 0, 0)
        canvas.endForm()
        canvas.doForm("art")
        canvas.save()
        for kind in ("docx", "pdf"):
            source = "field." + kind
            report = audit_pictures(source)
            self.assertEqual(report["status"], "review")
            self.assertNotIn(URL, str(report))
            opts = {} if kind == "docx" else {"pdf-1-1": "image.png"}
            self.assertEqual(
                repair_pictures(source, "no." + kind, report["sha256"], opts)["writes"],
                0,
            )
            self.assertFalse((self.root / ("no." + kind)).exists())
