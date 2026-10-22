"""Estilos, clases de leyenda y entradas de capas de datos.

Define la identidad visual (``Estilo``) y las entradas configurables de la
leyenda: raster con rampa continua, raster con paleta discreta, geometrias
vectoriales y lineas de texto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .defaults import (
    COLOR_CORPORATIVO,
    COLOR_FONDO,
    COLOR_GRIS,
    COLOR_LINEA,
    COLOR_MARCADOR,
    COLOR_MUTED,
    COLOR_PANEL,
    COLOR_PAPEL,
    COLOR_TEXTO,
    FUENTE_CUERPO,
    FUENTE_TITULOS,
)

# ---------------------------------------------------------------------------
# Identidad visual
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Estilo:
    """Colores y fuentes del plano."""

    color_corporativo: str = COLOR_CORPORATIVO
    color_texto: str = COLOR_TEXTO
    color_muted: str = COLOR_MUTED
    color_linea: str = COLOR_LINEA
    color_grilla: str = COLOR_GRIS
    color_fondo: str = COLOR_FONDO
    color_marcador: str = COLOR_MARCADOR
    fuente_titulos: str = FUENTE_TITULOS
    fuente_cuerpo: str = FUENTE_CUERPO
    # Page and panel backgrounds are separate tokens so a warm paper or a
    # tinted panel can be configured without touching the map background.
    color_papel: str = COLOR_PAPEL
    color_panel: str = COLOR_PANEL


# ---------------------------------------------------------------------------
# Entradas de leyenda / capas de datos
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Clase:
    """Una clase discreta de un raster con paleta."""

    minimo: float
    maximo: float = math.inf
    rango: str | None = None
    etiqueta: str = ""
    color: str = "#cccccc"

    def rango_texto(self) -> str:
        if self.rango:
            return self.rango
        if self.maximo == math.inf or self.maximo is None:
            return f"> {self.minimo:g}"
        return f"{self.minimo:g} - {self.maximo:g}"


@dataclass(frozen=True)
class RasterRampa:
    """Raster de una banda dibujado con una rampa de color continua.

    En la leyenda se muestra una barra degradada junto a ``etiqueta``.
    """

    archivo: str
    banda: int = 1
    colormap: str = "viridis"
    vmin: float | None = None
    vmax: float | None = None
    opacidad: float = 0.8
    etiqueta: str | None = None


@dataclass(frozen=True)
class RasterPaleta:
    """Raster de una banda dibujado con clases de color discretas."""

    archivo: str
    banda: int = 1
    clases: list[Clase] = field(default_factory=list)
    opacidad: float = 0.8


@dataclass(frozen=True)
class Geometria:
    """Capa vectorial con estilo de relleno y borde.

    ``fuente`` puede ser un GeoDataFrame, una ruta a GeoJSON/shapefile o una
    geometria shapely / cadena WKT. ``crs`` es opcional y solo se usa si la
    fuente no lo declara (p. ej. una geometria shapely o WKT).
    """

    fuente: object  # GeoDataFrame | str | shapely geometry
    relleno: str = "#3b6ea5"
    borde: str = "#1f3864"
    borde_grosor: float = 0.5
    etiqueta: str = ""
    opacidad: float = 1.0
    crs: str | None = None


@dataclass(frozen=True)
class TextoLeyenda:
    """Linea de texto simple en la leyenda (opcional swatch)."""

    etiqueta: str
    color: str | None = None


@dataclass(frozen=True)
class Leyenda:
    """Bloque de leyenda: titulo + entradas en orden."""

    titulo: str = "LEYENDA"
    entradas: list[object] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Utilidades de color
# ---------------------------------------------------------------------------


def rango_leyenda(entrada: object) -> str | None:
    """Etiqueta de rango de una entrada de rampa continua, si procede."""
    if isinstance(entrada, RasterRampa) and entrada.vmin is not None:
        return f"{entrada.vmin:g} - {entrada.vmax:g}"
    return None


def descripcion_visible(rango: str | None, etiqueta: str | None) -> str | None:
    """Return the optional right-hand legend description.

    The description is suppressed when it is empty or when it simply repeats
    the range already shown on the left. This prevents legends such as
    ``0 - 10   0 - 10`` when a user sets ``Clase.etiqueta`` to the range text.
    """
    if not etiqueta:
        return None
    texto = etiqueta.strip()
    if not texto:
        return None
    if rango is not None and texto == rango.strip():
        return None
    return texto


def filas_leyenda(leyenda: Leyenda) -> list[dict]:
    """Descompone la leyenda en filas (una por elemento visual).

    Cada fila es un dict con ``tipo`` en {``clase``, ``gradiente``, ``color``,
    ``texto``} y sus campos de estilo.
    """
    filas: list[dict] = []
    for entrada in leyenda.entradas:
        if isinstance(entrada, RasterPaleta):
            for clase in entrada.clases:
                filas.append(
                    {
                        "tipo": "clase",
                        "color": clase.color,
                        "rango": clase.rango_texto(),
                        "etiqueta": clase.etiqueta,
                    }
                )
        elif isinstance(entrada, RasterRampa):
            filas.append(
                {
                    "tipo": "gradiente",
                    "colormap": entrada.colormap,
                    "rango": rango_leyenda(entrada),
                    "etiqueta": entrada.etiqueta or "",
                }
            )
        elif isinstance(entrada, Geometria):
            filas.append(
                {
                    "tipo": "color",
                    "relleno": entrada.relleno,
                    "borde": entrada.borde,
                    "etiqueta": entrada.etiqueta,
                }
            )
        elif isinstance(entrada, TextoLeyenda):
            filas.append(
                {"tipo": "texto", "etiqueta": entrada.etiqueta,
                 "color": entrada.color}
            )
    return filas
