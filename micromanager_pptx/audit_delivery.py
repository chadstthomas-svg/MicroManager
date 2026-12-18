"""App-only, no-publish review of pinned public or locally approved files."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .audit_rules import Audit, evaluate
from .decks import folder
from .lifecycle import digest, snapshot

TOOL = "audit_files"
URI = "ui://micromanager/audit.html"


def _read(root, file):
    data = snapshot(root, file.file)
    if len(data) > 16 * 1024**2 or digest(data) != file.sha256:
        raise ValueError("Evidence changed or outside size limit")
    return data


def extract(raw, name, selectors):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "USERPROFILE",
            "LOCALAPPDATA",
            "SYSTEMDRIVE",
            "TEMP",
            "TMP",
            "LANG",
        }
    }
    worker = Path(__file__).with_name("audit_worker.py")
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(worker), Path(name).suffix[1:]],
            input=json.dumps(selectors).encode() + b"\n" + raw,
            env=env,
            capture_output=True,
            timeout=18,
            check=True,
        )
        result = json.loads(child.stdout)
        if not isinstance(result, dict):
            result = {}
    except (ValueError, OSError, subprocess.SubprocessError):
        result = {}
    return {k: result.get(k) for k in selectors}


def report(root, plan, selection="{}"):
    values = {}
    for file in plan.files:
        queries = {
            k: q.model_dump() for k, q in plan.fields.items() if q.file == file.file
        }
        values.update(extract(_read(root, file), file.file, queries))
    rows = evaluate(plan, values, selection)
    return json.dumps(
        {
            "version": "audit-v1",
            "plan": plan.fingerprint,
            "selection": digest(selection.encode()),
            "evidence": values,
            "records": rows,
            "writes": 0,
        },
        sort_keys=True,
    )


def verify(raw, plan, root, selection="{}"):
    data = json.loads(raw)
    values = data["evidence"]
    validate_evidence(plan, values)
    expected = {
        "version": "audit-v1",
        "plan": plan.fingerprint,
        "selection": digest(selection.encode()),
        "evidence": values,
        "records": evaluate(plan, values, selection),
        "writes": 0,
    }
    if expected != data:
        raise ValueError("Audit does not match approved request")
    for f in plan.files:
        _read(root, f)
    return data


def audit_server():
    plan = Audit.model_validate_json(os.environ.get("MICROMANAGER_AUDIT", ""))
    root = folder()

    def audit(selection: str = "{}") -> str:
        """Read only approved evidence. No files are created, edited or shared."""
        raw = report(root, plan, selection)
        verify(raw, plan, root, selection)
        return raw

    return read_only_server(audit)


def read_only_server(audit):
    server = FastMCP("MicroManager read-only audit")

    @server.resource(URI, mime_type="text/html;profile=mcp-app")
    def status() -> str:
        return '<!doctype html><meta charset="utf-8"><title>Local audit</title><p>Read-only review. Results return to the calling host.</p>'

    server.add_tool(
        audit,
        name=TOOL,
        structured_output=False,
        meta={"ui": {"resourceUri": URI, "visibility": ["app"]}},
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    return server


def validate_evidence(plan, values):
    if (
        not isinstance(values, dict)
        or set(values) != set(plan.fields)
        or any(
            v is not None
            and (
                not isinstance(v, str)
                or not re.fullmatch(r"-?[0-9]{1,18}(?:\.[0-9]{1,10})?", v)
            )
            for v in values.values()
        )
    ):
        raise ValueError("Invalid evidence")
