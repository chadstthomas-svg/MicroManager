"""Make a disposable PDF with an original chart. Film recovery via the installed MCP."""

import argparse
import asyncio
import base64
import hashlib
import io
import json
import tempfile
from pathlib import Path

import pypdfium2 as pdfium
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from playwright.async_api import async_playwright
from pypdf import PdfReader, PdfWriter
from record import HERE, encode, response
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def render(data, scale=2):
    with pdfium.PdfDocument(data) as doc:
        out = io.BytesIO()
        doc[0].render(scale=scale).to_pil().save(out, format="PNG")
        return out.getvalue()


def url(data):
    return "data:image/png;base64," + base64.b64encode(data).decode()


def create(folder):
    raw = io.BytesIO()
    c = Canvas(raw, pagesize=(468, 142))
    for index, amount in enumerate((36, 45, 39, 52, 58, 64, 77, 86)):
        x = 4 + index * 59
        y = amount * 1.07
        c.setFillColor(HexColor("#006558" if index > 4 else "#a6d8c8"))
        c.roundRect(x, 26, 46, y, 4, stroke=0, fill=1)
        c.setFillColor(HexColor("#07142c"))
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(x + 23, 32 + y, str(amount) + "%")
        c.setFont("Helvetica", 12)
        c.drawCentredString(x + 23, 6, "Week " + str(index + 1))
    c.showPage()
    c.save()
    chart = render(raw.getvalue(), 3)
    sheet = io.BytesIO()
    c = Canvas(sheet, pagesize=(520, 292))
    c.setFillColor(HexColor("#006558"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(26, 260, "OPERATIONS    /    TRAINING")
    c.setFillColor(HexColor("#07142c"))
    c.setFont("Times-Bold", 26)
    c.drawString(26, 224, "Course completion by week")
    c.drawImage(ImageReader(io.BytesIO(chart)), 26, 60, width=468, height=142)
    c.setStrokeColor(HexColor("#ccd0d5"))
    c.line(26, 46, 494, 46)
    c.setFont("Helvetica", 12)
    c.drawString(26, 21, "Training cohort   /   Synthetic data")
    c.drawRightString(494, 21, "01")
    c.showPage()
    c.save()
    original = sheet.getvalue()
    (folder / "Original.pdf").write_bytes(original)
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(original)))
    objects = writer.pages[0]["/Resources"]["/XObject"]
    del objects[next(iter(objects))]
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    writer.write(folder / "Received.pdf")
    return render(original)


async def film(options, folder):
    reference = create(folder)
    before = (folder / "Received.pdf").read_bytes()
    starting = render(before)
    assert starting != reference
    params = StdioServerParameters(
        command=options.server,
        args=[],
        env={
            "MICROMANAGER_DIR": str(folder),
            "MICROMANAGER_CREATE": "1",
            "HF_HUB_OFFLINE": "1",
        },
    )
    async with (
        stdio_client(params) as pipes,
        ClientSession(*pipes) as session,
        async_playwright() as pw,
    ):
        await session.initialize()
        browser = await pw.chromium.launch(channel=options.channel, headless=True)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            offline=True,
            record_video_dir=str(options.output),
            record_video_size={"width": 1280, "height": 720},
        )
        page = await context.new_page()
        await page.goto((HERE / "repair.html").as_uri())

        async def step(**data):
            await page.evaluate("step", data)

        await step(before=url(starting), after=url(starting))
        await page.wait_for_timeout(2300)
        await step(
            b="Checking the image reference",
            headline="1   /   Audit the incoming file",
            caption="audit_pictures",
        )
        problem = await response(
            session, ("audit_pictures", {"source": "Received.pdf", "expected_count": 1})
        )
        assert (
            problem["missing"] == 1
            and problem["sha256"] == hashlib.sha256(before).hexdigest()
        )
        await step(
            a="1 missing", b="1 issue found", caption="One broken image reference"
        )
        await page.wait_for_timeout(2100)
        await step(
            b="Restoring the chart",
            headline="2   /   Repair a new copy",
            caption="Use the matching approved PDF",
        )
        repaired = await response(
            session,
            (
                "repair_pictures",
                {
                    "source": "Received.pdf",
                    "filename": "Fixed.pdf",
                    "reference": "Original.pdf",
                    "expected_sha256": problem["sha256"],
                },
            ),
        )
        assert (
            repaired["writes"] == 1 and before == (folder / "Received.pdf").read_bytes()
        )
        final = (folder / "Fixed.pdf").read_bytes()
        await step(after=url(render(final)), b="1 embedded")
        await page.wait_for_timeout(2000)
        await step(
            b="Verifying offline",
            headline="3   /   Open the copy on its own",
            caption="No source image in the receiving folder",
        )
        with tempfile.TemporaryDirectory() as recipient:
            copy = Path(recipient) / "Only.pdf"
            copy.write_bytes(final)
            received = render(copy.read_bytes())
            assert received == reference and len(list(copy.parent.iterdir())) == 1
        check = await response(
            session, ("audit_pictures", {"source": "Fixed.pdf", "expected_count": 1})
        )
        assert (
            check["embedded"] == 1
            and check["issue_count"] == 0
            and check["status"] == "embedded"
        )
        await step(
            b="Offline render verified",
            after=url(received),
            headline="The chart matches the approved original",
            caption="1 restored   ·   0 remaining issues",
        )
        await page.wait_for_timeout(700)
        assert await page.evaluate(
            "document.querySelector('section').getBoundingClientRect().bottom<622"
        )
        await page.screenshot(path=str(options.output / "Repair.png"))
        await page.wait_for_timeout(3900)
        await context.close()
        source = await page.video.path()
        await browser.close()
        report = {
            "missing_before": 1,
            "embedded_after": 1,
            "original_unchanged": True,
            "recipient_files": 1,
            "remaining_image_issues": check["issue_count"],
            "render_scale": 2,
            "reference_png_sha256": hashlib.sha256(reference).hexdigest(),
            "recipient_png_sha256": hashlib.sha256(received).hexdigest(),
        }
        (options.output / "Repair.json").write_text(json.dumps(report, indent=2) + "\n")
        encode(source, options.output / "Repair.mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as sandbox:
        asyncio.run(film(args, Path(sandbox)))
