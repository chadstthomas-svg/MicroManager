"""Bounded native data layouts for the approved PowerPoint brief."""

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .asset_routing import ppt_fit
from .assets import Section


def label(text, limit):
    if (
        not text.strip()
        or len(text) > limit
        or text.lstrip().startswith(("=", "+", "@"))
        or any(ord(ch) < 32 for ch in text)
    ):
        raise ValueError("Use short, plain labels")


class Series(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: str
    values: list[float] = Field(min_length=2, max_length=8)


class Chart(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    kind: Literal["column", "line"]
    categories: list[str] = Field(min_length=2, max_length=8)
    series: list[Series] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def check(self):
        for item in self.categories:
            label(item, 12)
        if len(set(self.categories)) != len(self.categories) or len(
            {s.name for s in self.series}
        ) != len(self.series):
            raise ValueError("Ambiguous categories or series")
        for series in self.series:
            label(series.name, 24)
            if len(series.values) != len(self.categories) or any(
                not math.isfinite(n) or abs(n) > 1e10 or round(n, 4) != n
                for n in series.values
            ):
                raise ValueError("Check category count and numeric precision")
        return self


class BriefSlide(Section):
    table: list[list[str]] | None = Field(default=None, min_length=2, max_length=9)
    chart: Chart | None = None

    @model_validator(mode="after")
    def validate_objects(self):
        if self.images and (self.table or self.chart):
            raise ValueError("Place pictures on separate slides")
        if self.table:
            width = len(self.table[0])
            if not 2 <= width <= 6 or any(len(row) != width for row in self.table):
                raise ValueError("Use a rectangular table with a header")
            for row in self.table:
                for text in row:
                    label(text, 48)
            if len(set(self.table[0])) != width or len(
                {r[0] for r in self.table}
            ) != len(self.table):
                raise ValueError("Use unique row labels and headings")
        return self


def arrange(pages):
    """Choose side by side or stacked objects only when both fit."""
    metrics = {}
    rejected = []
    for num, (page, spec) in enumerate(pages, 1):
        if getattr(spec, "visibility", None) == "hidden":
            page["hide_slide"] = True
        if not (spec.chart or spec.table):
            continue
        slots = page["slots"]
        slots[0].update(x=40, y=20, w=880, h=48, size=30)
        slots[1].update(x=40, y=74, w=880, h=56, size=19)
        if any(
            ppt_fit(t, s["w"], s["h"], s["size"], s["face"], s["bold"], metrics)[0] > 1
            for s, t in zip(slots, [spec.title, spec.body])
        ):
            rejected.append(num)
            continue
        top = 145 if spec.body else 95
        full = (40, top, 880, 510 - top)
        layouts = [(full, full)]
        if spec.chart and spec.table:
            layouts = [
                ((40, top, 450, 510 - top), (510, top, 410, 510 - top)),
                ((40, top, 880, 200), (40, top + 214, 880, 296 - top)),
            ]
        choices = []
        for chart, table in layouts:
            matrix = None
            font = 0
            if spec.chart and any(
                ppt_fit(
                    k,
                    (chart[2] - 65) / len(spec.chart.categories),
                    20,
                    13,
                    "Arial",
                    False,
                    metrics,
                )[0]
                > 1
                for k in spec.chart.categories
            ):
                continue
            if spec.table:
                rows = spec.table
                h = min(49, table[3] / len(rows))
                w = table[2] / len(rows[0])
                font = next(
                    (
                        size
                        for size in (18, 16, 14)
                        if all(
                            ppt_fit(cell, w - 15, h - 9, size, "Arial", not i, metrics)[
                                0
                            ]
                            <= 1
                            for i, row in enumerate(rows)
                            for cell in row
                        )
                    ),
                    None,
                )
                if font is None:
                    continue
                matrix = (table[0], table[1], table[2], h * len(rows), font)
            name = "stacked" if chart[1] != table[1] else "side_by_side"
            prefer = getattr(spec, "prefer", "side_by_side")
            choices.append(((name == prefer, font, chart[3]), name, chart, matrix))
        if not choices:
            rejected.append(num)
            continue
        _, name, chart, matrix = max(choices)
        if matrix:
            page["matrix"] = matrix
        if spec.chart:
            page["plot"] = chart
        if len(layouts) > 1:
            page["arrangement"] = name
    return rejected


def add_objects(slide, layout, section):
    """Emit editable native objects, including the chart's embedded workbook."""
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    if "plot" in layout:
        spec = section.chart
        data = CategoryChartData()
        data.categories = spec.categories
        for series in spec.series:
            data.add_series(series.name, series.values)
        kind = (
            XL_CHART_TYPE.LINE_MARKERS
            if spec.kind == "line"
            else XL_CHART_TYPE.COLUMN_CLUSTERED
        )
        chart = slide.shapes.add_chart(kind, *map(Pt, layout["plot"]), data).chart
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(14)
        chart.font.name = "Arial"
        chart.font.size = Pt(13)
        for series, color in zip(chart.series, ("006B64", "34548F", "AC512D")):
            rgb = RGBColor.from_string(color)
            if spec.kind == "line":
                series.format.line.color.rgb = rgb
                series.format.line.width = Pt(2.5)
                series.marker.format.fill.solid()
                series.marker.format.fill.fore_color.rgb = rgb
            else:
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = rgb
    if "matrix" in layout:
        rows = section.table
        *box, points = layout["matrix"]
        table = slide.shapes.add_table(len(rows), len(rows[0]), *map(Pt, box)).table
        for i, row in enumerate(rows):
            for j, item in enumerate(row):
                cell = table.cell(i, j)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.margin_top = cell.margin_bottom = Pt(3)
                cell.margin_left = cell.margin_right = Pt(6)
                cell.fill.solid()
                shade = "103450" if not i else ("E4F2EF" if i % 2 else "F3F6FA")
                cell.fill.fore_color.rgb = RGBColor.from_string(shade)
                cell.text = item
                par = cell.text_frame.paragraphs[0]
                par.alignment = PP_ALIGN.RIGHT if j else PP_ALIGN.LEFT
                font = par.runs[0].font
                font.name = "Arial"
                font.size = Pt(points)
                font.bold = not i
                font.color.rgb = RGBColor.from_string("FFFFFF" if not i else "102941")
