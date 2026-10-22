"""Retículas del mapa principal y del mapa de situación.

El mapa principal muestra coordenadas UTM solo en los bordes inferior e
izquierdo (el superior y el derecho quedan limpios) con linea de retícula
blanca y etiquetas con fondo blanco semitransparente.
"""

from __future__ import annotations

import numpy as np

from .defaults import MAP_FRAME_PT, PASOS_RETICULA, PASOS_RETICULA_SITUACION


def _fmt_numero(v: float) -> str:
    return f"{round(v):,}".replace(",", " ")


def _paso(ancho: float, pasos: list[int], max_tramos: int) -> int:
    # El ultimo paso de la lista es el mas grueso: si ninguno cabe en
    # ``max_tramos`` tramos, se usa ese (evita StopIteration y mapas en blanco).
    return next((p for p in pasos if ancho / p <= max_tramos), pasos[-1])


def reticula_principal(
    ax,
    extent,
    *,
    color_linea: str = "w",
    alpha_linea: float = 0.45,
    color_texto: str = "#1a1a1a",
    fontsize: float = 5.5,
    factor: float = 1.0,
) -> None:
    """Retícula UTM del mapa principal con etiquetas abajo e izquierda.

    ``factor`` scales type, hairlines and the map frame for A3 output while
    keeping the labels in the collar outside the neatline.
    """
    x0, y0, x1, y1 = extent
    paso = _paso(x1 - x0, PASOS_RETICULA, 5)
    bb = {"boxstyle": "round,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.75}
    tam = fontsize * factor
    lw = 0.35 * factor
    offset = 3.0 * factor

    for x in np.arange(np.ceil(x0 / paso) * paso, x1, paso):
        ax.plot([x, x], [y0, y1], color=color_linea, lw=lw,
                alpha=alpha_linea, zorder=6)
        ax.annotate(_fmt_numero(x), (x, y0), xytext=(0, -offset),
                    textcoords="offset points", ha="center", va="top",
                    fontsize=tam, color=color_texto, bbox=bb,
                    annotation_clip=False)
    for y in np.arange(np.ceil(y0 / paso) * paso, y1, paso):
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
    """Retícula gruesa (100/250/500 km) del mapa de situación."""
    x0, y0, x1, y1 = extent
    paso = _paso(x1 - x0, PASOS_RETICULA_SITUACION, 6)
    for x in np.arange(np.ceil(x0 / paso) * paso, x1, paso):
        ax.axvline(x, color=color, lw=lw * factor, alpha=alpha)
    for y in np.arange(np.ceil(y0 / paso) * paso, y1, paso):
        ax.axhline(y, color=color, lw=lw * factor, alpha=alpha)
