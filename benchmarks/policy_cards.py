"""Reproduce the four model-card charts with synthetic orders over local MCP stdio."""

import asyncio
import json
import os
import platform
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryFile
from time import perf_counter_ns

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

APPS = {
    "XLSX": ["Excel"],
    "DOCX": ["Word"],
    "Outlook": ["Outlook"],
    "Office": ["Excel", "Word", "PowerPoint", "Outlook"],
}


def fixture(pack):
    apps = APPS[pack]
    rows, rules, expected = [], [], {}
    for i in range(96):
        group = i % 4
        unit = f"U{group}"
        amount = 882040 + (i % 3 - 1 if pack == "XLSX" else -(i + 1))
        statuses = dict.fromkeys(apps, "Clear")
        changed = apps
        decision = "propose"
        rule = {
            "unit": unit,
            "source": apps[group % len(apps)],
            "state": "Approved",
            "verified": True,
            "revision": 1,
            "text": "From 2028-02-01 until 2028-03-10 (exclusive): Hold when the invoice is at most $8,820.40 and the delay exceeds 2 days.",
        }
        variants = [rule]
        if pack == "XLSX":
            decision = "propose" if amount <= 882040 else "keep"
        elif pack == "DOCX":
            revised = rule | {
                "text": rule["text"].replace("Hold when", "Clear when"),
                "revision": 2,
            }
            if group == 0:
                variants.append(revised | {"state": "Draft"})
            elif group == 1:
                variants.append(revised)
                decision = "keep"
            elif group == 2:
                variants.append(revised | {"revision": 1})
                decision = "inspect"
            else:
                variants = [
                    rule | {"text": rule["text"].replace("2028-03-10", "2028-03-09")}
                ]
                decision = "inspect"
        elif pack == "Outlook":
            if group == 1:
                variants = [rule | {"state": "Quoted"}]
            elif group == 2:
                variants.append(rule | {"state": "Revoked", "revision": 2})
            elif group == 3:
                variants = [rule | {"verified": False}]
            if group:
                decision = "inspect"
        else:
            changed = [app for index, app in enumerate(apps) if (i % 16) & (1 << index)]
            statuses = {app: "Clear" if app in changed else "Hold" for app in apps}
            decision = "propose" if changed else "keep"
        if i < 4:
            rules.extend(variants)
        key = f"P{i:02}"
        rows.append(
            {
                "id": key,
                "unit": unit,
                "event": "Ordinary",
                "usd_cents": amount,
                "days": 3 + i // 4,
                "date": "2028-03-09",
                "statuses": statuses,
            }
        )
        expected[key] = (decision, changed if decision == "propose" else [])
    return rows, rules, expected


async def measure(session, pack):
    rows, rules, expected = fixture(pack)

    def request(chunk):
        units = {r["unit"] for r in chunk}
        return {
            "pack": pack,
            "runtime": "json",
            "orders": chunk,
            "boundaries": [],
            "rules": [r for r in rules if r["unit"] in units],
        }

    requests = {"single": [request([row]) for row in rows], "batch": [request(rows)]}

    async def run(mode):
        replies = []
        start = perf_counter_ns()
        for args in requests[mode]:
            replies.append(await session.call_tool("review_policy", args))
        elapsed = (perf_counter_ns() - start) / 1e6
        results = {}
        for reply in replies:
            assert not reply.isError, reply.content
            item = reply.structuredContent
            assert item["writes"] == 0 and item["execution"]["runtime"] == "json"
            results.update(item["orders"])
        assert set(results) == set(expected)
        for key, (action, changed) in expected.items():
            got = results[key]
            assert got["action"] == action and got.get("apps", []) == changed, (
                key,
                got,
                action,
            )
            if changed:
                assert got["target"] == "Hold"
        return elapsed, results

    _, reference = await run("batch")
    await run("single")
    raw = {"single": [], "batch": []}
    for i in range(6):
        for mode in ["batch", "single"] if i % 2 else ["single", "batch"]:
            elapsed, results = await run(mode)
            assert results == reference
            raw[mode].append(elapsed)
    return {
        "pack": pack,
        "test": "synthetic structured orders",
        "mode": "JSON CPU, warm local stdio",
        "python": platform.python_version(),
        "host": platform.system() + " " + platform.machine(),
        "orders": len(rows),
        "writes": 0,
        "actions": dict(Counter(v["action"] for v in reference.values())),
        "by_unit": {
            f"U{i}": dict(
                Counter(
                    reference[r["id"]]["action"] for r in rows if r["unit"] == f"U{i}"
                )
            )
            for i in range(4)
        },
        "statuses": len(rows) * len(APPS[pack]),
        "mismatches": sum(len(v.get("apps", [])) for v in reference.values()),
        "ms": raw,
        "median_ms": {name: median(values) for name, values in raw.items()},
    }


async def main():
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("HF_HUB_OFFLINE", "MICROMANAGER_HOME")
    }
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().parents[1] / "launch.py")],
        env=env,
    )
    with TemporaryFile(mode="w+") as err:
        async with (
            stdio_client(params, errlog=err) as pipes,
            ClientSession(*pipes) as session,
        ):
            await session.initialize()
            for pack in APPS:
                print(json.dumps(await measure(session, pack)), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
