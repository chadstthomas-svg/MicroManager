"""A local, opt-in MCP profile for data refresh from user-designated sources."""

import json
import os
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .assets import _worker, destination, source_data
from .decks import folder, validate_filename
from .lifecycle import digest, publish_copy, snapshot


def evidence_pin(source, raw, scope, feeds):
    manifest = [source, digest(raw), scope, [digest(data) for data in feeds]]
    return digest(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())


class SourceJob(BaseModel):
    """Immutable inputs for a single host-approved refresh or inspection."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    input_pptx: str
    period: str
    unit: str
    approved: list[str]
    supporting: list[str] = Field(default_factory=list)
    locked: list[str]
    output_pptx: str | None = None
    partial_copy: bool = False


def source_tool():
    raw = os.getenv("MICROMANAGER_SOURCE_JOB")
    if raw is None:
        return reconcile_powerpoint
    job = SourceJob.model_validate_json(raw)
    pin, _, _ = host_policy()
    if not pin:
        raise ValueError("A host-approved job requires a pinned source policy")

    def run_approved_job() -> dict[str, Any]:
        """Execute the single host-approved PowerPoint request. No arguments. All files, roles, locks, scope and output were selected locally. Stop on partial or review. Report fixed layers and any review_cells, review_claims and review_relations. Report arithmetic only from arithmetic entries. Never infer failed equations from unrelated held cells. Preserve flagged prose."""
        if host_policy()[0] != pin:
            raise ValueError("Restart after changing the host policy")
        return reconcile_powerpoint(**job.model_dump(), expected_sha256=pin)

    return run_approved_job


def host_policy():
    # Neither source rows nor MCP arguments may authorize a one-time exception.
    config = os.getenv("MICROMANAGER_SOURCE_POLICY")
    if not config:
        return None, [], []
    return parse_policy(config)


def parse_policy(config):
    obj = json.loads(config)
    if (
        not isinstance(obj, dict)
        or set(obj) - {"evidence_sha256", "locked", "decisions"}
        or not isinstance(obj.get("evidence_sha256"), str)
    ):
        raise ValueError("Invalid host policy")
    protected = obj.get("locked", [])
    if not isinstance(protected, list) or not all(
        isinstance(t, str) for t in protected
    ):
        raise ValueError("Invalid protected titles")
    decisions = obj.get("decisions", [])
    if (
        not isinstance(decisions, list)
        or len(decisions) > 32
        or any(
            not isinstance(d, dict)
            or set(d) != {"report", "category", "series", "file", "value"}
            for d in decisions
        )
        or len(config) > 32768
    ):
        raise ValueError("Invalid human decisions")
    return obj["evidence_sha256"], protected, decisions


def reconcile_powerpoint(
    input_pptx: str,
    period: str,
    unit: str,
    approved: list[str],
    supporting: list[str] | None = None,
    locked: list[str] | None = None,
    output_pptx: str | None = None,
    partial_copy: bool = False,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Infer the brief from input_pptx (existing .pptx name). Set output_pptx to a NEW .pptx name for repair, omit to inspect. All files are bare names, never directories or paths. Match Period,Unit,Report,Category,Series,Value CSV/XLSX rows. Only user-approved files authorize edits. Lock exact slide titles. partial_copy permits safe edits alongside preserved disputed cells. Pin repeat calls to evidence_sha256. Basis indices start at 1 in approved order. Report review_cells, review_claims and review_relations. Preserve flagged prose and stop."""
    policy = host_policy()
    if output_pptx and locked is None and policy[0] is None:
        raise ValueError(
            "Name the locked slide titles explicitly. Use locked=[] only when there are none."
        )
    job = SourceJob(
        input_pptx=input_pptx,
        period=period,
        unit=unit,
        approved=approved,
        supporting=supporting or [],
        locked=locked or [],
        output_pptx=output_pptx,
        partial_copy=partial_copy,
    )
    return run_source(
        job, policy, os.getenv("MICROMANAGER_SOURCE_RULES"), expected_sha256
    )


def source_inputs(job, policy, rules):
    """Read fresh bytes and validate the policy, including on a cached retry."""
    source, filename = job.input_pptx, job.output_pptx
    approved, supporting = job.approved, job.supporting
    period, unit = job.period, job.unit
    try:
        validate_filename(source)
        if filename is not None:
            validate_filename(filename)
    except ValueError as exc:
        raise ValueError(
            "Use the existing deck name for input_pptx and a new name for output_pptx. "
            "Both end in .pptx. Omit folders, drive letters and path separators."
        ) from exc
    names = approved + supporting
    if (
        not 1 <= len(names) <= 8
        or len({n.casefold() for n in names}) != len(names)
        or any(not n.lower().endswith((".csv", ".xlsx")) for n in names)
    ):
        raise ValueError("Supply 1 to 8 distinct CSV or XLSX files")
    host_pin, protected, _ = policy
    # Applying the host's locks precedes pin validation. A model can neither
    # drop a lock by passing [] nor redirect an approval to another source set.
    locked = list(dict.fromkeys([*protected, *job.locked]))
    if len(locked) > 30 or any(
        not s.strip() or len(s) > 180 for s in (period, unit, *(locked or []))
    ):
        raise ValueError("Check period, unit and locked report titles")
    raw = source_data(source)
    feeds = []
    for name in names:
        data = snapshot(folder(), name)
        if not 0 < len(data) <= 2 * 1024**2:
            raise ValueError("Use nonempty exports up to 2 MiB each")
        feeds.append(data)
    scope = {
        "period": period,
        "unit": unit,
        "approved": approved,
        "supporting": supporting or [],
        "locked": locked or [],
    }
    if rules is not None:
        if len(rules) > 32768:
            raise ValueError("Source rules too large")
        profile = json.loads(rules)
        if not isinstance(profile, dict):
            raise ValueError("Use a host rules object")
        scope["rules"] = profile
    pin = evidence_pin(source, raw, scope, feeds)
    if host_pin is not None and host_pin != pin:
        raise ValueError(
            "Source policy does not match. Check the files, roles, period, unit and locks."
        )
    return scope, raw, feeds, pin


def run_source(job, policy, rules, expected_sha256=None):
    source = job.input_pptx
    scope, raw, feeds, pin = source_inputs(job, policy, rules)
    path = destination(job.output_pptx) if job.output_pptx is not None else None
    partial_copy = job.partial_copy
    names = job.approved + job.supporting
    if expected_sha256 is not None and pin != expected_sha256:
        raise ValueError("Evidence changed. Inspect again.")
    header = dict(
        **scope,
        source_request=True,
        action="repair" if path else "verify",
        size=len(raw),
        pictures=list(map(len, feeds)),
        partial_copy=partial_copy,
        decisions=policy[2],
    )
    packet = b"".join([json.dumps(header).encode(), b"\n", raw, *feeds])
    result, output = _worker(packet, "repair-brief", 0)

    def check_inputs():
        if source_data(source) != raw or any(
            snapshot(folder(), n) != data for n, data in zip(names, feeds, strict=True)
        ):
            raise ValueError("Inputs changed. Review again.")

    check_inputs()
    result.update(evidence_sha256=pin, writes=0)
    if (
        not path
        or result["status"] != "verified"
        and not (partial_copy and result["status"] == "partial")
    ):
        return result
    if not output or len(output) > 32 * 1024**2:
        raise ValueError("No verified copy available")
    publish_copy(path, output, check_inputs)
    check_inputs()
    result.update(writes=1, filename=path.name, sha256=digest(output))
    return result
