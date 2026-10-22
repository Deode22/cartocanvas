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
import math
import os
from dataclasses import dataclass, field

from matplotlib.colors import to_rgba
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Polygon, Rectangle
from matplotlib.textpath import TextPath

from .defaults import (
    ANCHO_MAX_BARRA_MM,
    BORDER_PT,
    CABECERA_MM,
    PANEL_PADDING_MM,
    PANEL_RULE_PT,
    TRAMO_OBJETIVO_SEG_MM,
    TYPE_PANEL_PT,
)
from .estilos import (
    ESTILOS,
    FORMATO_POR_DEFECTO,
    _escalar,
    factor_formato,
    formato_pagina,
)
from .exceptions import LayoutError
from .i18n import formatear_entero
from .styles import Estilo

_TRAMOS_REDONDOS = sorted(
    f * 10**k for k in range(10) for f in (1, 2, 5)
)

# Anchos medios de etiqueta a fontsize 5 (DejaVu Sans) y hueco minimo, en mm.
_DIGITO_MM = 3.3 * 25.4 / 72.0
_SUFIJO_MM = 7.1 * 25.4 / 72.0  # " m"
_HUECO_MM = 1.0


def _espaciado_minimo_mm(seg: int, factor: float = 1.0) -> float:
    """Espaciado de segmento (mm) que evita el solape de etiquetas."""
    n = len(str(4 * seg))
    return ((_DIGITO_MM * (2 * n) + _SUFIJO_MM) / 2 + _HUECO_MM) * factor


def _layout(fig) -> Layout:
    layout = getattr(fig, "cc_layout", None)
    if layout is None:
        raise LayoutError("El layout no se ha fijado en la figura (fig.cc_layout)")
    return layout


# ---------------------------------------------------------------------------
# Text measurement / auto-fit
# ---------------------------------------------------------------------------

_PT_A_MM = 25.4 / 72.0


class TextoAjustado(str):
    """A string that also carries the font size used to make it fit.

    Subclassing ``str`` keeps it usable anywhere a plain string is expected
    (``ancho_texto_mm``, ``Axes.text``, f-strings) while exposing ``.size`` for
    callers that need the reduced font size.
    """

    size: float

    def __new__(cls, texto: str, size: float) -> TextoAjustado:
        obj = super().__new__(cls, texto)
        obj.size = float(size)
        return obj


def ancho_texto_mm(
    texto: str | None,
    size: float,
    family: str,
    weight: str = "normal",
) -> float:
    """Width of ``texto`` in millimetres at ``size`` points.

    Uses ``matplotlib.textpath.TextPath`` so the measurement matches the
    font actually used by the renderer. Empty text measures zero. If the
    font backend cannot measure a glyph, a conservative DejaVu-like fallback
    is used instead of raising during composition.
    """
    if not texto:
        return 0.0
    try:
        prop = FontProperties(family=family, weight=weight)
        path = TextPath((0, 0), str(texto), size=size, prop=prop)
        return float(path.get_extents().width) * _PT_A_MM
    except Exception:
        return len(str(texto)) * size * 0.55 * _PT_A_MM


def ajustar_texto(
    texto: str | None,
    max_w_mm: float,
    size: float,
    family: str,
    weight: str = "normal",
    min_size: float = 4.0,
) -> TextoAjustado:
    """Shrink and, if needed, truncate ``texto`` so it fits ``max_w_mm``.

    The font size is reduced in 0.25 pt steps down to ``min_size``. If the
    text still does not fit, it is truncated with an ellipsis at the minimum
    size. The returned ``TextoAjustado`` behaves like ``str`` and exposes the
    final size through ``.size``.
    """
    texto = "" if texto is None else str(texto)
    if not texto or max_w_mm <= 0:
        return TextoAjustado("", size)
    min_size = min(min_size, size)

    def _ancho(valor: str, tam: float) -> float:
        return ancho_texto_mm(valor, tam, family, weight)

    if _ancho(texto, size) <= max_w_mm:
        return TextoAjustado(texto, size)

    tam = size
    while tam > min_size + 1e-9:
        tam = max(min_size, tam - 0.25)
        if _ancho(texto, tam) <= max_w_mm:
            return TextoAjustado(texto, tam)

    if _ancho(texto, min_size) <= max_w_mm:
        return TextoAjustado(texto, min_size)

    elipsis = "…"
    if _ancho(elipsis, min_size) > max_w_mm:
        return TextoAjustado("", min_size)

    lo, hi = 0, len(texto)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidato = texto[:mid].rstrip() + elipsis
        if _ancho(candidato, min_size) <= max_w_mm:
            lo = mid
        else:
            hi = mid - 1
    return TextoAjustado(texto[:lo].rstrip() + elipsis, min_size)


# ---------------------------------------------------------------------------
# Validacion de layouts
# ---------------------------------------------------------------------------


def _validar_layout(datos: dict) -> None:
    """Valida la estructura minima de un layout JSON.

    Las zonas obligatorias de un plano (``mapa_principal`` y un ``cajetin`` con
    filas) deben existir, los tamaños deben ser positivos y ninguna zona puede
    salirse de la pagina.  Cualquier fallo se reporta como ``LayoutError``.
    """
    if not isinstance(datos, dict):
        raise LayoutError("El layout debe ser un diccionario JSON")
    for clave in ("formato", "orientacion", "pagina_mm", "zonas"):
        if clave not in datos:
            raise LayoutError(f"El layout no define '{clave}'")
    pagina = datos["pagina_mm"]
    if (
        not isinstance(pagina, (list, tuple))
        or len(pagina) != 2
        or any(not isinstance(v, (int, float)) for v in pagina)
        or pagina[0] <= 0
        or pagina[1] <= 0
    ):
        raise LayoutError("'pagina_mm' debe ser [ancho, alto] positivos")
    pw, ph = float(pagina[0]), float(pagina[1])
    zonas = datos["zonas"]
    if not isinstance(zonas, dict) or not zonas:
        raise LayoutError("El layout necesita al menos una zona")
    if "mapa_principal" not in zonas:
        raise LayoutError("El layout no define la zona 'mapa_principal'")
    cajetin = zonas.get("cajetin")
    if cajetin is None:
        raise LayoutError("El layout no define el 'cajetin'")
    if not isinstance(cajetin.get("filas"), list) or not cajetin["filas"]:
        raise LayoutError("El 'cajetin' necesita al menos una fila")

    def _validar_zona(z: dict, nombre: str) -> None:
        if not isinstance(z, dict) or "x" not in z or "w" not in z:
            raise LayoutError(f"La zona '{nombre}' debe tener x/w")
        for k in ("x", "w"):
            if not isinstance(z[k], (int, float)):
                raise LayoutError(f"La zona '{nombre}.{k}' debe ser numerica")
        if z["w"] <= 0:
            raise LayoutError(f"La zona '{nombre}' tiene dimension negativa")
        # El cajetin usa top/bottom; el resto usa y/h.
        if nombre == "cajetin" or ("top" in z and "bottom" in z):
            if "top" not in z or "bottom" not in z:
                raise LayoutError(
                    f"La zona '{nombre}' (cajetin) necesita top/bottom"
                )
            if not isinstance(z["top"], (int, float)) or not isinstance(
                z["bottom"], (int, float)
            ):
                raise LayoutError(f"La zona '{nombre}.top/bottom' no numericas")
            x0, y0, x1, y1 = z["x"], z["bottom"], z["x"] + z["w"], z["top"]
        else:
            if "y" not in z or "h" not in z:
                raise LayoutError(f"La zona '{nombre}' debe tener y/h")
            for k in ("y", "h"):
                if not isinstance(z[k], (int, float)):
                    raise LayoutError(
                        f"La zona '{nombre}.{k}' debe ser numerica"
                    )
            if z["h"] <= 0:
                raise LayoutError(
                    f"La zona '{nombre}' tiene dimension negativa"
                )
            x0, y0, x1, y1 = z["x"], z["y"], z["x"] + z["w"], z["y"] + z["h"]
        if (
            x0 < -1e-6
            or y0 < -1e-6
            or x1 > pw + 1e-6
            or y1 > ph + 1e-6
        ):
            raise LayoutError(
                f"La zona '{nombre}' se sale de la pagina ({pw} x {ph})"
            )

    for nombre, z in zonas.items():
        if isinstance(z, dict) and "x" in z:
            _validar_zona(z, nombre)
    for fila in cajetin["filas"]:
        if not isinstance(fila, dict) or "id" not in fila:
            raise LayoutError("Cada fila del cajetin necesita un 'id'")
        h_spec = fila.get("h", "auto")
        if h_spec not in ("auto", "restante") and (
            not isinstance(h_spec, (int, float)) or h_spec <= 0
        ):
            raise LayoutError(
                f"La fila '{fila['id']}' tiene una altura 'h' invalida: "
                f"{h_spec!r}"
            )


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

    @property
    def factor_tipografico(self) -> float:
        """Typography and ornament scale relative to A4.

        A3 contains twice the area of A4, so a pure area ratio would give
        ``sqrt(2)`` (~1.414). Limiting it to 1.2 keeps type comfortably
        readable without turning the page into a billboard. A4 portrait has
        the same area as A4 landscape and therefore stays at 1.0.
        """
        area = self.page_w * self.page_h
        return min(1.2, math.sqrt(area / (297.0 * 210.0)))

    def pt(self, value: float) -> float:
        """Scale a point size or stroke width by the typographic factor."""
        return value * self.factor_tipografico

    def mm(self, value: float) -> float:
        """Scale a millimetre ornament size by the typographic factor."""
        return value * self.factor_tipografico

    @property
    def cabecera_mm(self) -> float:
        """Height of a panel header in mm, scaled for the page format."""
        return self.mm(CABECERA_MM)

    @classmethod
    def cargar(cls, nombre: str, formato: str | None = None) -> Layout:
        if nombre in ESTILOS:
            return cls.desde_estilo(nombre, formato)
        ruta = os.path.join(
            os.path.dirname(__file__), "assets", "layouts", f"{nombre}.json"
        )
        if not os.path.exists(ruta):
            raise LayoutError(f"Layout '{nombre}' no encontrado en {ruta}")
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        _validar_layout(datos)
        formato_json = str(datos["formato"]).upper()
        if formato is not None and str(formato).upper() != formato_json:
            raise LayoutError(
                f"El layout '{nombre}' es para formato {formato_json}, no "
                f"{str(formato).upper()}. Usa un layout {str(formato).upper()} "
                "o un estilo (default/normalized/poster) para escalar."
            )
        return cls(
            formato=formato_json,
            orientacion=datos["orientacion"],
            pagina_mm=tuple(datos["pagina_mm"]),
            margen=datos.get("margen", 7.0),
            zonas=datos.get("zonas", {}),
        )

    @classmethod
    def desde_estilo(cls, nombre: str, formato: str | None = None) -> Layout:
        estilo = ESTILOS[nombre]
        orientacion = estilo["orientacion"]
        fmt = (formato or FORMATO_POR_DEFECTO).upper()
        factor = factor_formato(fmt, orientacion)
        zonas = {
            key: _escalar(z, factor)
            for key, z in estilo["zonas"].items()
        }
        return cls(
            formato=fmt,
            orientacion=orientacion,
            pagina_mm=formato_pagina(fmt, orientacion),
            margen=_escalar(estilo.get("margen", 7.0), factor),
            zonas=zonas,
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

        Cada fila puede sobrescribir ``x``/``w`` (por defecto los del cajetin)
        y agruparse en una ``columna`` (clave con cursores verticales propios),
        de modo que varias columnas se apilan en paralelo dentro del cajetin.

        Las filas top-ancladas se apilan desde arriba, las de ``ancla:
        "bottom"`` desde abajo y la fila ``h: "restante"`` ocupa el espacio
        sobrante de su columna. Las filas con ``y0``/``y1`` explicitos son
        cajas absolutas: se colocan tal cual y no consumen cursores. Las filas
        con ``misma_altura`` copian el rectangulo vertical (``y0``/``y1``) de
        otra fila ya colocada. ``alturas`` aporta la altura en mm de las filas
        ``"auto"``.
        """
        c = self.cajetin()
        x0, w = c["x"], c["w"]
        top = c["top"]
        bottom = c["bottom"]
        gap = c.get("gap", 3.0)
        cursores: dict[str, list[float]] = {}
        colocadas: dict[str, dict] = {}
        pendientes: list[tuple[dict, str]] = []
        pendientes_igual: list[dict] = []

        def _caja(fila, y_bottom, y_top) -> dict:
            return self._fila(
                fila, fila.get("x", x0), fila.get("w", w), y_bottom, y_top
            )

        for fila in c["filas"]:
            rid = fila["id"]
            if "misma_altura" in fila:
                pendientes_igual.append(fila)
                continue
            if "y0" in fila and "y1" in fila:
                colocadas[rid] = self._fila(
                    fila, fila.get("x", x0), fila.get("w", w),
                    fila["y0"], fila["y1"],
                )
                continue
            col = fila.get("columna", "")
            cursor_top, cursor_bottom = cursores.get(
                col, [top, bottom]
            )
            h_spec = fila.get("h", "auto")
            if h_spec == "restante":
                pendientes.append((fila, col))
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
            cursores[col] = [cursor_top, cursor_bottom]
            colocadas[rid] = _caja(fila, y_bottom, y_top)

        for fila, col in pendientes:
            rid = fila["id"]
            cursor_top, cursor_bottom = cursores.get(col, [top, bottom])
            h = cursor_top - cursor_bottom
            if h < 1:
                raise LayoutError(
                    f"No queda espacio para la fila '{rid}' del cajetin"
                )
            colocadas[rid] = _caja(fila, cursor_bottom, cursor_top)

        for fila in pendientes_igual:
            rid = fila["id"]
            ref = colocadas.get(fila["misma_altura"])
            if ref is None:
                raise LayoutError(
                    f"Fila '{rid}' referencia una fila desconocida: "
                    f"'{fila['misma_altura']}'"
                )
            colocadas[rid] = self._fila(
                fila, fila.get("x", x0), fila.get("w", w),
                ref["y0"], ref["y1"],
            )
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
            "fondo": fila.get("fondo", False),
            "sombra": fila.get("sombra", False),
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
    """Mantenido por compatibilidad; dibuja un rectangulo relleno en mm."""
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
    """Create a millimetre axes for a cartouche row.

    The panel uses ``Estilo.color_panel`` instead of assuming white, honours
    ``fondo``/``borde``/``sombra``, and draws a quiet header: a very light
    corporate tint, a 0.8 pt rule and uppercase corporate type. The heavy
    solid navy bar is reserved for the main title band.
    """
    ax = layout.fig_axes(fig, zona["x0"], zona["y0"], zona["x1"], zona["y1"])
    ax.axis("off")
    # Cartouche panels sit above a page-level shadow drawn by ``canvas``.
    ax.set_zorder(2)
    # An axes carries a white background patch by default; hide it so
    # ``fondo=False`` is genuinely transparent over maps or a warm page.
    ax.patch.set_visible(False)
    ax.set_xlim(0, zona["w"])
    ax.set_ylim(0, zona["h"])
    ancho, alto = zona["w"], zona["h"]

    if zona.get("sombra"):
        offset = layout.mm(1.2)
        ax.add_patch(
            Rectangle(
                (offset, -offset), ancho, alto,
                fc=estilo.color_texto, alpha=0.18, ec="none",
                clip_on=False, zorder=-8,
            )
        )
    if zona.get("fondo"):
        ax.add_patch(
            Rectangle((0, 0), ancho, alto, fc=estilo.color_panel,
                      ec="none", clip_on=False, zorder=-6)
        )
    if zona.get("borde", True):
        ax.add_patch(
            Rectangle((0, 0), ancho, alto, fill=False,
                      ec=estilo.color_linea, lw=layout.pt(BORDER_PT),
                      clip_on=False, zorder=10)
        )

    if zona.get("titulo") and alto > 0:
        alto_cab = min(layout.cabecera_mm, alto)
        pad = layout.mm(PANEL_PADDING_MM)
        ax.add_patch(
            Rectangle(
                (0, alto - alto_cab), ancho, alto_cab,
                fc=to_rgba(estilo.color_corporativo, 0.06),
                ec="none", clip_on=False, zorder=1,
            )
        )
        ax.plot(
            [0, ancho], [alto - alto_cab, alto - alto_cab],
            color=estilo.color_corporativo, lw=layout.pt(PANEL_RULE_PT),
            solid_capstyle="butt", clip_on=False, zorder=2,
        )
        texto = ajustar_texto(
            str(zona["titulo"]).upper(),
            max(1.0, ancho - 2 * pad),
            layout.pt(TYPE_PANEL_PT),
            estilo.fuente_titulos,
            weight="bold",
            min_size=layout.pt(4.2),
        )
        ax.text(
            pad,
            alto - alto_cab / 2,
            str(texto),
            ha="left",
            va="center",
            fontsize=texto.size,
            fontweight="bold",
            color=estilo.color_corporativo,
            family=estilo.fuente_titulos,
            clip_on=True,
            zorder=3,
        )
    return ax


def flecha_norte(
    ax,
    x: float,
    y: float,
    s: float = 1.0,
    *,
    factor: float = 1.0,
):
    """Draw a north arrow; ``factor`` scales typography and stroke width."""
    esc = s * factor
    lw = 0.5 * factor
    ax.add_patch(
        Polygon(
            [(x, y + 7.0 * esc), (x - 3.2 * esc, y - 0.2 * esc),
             (x, y + 1.9 * esc)],
            closed=True, fc="w", ec="k", lw=lw,
        )
    )
    ax.add_patch(
        Polygon(
            [(x, y + 7.0 * esc), (x + 3.2 * esc, y - 0.2 * esc),
             (x, y + 1.9 * esc)],
            closed=True, fc="k", ec="k", lw=lw,
        )
    )
    ax.text(
        x, y + 7.3 * esc, "N", ha="center", va="center",
        fontsize=6.5 * factor, fontweight="bold",
    )


def barra_escala(
    ax,
    x: float,
    y: float,
    escala: int,
    *,
    ancho_max_mm: float = ANCHO_MAX_BARRA_MM,
    izquierda: bool = False,
    factor: float = 1.0,
    lang: str = "ES",
):
    """Barra de 4 segmentos con tramo redondo, ancho estable y etiquetas
    separadas. Por defecto queda centrada en ``x``; con ``izquierda=True``
    el borde izquierdo de la barra se ancla en ``x``.

    El tramo se elige como el menor multiplo redondo (1, 2, 5 x 10^k metros)
    cuyo segmento mida al menos ``TRAMO_OBJETIVO_SEG_MM`` mm y deje hueco
    entre las etiquetas, de modo que la barra ocupe un ancho parecido sea cual
    sea la escala del plano. ``factor`` escala altura, tipografia y trazos.
    """
    objetivo = TRAMO_OBJETIVO_SEG_MM * factor / 1000 * escala
    # Candidatos que cubren el objetivo y caben en el ancho maximo; si ninguno
    # cabe, se elige el mas fino posible para no dibujar una barra gigante.
    candidatos = [c for c in _TRAMOS_REDONDOS if c >= objetivo]
    if not candidatos:
        candidatos = list(_TRAMOS_REDONDOS)
    seg: float | None = None
    for c in candidatos:
        seg_mm = c / escala * 1000
        if (seg_mm >= _espaciado_minimo_mm(c, factor)
                and 4 * seg_mm <= ancho_max_mm):
            seg = c
            break
    if seg is None:
        for c in candidatos:
            seg_mm = c / escala * 1000
            if 4 * seg_mm <= ancho_max_mm:
                seg = c
                break
    if seg is None:
        seg = candidatos[0]
    seg_mm = seg / escala * 1000
    x0 = x if izquierda else x - 2 * seg_mm

    alto = 1.6 * factor
    sep = 1.0 * factor
    tam = 5.5 * factor
    lw = 0.4 * factor

    def _etiqueta(v: float) -> str:
        return formatear_entero(v, lang)

    for i in range(4):
        ax.add_patch(
            Rectangle((x0 + i * seg_mm, y), seg_mm, alto,
                      fc="k" if i % 2 else "w", ec="k", lw=lw)
        )
        ax.text(x0 + i * seg_mm, y - sep, _etiqueta(i * seg),
                ha="center", va="top", fontsize=tam)
    ax.text(x0 + 4 * seg_mm, y - sep, f"{_etiqueta(4 * seg)} m",
            ha="center", va="top", fontsize=tam)
