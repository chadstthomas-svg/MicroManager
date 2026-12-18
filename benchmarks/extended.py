"""Run two independent warm MCP clients, separately by default. Emit NDJSON for a live monitor."""

import asyncio
import hashlib
import json
import multiprocessing as mp
import os
import platform
import sys
from pathlib import Path
from tempfile import TemporaryFile
from time import perf_counter_ns

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from policy_cards import fixture


async def worker(size, start, queue, count):
    rows, rules, expected = fixture("Office")
    requests = []
    for i in range(count):
        for j in range(0, 96, size):
            part = [dict(r, id=f"B{i:03}" + r["id"]) for r in rows[j : j + size]]
            units = {r["unit"] for r in part}
            requests.append(
                {
                    "orders": part,
                    "rules": [r for r in rules if r["unit"] in units],
                    "boundaries": [],
                    "pack": "Office",
                    "runtime": "json",
                }
            )
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve().parents[1] / "launch.py")],
        env={
            k: os.environ[k]
            for k in ("HF_HUB_OFFLINE", "MICROMANAGER_HOME")
            if k in os.environ
        },
    )
    with TemporaryFile(mode="w+") as err:
        async with (
            stdio_client(params, errlog=err) as pipes,
            ClientSession(*pipes) as client,
        ):
            await client.initialize()

            async def call(req):
                reply = await client.call_tool("review_policy", req)
                obj = reply.structuredContent
                if (
                    reply.isError
                    or obj["writes"]
                    or obj["execution"]["runtime"] != "json"
                ):
                    raise RuntimeError(str(reply.content)[:400])
                got = obj["orders"]
                if set(got) != {x["id"] for x in req["orders"]}:
                    raise ValueError("incomplete reply")
                for k, v in got.items():
                    action, apps = expected[k[-3:]]
                    if (
                        v["action"] != action
                        or v.get("apps", []) != apps
                        or (apps and v["target"] != "Hold")
                    ):
                        raise ValueError(k)
                return got

            for req in requests[: 96 // size]:
                await call(req)
            queue.put(("ready", size))
            start.wait(90)
            if not start.is_set():
                raise TimeoutError()
            begin = perf_counter_ns()
            data = {}
            stamps = []
            last = 0
            for req in requests:
                data.update(await call(req))
                t = perf_counter_ns()
                stamps.append(t)
                if t - last > 20_000_000 or len(data) == count * 96:
                    queue.put(("live", size, len(data), t))
                    last = t
            digest = hashlib.sha256(
                json.dumps(data, sort_keys=True).encode()
            ).hexdigest()
            queue.put(("done", size, begin, stamps, digest))


def launch(*args):
    asyncio.run(worker(*args))


def run(path, count=100, separate=True):
    def send(**event):
        print(json.dumps(event), flush=True)

    start = mp.Event()
    q = mp.Queue()
    tasks = []
    try:
        runs = {}
        for group in [[96], [1]] if separate else [[1, 96]]:
            start.clear()
            for size in group:
                p = mp.Process(target=launch, args=(size, start, q, count))
                p.start()
                tasks.append(p)
            for _ in group:
                if q.get(timeout=60)[0] != "ready":
                    raise ValueError("startup")
            origin = perf_counter_ns()
            start.set()
            send(start=True, group=group)
            while len(runs) < len(tasks):
                name, size, *values = q.get(timeout=30)
                if name == "live":
                    send(size=size, n=values[0], ms=(values[1] - origin) / 1e6)
                else:
                    begin, times, digest = values
                    runs[str(size)] = {
                        "offset_ms": (begin - origin) / 1e6,
                        "ms": [(t - origin) / 1e6 for t in times],
                        "sha256": digest,
                    }
            for p in tasks:
                p.join(15)
                if p.exitcode != 0:
                    raise RuntimeError("worker failed")
        if runs["1"]["sha256"] != runs["96"]["sha256"]:
            raise ValueError("decision mismatch")
        ratio = runs["1"]["ms"][-1] / runs["96"]["ms"][-1]
        record = {
            "orders": count * 96,
            "writes": 0,
            "ratio": ratio,
            "runs": runs,
            "host": platform.platform(),
            "python": platform.python_version(),
            "separate": separate,
            "fixture_sha256": hashlib.sha256(
                Path(__file__).with_name("policy_cards.py").read_bytes()
            ).hexdigest(),
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "runtime": "JSON CPU, warm local stdio including validation",
        }
        path.write_text(json.dumps(record), encoding="utf8")
        send(verified=ratio)
    finally:
        for p in tasks:
            if p.is_alive():
                p.terminate()


if __name__ == "__main__":
    run(
        Path(sys.argv[1]),
        int(sys.argv[2]) if len(sys.argv) > 2 else 100,
        "--concurrent" not in sys.argv,
    )
