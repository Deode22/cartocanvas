"""CartoCanvas: generacion de planos cartograficos profesionales.

Uso:

    import cartocanvas

    plano = cartocanvas.CartoMap(
        titulo="...", subtitulo="...", empresa="...",
        leyenda=cartocanvas.Leyenda(titulo="...", entradas=[...]),
        datos=[cartocanvas.Dato("Superficie", "")],
    )
    plano.generar()
"""

from ._version import __version__
from .canvas import CartoMap, Dato
from .exceptions import (
    CartoCanvasError,
    CRSError,
    GeometryError,
    LayerError,
    LayoutError,
    RasterError,
    SinDatosValidosError,
)
from .export import exportar
from .i18n import formatear, formatear_entero, normalizar_idioma, traducir
from .layers import CapaBase
from .styles import (
    Clase,
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
    TextoLeyenda,
)

__all__ = [
    "CRSError",
    "CapaBase",
    "CartoCanvasError",
    "CartoMap",
    "Clase",
    "Dato",
    "Estilo",
    "Geometria",
    "GeometryError",
    "LayerError",
    "LayoutError",
    "Leyenda",
    "RasterError",
    "RasterPaleta",
    "RasterRampa",
    "SinDatosValidosError",
    "TextoLeyenda",
    "__version__",
    "exportar",
    "formatear",
    "formatear_entero",
    "normalizar_idioma",
    "traducir",
]
