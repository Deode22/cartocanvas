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
    MAP_FRAME_PT,
    PASOS_RETICULA_SITUACION,
    RETICULA_ETIQUETAS_OBJETIVO,
)

_NICE_MULTIPLIERS = (1.0, 2.0, 2.5, 5.0)


def _fmt_numero(v: float) -> str:
    return f"{round(v):,}".replace(",", " ")


def _paso(ancho: float, pasos: list[int], max_tramos: int) -> int:
    # El ultimo paso de la lista es el mas grueso: si ninguno cabe en
    # ``max_tramos`` tramos, se usa ese (evita StopIteration y mapas en blanco).
    return next((p for p in pasos if ancho / p <= max_tramos), pasos[-1])


def _pasos_candidatos(span: float) -> list[float]:
    """Nice round grid steps (1, 2, 2.5, 5 x 10^n) around ``span``."""
    if span <= 0:
        return [1.0]
    exp_lo = math.floor(math.log10(span)) - 2
    exp_hi = math.ceil(math.log10(span)) + 1
    pasos: set[float] = set()
    for exp in range(exp_lo, exp_hi + 1):
        for mult in _NICE_MULTIPLIERS:
            valor = mult * (10.0 ** exp)
            if valor < 1.0:
                continue
            # Keep projected UTM coordinates as round whole metres.
            if abs(valor - round(valor)) > 1e-9:
                continue
            pasos.add(float(round(valor)))
    return sorted(pasos)


def _posiciones_eje(lo: float, hi: float, paso: float) -> list[float]:
    """Grid positions inside ``[lo, hi)`` aligned to multiples of ``paso``."""
    if paso <= 0 or hi <= lo:
        return []
    eps = 1e-9
    inicio = math.ceil(lo / paso - eps) * paso
    valores: list[float] = []
    v = inicio
    # Guard against pathological iteration counts if something goes wrong.
    for _ in range(10_000):
        if v >= hi - eps * paso:
            break
        valores.append(v)
        v += paso
    return valores


def _candidatos_eje(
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
        (paso, posiciones)
        for paso in _pasos_candidatos(span)
        for posiciones in (_posiciones_eje(lo, hi, paso),)
        if 1 <= len(posiciones) <= max_etiquetas
    ]
    if not options:
        # No candidate fits the budget: take the coarsest available step.
        paso = _pasos_candidatos(span)[-1]
        posiciones = _posiciones_eje(lo, hi, paso)
        return [(paso, posiciones)] if posiciones else []
    # Avoid an edge with only a handful of labels when denser options exist.
    minimo = min(max(1, objetivo - 1), max_etiquetas)
    preferidos = [item for item in options if len(item[1]) >= minimo]
    return preferidos or options


def _elegir_paso(
    lo: float,
    hi: float,
    *,
    objetivo: int,
    max_etiquetas: int,
) -> tuple[float, list[float]]:
    """Pick the nice step whose label count stays closest to ``objetivo``."""
    options = _candidatos_eje(lo, hi, objetivo, max_etiquetas)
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


def _elegir_pasos(
    extent: tuple[float, float, float, float],
    *,
    objetivo: int,
    max_x: int,
    max_y: int,
) -> tuple[list[float], list[float]]:
    """Choose the x and y grid steps together so both edges show a similar count."""
    x0, y0, x1, y1 = extent
    opciones_x = _candidatos_eje(x0, x1, objetivo, max_x)
    opciones_y = _candidatos_eje(y0, y1, objetivo, max_y)
    if not opciones_x or not opciones_y:
        _, xs = _elegir_paso(x0, x1, objetivo=objetivo, max_etiquetas=max_x)
        _, ys = _elegir_paso(y0, y1, objetivo=objetivo, max_etiquetas=max_y)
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


def _dimensiones_mm(ax, ancho_mm: float | None, alto_mm: float | None) -> tuple[float, float]:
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
        float(ancho_mm) if ancho_mm and ancho_mm > 0 else ancho_real,
        float(alto_mm) if alto_mm and alto_mm > 0 else alto_real,
    )


def reticula_principal(
    ax,
    extent,
    *,
    color_linea: str = "w",
    alpha_linea: float = 0.45,
    color_texto: str = "#1a1a1a",
    fontsize: float = 5.5,
    factor: float = 1.0,
    ancho_mm: float | None = None,
    alto_mm: float | None = None,
) -> None:
    """UTM graticule of the main map with labels on the bottom/left edges.

    ``factor`` scales type, hairlines and the map frame for A3 output while
    keeping the labels in the collar outside the neatline. ``ancho_mm`` and
    ``alto_mm`` are the physical dimensions of the map panel; they bound the
    number of labels so they never overlap, while both axes aim for the same
    target count independently of the extent.
    """
    x0, y0, x1, y1 = extent
    ancho, alto = _dimensiones_mm(ax, ancho_mm, alto_mm)
    bb = {"boxstyle": "round,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.75}
    tam = fontsize * factor
    lw = 0.35 * factor
    offset = 3.0 * factor

    # Rough label footprint (7-char UTM number) at the current font size.
    etiqueta_mm = 7 * 0.62 * tam * 25.4 / 72.0 + 3.0 * factor
    objetivo = RETICULA_ETIQUETAS_OBJETIVO
    max_x = max(2, int(ancho / etiqueta_mm) + 1) if ancho > 0 else objetivo
    max_y = max(2, int(alto / etiqueta_mm) + 1) if alto > 0 else objetivo
    xs, ys = _elegir_pasos(
        (x0, y0, x1, y1), objetivo=objetivo, max_x=max_x, max_y=max_y
    )
    ancho_eje = max(1e-9, x1 - x0)
    margen_lbl = (
        min(0.45, (etiqueta_mm * 0.5) / max(ancho, 1e-6))
        if ancho > 0 else 0.0
    )

    for x in xs:
        ax.plot([x, x], [y0, y1], color=color_linea, lw=lw,
                alpha=alpha_linea, zorder=6)
        frac = (x - x0) / ancho_eje
        if frac < margen_lbl:
            ha, dx = "left", offset
        elif frac > 1.0 - margen_lbl:
            ha, dx = "right", -offset
        else:
            ha, dx = "center", 0.0
        ax.annotate(_fmt_numero(x), (x, y0), xytext=(dx, -offset),
                    textcoords="offset points", ha=ha, va="top",
                    fontsize=tam, color=color_texto, bbox=bb,
                    annotation_clip=False)
    for y in ys:
        ax.plot([x0, x1], [y, y], color=color_linea, lw=lw,
                alpha=alpha_linea, zorder=6)
        ax.annotate(_fmt_numero(y), (x0, y), xytext=(-offset, 0),
                    textcoords="offset points", ha="right", va="center",
                    rotation=90, fontsize=tam, color=color_texto, bbox=bb,
                    annotation_clip=False)

    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_linewidth(MAP_FRAME_PT * factor)
        sp.set_color(color_texto)


def reticula_situacion(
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
    paso = _paso(x1 - x0, PASOS_RETICULA_SITUACION, 6)
    for x in np.arange(np.ceil(x0 / paso) * paso, x1, paso):
        ax.axvline(x, color=color, lw=lw * factor, alpha=alpha)
    for y in np.arange(np.ceil(y0 / paso) * paso, y1, paso):
        ax.axhline(y, color=color, lw=lw * factor, alpha=alpha)
