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
from matplotlib.patches import Polygon, Rectangle

from .defaults import (
    ANCHO_MAX_BARRA_MM,
    BORDER_PT,
    CABECERA_MM,
    PANEL_PADDING_MM,
    PANEL_RULE_PT,
    TRAMO_OBJETIVO_SEG_MM,
    TYPE_PANEL_PT,
)
from .estilos import ESTILOS, FORMATO_POR_DEFECTO
from .exceptions import LayoutError
from .i18n import formatear_entero
from .metrics import (
    TextoAjustado as TextoAjustado,
)
from .metrics import (
    ajustar_texto as ajustar_texto,
)
from .metrics import (
    ancho_texto_mm as ancho_texto_mm,
)
from .styles import Estilo

_TRAMOS_REDONDOS = sorted(
    f * 10**k for k in range(10) for f in (1, 2, 5)
)

# Hueco minimo entre etiquetas consecutivas de la barra de escala, en mm.
_HUECO_ETIQUETA_MM = 0.9


def _modo_etiquetas_escala(
    seg: int,
    seg_mm: float,
    factor: float,
    lang: str,
) -> str | None:
    """Return the densest label layout that avoids overlaps for this bar.

    ``all`` labels every segment boundary (0, 1, 2, 3, 4), ``even`` labels the
    even boundaries (0, 2, 4) and ``ends`` labels only both ends. The last
    label is right-aligned and carries the unit (``m``), so its full width is
    measured from the end of the bar rather than centred on the tick.
    """
    from .metrics import ancho_texto_mm

    tam = 5.5 * factor
    gap = _HUECO_ETIQUETA_MM * factor

    def ancho(indice: int) -> float:
        texto = formatear_entero(indice * seg, lang)
        if indice == 4:
            texto += " m"
        return ancho_texto_mm(texto, tam, "DejaVu Sans")

    w = {i: ancho(i) for i in range(5)}
    # Last tick is right-aligned: its centre is w[4]/2 closer to the previous
    # tick, so the previous centred label needs w[3]/2 + w[4] + gap of room.
    if all(
        seg_mm >= (w[i] + w[i + 1]) / 2 + gap for i in range(3)
    ) and seg_mm >= w[3] / 2 + w[4] + gap:
        return "all"
    if (
        2 * seg_mm >= (w[0] + w[2]) / 2 + gap
        and 2 * seg_mm >= w[2] / 2 + w[4] + gap
    ):
        return "even"
    if 4 * seg_mm >= w[0] / 2 + w[4] + gap:
        return "ends"
    return None


def _layout(fig) -> Layout:
    layout = getattr(fig, "cc_layout", None)
    if layout is None:
        raise LayoutError("El layout no se ha fijado en la figura (fig.cc_layout)")
    return layout


# ---------------------------------------------------------------------------
# Text measurement / auto-fit (re-exported from metrics)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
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
    plantilla: str = ""
    iso: dict = field(default_factory=dict)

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
    def cargar(
        cls,
        nombre: str,
        formato: str | None = None,
        *,
        orientacion: str | None = None,
        bloques: object = None,
        contenido: dict | None = None,
        panel_pos: str | None = "right",
        margen_encuadernacion: float = 0.0,
        iso_norm: bool = False,
    ) -> Layout:
        """Load a built-in family template or an editable JSON layout.

        ``default``, ``normalized`` and ``poster`` accept any A4/A3 size and
        either orientation, plus block toggles and measured content for the
        responsive layout engine. ``iso_norm=True`` upgrades ``normalized`` and
        ``poster`` to their ISO 5457/7200 sheet variants (``iso_normalized`` /
        ``iso_poster``), also available directly by template name. JSON layouts
        remain exact, format-specific sheets for backwards compatibility.
        """
        from .templates import es_plantilla

        if nombre in ESTILOS or es_plantilla(nombre):
            return cls.desde_estilo(
                nombre,
                formato,
                orientacion=orientacion,
                bloques=bloques,
                contenido=contenido,
                panel_pos=panel_pos,
                margen_encuadernacion=margen_encuadernacion,
                iso_norm=iso_norm,
            )
        if iso_norm:
            raise LayoutError(
                "iso_norm solo se aplica a las plantillas integradas "
                "normalized, poster o iso-norm."
            )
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
        if orientacion is not None:
            from .templates import normalizar_orientacion

            pedida = normalizar_orientacion(orientacion)
            if pedida != datos["orientacion"]:
                raise LayoutError(
                    f"El layout '{nombre}' es {datos['orientacion']}; usa los "
                    "estilos default/normalized/poster para cambiar de "
                    "orientacion."
                )
        return cls(
            formato=formato_json,
            orientacion=datos["orientacion"],
            pagina_mm=tuple(datos["pagina_mm"]),
            margen=datos.get("margen", 7.0),
            zonas=datos.get("zonas", {}),
            plantilla=nombre,
            iso=datos.get("iso", {}),
        )

    @classmethod
    def desde_estilo(
        cls,
        nombre: str,
        formato: str | None = None,
        *,
        orientacion: str | None = None,
        bloques: object = None,
        contenido: dict | None = None,
        panel_pos: str | None = "right",
        margen_encuadernacion: float = 0.0,
        iso_norm: bool = False,
    ) -> Layout:
        from .templates import build_layout

        datos = build_layout(
            nombre,
            formato or FORMATO_POR_DEFECTO,
            orientacion=orientacion,
            bloques=bloques,
            contenido=contenido,
            panel_pos=panel_pos,
            margen_encuadernacion=margen_encuadernacion,
            iso_norm=iso_norm,
        )
        return cls(
            formato=datos["formato"],
            orientacion=datos["orientacion"],
            pagina_mm=tuple(datos["pagina_mm"]),
            margen=datos["margen"],
            zonas=datos["zonas"],
            plantilla=datos.get("plantilla", nombre),
            iso=datos.get("iso", {}),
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
    fc: object = "none",
    ec: object | None = None,
    lw: float = 0.8,
    zorder: float = 5,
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

    Panels are quiet cards: ``Estilo.color_panel`` background, soft hairline
    border, a tinted header strip with a slim accent tab and uppercase bold
    section type. ``fondo``/``borde``/``sombra`` remain optional.
    """
    ax = layout.fig_axes(fig, zona["x0"], zona["y0"], zona["x1"], zona["y1"])
    ax.axis("off")
    ax.set_zorder(2)
    ax.patch.set_visible(False)
    ax.set_xlim(0, zona["w"])
    ax.set_ylim(0, zona["h"])
    ancho, alto = zona["w"], zona["h"]

    cajetin = layout.zonas.get("cajetin") or {}
    estilo_panel = cajetin.get("estilo_panel", "tecnico")
    es_iso = estilo_panel == "iso"

    if zona.get("sombra"):
        offset = layout.mm(1.2)
        ax.add_patch(
            Rectangle(
                (offset, -offset), ancho, alto,
                fc=estilo.color_texto, alpha=0.16, ec="none",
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
            Rectangle(
                (0, 0), ancho, alto, fill=False,
                ec=to_rgba(
                    estilo.color_texto, 0.55 if es_iso else 0.16
                ),
                lw=layout.pt(
                    (BORDER_PT * 1.20) if es_iso else (BORDER_PT * 0.85)
                ),
                clip_on=False, zorder=10,
            )
        )

    if zona.get("titulo") and alto > 0:
        alto_cab = min(layout.cabecera_mm, alto)
        pad = layout.mm(PANEL_PADDING_MM)
        tint = 0.0 if es_iso else (
            0.095 if estilo_panel == "comercial" else (
                0.075 if estilo_panel == "editorial" else 0.06
            )
        )
        if tint > 0.0:
            ax.add_patch(
                Rectangle(
                    (0, alto - alto_cab), ancho, alto_cab,
                    fc=to_rgba(estilo.color_corporativo, tint),
                    ec="none", clip_on=False, zorder=1,
                )
            )
        tab_w = min(layout.mm(1.15), ancho * 0.12)
        tab_color = (
            estilo.color_acento
            if estilo_panel in ("editorial", "comercial")
            else estilo.color_corporativo
        )
        if not es_iso:
            ax.add_patch(
                Rectangle(
                    (0, alto - alto_cab), tab_w, alto_cab,
                    fc=tab_color, ec="none", clip_on=False, zorder=2,
                )
            )
        else:
            tab_w = 0.0
        ax.plot(
            [0, ancho], [alto - alto_cab, alto - alto_cab],
            color=(
                estilo.color_texto if es_iso
                else estilo.color_corporativo
            ),
            lw=layout.pt(
                0.45 if es_iso
                else PANEL_RULE_PT * (
                    0.95 if estilo_panel == "editorial" else 0.75
                )
            ),
            solid_capstyle="butt", clip_on=False, zorder=2,
        )
        text_x = pad + tab_w + (0.0 if es_iso else layout.mm(0.8))
        texto = ajustar_texto(
            str(zona["titulo"]).upper(),
            max(1.0, ancho - text_x - pad),
            layout.pt(TYPE_PANEL_PT),
            estilo.fuente_titulos,
            weight="bold",
            min_size=layout.pt(4.2),
        )
        ax.text(
            text_x,
            alto - alto_cab / 2,
            str(texto),
            ha="left",
            va="center",
            fontsize=texto.size,
            fontweight="bold",
            color=estilo.color_texto if es_iso else estilo.color_corporativo,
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
    color: str = "#1f3864",
    acento: str = "#C8553D",  # kept for API compatibility; no pivot dot
):
    """Draw a clean two-tone north arrow; ``factor`` scales the symbol.

    The arrow has just the two symmetric halves (white outline / solid navy)
    with no label or accent pivot, keeping the symbol neutral and legible at
    small sizes.
    """
    del acento
    esc = s * factor
    lw = 0.55 * factor
    ax.add_patch(
        Polygon(
            [(x, y + 7.1 * esc), (x - 3.0 * esc, y + 0.1 * esc),
             (x, y + 2.0 * esc)],
            closed=True, fc="white", ec=color, lw=lw, zorder=4,
        )
    )
    ax.add_patch(
        Polygon(
            [(x, y + 7.1 * esc), (x + 3.0 * esc, y + 0.1 * esc),
             (x, y + 2.0 * esc)],
            closed=True, fc=color, ec=color, lw=lw, zorder=4,
        )
    )


def _geometria_barra_escala(
    escala: int,
    ancho_max_mm: float,
    factor: float,
    lang: str,
) -> tuple[float, float, str]:
    """Return ``(segmento_m, segmento_mm, modo_etiquetas)`` for a scale bar."""
    objetivo = TRAMO_OBJETIVO_SEG_MM * factor / 1000 * escala
    # Candidatos que cubren el objetivo, caben en el ancho maximo y admiten
    # alguna disposicion de etiquetas sin solapes. Si ninguno cubre el
    # objetivo, se elige el mayor tramo redondo que quepa y sea legible.
    candidatos = [c for c in _TRAMOS_REDONDOS if c >= objetivo]
    if not candidatos:
        candidatos = list(_TRAMOS_REDONDOS)
    seg: float | None = None
    seg_mm = 0.0
    modo = "ends"
    for c in candidatos:
        posible = c / escala * 1000
        if 4 * posible > ancho_max_mm + 1e-9:
            continue
        modo_c = _modo_etiquetas_escala(c, posible, factor, lang)
        if modo_c is not None:
            seg, seg_mm, modo = float(c), posible, modo_c
            break
    if seg is None:
        # No candidate at or above the target fits: fall back to the largest
        # round segment whose four divisions fit and whose labels are legible.
        for c in reversed(_TRAMOS_REDONDOS):
            posible = c / escala * 1000
            if 4 * posible > ancho_max_mm + 1e-9:
                continue
            modo_c = _modo_etiquetas_escala(c, posible, factor, lang)
            if modo_c is not None:
                seg, seg_mm, modo = float(c), posible, modo_c
                break
    if seg is None:
        # Last resort for extremely narrow panels: keep the narrowest round
        # bar that fits the width; endpoint labels are clipped by the axes.
        fitting = [
            (c, c / escala * 1000) for c in _TRAMOS_REDONDOS
            if 4 * (c / escala * 1000) <= ancho_max_mm + 1e-9
        ]
        if fitting:
            seg, seg_mm = float(fitting[-1][0]), fitting[-1][1]
        else:
            seg = float(min(_TRAMOS_REDONDOS))
            seg_mm = seg / escala * 1000
        modo = "ends"
    return seg, seg_mm, modo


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
    color: str = "#1a1a1a",
    texto_color: str = "#333333",
    etiqueta_escala: str | None = None,
):
    """Barra de 4 segmentos con tramo redondo, ancho estable y etiquetas
    separadas. Por defecto queda centrada en ``x``; con ``izquierda=True``
    el borde izquierdo de la barra se ancla en ``x``.

    El tramo se elige como el menor multiplo redondo (1, 2, 5 x 10^k metros)
    cuyo segmento mida al menos ``TRAMO_OBJETIVO_SEG_MM`` mm y deje hueco
    entre las etiquetas, de modo que la barra ocupe un ancho parecido sea cual
    sea la escala del plano. ``factor`` escala altura, tipografia y trazos.

    When ``etiqueta_escala`` is provided (for example ``"Escala 1:15.000"``)
    it is drawn right-aligned above the bar, keeping the representative
    fraction visually paired with the graphic scale bar.
    """
    seg, seg_mm, modo = _geometria_barra_escala(
        escala, ancho_max_mm, factor, lang
    )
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
                      fc=color if i % 2 else "white", ec=color, lw=lw)
        )
    # Label placements adapt to the available width: all boundaries, even
    # boundaries, or only the ends. The final label is right-aligned so it
    # never pokes past the bar into the panel border on narrow sidebars.
    indices = {"all": (0, 1, 2, 3), "even": (0, 2), "ends": (0,)}[modo]
    for i in indices:
        ax.text(x0 + i * seg_mm, y - sep, _etiqueta(i * seg),
                ha="center", va="top", fontsize=tam, color=texto_color)
    ax.text(x0 + 4 * seg_mm, y - sep, f"{_etiqueta(4 * seg)} m",
            ha="right", va="top", fontsize=tam, color=texto_color)
    if etiqueta_escala:
        etiqueta = ajustar_texto(
            str(etiqueta_escala),
            4 * seg_mm,
            tam,
            "DejaVu Sans",
            weight="bold",
            min_size=max(3.6 * factor, tam * 0.72),
        )
        ax.text(
            x0 + 4 * seg_mm,
            y + alto + 0.8 * factor,
            str(etiqueta),
            ha="right",
            va="bottom",
            fontsize=etiqueta.size,
            fontweight="bold",
            color=color,
        )
