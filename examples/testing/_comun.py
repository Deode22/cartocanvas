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


def output(name: str) -> str:
    """Path to the PDF: ``examples/output/<nombre>/<nombre>.pdf``."""
    d = os.path.join(OUTPUT, name)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{name}.pdf")


def plano_base(
    name: str,
    *,
    legend,
    title=None,
    subtitle=None,
    company=None,
    layout="normalized",
    format="A4",
    **kwargs,
) -> cc.CartoMap:
    """CartoMap with the defaults shared by the visual test examples."""
    return cc.CartoMap(
        output=output(name),
        title=title or "Plano de prueba",
        subtitle=subtitle or "Suite de tests CartoCanvas",
        company=company or "CartoCanvas S.L.",
        legend=legend,
        layout=layout,
        format=format,
        cache_dir=CACHE,
        **kwargs,
    )


def zone_polygon():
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
