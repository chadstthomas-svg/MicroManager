"""Record real calls to two local MicroManager servers and replay the completion times."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from time import perf_counter

import imageio_ffmpeg
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from policy_cards import fixture

TITLES = {
    "Office": (
        "Can four apps agree on 96 orders?",
        "Synthetic orders across Excel, Word, PowerPoint and Outlook",
    ),
    "XLSX": (
        "Which invoices cross the threshold?",
        "96 synthetic orders around a one-cent boundary",
    ),
    "DOCX": (
        "Which policy revision applies?",
        "96 synthetic orders with dated rules and revisions",
    ),
    "Outlook": (
        "Which approvals still count?",
        "96 synthetic orders with current, revoked or quoted evidence",
    ),
    "PPTX": (
        "How fast can we triage 96 slides?",
        "96 synthetic observations, including missing sources and motion",
    ),
}


def requests(pack):
    if pack == "PPTX":
        sample = json.loads(
            (HERE.parents[1] / "micromanager_pptx/example.json").read_bytes()
        )
        rows = [
            dict(
                sample,
                has_source=i % 7 != 0,
                moving=i % 11 == 0,
                kind=("picture", "chart", "table", "text")[i % 4],
                changed_pixels=sample["changed_pixels"] + i * 121,
            )
            for i in range(96)
        ]
        return (
            [("score_observation", {"observation": r}) for r in rows],
            ("score_batch", {"observations": rows, "runtime": "json"}),
            None,
        )
    rows, rules, expected = fixture(pack)

    def request(chunk):
        units = {r["unit"] for r in chunk}
        return "review_policy", {
            "pack": pack,
            "runtime": "json",
            "orders": chunk,
            "boundaries": [],
            "rules": [r for r in rules if r["unit"] in units],
        }

    return [request([r]) for r in rows], request(rows), expected


async def response(session, request):
    reply = await session.call_tool(*request)
    if reply.isError:
        raise ValueError(str(reply.content)[:200])
    return reply.structuredContent


async def record(browser, options, pack, clients):
    singles, batch, expected = requests(pack)
    for client in clients:
        await response(client, singles[0])
        await response(client, batch)
    context = await browser.new_context(
        viewport={"width": 1280, "height": 720},
        offline=True,
        record_video_dir=str(options.output),
        record_video_size={"width": 1280, "height": 720},
    )
    page = await context.new_page()
    await page.goto((HERE / "console.html").as_uri())
    title, hint = TITLES[pack]
    await page.evaluate("setup", {"title": title, "hint": hint, "pack": pack})
    await page.wait_for_timeout(2000)
    times = [[], []]

    async def run(idx, work):
        results = []
        for req in work:
            item = await response(clients[idx], req)
            times[idx].extend(
                [round((perf_counter() - begin) * 1000, 3)] * (96 if idx else 1)
            )
            results.append(item)
        return results

    await page.evaluate("live", times)
    begin = perf_counter()
    pending = asyncio.gather(run(0, singles), run(1, [batch]))
    while not pending.done():
        await asyncio.sleep(0.04)
        await page.evaluate("live", times)
    one, many = await pending
    if expected:
        assert all(r["writes"] == 0 for r in one + many)
        results = {k: v for item in one for k, v in item["orders"].items()}
        assert results == many[0]["orders"] and len(results) == 96
        for key, (action, apps) in expected.items():
            assert (
                results[key]["action"] == action
                and results[key].get("apps", []) == apps
            )
            if apps:
                assert results[key]["target"] == "Hold"
    else:
        assert one == many[0]["results"] and many[0]["edit_authorized"] is False
        for item in one:
            if item["tree_used"]:
                assert item["edit_authorized"] is False
            else:
                assert item["vote"] in {"defer", "abstain"} and not item.get(
                    "edit_authorized"
                )
    await page.evaluate("live", times)
    await page.wait_for_timeout(950)
    await page.evaluate("replay", [times, 7800])
    await page.evaluate("done", times)
    assert await page.evaluate(
        "document.querySelector('section').getBoundingClientRect().bottom<622"
    )
    await page.wait_for_timeout(350)
    await page.screenshot(path=str(options.output / (pack + ".png")))
    await page.wait_for_timeout(3800)
    await context.close()
    source = await page.video.path()
    result = {
        "pack": pack,
        "individual_ms": times[0][-1],
        "batch_ms": times[1][-1],
        "equal_decisions": 96,
        "writes": 0,
        "individual_completion_ms": times[0],
        "replay_ms": 7800,
        "runtime": "JSON CPU",
        "transport": "two warm local stdio servers",
    }
    (options.output / (pack + ".json")).write_text(json.dumps(result, indent=2) + "\n")
    print(pack, times[0][-1], times[1][-1], flush=True)
    encode(source, options.output / (pack + ".mp4"))


def encode(source, target):
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
    )


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("packs", nargs="*")
    options = parser.parse_args()
    options.output.mkdir(exist_ok=True, parents=True)
    async with AsyncExitStack() as stack:
        clients = []
        for _ in range(2):
            env = {
                k: os.environ[k]
                for k in ("MICROMANAGER_HOME", "HF_HUB_OFFLINE")
                if k in os.environ
            }
            env["MICROMANAGER_CREATE"] = "0"
            params = StdioServerParameters(command=options.server, args=[], env=env)
            stream = await stack.enter_async_context(
                stdio_client(params, errlog=sys.stderr)
            )
            session = await stack.enter_async_context(ClientSession(*stream))
            await session.initialize()
            clients.append(session)
        pw = await stack.enter_async_context(async_playwright())
        browser = await pw.chromium.launch(channel=options.channel, headless=True)
        try:
            for pack in options.packs or TITLES:
                await record(browser, options, pack, clients)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
