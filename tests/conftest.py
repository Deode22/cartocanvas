"""Fixtures comunes de los tests de cartocanvas.

Matplotlib se fuerza a backend no interactivo (Agg) antes de importar el
paquete, para que los tests que crean figuras funcionen en cabeza.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest
from PIL import Image


def _img_png_bytes(size: int = 2) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (size, size), (120, 120, 120, 255)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def png_bytes() -> bytes:
    return _img_png_bytes()


@pytest.fixture
def array_rgba():
    """Un array RGBA/float32 de 2x2 (raster de ejemplo en EPSG:25830)."""
    rgb = np.array(
        [
            [[10.0, 20.0, 30.0], [10.0, 20.0, 30.0]],
            [[40.0, 50.0, 60.0], [40.0, 50.0, 60.0]],
        ],
        dtype="float32",
    )  # (2, 2, 3) RGB
    a = np.full((2, 2, 1), 255.0, dtype="float32")
    return np.concatenate([rgb, a], axis=-1)  # (2, 2, 4) RGBA


@pytest.fixture
def make_tiff(tmp_path):
    """Factory: crea un GeoTIFF de una banda con la resolucion pedida."""

    def _write_tiff(metadata, bounds, crs="EPSG:25830", nodata=None):
        import rasterio
        from rasterio.transform import from_bounds

        h, w = metadata.shape
        path = tmp_path / "test_raster.tif"
        transform = from_bounds(bounds[0], bounds[1], bounds[2], bounds[3],
                                w, h)
        with rasterio.open(
            path, "w", driver="GTiff", width=w, height=h, count=1,
            dtype=metadata.dtype, crs=crs, transform=transform, nodata=nodata,
        ) as dst:
            dst.write(metadata, 1)
        return path

    return _write_tiff


@pytest.fixture
def fake_gdf():
    import geopandas as gpd
    from shapely.geometry import Polygon

    return gpd.GeoDataFrame(
        {"nombre": ["a"]},
        geometry=[Polygon([(0, 0), (0, 1000), (1000, 1000), (1000, 0)])],
        crs="EPSG:25830",
    )


@pytest.fixture
def gdf_vacia():
    import geopandas as gpd

    return gpd.GeoDataFrame(geometry=[], crs="EPSG:25830")