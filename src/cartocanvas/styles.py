"""Estilos, clases de leyenda y entradas de capas de datos.

Define la identidad visual (``Estilo``) y las entradas configurables de la
leyenda: raster con rampa continua, raster con paleta discreta, geometrias
vectoriales y lineas de texto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from dataclasses import fields as dataclass_fields

from .defaults import (
    ACCENT_COLOR,
    BACKGROUND_COLOR,
    BODY_FONT,
    CORPORATE_COLOR,
    GRID_COLOR,
    LINE_COLOR,
    MARKER_COLOR,
    MUTED_COLOR,
    PANEL_COLOR,
    PAPER_COLOR,
    SOFT_PANEL_COLOR,
    TEXT_COLOR,
    TITLE_FONT,
)

# ---------------------------------------------------------------------------
# Identidad visual
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TitleStyle:
    """Aspecto configurable de los bloques de titulo.

    The default values reproduce the editorial poster title: a translucent
    tinted fill (the corporate colour at 10 % opacity), coloured corporate
    navy title, muted subtitle/metadata and a slim terracotta accent bar.
    ``color_fondo``, ``color_texto``, ``color_subtitulo``, ``color_meta`` and
    ``color_acento`` set to ``None`` inherit the corresponding ``Estilo``
    token, so changing the corporate palette also recolours the titles by
    default.

    ``opacidad_fondo`` controls the translucency of the shaded title card.
    """

    background_color: str | None = None
    background_opacity: float = 0.10
    text_color: str | None = None
    subtitle_color: str | None = None
    meta_color: str | None = None
    accent_color: str | None = None
    show_accent: bool = True

    def __post_init__(self) -> None:
        if not 0.0 <= float(self.background_opacity) <= 1.0:
            raise ValueError("opacidad_fondo debe estar entre 0 y 1")


@dataclass(frozen=True)
class Style:
    """Colores y fuentes del plano."""

    corporate_color: str = CORPORATE_COLOR
    text_color: str = TEXT_COLOR
    muted_color: str = MUTED_COLOR
    line_color: str = LINE_COLOR
    grid_color: str = GRID_COLOR
    background_color: str = BACKGROUND_COLOR
    marker_color: str = MARKER_COLOR
    title_font: str = TITLE_FONT
    body_font: str = BODY_FONT
    # Page and panel backgrounds are separate tokens so a warm paper or a
    # tinted panel can be configured without touching the map background.
    paper_color: str = PAPER_COLOR
    panel_color: str = PANEL_COLOR
    soft_panel_color: str = SOFT_PANEL_COLOR
    accent_color: str = ACCENT_COLOR
    # Unified title-card style (poster look by default for every template).
    title_style: TitleStyle = field(default_factory=TitleStyle)
    # Soft shadow plate behind the main map (disable for flat/monochrome styles).
    plate_shadow: bool = True


# ---------------------------------------------------------------------------
# Bloques activables de la composicion
# ---------------------------------------------------------------------------

_BLOCK_ALIASES: dict[str, str] = {
    "title": "title",
    "subtitle": "subtitle",
    "company": "company",
    "author": "company",
    "legend": "legend",
    "locator": "locator",
    "situation": "locator",
    "situation_map": "locator",
    "scale": "scale",
    "scale_bar": "scale",
    "north": "north",
    "north_arrow": "north",
    "metadata": "metadata",
    "cartouche": "metadata",
    "sources": "sources",
    "source": "sources",
    "source_data": "sources",
    "notes": "notes",
    "logos": "logo",
    # Legacy Spanish aliases.
    "titulo": "title",
    "subtitulo": "subtitle",
    "empresa": "company",
    "leyenda": "legend",
    "situacion": "locator",
    "mapa_situacion": "locator",
    "escala": "scale",
    "norte": "north",
    "datos": "metadata",
    "metadatos": "metadata",
    "cajetin": "metadata",
    "fuentes": "sources",
    "fuente_datos": "sources",
    "notas": "notes",
}


@dataclass(frozen=True)
class Blocks:
    """Activa o desactiva de forma independiente cada bloque del plano.

    Todos los bloques estan activos por defecto. Un bloque cuyo contenido no
    existe (por ejemplo ``notas`` sin texto o ``fuentes`` sin capas base ni
    fuente declarada) se omite automaticamente y el motor de layout
    redistribuye su espacio.
    """

    title: bool = True
    subtitle: bool = True
    company: bool = True
    legend: bool = True
    locator: bool = True
    scale: bool = True
    north: bool = True
    metadata: bool = True
    sources: bool = True
    notes: bool = True
    logo: bool = True

    @classmethod
    def from_value(cls, value: object) -> Blocks:
        """Normaliza ``None``, un ``Bloques`` o un diccionario con alias."""
        if value is None:
            return cls()
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            validos = {f.name for f in dataclass_fields(cls)}
            metadata: dict[str, bool] = {}
            for key, is_active in value.items():
                name = _BLOCK_ALIASES.get(
                    str(key).strip().lower(), str(key).strip().lower()
                )
                if name not in validos:
                    raise ValueError(
                        f"Bloque desconocido: {key!r}. Usa: "
                        + ", ".join(sorted(validos))
                    )
                metadata[name] = bool(is_active)
            return cls(**metadata)
        raise TypeError("bloques debe ser Bloques, un dict o None")

    def is_active(self, name: str) -> bool:
        return bool(getattr(self, name))


# ---------------------------------------------------------------------------
# Entradas de leyenda / capas de datos
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LegendClass:
    """Una clase discreta de un raster con paleta."""

    minimum: float
    maximum: float = math.inf
    range_label: str | None = None
    label: str = ""
    color: str = "#cccccc"

    def range_text(self) -> str:
        if self.range_label:
            return self.range_label
        if self.maximum == math.inf or self.maximum is None:
            return f"> {self.minimum:g}"
        return f"{self.minimum:g} - {self.maximum:g}"


@dataclass(frozen=True)
class RasterRamp:
    """Raster de una banda dibujado con una rampa de color continua.

    En la leyenda se muestra una barra degradada junto a ``etiqueta``.
    """

    path: str
    band: int = 1
    colormap: str = "viridis"
    vmin: float | None = None
    vmax: float | None = None
    opacity: float = 0.8
    label: str | None = None


@dataclass(frozen=True)
class RasterPalette:
    """Raster de una banda dibujado con clases de color discretas."""

    path: str
    band: int = 1
    classes: list[LegendClass] = field(default_factory=list)
    opacity: float = 0.8


@dataclass(frozen=True)
class Geometry:
    """Capa vectorial con estilo de relleno y borde.

    ``fuente`` puede ser un GeoDataFrame, una ruta a GeoJSON/shapefile o una
    geometria shapely / cadena WKT. ``crs`` es opcional y solo se usa si la
    fuente no lo declara (p. ej. una geometria shapely o WKT).
    """

    source: object  # GeoDataFrame | str | shapely geometry
    fill: str = "#3b6ea5"
    stroke: str = "#1f3864"
    stroke_width: float = 0.5
    label: str = ""
    opacity: float = 1.0
    crs: str | None = None


@dataclass(frozen=True)
class LegendText:
    """Linea de texto simple en la leyenda (opcional swatch)."""

    label: str
    color: str | None = None


@dataclass(frozen=True)
class Legend:
    """Bloque de leyenda: titulo + entradas en orden."""

    title: str = "LEGEND"
    entries: list[object] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Utilidades de color
# ---------------------------------------------------------------------------


def legend_range(entry: object) -> str | None:
    """Etiqueta de rango de una entrada de rampa continua, si procede."""
    if isinstance(entry, RasterRamp) and entry.vmin is not None:
        return f"{entry.vmin:g} - {entry.vmax:g}"
    return None


def visible_description(range_label: str | None, label: str | None) -> str | None:
    """Return the optional right-hand legend description.

    The description is suppressed when it is empty or when it simply repeats
    the range already shown on the left. This prevents legends such as
    ``0 - 10   0 - 10`` when a user sets ``Clase.etiqueta`` to the range text.
    """
    if not label:
        return None
    text = label.strip()
    if not text:
        return None
    if range_label is not None and text == range_label.strip():
        return None
    return text


def legend_rows(legend: Legend) -> list[dict]:
    """Descompone la leyenda en filas (una por elemento visual).

    Cada fila es un dict con ``tipo`` en {``clase``, ``gradiente``, ``color``,
    ``texto``} y sus campos de estilo.
    """
    rows: list[dict] = []
    for entry in legend.entries:
        if isinstance(entry, RasterPalette):
            for clase in entry.classes:
                rows.append(
                    {
                        "tipo": "clase",
                        "color": clase.color,
                        "rango": clase.range_text(),
                        "etiqueta": clase.label,
                    }
                )
        elif isinstance(entry, RasterRamp):
            rows.append(
                {
                    "tipo": "gradiente",
                    "colormap": entry.colormap,
                    "rango": legend_range(entry),
                    "etiqueta": entry.label or "",
                }
            )
        elif isinstance(entry, Geometry):
            rows.append(
                {
                    "tipo": "color",
                    "relleno": entry.fill,
                    "borde": entry.stroke,
                    "etiqueta": entry.label,
                }
            )
        elif isinstance(entry, LegendText):
            rows.append(
                {"tipo": "texto", "etiqueta": entry.label,
                 "color": entry.color}
            )
    return rows
