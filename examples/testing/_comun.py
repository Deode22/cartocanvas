"""Shared helpers for the visual test examples in ``examples/testing/``."""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = os.path.abspath(os.path.join(AQUI, ".."))
DATA = os.path.join(EXAMPLES, "data")
OUTPUT = os.path.join(EXAMPLES, "output")
CACHE = os.path.join(EXAMPLES, ".cache")
RUSLE = os.path.join(DATA, "A_rusle_actual.tif")
POLIGONO = os.path.join(DATA, "zona_estudio.geojson")

try:
    import cartocanvas as cc
except ImportError:  # pragma: no cover
    sys.path.insert(0, os.path.abspath(os.path.join(EXAMPLES, "..", "src")))
    import cartocanvas as cc


def salida(nombre: str) -> str:
    """Path to the PDF: ``examples/output/<nombre>/<nombre>.pdf``."""
    d = os.path.join(OUTPUT, nombre)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{nombre}.pdf")


def plano_base(
    nombre: str,
    *,
    leyenda,
    titulo=None,
    subtitulo=None,
    empresa=None,
    layout="normalized",
    formato="A4",
    **kwargs,
) -> cc.CartoMap:
    """CartoMap with the defaults shared by the visual test examples."""
    return cc.CartoMap(
        salida=salida(nombre),
        titulo=titulo or "Plano de prueba",
        subtitulo=subtitulo or "Suite de tests CartoCanvas",
        empresa=empresa or "CartoCanvas S.L.",
        leyenda=leyenda,
        layout=layout,
        formato=formato,
        cache_dir=CACHE,
        **kwargs,
    )


def poligono_zona():
    """GeoDataFrame with a polygon around the RUSLE raster.

    Combines raster and geometry in the same map without letting distant
    (geographically unrelated) data inflate the extent.
    """
    import geopandas as gpd
    import rasterio
    from shapely.geometry import box

    with rasterio.open(RUSLE) as src:
        b = src.bounds
        epsg = src.crs.to_epsg()
    g = box(b.left - 100, b.bottom - 100, b.right + 100, b.top + 100)
    return gpd.GeoDataFrame(geometry=[g], crs=epsg)
