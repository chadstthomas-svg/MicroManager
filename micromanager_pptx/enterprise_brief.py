"""Policy for incomplete, explicitly approved enterprise PowerPoint briefs."""

import re
from decimal import Decimal
from typing import Literal

from .data_brief import BriefSlide


class EnterpriseSlide(BriefSlide):
    visibility: Literal["visible", "hidden", "preserve"] = "preserve"
    comparison: Literal["match", "table", "chart", "independent"] = "match"
    prefer: Literal["auto", "side_by_side", "stacked"] = "auto"


def reconcile(slide):
    """Resolve only declared authorities on exactly aligned, plain numeric grids."""
    chart, rows = slide.chart, slide.table
    if not chart or not rows or slide.comparison == "independent":
        return None
    if (
        rows[0][1:] != [s.name for s in chart.series]
        or [r[0] for r in rows[1:]] != chart.categories
    ):
        return "label_conflict"
    conflicts = []
    for j, series in enumerate(chart.series):
        for i, value in enumerate(series.values):
            raw = rows[i + 1][j + 1]
            if not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,10})(?:\.[0-9]{1,4})?", raw):
                return "numeric_format"
            number = Decimal(raw)
            if abs(number) > 10**10:
                return "numeric_format"
            if number != Decimal(str(value)):
                conflicts.append((j, i, number, value))
    if conflicts and slide.comparison == "match":
        return "source_conflict"
    for j, i, number, value in conflicts:
        if slide.comparison == "table":
            chart.series[j].values[i] = float(number)
        else:
            rows[i + 1][j + 1] = str(int(value)) if value.is_integer() else str(value)
    return None


def plan_enterprise(slides, action):
    """Unspecified bodies and visibility are never authorization to change them."""
    issues = {}
    for n, slide in enumerate(slides, 1):
        flags = []
        if action == "create" and slide.visibility == "preserve":
            flags.append("visibility_required")
        problem = reconcile(slide)
        if problem:
            flags.append(problem)
        if flags:
            issues[n] = flags
    return issues


def disputed_cells(slides, issues, *, include_values=False):
    """Show aligned brief coordinates. The host alone can opt in to numeric detail."""
    result = {}
    for n, flags in issues.items():
        if "source_conflict" not in flags:
            continue
        slide = slides[n - 1]
        cells = []
        for j, series in enumerate(slide.chart.series):
            for i, value in enumerate(series.values):
                raw = slide.table[i + 1][j + 1]
                if Decimal(raw) == Decimal(str(value)):
                    continue
                item = {"cell": f"{chr(66 + j)}{i + 2}"}
                if include_values:
                    item.update(chart=value, table=raw)
                cells.append(item)
        result[str(n)] = {"cells": cells[:4], "total": len(cells)}
    return result
