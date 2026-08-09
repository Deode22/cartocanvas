"""Excepciones propias del modulo cartocanvas."""

from __future__ import annotations


class CartoCanvasError(Exception):
    """Error base de CartoCanvas."""


class CRSError(CartoCanvasError):
    """CRS invalido o no resoluble."""


class RasterError(CartoCanvasError):
    """Problemas con un raster de entrada."""


class SinDatosValidosError(RasterError):
    """Un raster no contiene datos validos despues de reproyectar."""


class GeometryError(CartoCanvasError):
    """Problemas con una geometria o capa vectorial."""


class LayerError(CartoCanvasError):
    """Capa base (XYZ/WMS) no disponible o mal configurada."""


class LayoutError(CartoCanvasError):
    """Layout JSON invalido o zona inexistente."""
