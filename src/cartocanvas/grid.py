"""Map graticules for the main map and the locator map.

The main map shows UTM coordinates on the bottom and left edges (the top and
right edges stay clean) with white grid lines and labels on a translucent
white pill. The grid step is chosen responsively: both axes target the same
number of labels (~6, capped only on very small panels) using nice round
steps, so changing the extent, paper size, orientation or template never
leaves an edge with just one or two coordinates.
"""

from __future__ import annotations

import math

import numpy as np

from .defaults import (
    LOCATOR_GRID_STEPS,
    MAP_FRAME_PT,
    TARGET_GRID_LABELS,
)

_NICE_MULTIPLIERS = (1.0, 2.0, 2.5, 5.0)


def _format_number(v: float) -> str:
    return f"{round(v):,}".replace(",", " ")


def _step(ancho: float, steps: list[int], max_tramos: int) -> int:
    # El ultimo paso de la lista es el mas grueso: si ninguno cabe en
    # ``max_tramos`` tramos, se usa ese (evita StopIteration y mapas en blanco).
    return next((p for p in steps if ancho / p <= max_tramos), steps[-1])


def _candidate_steps(span: float) -> list[float]:
    """Nice round grid steps (1, 2, 2.5, 5 x 10^n) around ``span``."""
    if span <= 0:
        return [1.0]
    exp_lo = math.floor(math.log10(span)) - 2
    exp_hi = math.ceil(math.log10(span)) + 1
    steps: set[float] = set()
    for exp in range(exp_lo, exp_hi + 1):
        for mult in _NICE_MULTIPLIERS:
            value = mult * (10.0 ** exp)
            if value < 1.0:
                continue
            # Keep projected UTM coordinates as round whole metres.
            if abs(value - round(value)) > 1e-9:
                continue
            steps.add(float(round(value)))
    return sorted(steps)


def _axis_positions(lo: float, hi: float, pitch: float) -> list[float]:
    """Grid positions inside ``[lo, hi)`` aligned to multiples of ``paso``."""
    if pitch <= 0 or hi <= lo:
        return []
    eps = 1e-9
    start = math.ceil(lo / pitch - eps) * pitch
    values: list[float] = []
    v = start
    # Guard against pathological iteration counts if something goes wrong.
    for _ in range(10_000):
        if v >= hi - eps * pitch:
            break
        values.append(v)
        v += pitch
    return values


def _axis_candidates(
    lo: float,
    hi: float,
    objetivo: int,
    max_etiquetas: int,
) -> list[tuple[float, list[float]]]:
    """Valid ``(step, positions)`` options for one axis, filtered by budget."""
    span = hi - lo
    if span <= 0:
        return []
    options = [
        (pitch, positions)
        for pitch in _candidate_steps(span)
        for positions in (_axis_positions(lo, hi, pitch),)
        if 1 <= len(positions) <= max_etiquetas
    ]
    if not options:
        # No candidate fits the budget: take the coarsest available step.
        pitch = _candidate_steps(span)[-1]
        positions = _axis_positions(lo, hi, pitch)
        return [(pitch, positions)] if positions else []
    # Avoid an edge with only a handful of labels when denser options exist.
    minimum = min(max(1, objetivo - 1), max_etiquetas)
    preferidos = [item for item in options if len(item[1]) >= minimum]
    return preferidos or options


def _choose_step(
    lo: float,
    hi: float,
    *,
    objetivo: int,
    max_etiquetas: int,
) -> tuple[float, list[float]]:
    """Pick the nice step whose label count stays closest to ``objetivo``."""
    options = _axis_candidates(lo, hi, objetivo, max_etiquetas)
    if not options:
        return 1.0, []
    # On a tie prefer the denser grid (count >= target): an edge with eight
    # coordinates reads better than one with only four.
    options.sort(
        key=lambda item: (
            abs(len(item[1]) - objetivo),
            0.0 if len(item[1]) >= objetivo else 1.0,
            -item[0],
        )
    )
    return options[0]


def _choose_steps(
    extent: tuple[float, float, float, float],
    *,
    objetivo: int,
    max_x: int,
    max_y: int,
) -> tuple[list[float], list[float]]:
    """Choose the x and y grid steps together so both edges show a similar count."""
    x0, y0, x1, y1 = extent
    opciones_x = _axis_candidates(x0, x1, objetivo, max_x)
    opciones_y = _axis_candidates(y0, y1, objetivo, max_y)
    if not opciones_x or not opciones_y:
        _, xs = _choose_step(x0, x1, objetivo=objetivo, max_etiquetas=max_x)
        _, ys = _choose_step(y0, y1, objetivo=objetivo, max_etiquetas=max_y)
        return xs, ys

    mejor: tuple[float, list[float], list[float]] | None = None
    for _, xs in opciones_x:
        nx = len(xs)
        for _, ys in opciones_y:
            ny = len(ys)
            coste = (
                abs(nx - objetivo)
                + abs(ny - objetivo)
                + 1.25 * abs(nx - ny)
                + 0.5 * max(0, nx - (objetivo + 2))
                + 0.5 * max(0, ny - (objetivo + 2))
                + (0.0 if nx >= objetivo else 0.25)
                + (0.0 if ny >= objetivo else 0.25)
            )
            if mejor is None or coste < mejor[0]:
                mejor = (coste, xs, ys)
    assert mejor is not None
    return mejor[1], mejor[2]


def _dimensions_mm(ax, width_mm: float | None, height_mm: float | None) -> tuple[float, float]:
    """Physical size of the axes in millimetres (figure fallback)."""
    fig = getattr(ax, "figure", None)
    if fig is not None:
        try:
            pos = ax.get_position()
            fw, fh = fig.get_size_inches()
            ancho_real = float(pos.width * fw * 25.4)
            alto_real = float(pos.height * fh * 25.4)
        except Exception:
            ancho_real = alto_real = 0.0
    else:
        ancho_real = alto_real = 0.0
    return (
        float(width_mm) if width_mm and width_mm > 0 else ancho_real,
        float(height_mm) if height_mm and height_mm > 0 else alto_real,
    )


def draw_main_grid(
    ax,
    extent,
    *,
    line_color: str = "w",
    line_alpha: float = 0.45,
    text_color: str = "#1a1a1a",
    fontsize: float = 5.5,
    factor: float = 1.0,
    width_mm: float | None = None,
    height_mm: float | None = None,
) -> None:
    """UTM graticule of the main map with labels on the bottom/left edges.

    ``factor`` scales type, hairlines and the map frame for A3 output while
    keeping the labels in the collar outside the neatline. ``ancho_mm`` and
    ``alto_mm`` are the physical dimensions of the map panel; they bound the
    number of labels so they never overlap, while both axes aim for the same
    target count independently of the extent.
    """
    x0, y0, x1, y1 = extent
    ancho, alto = _dimensions_mm(ax, width_mm, height_mm)
    bb = {"boxstyle": "round,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.75}
    tam = fontsize * factor
    lw = 0.35 * factor
    offset = 3.0 * factor

    # Rough label footprint (7-char UTM number) at the current font size.
    etiqueta_mm = 7 * 0.62 * tam * 25.4 / 72.0 + 3.0 * factor
    objetivo = TARGET_GRID_LABELS
    max_x = max(2, int(ancho / etiqueta_mm) + 1) if ancho > 0 else objetivo
    max_y = max(2, int(alto / etiqueta_mm) + 1) if alto > 0 else objetivo
    xs, ys = _choose_steps(
        (x0, y0, x1, y1), objetivo=objetivo, max_x=max_x, max_y=max_y
    )
    ancho_eje = max(1e-9, x1 - x0)
    margen_lbl = (
        min(0.45, (etiqueta_mm * 0.5) / max(ancho, 1e-6))
        if ancho > 0 else 0.0
    )

    for x in xs:
        ax.plot([x, x], [y0, y1], color=line_color, lw=lw,
                alpha=line_alpha, zorder=6)
        frac = (x - x0) / ancho_eje
        if frac < margen_lbl:
            ha, dx = "left", offset
        elif frac > 1.0 - margen_lbl:
            ha, dx = "right", -offset
        else:
            ha, dx = "center", 0.0
        ax.annotate(_format_number(x), (x, y0), xytext=(dx, -offset),
                    textcoords="offset points", ha=ha, va="top",
                    fontsize=tam, color=text_color, bbox=bb,
                    annotation_clip=False)
    for y in ys:
        ax.plot([x0, x1], [y, y], color=line_color, lw=lw,
                alpha=line_alpha, zorder=6)
        ax.annotate(_format_number(y), (x0, y), xytext=(-offset, 0),
                    textcoords="offset points", ha="right", va="center",
                    rotation=90, fontsize=tam, color=text_color, bbox=bb,
                    annotation_clip=False)

    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_linewidth(MAP_FRAME_PT * factor)
        sp.set_color(text_color)


def draw_locator_grid(
    ax,
    extent,
    *,
    color: str = "#9aa5b6",
    lw: float = 0.3,
    alpha: float = 0.6,
    factor: float = 1.0,
) -> None:
    """Coarse grid (100/250/500 km) of the locator map."""
    x0, y0, x1, y1 = extent
    pitch = _step(x1 - x0, LOCATOR_GRID_STEPS, 6)
    for x in np.arange(np.ceil(x0 / pitch) * pitch, x1, pitch):
        ax.axvline(x, color=color, lw=lw * factor, alpha=alpha)
    for y in np.arange(np.ceil(y0 / pitch) * pitch, y1, pitch):
        ax.axhline(y, color=color, lw=lw * factor, alpha=alpha)
