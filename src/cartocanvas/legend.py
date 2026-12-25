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

from .defaults import CABECERA_MM, PANEL_PADDING_MM

# Shared row metrics in A4 millimetres (multiplied by the typographic factor).
LEGEND_ROW_MM = 4.6
DATA_ROW_MM = 4.1
ROW_TOP_MM = CABECERA_MM + PANEL_PADDING_MM - 0.3  # 7.2 mm from panel top
ROW_BOTTOM_MM = 3.2
MIN_ROW_MM = 3.0
LEGEND_COL_GAP_MM = 2.0
SWATCH_W_MM = 4.5
SWATCH_H_MM = 3.0


@dataclass(frozen=True)
class PlanLeyenda:
    """Computed geometry for a legend panel."""

    n_cols: int
    rows_per_col: int
    paso: float
    col_w: float
    visibles: int
    extra: int
    inicio: float
    gap: float
    pad_x: float
    swatch_w: float
    swatch_h: float
    alto_usado: float
    tolerante: bool = True

    def as_dict(self) -> dict:
        return {
            "n_cols": self.n_cols,
            "rows_per_col": self.rows_per_col,
            "paso": self.paso,
            "col_w": self.col_w,
            "visibles": self.visibles,
            "extra": self.extra,
            "inicio": self.inicio,
            "gap": self.gap,
            "pad_x": self.pad_x,
            "swatch_w": self.swatch_w,
            "swatch_h": self.swatch_h,
            "alto_usado": self.alto_usado,
        }


def planificar_leyenda(
    n: int,
    *,
    ancho_panel: float,
    alto_panel: float,
    typ: float,
    ancho_etiqueta: float = 0.0,
    ancho_rango: float = 0.0,
    inicio: float | None = None,
    paso_base: float | None = None,
    tolerante: bool = True,
    max_cols: int = 4,
) -> PlanLeyenda:
    """Plan columns, rows, pitch and visible entries for a legend panel.

    Parameters are in millimetres. ``typ`` is the page typographic factor
    (``Layout.factor_tipografico``), used when explicit metrics are omitted.
    ``ancho_rango`` is the widest range/short label that should remain fully
    readable beside the swatch; it raises the minimum column width so ranges
    are not truncated before considering more columns.
    """
    inicio = (ROW_TOP_MM * typ) if inicio is None else float(inicio)
    paso_base = (LEGEND_ROW_MM * typ) if paso_base is None else float(paso_base)
    pad_x = PANEL_PADDING_MM * typ
    gap = LEGEND_COL_GAP_MM * typ
    sw = SWATCH_W_MM * typ
    sh = SWATCH_H_MM * typ
    bottom = max(ROW_BOTTOM_MM * typ, paso_base * 0.55)
    min_pitch = MIN_ROW_MM * typ

    if n <= 0:
        return PlanLeyenda(
            n_cols=1,
            rows_per_col=1,
            paso=paso_base,
            col_w=max(1.0, ancho_panel - 2 * pad_x),
            visibles=0,
            extra=0,
            inicio=inicio,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            alto_usado=inicio + bottom,
            tolerante=tolerante,
        )

    ancho_util = max(1.0, ancho_panel - 2 * pad_x)
    # A column needs room for the swatch, the gutter and a readable label.
    # The label-length estimate raises the comfort width, capped so a very
    # long label cannot force a single overly narrow column.
    min_col = max(
        18.0 * typ,
        min(ancho_etiqueta * 0.55 + sw + gap,
            max(18.0 * typ, ancho_util * 0.46)),
        sw + gap + ancho_rango + 1.2 * typ,
    )
    max_feasible = max(1, int((ancho_util + gap) // (min_col + gap)))
    max_feasible = max(1, min(max_cols, max_feasible))

    disponible = alto_panel - inicio - bottom

    def _height(rows: int, pitch: float) -> float:
        return inicio + max(0, rows - 1) * pitch + bottom

    if disponible <= 0:
        # Not even one row fits: in tolerant mode show a clipped panel with a
        # zero-height content area rather than overflowing; strict callers get
        # a plan with zero visible rows and let the canvas raise.
        return PlanLeyenda(
            n_cols=1,
            rows_per_col=1,
            paso=paso_base,
            col_w=ancho_util,
            visibles=0,
            extra=n,
            inicio=inicio,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            alto_usado=alto_panel,
            tolerante=tolerante,
        )

    # 1) Try to fit every row at the base pitch. Fewer columns read better, so
    # pick the smallest column count that fits vertically.
    for cols in range(1, max_feasible + 1):
        rows = math.ceil(n / cols)
        if _height(rows, paso_base) <= alto_panel + 1e-6:
            col_w = (ancho_util - (cols - 1) * gap) / cols
            return PlanLeyenda(
                n_cols=cols,
                rows_per_col=rows,
                paso=paso_base,
                col_w=col_w,
                visibles=n,
                extra=0,
                inicio=inicio,
                gap=gap,
                pad_x=pad_x,
                swatch_w=sw,
                swatch_h=sh,
                alto_usado=_height(rows, paso_base),
                tolerante=tolerante,
            )

    # 2) Use the maximum sensible number of columns and compress the pitch,
    # never below the readable minimum.
    cols = max_feasible
    rows = math.ceil(n / cols)
    min_height = _height(rows, min_pitch)
    if min_height <= alto_panel + 1e-6:
        paso = (
            min(paso_base, disponible / (rows - 1))
            if rows > 1 else paso_base
        )
        paso = max(min_pitch, paso)
        col_w = (ancho_util - (cols - 1) * gap) / cols
        return PlanLeyenda(
            n_cols=cols,
            rows_per_col=rows,
            paso=paso,
            col_w=col_w,
            visibles=n,
            extra=0,
            inicio=inicio,
            gap=gap,
            pad_x=pad_x,
            swatch_w=sw,
            swatch_h=sh,
            alto_usado=_height(rows, paso),
            tolerante=tolerante,
        )

    # 3) Truncate with a final "… +N" summary row when the layout is tolerant.
    cap_rows = max(1, int(disponible // min_pitch) + 1)
    capacity = cap_rows * cols
    visibles = max(0, capacity - (1 if n > 0 else 0))
    visibles = min(n, visibles)
    extra = n - visibles
    rows = max(1, math.ceil((visibles + (1 if extra > 0 else 0)) / cols))
    paso = (
        max(min_pitch, min(paso_base, disponible / (rows - 1)))
        if rows > 1 else paso_base
    )
    col_w = (ancho_util - (cols - 1) * gap) / cols
    return PlanLeyenda(
        n_cols=cols,
        rows_per_col=rows,
        paso=paso,
        col_w=col_w,
        visibles=visibles,
        extra=extra,
        inicio=inicio,
        gap=gap,
        pad_x=pad_x,
        swatch_w=sw,
        swatch_h=sh,
        alto_usado=_height(rows, paso),
        tolerante=tolerante,
    )
