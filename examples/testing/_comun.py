"""Helpers compartidos por los tests de ``examples/testing/``."""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.abspath(os.path.join(AQUI, ".."))
OUTPUT = os.path.join(DATOS, "output")
CACHE = os.path.join(DATOS, ".cache")
RUSLE = os.path.join(DATOS, "A_rusle_actual.tif")
POLIGONO = os.path.join(DATOS, "test.geojson")

try:
    import cartocanvas as cc
except ImportError:  # pragma: no cover
    sys.path.insert(0, os.path.abspath(os.path.join(DATOS, "..", "src")))
    import cartocanvas as cc


def salida(nombre: str) -> str:
    """Ruta del PDF: ``examples/output/<nombre>/<nombre>.pdf`` (crea la carpeta)."""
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
    layout="a4_landscape",
    **kwargs,
) -> cc.CartoMap:
    """CartoMap con valores por defecto compartidos por los tests."""
    return cc.CartoMap(
        salida=salida(nombre),
        titulo=titulo or "Plano de prueba",
        subtitulo=subtitulo or "Suite de tests CartoCanvas",
        empresa=empresa or "CartoCanvas S.L.",
        leyenda=leyenda,
        layout=layout,
        cache_dir=CACHE,
        **kwargs,
    )


def poligono_zona():
    """GeoDataFrame con un poligono que envuelve el raster RUSLE.

    Permite combinar en un mismo plano raster + geometria sin que los
    datos (geograficamente distantes) inflen el extent.
    """
    import geopandas as gpd
    import rasterio
    from shapely.geometry import box

    with rasterio.open(RUSLE) as src:
        b = src.bounds
        epsg = src.crs.to_epsg()
    g = box(b.left - 100, b.bottom - 100, b.right + 100, b.top + 100)
    return gpd.GeoDataFrame(geometry=[g], crs=epsg)
