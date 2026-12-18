"""Bounded local waits and replay protection for explicitly requested photo jobs."""

import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from pathlib import Path

from .assets import source_data
from .decks import folder
from .lifecycle import digest, snapshot

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="photo-preview")
_lock = threading.Lock()
_jobs = {}


def ledger():
    # No document paths, prompts, references or pixels are persisted.
    root = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache"))
        / "MicroManager"
        / "preview-receipts"
    )
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(root / "jobs.sqlite", timeout=2)
    db.execute(
        "CREATE TABLE IF NOT EXISTS jobs (slot TEXT PRIMARY KEY, token TEXT, started INT, receipt TEXT)"
    )
    return db


def verify(root, params, receipt):
    if root != folder() or os.getenv("MICROMANAGER_CREATE") != "1":
        raise ValueError("Preview scope changed")
    if digest(source_data(params["source"])) != params["expected_sha256"].lower():
        raise ValueError("Source changed since preview")
    for policy in params["policies"]:
        for key in ("reference", "protected_logo", "alternative"):
            src = getattr(policy, key, None)
            if src and (
                not src.sha256 or digest(snapshot(root, src.file)) != src.sha256.lower()
            ):
                raise ValueError("Preview dependency changed or unpinned")
    for pos, sha in receipt:
        name = f"{params['prefix']}-{pos}.png"
        if digest(snapshot(root, name)) != sha:
            raise ValueError("Saved preview changed. Inspect it before continuing.")


def receipt_for(result):
    return [
        [v["position"], v["preview_sha256"]]
        for v in result["results"]
        if "preview" in v
    ]


def execute(fn, params, root, slot, token):
    try:
        if root != folder():
            raise ValueError("Preview scope changed")
        report = fn(**params)
        receipt = receipt_for(report)
        with closing(ledger()) as db, db:
            db.execute(
                "UPDATE jobs SET receipt=? WHERE slot=? AND token=?",
                (json.dumps(receipt), slot, token),
            )
        return report
    except Exception:
        # Never overwrite even if an interrupted request published only part of its output.
        with closing(ledger()) as db, db:
            db.execute(
                "DELETE FROM jobs WHERE slot=? AND token=? AND receipt IS NULL",
                (slot, token),
            )
        raise


def submit(fn, params, wait_ms, model):
    if type(wait_ms) is not int or not 0 <= wait_ms <= 20000:
        raise ValueError("wait_ms must be between 0 and 20000")
    if os.getenv("MICROMANAGER_CREATE") != "1":
        raise ValueError("Creation disabled")
    root = folder()
    key = json.dumps(
        params,
        sort_keys=True,
        default=lambda p: p.model_dump(mode="json"),
        allow_nan=False,
    )
    slot = digest(
        (os.path.normcase(str(root)) + "\0" + params["prefix"].casefold()).encode()
    )
    token = digest((slot + model + key).encode())
    now = int(time.time())

    def pending():
        return {
            "status": "pending",
            "job": token,
            "writes": 0,
            "retry_after_ms": 1500,
            "instruction": "Repeat preview_photo with identical inputs and prefix. Only wait_ms may change. The original job may still write.",
        }

    with _lock:
        # Keep full diagnostics in memory only, with a compact durable receipt after restart.
        for old, (job, _, start) in list(_jobs.items()):
            if job.done() and (
                now - start > 900 or len(_jobs) > 32 or job.exception() is not None
            ):
                _jobs.pop(old)
        existing = _jobs.get(slot)
        if existing:
            job, prior, _ = existing
            if prior != token:
                raise ValueError("Prefix reserved for a different preview")
        else:
            if any(not x[0].done() for x in _jobs.values()):
                raise ValueError(
                    "Preview running. Wait for it before starting another request."
                )
            with closing(ledger()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM jobs WHERE started<?", (now - 86400,))
                row = db.execute(
                    "SELECT token, started, receipt FROM jobs WHERE slot=?", (slot,)
                ).fetchone()
                if row is None:
                    db.execute(
                        "INSERT INTO jobs VALUES (?,?,?,NULL)", (slot, token, now)
                    )
            if row:
                if row[0] != token:
                    raise ValueError("Prefix reserved for a different preview")
                if row[2] is None:
                    if now - row[1] > 600:
                        raise ValueError(
                            "Unconfirmed preview. Inspect existing outputs before using a fresh prefix."
                        )
                    return pending()
                receipt = json.loads(row[2])
                verify(root, params, receipt)
                return {
                    "status": "recovered",
                    "job": token,
                    "writes": 0,
                    "original_writes": len(receipt),
                    "results": [
                        {
                            "position": i,
                            "preview": f"{params['prefix']}-{i}.png",
                            "preview_sha256": sha,
                        }
                        for i, sha in receipt
                    ],
                }
            job = _pool.submit(execute, fn, params, root, slot, token)
            _jobs[slot] = (job, token, now)
    try:
        result = job.result(wait_ms / 1000)
    except TimeoutError:
        if job.done():
            result = job.result()
        else:
            return pending()
    if existing:
        verify(root, params, receipt_for(result))
        return dict(
            result,
            job=token,
            recovered=True,
            writes=0,
            original_writes=result["writes"],
        )
    return dict(result, job=token)
