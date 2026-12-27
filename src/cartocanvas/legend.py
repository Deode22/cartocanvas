"""Responsive legend sizing.

The legend panel measures the real available space, chooses the number of
columns (1 to 4) that fits the rows at a comfortable pitch, compresses the
pitch down to a readable minimum before splitting into more columns and, as a
last resort for tolerant/responsive layouts, trims rows and reports how many
entries were left out. It never draws outside the panel.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .defaults import HEADER_MM, PANEL_PADDING_MM

# Shared row metrics in A4 millimetres (multiplied by the typographic factor).
LEGEND_ROW_MM = 4.6
DATA_ROW_MM = 4.1
ROW_TOP_MM = HEADER_MM + PANEL_PADDING_MM - 0.3  # 7.2 mm from panel top
ROW_BOTTOM_MM = 3.2
MIN_ROW_MM = 3.0
LEGEND_COL_GAP_MM = 2.0
SWATCH_W_MM = 4.5
SWATCH_H_MM = 3.0


@dataclass(frozen=True)
class LegendPlan:
    """Computed geometry for a legend panel."""

    columns: int
    rows_per_column: int
    pitch: float
    column_width: float
    visible: int
    extra: int
    start: float
    gap: float
    pad_x: float
    swatch_w: float
    swatch_h: float
    used_height: float
    tolerant: bool = True

    def as_dict(self) -> dict:
        return {
            "n_cols": self.columns,
            "rows_per_col": self.rows_per_column,
            "paso": self.pitch,
            "col_w": self.column_width,
            "visibles": self.visible,
            "extra": self.extra,
            "inicio": self.start,
            "gap": self.gap,
            "pad_x": self.pad_x,
            "swatch_w": self.swatch_w,
            "swatch_h": self.swatch_h,
            "alto_usado": self.used_height,
        }


def plan_legend(
    n: int,
    *,
    panel_width: float,
    panel_height: float,
    typ: float,
    label_width: float = 0.0,
    range_width: float = 0.0,
    start: float | None = None,
    base_pitch: float | None = None,
    tolerant: bool = True,
    max_cols: int = 4,
) -> LegendPlan:
    """Plan columns, rows, pitch and visible entries for a legend panel.

    Parameters are in millimetres. ``typ`` is the page typographic factor
    (``Layout.factor_tipografico``), used when explicit metrics are omitted.
    ``ancho_rango`` is the widest range/short label that should remain fully
    readable beside the swatch; it raises the minimum column width so ranges
    are not truncated before considering more columns.
    """
    start = (ROW_TOP_MM * typ) if start is None else float(start)
    base_pitch = (LEGEND_ROW_MM * typ) if base_pitch is None else float(base_pitch)
    pad_x = PANEL_PADDING_MM * typ
    gap = LEGEND_COL_GAP_MM * typ
    sw = SWATCH_W_MM * typ
    sh = SWATCH_H_MM * typ
    bottom = max(ROW_BOTTOM_MM * typ, base_pitch * 0.55)
    min_pitch = MIN_ROW_MM * typ

    if n <= 0:
        return LegendPlan(
            columns=1,
            rows_per_column=1,
            pitch=base_pitch,
            column_width=max(1.0, panel_width - 2 * pad_x),
            visible=0,
            extra=0,
            start=start,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            used_height=start + bottom,
            tolerant=tolerant,
        )

    ancho_util = max(1.0, panel_width - 2 * pad_x)
    # A column must fit the swatch, gutter and the full widest label/range
    # without relying on ellipsis truncation. When the panel is narrow this
    # intentionally collapses to one column and compresses the row pitch
    # instead of hiding parts of the legend text.
    min_col = max(
        18.0 * typ,
        sw + gap + max(label_width, range_width) + 1.2 * typ,
    )
    max_feasible = max(1, int((ancho_util + gap) // (min_col + gap)))
    max_feasible = max(1, min(max_cols, max_feasible))

    disponible = panel_height - start - bottom

    def _height(rows: int, pitch: float) -> float:
        return start + max(0, rows - 1) * pitch + bottom

    if disponible <= 0:
        # Not even one row fits: in tolerant mode show a clipped panel with a
        # zero-height content area rather than overflowing; strict callers get
        # a plan with zero visible rows and let the canvas raise.
        return LegendPlan(
            columns=1,
            rows_per_column=1,
            pitch=base_pitch,
            column_width=ancho_util,
            visible=0,
            extra=n,
            start=start,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            used_height=panel_height,
            tolerant=tolerant,
        )

    # 1) Try to fit every row at the base pitch. Fewer columns read better, so
    # pick the smallest column count that fits vertically.
    for cols in range(1, max_feasible + 1):
        rows = math.ceil(n / cols)
        if _height(rows, base_pitch) <= panel_height + 1e-6:
            column_width = (ancho_util - (cols - 1) * gap) / cols
            return LegendPlan(
                columns=cols,
                rows_per_column=rows,
                pitch=base_pitch,
                column_width=column_width,
                visible=n,
                extra=0,
                start=start,
                gap=gap,
                pad_x=pad_x,
                swatch_w=sw,
                swatch_h=sh,
                used_height=_height(rows, base_pitch),
                tolerant=tolerant,
            )

    # 2) Use the maximum sensible number of columns and compress the pitch,
    # never below the readable minimum.
    cols = max_feasible
    rows = math.ceil(n / cols)
    min_height = _height(rows, min_pitch)
    if min_height <= panel_height + 1e-6:
        pitch = (
            min(base_pitch, disponible / (rows - 1))
            if rows > 1 else base_pitch
        )
        pitch = max(min_pitch, pitch)
        column_width = (ancho_util - (cols - 1) * gap) / cols
        return LegendPlan(
            columns=cols,
            rows_per_column=rows,
            pitch=pitch,
            column_width=column_width,
            visible=n,
            extra=0,
            start=start,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            used_height=_height(rows, pitch),
            tolerant=tolerant,
        )

    # 3) Truncate with a final "… +N" summary row when the layout is tolerant.
    cap_rows = max(1, int(disponible // min_pitch) + 1)
    capacity = cap_rows * cols
    visible = max(0, capacity - (1 if n > 0 else 0))
    visible = min(n, visible)
    extra = n - visible
    rows = max(1, math.ceil((visible + (1 if extra > 0 else 0)) / cols))
    pitch = (
        max(min_pitch, min(base_pitch, disponible / (rows - 1)))
        if rows > 1 else base_pitch
    )
    column_width = (ancho_util - (cols - 1) * gap) / cols
    return LegendPlan(
        columns=cols,
        rows_per_column=rows,
        pitch=pitch,
        column_width=column_width,
        visible=visible,
        extra=extra,
        start=start,
        gap=gap,
        pad_x=pad_x,
        swatch_w=sw,
        swatch_h=sh,
        used_height=_height(rows, pitch),
        tolerant=tolerant,
    )
