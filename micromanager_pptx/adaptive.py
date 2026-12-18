"""One stdio capability for a bounded set of independently approved source jobs."""

import json
import os
import re
from threading import Lock
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .assets import destination
from .decks import folder
from .lifecycle import digest, publish_copy, snapshot
from .source_receipt import source_receipt
from .source_task import SourceJob, parse_policy, run_source, source_inputs


class Approved(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    job: SourceJob
    policy: dict[str, Any]
    rules: dict[str, Any] | None = None

    def arguments(self):
        policy = parse_policy(json.dumps(self.policy))
        if not re.fullmatch("[0-9a-f]{64}", policy[0]):
            raise ValueError("Pin each job to its approved evidence")
        rules = json.dumps(self.rules) if self.rules is not None else None
        return self.job, policy, rules


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    items: list[Approved] = Field(min_length=1, max_length=4)
    receipt: str | None = None


def route(result):
    """Only unresolved evidence or failed checks require a decision."""
    if result.get("reason") or result.get("issues"):
        return "inspect locally"
    if result.get("review_relations") or result.get("review_claims"):
        return "review evidence"
    if result.get("review_cells") or result.get("unmapped_keys"):
        return "check sources"
    if result.get("status") not in ("verified", "unchanged"):
        return "inspect locally"
    return "done"


def summary(name, result):
    """Surface exceptions even if the host only displays the short reply."""
    status = result["status"]
    if result["writes"]:
        parts = [f"Saved {result['filename']}", f"{status} deck"]
        count = sum(len(v) for v in result.get("fixed", {}).values())
        slides = ", ".join(map(str, result.get("fixed", {})))
        noun = "repair" if count == 1 else "repairs"
        parts.append(f"{count} {noun}" + (f" on slides {slides}" if slides else ""))
    else:
        parts = [name, status, "no deck written"]
    for field, label in (("locked_slides", "protected"), ("hidden_slides", "hidden")):
        if result.get(field):
            parts.append(f"{label} slides " + ", ".join(map(str, result[field])))
    if result.get("review_cells"):
        count = sum(len(v) for v in result["review_cells"].values())
        slides = ", ".join(map(str, result["review_cells"]))
        cells = "cell" if count == 1 else "cells"
        parts.append(f"{count} held {cells} on slides {slides}")
    if result.get("review_claims"):
        parts.append(
            "claims to review on slides " + ", ".join(map(str, result["review_claims"]))
        )
    for item in result.get("arithmetic", []):
        parts.append(f"rule {item['rule']} {item['status']} at {item['target']}")
    if result.get("unmapped_keys"):
        parts.append(f"{result['unmapped_keys']} unmapped keys")
    action = route(result)
    if action != "done":
        parts.append(action)
    return " · ".join(parts)


def adaptive_tool(*, host=False):
    """Bind host settings once. A repeated call cannot start a second write."""
    legacy = (
        "MICROMANAGER_SOURCE_JOB",
        "MICROMANAGER_SOURCE_POLICY",
        "MICROMANAGER_SOURCE_RULES",
    )
    if any(os.getenv(k) for k in legacy):
        raise ValueError("Bind all jobs, policies and rules inside the batch")
    key = "MICROMANAGER_SOURCE_BATCH"
    raw = os.getenv(key, "")
    if not raw or len(raw) > 65536:
        raise ValueError("Supply a bounded host-approved source batch")
    batch = Batch.model_validate_json(raw)
    if host and not batch.receipt:
        raise ValueError("Host delivery requires an approved .txt receipt")
    jobs = [item.arguments() for item in batch.items]
    root = folder()
    guards = ("MICROMANAGER_PPTX_FILE", "MICROMANAGER_PPTX_SHA256")
    grants = tuple(os.getenv(k) for k in guards)
    names = [job.input_pptx.casefold() for job, _, _ in jobs]
    outputs = [job.output_pptx for job, _, _ in jobs if job.output_pptx is not None]
    names.extend(n.casefold() for n in outputs)
    if len(set(names)) != len(names):
        raise ValueError("Use distinct deck names across the batch")
    if batch.receipt is not None and not batch.receipt.lower().endswith(".txt"):
        raise ValueError("Use a new .txt receipt")
    lock = Lock()
    saved = {}
    completed = None
    started = False

    def recheck():
        if (
            os.getenv(key) != raw
            or any(os.getenv(k) for k in legacy)
            or os.getenv("MICROMANAGER_CREATE") != "1"
            or folder() != root
            or tuple(os.getenv(k) for k in guards) != grants
        ):
            raise ValueError("Host settings changed. Start a new approved session.")
        for args in jobs:
            source_inputs(*args)
        for name, expected in saved.items():
            if digest(snapshot(root, name)) != expected:
                raise ValueError("Saved output changed. Review the files locally.")
        for name in outputs:
            if name not in saved:
                destination(name)

    def refresh() -> str:
        """Run once. Copy the complete response verbatim. Do not interpret, reformat or retry."""
        nonlocal completed, started
        with lock:
            recheck()
            if completed is not None:
                return completed
            if started:
                raise ValueError(
                    "Interrupted batch. Inspect saved files before restarting."
                )
            receipt = destination(batch.receipt) if batch.receipt else None
            started = True
            details, lines, results = [], [], []
            for args in jobs:
                job = args[0]
                try:
                    result = run_source(*args)
                except (OSError, ValueError) as exc:
                    # A late failure could follow a successful rename. Never claim
                    # a rollback, or re-run already published siblings.
                    raise ValueError(
                        f"Stopped at {job.input_pptx}. Check local outputs before retrying. "
                        f"Previously saved in this batch: {', '.join(saved) or 'none'}."
                    ) from exc
                if result["writes"]:
                    if result["filename"] != job.output_pptx:
                        raise ValueError("Unexpected output")
                    saved[job.output_pptx] = result["sha256"]
                if host:
                    results.append(result)
                detail = source_receipt(result)
                lines.append(summary(job.input_pptx, result))
                details.append(
                    f"Source {job.input_pptx}\nEvidence SHA-256 {result['evidence_sha256']}\n{detail}\nNext step · {route(result)}"
                )
            recheck()
            full = "\n\n".join(details)
            if receipt:
                # The host can display this header directly, independent of
                # how the language model paraphrases the MCP response.
                lines.insert(0, "Complete receipt saved as " + receipt.name)
                header = "\n".join(lines)
                data = (header + "\n\n" + full + "\n").encode("utf-8")
                try:
                    publish_copy(receipt, data, recheck)
                except (OSError, ValueError) as exc:
                    raise ValueError(
                        "Receipt unconfirmed. Inspect the working folder. "
                        f"Decks saved before this error: {', '.join(saved) or 'none'}."
                    ) from exc
                saved[receipt.name] = digest(data)
                recheck()
            else:
                lines.append(full)
            message = "\n".join(lines)
            if host:
                from .delivery import encode_delivery

                message = encode_delivery(batch, results, message, saved[receipt.name])
            completed = message
            return completed

    return refresh
