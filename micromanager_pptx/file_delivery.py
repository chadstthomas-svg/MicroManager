"""App-only, single-plan MCP operation for bounded cross-format count requests."""

import base64
import html
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Lock

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .decks import folder
from .file_intake import FilePlan, decisions
from .lifecycle import Stop, digest, publish_copy, snapshot

TOOL = "process_files"
URI = "ui://micromanager/files.html"


def inspect(data, ext, key, value):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "LOCALAPPDATA",
            "LANG",
            "SYSTEMDRIVE",
        }
    }
    try:
        p = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).with_name("file_worker.py")),
                ext,
                key,
                "" if value is None else str(value),
            ],
            input=data,
            capture_output=True,
            env=env,
            timeout=10,
            check=True,
        )
        return json.loads(p.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"stop": "reader failed"}


def checked(root, item):
    raw = snapshot(root, item.source)
    if digest(raw) != item.sha256:
        raise Stop("Input changed")
    return raw


def _preflight(root, plan, *, fresh):
    if not root.is_dir():
        raise Stop("Missing review directory")
    names = [plan.receipt] + [i.output for i in plan.items if i.output]
    for name in names:
        if fresh and os.path.lexists(root / name):
            raise Stop("Choose unused destinations")
    for item in plan.items:
        checked(root, item)


def _fact(plan, item, key):
    candidates = [
        f
        for f in plan.facts
        if f.scope == item.scope
        and f.metric.lower() == key
        and (
            not f.only_sha256
            or (item.sha256 == f.only_sha256 and item.source == f.only_source)
        )
    ]
    if not candidates:
        return None, "no evidence"
    if len({f.value for f in candidates}) != 1:
        return None, "conflicting evidence"
    return candidates[0].value, "once" if any(
        f.only_sha256 for f in candidates
    ) else "shared"


def _result(root, plan, item, intent, seen):
    action, key, via = intent
    rec = {
        "source": item.source,
        "input_sha256": item.sha256,
        "action": action,
        "metric": key,
        "via": via,
        "reused": False,
        "status": "review",
    }
    if action == "REVIEW":
        return dict(rec, reason="unresolved wording")
    if action == "HOLD":
        return dict(rec, status="preserved")
    if action == "UPDATE" and not item.output:
        return dict(rec, reason="no output permission")
    cache_key = item.scope, key
    if cache_key in seen:
        value, kind = seen[cache_key], "shared"
        rec["reused"] = True
    else:
        value, kind = _fact(plan, item, key)
    if value is None:
        return dict(rec, reason=kind)
    check = inspect(
        checked(root, item),
        Path(item.source).suffix[1:],
        key,
        value if action == "UPDATE" else None,
    )
    if "stop" in check:
        return dict(rec, reason=check["stop"])
    old = check["value"]
    rec.update(expected=value, observed=old, location=check["ref"])
    if action == "CHECK" or old == value:
        rec.update(status="match" if old == value else "mismatch")
    else:
        if not check.get("copy"):
            return dict(rec, reason="unverified output")
        copy = base64.b64decode(check["copy"], validate=True)
        publish_copy(root / item.output, copy, lambda: checked(root, item))
        rec.update(status="corrected", output=item.output, sha256=digest(copy))
    if (
        kind == "shared"
        and rec["status"] in ("corrected", "match")
        and not any(
            f.only_sha256 and f.scope == item.scope and f.metric.lower() == key
            for f in plan.facts
        )
    ):
        seen[cache_key] = value
    return rec


def _receipt(plan, reply):
    return {
        "version": "files-v1",
        "plan": plan.fingerprint,
        "selection": digest(reply.encode()),
        "records": [],
    }


def process(root, plan, reply=""):
    """Reject a changed input before any write. Each published file is atomic."""
    if len(reply) > 256:
        raise Stop("Selection too long")
    _preflight(root, plan, fresh=True)
    receipt = _receipt(plan, reply)
    seen = {}
    for item, intent in zip(plan.items, decisions(plan, reply), strict=True):
        receipt["records"].append(_result(root, plan, item, intent, seen))
    raw = json.dumps(receipt, indent=2, ensure_ascii=True).encode()
    publish_copy(root / plan.receipt, raw, lambda: _preflight(root, plan, fresh=False))
    return json.dumps({"receipt": plan.receipt, "sha256": digest(raw)})


def verify_files(raw, plan, root, reply=""):
    receipt = snapshot(root, plan.receipt)
    if json.loads(raw) != {"receipt": plan.receipt, "sha256": digest(receipt)}:
        raise Stop("Wrong receipt")
    report = json.loads(receipt)
    expected = _receipt(plan, reply)
    rows = report.pop("records")
    if report != {k: v for k, v in expected.items() if k != "records"} or len(
        rows
    ) != len(plan.items):
        raise Stop("Plan mismatch")
    for item, row, (action, key, via) in zip(
        plan.items, rows, decisions(plan, reply), strict=True
    ):
        checked(root, item)
        if (
            row["source"],
            row["input_sha256"],
            row["action"],
            row["metric"],
            row["via"],
        ) != (item.source, item.sha256, action, key, via):
            raise Stop("Request mismatch")
        status = row["status"]
        if status == "corrected":
            if (
                action != "UPDATE"
                or not item.output
                or row["output"] != item.output
                or digest(snapshot(root, item.output)) != row["sha256"]
            ):
                raise Stop("Copy does not match")
        elif (
            "output" in row
            or "sha256" in row
            or (item.output and os.path.lexists(root / item.output))
        ):
            raise Stop("Unexpected copy")
        if status in ("match", "mismatch", "corrected"):
            value, _ = _fact(plan, item, key)
            if (
                action not in ("CHECK", "UPDATE")
                or value is None
                or value != row["expected"]
                or (row["observed"] == value) != (status == "match")
                or (status == "mismatch" and action != "CHECK")
            ):
                raise Stop("Fact mismatch")
        elif not (
            (status == "review" and row.get("reason"))
            or (status == "preserved" and action == "HOLD")
        ):
            raise Stop("Unknown disposition")
    return {**report, "records": rows}


def files_server():
    config = os.environ.get("MICROMANAGER_PORTFOLIO")
    if config is not None:
        if "MICROMANAGER_FILE_PLAN" in os.environ:
            raise Stop("Select one plan")
        from . import portfolio_delivery
        from .portfolio_intake import Portfolio

        plan = Portfolio.model_validate_json(config)
        execute = portfolio_delivery.process
        verify = portfolio_delivery.verify_files
    else:
        plan = FilePlan.model_validate_json(
            os.environ.get("MICROMANAGER_FILE_PLAN", "")
        )
        execute = process
        verify = verify_files
    root = folder()
    default = "{}" if config is not None else ""
    server = FastMCP("MicroManager files")
    lock = Lock()
    saved = None

    def run(selection: str = "") -> str:
        """Execute this approved batch once. Supply only bounded language choices."""
        nonlocal saved
        with lock:
            if saved is None:
                result = execute(root, plan, selection or default)
                verify(result, plan, root, selection or default)
                saved = (result, selection)
            result, prior = saved
            if prior != selection:
                raise Stop("Selection changed")
            verify(result, plan, root, selection or default)
            return result

    @server.resource(URI, mime_type="text/html;profile=mcp-app")
    def view() -> str:
        text = "Waiting for the approved operation."
        if saved:
            text = json.dumps(
                verify(saved[0], plan, root, saved[1] or default), indent=2
            )
        return (
            '<!doctype html><meta charset="utf-8"><title>File review</title><pre>'
            + html.escape(text)
            + "</pre>"
        )

    server.add_tool(
        run,
        name=TOOL,
        structured_output=False,
        meta={"ui": {"resourceUri": URI, "visibility": ["app"]}},
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    return server
