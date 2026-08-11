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

from .canvas import CartoMap, Dato
from .export import exportar
from .exceptions import (
    CRSError,
    CartoCanvasError,
    GeometryError,
    LayerError,
    LayoutError,
    RasterError,
    SinDatosValidosError,
)
from .i18n import formatear, normalizar_idioma, traducir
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

__version__ = "0.1.0"

__all__ = [
    "CartoMap",
    "Dato",
    "Estilo",
    "Leyenda",
    "Clase",
    "RasterRampa",
    "RasterPaleta",
    "Geometria",
    "TextoLeyenda",
    "CapaBase",
    "exportar",
    "formatear",
    "normalizar_idioma",
    "traducir",
    "CartoCanvasError",
    "CRSError",
    "RasterError",
    "SinDatosValidosError",
    "GeometryError",
    "LayerError",
    "LayoutError",
]
