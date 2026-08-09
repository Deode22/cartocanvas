"""Composicion absoluta en milimetros y layouts por JSON.

Todo el plano se dibuja con coordenadas absolutas en milimetros (origen
abajo-izquierda), ancladas a ``fig.transFigure`` o a ejes de caja creados con
``fig.add_axes``. Los tamaños y las posiciones vienen de los layouts JSON en
``assets/layouts``, lo que permite A4/A3 en apaisado o vertical sin tocar el
codigo de dibujo.

Las primitivas de figura leen las dimensiones de pagina de ``fig.cc_layout``
(attributo que fija ``canvas`` antes de componer).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle

from .defaults import ANCHO_MAX_BARRA_MM, TRAMO_OBJETIVO_SEG_MM
from .exceptions import LayoutError
from .styles import Estilo


_TRAMOS_REDONDOS = sorted(
    f * 10**k for k in range(0, 10) for f in (1, 2, 5)
)

# Anchos medios de etiqueta a fontsize 5 (DejaVu Sans) y hueco minimo, en mm.
_DIGITO_MM = 3.3 * 25.4 / 72.0
_SUFIJO_MM = 7.1 * 25.4 / 72.0  # " m"
_HUECO_MM = 1.0


def _espaciado_minimo_mm(seg: int) -> float:
    """Espaciado de segmento (mm) que evita el solape de etiquetas."""
    n = len(str(4 * seg))
    return (_DIGITO_MM * (2 * n) + _SUFIJO_MM) / 2 + _HUECO_MM


def _layout(fig) -> "Layout":
    layout = getattr(fig, "cc_layout", None)
    if layout is None:
        raise LayoutError("El layout no se ha fijado en la figura (fig.cc_layout)")
    return layout


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------


@dataclass
class Layout:
    formato: str
    orientacion: str
    pagina_mm: tuple[float, float]
    margen: float
    zonas: dict = field(default_factory=dict)

    @property
    def page_w(self) -> float:
        return self.pagina_mm[0]

    @property
    def page_h(self) -> float:
        return self.pagina_mm[1]

    @classmethod
    def cargar(cls, nombre: str) -> "Layout":
        ruta = os.path.join(
            os.path.dirname(__file__), "assets", "layouts", f"{nombre}.json"
        )
        if not os.path.exists(ruta):
            raise LayoutError(f"Layout '{nombre}' no encontrado en {ruta}")
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        return cls(
            formato=datos["formato"],
            orientacion=datos["orientacion"],
            pagina_mm=tuple(datos["pagina_mm"]),
            margen=datos.get("margen", 7.0),
            zonas=datos.get("zonas", {}),
        )

    def zona_mm(self, nombre: str) -> tuple[float, float, float, float]:
        """Devuelve (x0, y0, x1, y1) en mm para una zona simple."""
        z = self.zonas.get(nombre)
        if not z:
            raise LayoutError(f"Zona '{nombre}' no existe en el layout")
        return (z["x"], z["y"], z["x"] + z["w"], z["y"] + z["h"])

    def cajetin(self) -> dict:
        c = self.zonas.get("cajetin")
        if not c:
            raise LayoutError("El layout no define el cajetin")
        return c

    def resolver_cajetin(self, alturas: dict[str, float]) -> dict[str, dict]:
        """Coloca las filas del cajetin en mm.

        Las filas top-ancladas se apilan desde arriba, las de ``ancla:
        "bottom"`` desde abajo y la fila ``h: "restante"`` ocupa el espacio
        sobrante. ``alturas`` aporta la altura en mm de las filas ``"auto"``.
        """
        c = self.cajetin()
        x0, w = c["x"], c["w"]
        top = c["top"]
        bottom = c["bottom"]
        gap = c.get("gap", 3.0)
        cursor_top = top
        cursor_bottom = bottom
        colocadas: dict[str, dict] = {}
        pendientes: list[dict] = []

        for fila in c["filas"]:
            rid = fila["id"]
            h_spec = fila.get("h", "auto")
            if h_spec == "restante":
                pendientes.append(fila)
                continue
            if h_spec == "auto":
                if rid not in alturas:
                    raise LayoutError(f"Fila '{rid}' necesita altura automatica")
                h = alturas[rid]
            else:
                h = float(h_spec)
            if fila.get("ancla") == "bottom":
                y_bottom = cursor_bottom
                y_top = y_bottom + h
                cursor_bottom = y_top + gap
            else:
                y_top = cursor_top
                y_bottom = y_top - h
                cursor_top = y_bottom - gap
            colocadas[rid] = self._fila(fila, x0, w, y_bottom, y_top)

        for fila in pendientes:
            rid = fila["id"]
            h = cursor_top - cursor_bottom
            if h < 1:
                raise LayoutError(
                    f"No queda espacio para la fila '{rid}' del cajetin"
                )
            colocadas[rid] = self._fila(fila, x0, w, cursor_bottom, cursor_top)
        return colocadas

    @staticmethod
    def _fila(fila: dict, x0: float, w: float, y0: float, y1: float) -> dict:
        return {
            "id": fila["id"],
            "x0": x0,
            "x1": x0 + w,
            "y0": y0,
            "y1": y1,
            "w": w,
            "h": y1 - y0,
            "titulo": fila.get("titulo"),
            "borde": fila.get("borde", True),
            "extra": fila.get("extra", {}),
        }

    def fig_axes(self, fig, x0: float, y0: float, x1: float, y1: float):
        """Crea un axes en una zona en mm (fraccion de figura)."""
        return fig.add_axes(
            [
                x0 / self.page_w,
                y0 / self.page_h,
                (x1 - x0) / self.page_w,
                (y1 - y0) / self.page_h,
            ]
        )


# ---------------------------------------------------------------------------
# Primitivas de figura (mm, origen abajo-izquierda)
# ---------------------------------------------------------------------------


def texto_fig(
    fig,
    x_mm: float,
    y_mm: float,
    s: str,
    *,
    size: float = 7,
    color: str = "#1a1a1a",
    weight: str = "normal",
    ha: str = "left",
    va: str = "center",
    family: str | None = None,
):
    layout = _layout(fig)
    return fig.text(
        x_mm / layout.page_w,
        y_mm / layout.page_h,
        s,
        fontsize=size,
        color=color,
        fontweight=weight,
        ha=ha,
        va=va,
        family=family,
    )


def rect_fig(
    fig,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    fc: str = "none",
    ec: str | None = None,
    lw: float = 0.8,
    zorder: int = 5,
):
    layout = _layout(fig)
    fig.patches.append(
        Rectangle(
            (x0 / layout.page_w, y0 / layout.page_h),
            (x1 - x0) / layout.page_w,
            (y1 - y0) / layout.page_h,
            transform=fig.transFigure,
            facecolor=fc,
            edgecolor=ec,
            linewidth=lw,
            zorder=zorder,
        )
    )


def swatch_fig(
    fig,
    x_mm: float,
    y_mm: float,
    w_mm: float,
    h_mm: float,
    *,
    fc: str,
    ec: str = "#333333",
    lw: float = 0.4,
    zorder: int = 5,
):
    layout = _layout(fig)
    fig.patches.append(
        Rectangle(
            (x_mm / layout.page_w, y_mm / layout.page_h),
            w_mm / layout.page_w,
            h_mm / layout.page_h,
            transform=fig.transFigure,
            facecolor=fc,
            edgecolor=ec,
            linewidth=lw,
            zorder=zorder,
        )
    )


# ---------------------------------------------------------------------------
# Primitivas de caja (dentro de un axes en coordenadas mm)
# ---------------------------------------------------------------------------


def nueva_caja(fig, layout: Layout, zona: dict, *, estilo: Estilo):
    """Crea un axes (0..w, 0..h) con borde opcional y banda de titulo."""
    ax = layout.fig_axes(fig, zona["x0"], zona["y0"], zona["x1"], zona["y1"])
    ax.axis("off")
    ax.set_xlim(0, zona["w"])
    ax.set_ylim(0, zona["h"])
    if zona.get("borde", True):
        ax.add_patch(
            Rectangle((0, 0), zona["w"], zona["h"], fill=False,
                      ec=estilo.color_grilla, lw=0.6, clip_on=False)
        )
    if zona.get("titulo"):
        h = zona["h"]
        ax.add_patch(
            Rectangle((0, h - 5), zona["w"], 5, fc=estilo.color_corporativo,
                      ec=estilo.color_corporativo, lw=0.6, clip_on=False)
        )
        ax.text(
            zona["w"] / 2,
            h - 2.5,
            zona["titulo"],
            ha="center",
            va="center",
            fontsize=6.5,
            fontweight="bold",
            color="white",
            family=estilo.fuente_titulos,
        )
    return ax


def flecha_norte(ax, x: float, y: float, s: float = 1.0):
    ax.add_patch(
        Polygon(
            [(x, y + 5.8 * s), (x - 2.8 * s, y - 0.2 * s), (x, y + 1.6 * s)],
            closed=True, fc="w", ec="k", lw=0.5,
        )
    )
    ax.add_patch(
        Polygon(
            [(x, y + 5.8 * s), (x + 2.8 * s, y - 0.2 * s), (x, y + 1.6 * s)],
            closed=True, fc="k", ec="k", lw=0.5,
        )
    )
    ax.text(x, y + 6.2 * s, "N", ha="center", va="bottom", fontsize=6.5,
            fontweight="bold")


def barra_escala(
    ax,
    x: float,
    y: float,
    escala: int,
    *,
    ancho_max_mm: float = ANCHO_MAX_BARRA_MM,
):
    """Barra de 4 segmentos con tramo redondo, ancho estable y etiquetas
    separadas, centrada en x.

    El tramo se elige como el menor multiplo redondo (1, 2, 5 x 10^k metros)
    cuyo segmento mida al menos ``TRAMO_OBJETIVO_SEG_MM`` mm y deje hueco
    entre las etiquetas, de modo que la barra ocupe un ancho parecido sea cual
    sea la escala del plano.
    """
    objetivo = TRAMO_OBJETIVO_SEG_MM / 1000 * escala
    seg = _TRAMOS_REDONDOS[-1]
    for candidato in _TRAMOS_REDONDOS:
        if candidato < objetivo:
            continue
        seg_mm = candidato / escala * 1000
        if 4 * seg_mm > ancho_max_mm:
            break
        if seg_mm >= _espaciado_minimo_mm(candidato):
            seg = candidato
            break
    seg_mm = seg / escala * 1000
    x0 = x - 2 * seg_mm
    for i in range(4):
        ax.add_patch(
            Rectangle((x0 + i * seg_mm, y), seg_mm, 1.2,
                      fc="k" if i % 2 else "w", ec="k", lw=0.4)
        )
        ax.text(x0 + i * seg_mm, y - 0.8, f"{i * seg}",
                ha="center", va="top", fontsize=5)
    ax.text(x0 + 4 * seg_mm, y - 0.8, f"{4 * seg} m",
            ha="center", va="top", fontsize=5)
