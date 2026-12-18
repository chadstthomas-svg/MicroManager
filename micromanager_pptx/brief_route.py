"""Client-side routing for one approved task. No file access, network or state."""

from dataclasses import dataclass
from typing import Literal


def select_profile(slides, *, approved=False, all_visible=False):
    """Decide which tools to expose before a turn. The server validates every field."""
    if approved and isinstance(slides, dict):
        rows = slides.get("slides")
        if (
            slides.get("schema") != "enterprise-v1"
            or slides.keys() - {"schema", "slides", "partial_copy"}
            or type(slides.get("partial_copy", False)) is not bool
            or not isinstance(rows, list)
            or not 1 <= len(rows) <= 30
        ):
            return "standard"
        objects = []
        for row in rows:
            if (
                not isinstance(row, dict)
                or row.get("visibility", "preserve")
                not in ("hidden", "visible", "preserve")
                or row.get("comparison", "match")
                not in ("table", "chart", "match", "independent")
                or row.get("prefer", "auto") not in ("stacked", "side_by_side", "auto")
                or (
                    ("comparison" in row or "prefer" in row)
                    and not ("table" in row and "chart" in row)
                )
            ):
                return "standard"
            objects.append(
                {
                    k: v
                    for k, v in row.items()
                    if k not in ("visibility", "comparison", "prefer")
                }
            )
        route = select_profile(objects, approved=True, all_visible=True)
        return "enterprise" if route != "standard" else route
    if not approved or not all_visible:
        return "standard"
    if not isinstance(slides, list) or not 1 <= len(slides) <= 30:
        return "standard"
    kinds = set()
    for row in slides:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("title"), str)
            or not row["title"].strip()
        ):
            return "standard"
        if set(row) - {"title", "body", "images", "chart", "table"}:
            return "standard"
        images = row.get("images", [])
        if (
            not isinstance(images, list)
            or len(images) > 1
            or (images and ("table" in row or "chart" in row))
        ):
            return "standard"
        if "table" in row:
            rows = row["table"]
            if (
                not isinstance(rows, list)
                or not 2 <= len(rows) <= 9
                or any(
                    not isinstance(r, list)
                    or not 2 <= len(r) <= 6
                    or len(r) != len(rows[0])
                    for r in rows
                )
            ):
                return "standard"
            kinds.add("table")
        if "chart" in row:
            spec = row["chart"]
            if not isinstance(spec, dict) or spec.get("kind") not in ("line", "column"):
                return "standard"
            cats = spec.get("categories")
            series = spec.get("series")
            if (
                not isinstance(cats, list)
                or not 2 <= len(cats) <= 8
                or not isinstance(series, list)
                or not 1 <= len(series) <= 3
                or any(
                    not isinstance(s, dict)
                    or not isinstance(s.get("values"), list)
                    or len(s["values"]) != len(cats)
                    for s in series
                )
            ):
                return "standard"
            kinds.add("chart")
    return "mixed" if len(kinds) == 2 else next(iter(kinds), "simple")


@dataclass(frozen=True)
class BriefRequest:
    action: Literal["create", "verify", "repair"]
    brief: str
    source: str | None = None
    filename: str | None = None
    keep_original_pngs: bool = False
    expected_sha256: str | None = None

    def route(
        self, *, eligible: bool, available: bool, result: dict | None = None
    ) -> dict:
        """Pass only a result from this exact, unchanged task in this turn.

        Eligibility requires an approved legacy or enterprise brief and supported layout.
        Discard prior results whenever any input, file or request changes.
        """
        if result is not None:
            success = result.get("status") == "verified" and (
                self.action == "verify"
                and result.get("writes") == 0
                or self.action in ("create", "repair")
                and result.get("writes") == 1
                and result.get("filename") == self.filename
                and bool(result.get("sha256"))
            )
            clean = (
                self.action == "repair"
                and result.get("status") == "unchanged"
                and result.get("writes") == 0
            )
            if (success or clean) and result.get("next") == "stop":
                return {"route": "stop"}
            if (
                result.get("status") == "partial"
                and result.get("next") == "review_flagged"
            ):
                return {
                    "route": "review",
                    "issues": result.get("issues", {}),
                    "brief_conflicts": result.get("brief_conflicts", {}),
                    "reason": "Request a source decision. Rechecking the same brief cannot resolve the conflict.",
                }
            return {
                "route": "review",
                "issues": result.get("issues", []),
                "reason": result.get("reason", "Check unresolved items"),
            }
        if not eligible or not available:
            return {"route": "standard"}
        if (
            self.action not in ("create", "verify", "repair")
            or not self.brief.lower().endswith(".json")
            or (self.source is not None) != (self.action != "create")
            or (self.filename is not None) != (self.action != "verify")
            or self.filename
            and self.source
            and self.filename.casefold() == self.source.casefold()
        ):
            return {"route": "review", "reason": "Check the request and new filename"}
        args = {k: v for k, v in vars(self).items() if v is not None}
        return {"route": "compact", "tool": "powerpoint_task", "arguments": args}
