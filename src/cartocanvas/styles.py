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
    COLOR_ACENTO,
    COLOR_CORPORATIVO,
    COLOR_FONDO,
    COLOR_GRIS,
    COLOR_LINEA,
    COLOR_MARCADOR,
    COLOR_MUTED,
    COLOR_PANEL,
    COLOR_PANEL_SUAVE,
    COLOR_PAPEL,
    COLOR_TEXTO,
    FUENTE_CUERPO,
    FUENTE_TITULOS,
)

# ---------------------------------------------------------------------------
# Identidad visual
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EstiloTitulo:
    """Aspecto configurable de los bloques de titulo.

    The default values reproduce the editorial poster title: a translucent
    tinted fill (the corporate colour at 10 % opacity), coloured corporate
    navy title, muted subtitle/metadata and a slim terracotta accent bar.
    ``color_fondo``, ``color_texto``, ``color_subtitulo``, ``color_meta``,
    ``color_acento`` and ``sombra_color`` set to ``None`` inherit the
    corresponding ``Estilo`` token, so changing the corporate palette also
    recolours the titles by default.

    ``opacidad_fondo`` controls the translucency of the shaded title card and
    ``sombra_opacidad`` adds an optional offset drop shadow behind it.
    """

    color_fondo: str | None = None
    opacidad_fondo: float = 0.10
    color_texto: str | None = None
    color_subtitulo: str | None = None
    color_meta: str | None = None
    color_acento: str | None = None
    mostrar_acento: bool = True
    sombra_opacidad: float = 0.0
    sombra_color: str | None = None
    sombra_offset_mm: float = 1.2

    def __post_init__(self) -> None:
        if not 0.0 <= float(self.opacidad_fondo) <= 1.0:
            raise ValueError("opacidad_fondo debe estar entre 0 y 1")
        if not 0.0 <= float(self.sombra_opacidad) <= 1.0:
            raise ValueError("sombra_opacidad debe estar entre 0 y 1")
        if float(self.sombra_offset_mm) < 0:
            raise ValueError("sombra_offset_mm no puede ser negativo")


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
    color_panel_suave: str = COLOR_PANEL_SUAVE
    color_acento: str = COLOR_ACENTO
    # Unified title-card style (poster look by default for every template).
    estilo_titulo: EstiloTitulo = field(default_factory=EstiloTitulo)


# ---------------------------------------------------------------------------
# Bloques activables de la composicion
# ---------------------------------------------------------------------------

_BLOQUES_ALIAS: dict[str, str] = {
    "title": "titulo",
    "subtitle": "subtitulo",
    "company": "empresa",
    "author": "empresa",
    "legend": "leyenda",
    "locator": "situacion",
    "mapa_situacion": "situacion",
    "situation": "situacion",
    "situation_map": "situacion",
    "scale": "escala",
    "scale_bar": "escala",
    "north": "norte",
    "north_arrow": "norte",
    "metadata": "datos",
    "cartouche": "datos",
    "metadatos": "datos",
    "cajetin": "datos",
    "sources": "fuentes",
    "source": "fuentes",
    "source_data": "fuentes",
    "fuente_datos": "fuentes",
    "notes": "notas",
    "logos": "logo",
}


@dataclass(frozen=True)
class Bloques:
    """Activa o desactiva de forma independiente cada bloque del plano.

    Todos los bloques estan activos por defecto. Un bloque cuyo contenido no
    existe (por ejemplo ``notas`` sin texto o ``fuentes`` sin capas base ni
    fuente declarada) se omite automaticamente y el motor de layout
    redistribuye su espacio.
    """

    titulo: bool = True
    subtitulo: bool = True
    empresa: bool = True
    leyenda: bool = True
    situacion: bool = True
    escala: bool = True
    norte: bool = True
    datos: bool = True
    fuentes: bool = True
    notas: bool = True
    logo: bool = True

    @classmethod
    def desde(cls, valor: object) -> Bloques:
        """Normaliza ``None``, un ``Bloques`` o un diccionario con alias."""
        if valor is None:
            return cls()
        if isinstance(valor, cls):
            return valor
        if isinstance(valor, dict):
            validos = {f.name for f in dataclass_fields(cls)}
            datos: dict[str, bool] = {}
            for clave, activo in valor.items():
                nombre = _BLOQUES_ALIAS.get(
                    str(clave).strip().lower(), str(clave).strip().lower()
                )
                if nombre not in validos:
                    raise ValueError(
                        f"Bloque desconocido: {clave!r}. Usa: "
                        + ", ".join(sorted(validos))
                    )
                datos[nombre] = bool(activo)
            return cls(**datos)
        raise TypeError("bloques debe ser Bloques, un dict o None")

    def activo(self, nombre: str) -> bool:
        return bool(getattr(self, nombre))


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
