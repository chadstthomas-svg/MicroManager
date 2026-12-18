"""One verified output per document, even when several counts change."""

import base64
import json
import os
from pathlib import Path

from .file_delivery import _fact, _preflight, checked, inspect
from .lifecycle import Stop, digest, publish_copy, snapshot
from .portfolio_intake import resolve


def _row(intent):
    return {
        "action": intent.action,
        "metric": intent.metric,
        "via": intent.via,
        "status": "review",
    }


def _competing(actions, key):
    kinds = {a.action for a in actions if a.metric == key}
    return "UPDATE" in kinds and len(kinds) > 1


def _document(root, plan, item, actions, seen):
    original = checked(root, item)
    ext = Path(item.source).suffix[1:]
    candidate = original
    record = {"source": item.source, "input_sha256": item.sha256, "steps": []}
    steps = record["steps"]
    edits = {}
    for intent in actions:
        row = _row(intent)
        steps.append(row)
        key = intent.metric
        if intent.action == "REVIEW":
            row["reason"] = "unresolved wording"
            continue
        if _competing(actions, key):
            row["reason"] = "competing instructions"
            continue
        if intent.action == "HOLD":
            row["status"] = "preserved"
            continue
        update = intent.action == "UPDATE"
        if update and not item.output:
            row["reason"] = "no output permission"
            continue
        value, kind = _fact(plan, item, key)
        if value is None:
            row["reason"] = kind
            continue
        row["reused"] = kind == "shared" and (item.scope, key, value) in seen
        if update and key in edits:
            row.update(edits[key])
            continue
        result = inspect(
            candidate if update else original, ext, key, value if update else None
        )
        if "stop" in result:
            row["reason"] = result["stop"]
            continue
        row.update(location=result["ref"], observed=result["value"], expected=value)
        if value == result["value"]:
            row["status"] = "match"
        elif not update:
            row["status"] = "mismatch"
        elif result.get("copy"):
            candidate = base64.b64decode(result["copy"], validate=True)
            row["status"] = "corrected"
            edits[key] = {
                k: row[k] for k in ("location", "observed", "expected", "status")
            }
        else:
            row["reason"] = "unverified output"

    blocked = any(r["status"] == "review" for r in steps)
    if edits and not blocked:
        # A later change must preserve all earlier outcomes, including check-only counts.
        for row in steps:
            if "observed" not in row:
                continue
            check = inspect(candidate, ext, row["metric"], None)
            want = row["expected"] if row["status"] == "corrected" else row["observed"]
            if (check.get("ref"), check.get("value")) != (row["location"], want):
                blocked = True
                break
    if blocked:
        for row in steps:
            if row["status"] == "corrected":
                row.update(status="review", reason="document withheld")
    elif edits:
        publish_copy(root / item.output, candidate, lambda: checked(root, item))
        record.update(output=item.output, sha256=digest(candidate))

    for row in steps:
        if (
            row["status"] in ("match", "corrected")
            and _fact(plan, item, row["metric"])[1] == "shared"
        ):
            seen.add((item.scope, row["metric"], row["expected"]))
    return record


def process(root, plan, selection="{}"):
    actions = list(resolve(plan, selection))
    _preflight(root, plan, fresh=True)
    seen = set()
    report = {
        "version": "portfolio-v1",
        "plan": plan.fingerprint,
        "selection": digest(selection.encode()),
        "records": [
            _document(root, plan, item, steps, seen)
            for item, steps in zip(plan.items, actions, strict=True)
        ],
    }
    raw = json.dumps(report, ensure_ascii=True, indent=2).encode()
    publish_copy(root / plan.receipt, raw, lambda: _preflight(root, plan, fresh=False))
    return json.dumps({"receipt": plan.receipt, "sha256": digest(raw)})


def _validate_step(plan, item, actions, intent, row):
    if (row["action"], row["metric"], row["via"]) != (
        intent.action,
        intent.metric,
        intent.via,
    ):
        raise Stop("Unexpected interpretation")
    status = row["status"]
    if status == "review":
        if not row.get("reason"):
            raise Stop("Missing review reason")
        return
    if _competing(actions, intent.metric):
        raise Stop("Conflicting instructions")
    if status == "preserved" and intent.action == "HOLD":
        return
    value, _ = _fact(plan, item, intent.metric)
    if (
        status not in ("corrected", "match", "mismatch")
        or value is None
        or value != row["expected"]
        or (status == "match") != (value == row["observed"])
        or not row["location"]
        or intent.action not in ("CHECK", "UPDATE")
        or (status == "corrected" and intent.action != "UPDATE")
        or (status == "mismatch" and intent.action != "CHECK")
    ):
        raise Stop("Evidence mismatch")


def verify_files(raw, plan, root, selection="{}"):
    receipt = snapshot(root, plan.receipt)
    if json.loads(raw) != {"receipt": plan.receipt, "sha256": digest(receipt)}:
        raise Stop("Wrong receipt")
    report = json.loads(receipt)
    if (
        report["version"] != "portfolio-v1"
        or report["plan"] != plan.fingerprint
        or report["selection"] != digest(selection.encode())
    ):
        raise Stop("Wrong approval")
    for item, actions, record in zip(
        plan.items, resolve(plan, selection), report["records"], strict=True
    ):
        checked(root, item)
        if record["source"] != item.source or record["input_sha256"] != item.sha256:
            raise Stop("Wrong document")
        for intent, row in zip(actions, record["steps"], strict=True):
            _validate_step(plan, item, actions, intent, row)
        states = {r["status"] for r in record["steps"]}
        if "corrected" in states:
            if (
                "review" in states
                or not item.output
                or record["output"] != item.output
                or digest(snapshot(root, item.output)) != record["sha256"]
            ):
                raise Stop("Unverified copy")
        elif (
            "output" in record
            or "sha256" in record
            or (item.output and os.path.lexists(root / item.output))
        ):
            raise Stop("Unexpected copy")
    return report
