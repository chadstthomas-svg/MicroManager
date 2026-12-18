"""Summarize a saved client turn without loading prompts, provider logs or credentials.

Input is a benchmark result JSON, an optional JSON array of per-request counters
and a native grade JSON for a saved file. Pass deltas, never cumulative snapshots.
"""

import argparse
import json
from pathlib import Path


def counters(data):
    for k in ("input", "cached", "output"):
        if type(data.get(k)) is not int or data[k] < 0:
            raise ValueError(f"Missing or invalid {k} meter")
    if data["cached"] > data["input"]:
        raise ValueError("Cached input must be a subset of input")
    return {k: data[k] for k in ("input", "cached", "output")}


def summarize(turn, requests=None, grade=None):
    usage = turn["usage"]
    row = counters(usage)
    row["uncached"] = row["input"] - row["cached"]
    row["total"] = row["input"] + row["output"]
    raw = usage.get("raw", {})
    if raw.get("totalTokens", row["total"]) != row["total"]:
        raise ValueError("Client total differs from input plus output")
    calls = turn["calls"]
    if not isinstance(calls, list) or not all(isinstance(v, str) for v in calls):
        raise ValueError("Expected a list of tool names")
    row.update(
        calls=len(calls),
        requests=raw.get("modelRequestCount"),
        reconciled=False,
        seconds=turn["seconds"],
        saved=bool(turn.get("file")),
    )
    if requests is not None:
        if not requests or not isinstance(requests, list):
            raise ValueError("Empty request trace")
        counts = [counters(m) for m in requests]
        if row["requests"] is not None and len(counts) != row["requests"]:
            raise ValueError("Request count differs from provider meter")
        if any(sum(m[k] for m in counts) != row[k] for k in counts[0]):
            raise ValueError("Request meters do not sum to turn usage")
        row.update(
            requests=len(counts),
            first=counts[0]["input"],
            last=counts[-1]["input"],
            reconciled=True,
        )
    if row["requests"]:
        row["mean_input"] = round(row["input"] / row["requests"], 2)
    if grade is not None:
        if (
            not row["saved"]
            or not turn.get("file_hash")
            or grade["sha256"] != turn["file_hash"]
        ):
            raise ValueError("The grade belongs to another file")
        row.update(
            slides=grade["total"],
            passed=grade["passed"],
            fixed=sum(grade["fixed"]),
            defects=len(grade["fixed"]),
            full=grade["passed"] == grade["total"]
            and all(grade["fixed"])
            and turn.get("inputs_unchanged") is True
            and turn.get("status") == "turn.completed",
        )
    return row


def summarize_batch(turn, grades, approved_tools, requests=None):
    """Count usage once per turn and verify one grade per requested deck.

    Only for zero-argument, host-bound calls. Two different approved tools are
    distinct work, even when their underlying Python function has the same name.
    """
    row = summarize(turn, requests)
    return _grade_batch(turn, grades, approved_tools, row, "turn.completed")


def summarize_local(turn, grades, events):
    """Count zero model turns only for a verified host operation with no prompt."""
    tool = "mcp__micromanager__reconcile_powerpoint"
    methods = [e["method"] for e in events if e["event"] == "rpc"]
    names = [e["event"] for e in events]
    if (
        methods
        not in (
            ["mcpServer/tool/call"],
            ["mcp/uiOpenInstance", "mcp/uiCallTool", "mcp/uiCloseInstance"],
        )
        or turn.get("usage") is not None
        or turn.get("answer") is not None
        or turn.get("status") != "local.completed"
        or turn.get("calls") != [tool]
        or not turn.get("receipt")
        or any(n in names for n in ("prompt", "usage", "meter", "error"))
        or [n for n in names if n in ("local", "tool", "toolend", "verified", "end")]
        != ["local", "tool", "toolend", "verified", "end"]
        or events[names.index("toolend")].get("status") != "completed"
        or events[-1].get("status") != "local.completed"
    ):
        raise ValueError("Not a confirmed host-only operation")
    row = {
        "input": 0,
        "cached": 0,
        "uncached": 0,
        "output": 0,
        "total": 0,
        "calls": 1,
        "requests": 0,
        "reconciled": False,
        "saved": bool(turn.get("file")),
        "seconds": turn["seconds"],
    }
    return _grade_batch(turn, grades, [tool], row, "local.completed")


def _grade_batch(turn, grades, approved_tools, row, completed):
    files = turn["files"]
    if not grades or not files or set(files) != set(grades):
        raise ValueError("Grade every requested deck")
    if not approved_tools or len(set(approved_tools)) != len(approved_tools):
        raise ValueError("Specify distinct host capabilities")
    calls = turn["calls"]
    counts = [calls.count(t) for t in approved_tools]
    row.update(
        decks=len(grades),
        duplicates=sum(max(0, n - 1) for n in counts),
        missing=counts.count(0),
        other=len(calls) - sum(counts),
    )
    for name, grade in grades.items():
        if not files[name] or files[name] != grade["sha256"]:
            raise ValueError("Grade and saved copy disagree")
        if not 0 <= grade["passed"] <= grade["total"] or grade["total"] <= 0:
            raise ValueError("Invalid slide count")
        if not isinstance(grade["fixed"], list) or any(
            type(f) is not bool for f in grade["fixed"]
        ):
            raise ValueError("Expected Boolean defect checks")
    row.update(
        slides=sum(g["total"] for g in grades.values()),
        passed=sum(g["passed"] for g in grades.values()),
        defects=sum(len(g["fixed"]) for g in grades.values()),
        fixed=sum(sum(g["fixed"]) for g in grades.values()),
    )
    row["full"] = (
        row["saved"]
        and turn.get("inputs_unchanged") is True
        and turn.get("status") == completed
        and row["passed"] == row["slides"]
        and row["fixed"] == row["defects"]
        and not row["missing"]
        and not row["other"]
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("turn", type=Path)
    parser.add_argument("--requests", type=Path)
    parser.add_argument("--grade", type=Path)
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig")) if path else None

    print(
        json.dumps(
            summarize(read(args.turn), read(args.requests), read(args.grade)), indent=2
        )
    )


if __name__ == "__main__":
    main()
