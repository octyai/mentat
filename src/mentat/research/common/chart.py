"""Chart configuration types for research web visualization.

Ported from PMA src/common/interfaces/chart.py (MIT license).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any


class ChartType(str, Enum):
    LINE = "line"
    BAR = "bar"
    STACKED_BAR = "stacked-bar"
    STACKED_BAR_100 = "stacked-bar-100"
    AREA = "area"
    STACKED_AREA_100 = "stacked-area-100"
    PIE = "pie"
    SCATTER = "scatter"
    TREEMAP = "treemap"
    HEATMAP = "heatmap"


class UnitType(str, Enum):
    DOLLARS = "dollars"
    PERCENT = "percent"
    BYTES = "bytes"
    ETH = "eth"
    BTC = "btc"
    CENTS = "cents"
    NUMBER = "number"


class ScaleType(str, Enum):
    LINEAR = "linear"
    LOG = "log"


@dataclass
class Series:
    """A named data series for scatter charts."""

    name: str
    data: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "data": self.data}


@dataclass
class ChartConfig:
    """Configuration for a ResearchChart component."""

    type: ChartType
    data: list[dict[str, Any]]
    series: list[Series] | None = None
    xKey: str | None = None
    yKeys: list[str] | None = None
    yKey: str | None = None
    zKey: str | None = None
    title: str | None = None
    height: int | None = None
    stacked: bool | None = None
    nameKey: str | None = None
    valueKey: str | None = None
    childrenKey: str | None = None
    xScale: ScaleType | None = None
    yScale: ScaleType | None = None
    yUnit: UnitType | None = None
    strokeDasharrays: list[str | None] | None = None
    caption: str | None = None
    colors: dict[str, str] | None = None
    xLabel: str | None = None
    yLabel: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"type": self.type.value, "data": self.data}
        if self.series is not None:
            result["series"] = [s.to_dict() for s in self.series]
        if self.xKey is not None:
            result["xKey"] = self.xKey
        if self.yKeys is not None:
            result["yKeys"] = self.yKeys
        if self.yKey is not None:
            result["yKey"] = self.yKey
        if self.zKey is not None:
            result["zKey"] = self.zKey
        if self.title is not None:
            result["title"] = self.title
        if self.height is not None:
            result["height"] = self.height
        if self.stacked is not None:
            result["stacked"] = self.stacked
        if self.nameKey is not None:
            result["nameKey"] = self.nameKey
        if self.valueKey is not None:
            result["valueKey"] = self.valueKey
        if self.childrenKey is not None:
            result["childrenKey"] = self.childrenKey
        if self.xScale is not None:
            result["xScale"] = self.xScale.value
        if self.yScale is not None:
            result["yScale"] = self.yScale.value
        if self.yUnit is not None:
            result["yUnit"] = self.yUnit.value
        if self.strokeDasharrays is not None:
            result["strokeDasharrays"] = self.strokeDasharrays
        if self.caption is not None:
            result["caption"] = self.caption
        if self.colors is not None:
            result["colors"] = self.colors
        if self.xLabel is not None:
            result["xLabel"] = self.xLabel
        if self.yLabel is not None:
            result["yLabel"] = self.yLabel
        return result

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


def line_chart(
    data: list[dict[str, Any]], x: str = "x", y: list[str] | str = "y", **kwargs: Any
) -> ChartConfig:
    yKeys = [y] if isinstance(y, str) else y
    return ChartConfig(type=ChartType.LINE, data=data, xKey=x, yKeys=yKeys, **kwargs)


def bar_chart(
    data: list[dict[str, Any]], x: str = "x", y: list[str] | str = "y",
    stacked: bool = False, **kwargs: Any,
) -> ChartConfig:
    yKeys = [y] if isinstance(y, str) else y
    chart_type = ChartType.STACKED_BAR if stacked else ChartType.BAR
    return ChartConfig(type=chart_type, data=data, xKey=x, yKeys=yKeys, **kwargs)


def scatter_chart(
    data: list[dict[str, Any]], x: str = "x", y: str = "y",
    z: str | None = None, series: list[Series] | None = None, **kwargs: Any,
) -> ChartConfig:
    return ChartConfig(
        type=ChartType.SCATTER, data=data, xKey=x, yKeys=[y], zKey=z,
        series=series, **kwargs,
    )
