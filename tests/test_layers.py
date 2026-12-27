"""Tests de regresion de capas: geometrias, rasters, WMS y URL de teselas.

Todo es hermetico (sin red): las peticiones WMS se simulan con una sesion
falsa y los rasters se crean en ``tmp_path`` con rasterio.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pytest

from cartocanvas.exceptions import (
    GeometryError,
    RasterError,
)
from cartocanvas.layers import (
    BaseLayer,
    _url_tile,
    fetch_wms,
    load_geometry,
    load_raster,
    reproject_rgba,
)
from cartocanvas.styles import Geometry, RasterRamp

# ---------------------------------------------------------------------------
# Geometrias
# ---------------------------------------------------------------------------


class TestGeometrias:
    def test_gdf_vacia_levanta_geometry_error(self, gdf_vacia):
        with pytest.raises(GeometryError, match=r"vac[ií]a|empty"):
            load_geometry(Geometry(gdf_vacia), "EPSG:25830")

    def test_gdf_vacia_sin_crs_pero_crs_en_entrada(self, gdf_vacia):
        gdf_sin_crs = gpd.GeoDataFrame(
            geometry=gpd.GeoSeries([], crs=None)
        )
        with pytest.raises(GeometryError, match=r"vac[ií]a|empty"):
            load_geometry(Geometry(gdf_sin_crs, crs="EPSG:25830"),
                             "EPSG:25830")

    def test_geometria_valida_reproyectada(self, fake_gdf):
        res = load_geometry(Geometry(fake_gdf), "EPSG:4326")
        assert len(res.gdf) == 1
        x0, y0, x1, y1 = res.bounds
        assert x0 < x1 and y0 < y1

    def test_ruta_inexistente_levanta_geometry_error(self, tmp_path):
        path = str(tmp_path / "no_existe.geojson")
        with pytest.raises(GeometryError, match="No existe"):
            load_geometry(Geometry(path), "EPSG:25830")


# ---------------------------------------------------------------------------
# Rasters
# ---------------------------------------------------------------------------


class TestRasters:
    def test_archivo_inexistente_levanta_raster_error(self):
        with pytest.raises(RasterError, match="no encontrad"):
            load_raster(RasterRamp("no_existe_raster.tif"), "EPSG:25830")

    def test_raster_sin_datos_validos(self, make_tiff):
        metadata = np.full((4, 4), np.nan, dtype="float32")
        path = make_tiff(metadata, (0, 0, 100, 100))
        with pytest.raises(RasterError):
            load_raster(RasterRamp(str(path)), "EPSG:25830")

    def test_area_km2_según_resolucion_real(self, make_tiff):
        # Pixel de 30 m (10x10) -> 900 m2 por pixel, 100 pixeles = 0.09 km2.
        metadata = np.arange(100, dtype="float32").reshape(10, 10) + 1
        path = make_tiff(metadata, (0, 0, 300, 300))
        rd = load_raster(RasterRamp(str(path)), "EPSG:25830")
        assert rd.area_km2 == pytest.approx(0.09, rel=1e-6)

    def test_area_km2_pixel_10m(self, make_tiff):
        # Pixel de 10 m -> el valor que antes estaba hardcodeado.
        metadata = np.ones((10, 10), dtype="float32")
        path = make_tiff(metadata, (0, 0, 100, 100))
        rd = load_raster(RasterRamp(str(path)), "EPSG:25830")
        assert rd.area_km2 == pytest.approx(0.01, rel=1e-6)

    def test_bounds_de_lectura(self, make_tiff):
        metadata = np.ones((4, 4), dtype="float32")
        path = make_tiff(metadata, (1000, 2000, 1100, 2100))
        rd = load_raster(RasterRamp(str(path)), "EPSG:25830")
        assert rd.bounds == pytest.approx((1000, 2000, 1100, 2100))


# ---------------------------------------------------------------------------
# Reproyeccion RGBA
# ---------------------------------------------------------------------------


class TestDefaultLayers:
    def test_por_defecto_es_esri_world_imagery_xyz(self):
        layers = BaseLayer.default_main_layers()
        assert len(layers) == 1
        layer = layers[0]
        assert layer.type == "xyz"
        assert "World_Imagery/MapServer/tile/{z}/{y}/{x}" in layer.url
        assert "arcgisonline.com" in layer.url
        assert layer.name == "Esri World Imagery"
        assert "Esri" in layer.attribution
        assert "PNOA" not in layer.url
        assert "ign.es" not in layer.url

    def test_localizador_por_defecto_sigue_siendo_esri_community(self):
        layers = BaseLayer.default_locator_layers()
        assert len(layers) == 1
        assert layers[0].type == "xyzvectortiles"
        assert layers[0].name == "Esri Community Map"


class TestReproyectarRgba:
    def test_identidad(self, array_rgba):
        bbox = (0.0, 0.0, 10.0, 10.0)
        out = reproject_rgba(array_rgba, "EPSG:25830", bbox,
                               "EPSG:25830", bbox)
        assert out.shape == array_rgba.shape
        assert np.isfinite(out).all()

    def test_distinta_resolucion_mantiene_fondo_transparente(self, array_rgba):
        # Los pixeles fuera de la fuente deben quedar a 0 (transparente),
        # no con ruido de memoria sin inicializar.
        src = (0.0, 0.0, 10.0, 10.0)
        dst = (0.0, 0.0, 20.0, 20.0)
        out = reproject_rgba(array_rgba, "EPSG:25830", src, "EPSG:25830",
                              dst)
        assert out.shape == (2, 2, 4)
        esquina = tuple(int(v) for v in out[0, 0])
        assert esquina == (0, 0, 0, 0), f"esquina no transparente: {esquina}"


# ---------------------------------------------------------------------------
# WMS
# ---------------------------------------------------------------------------


class _SesionFalsa:
    def __init__(self, response: bytes):
        self.response = response
        self.peticiones: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        self.peticiones.append((url, params or {}))
        import requests

        resp = requests.Response()
        resp.status_code = 200
        resp._content = self.response
        resp.url = url
        return resp


class TestWms:
    def _fetch(self, layer, crs, bbox, png_bytes):
        ses = _SesionFalsa(png_bytes)
        img = fetch_wms(layer, bbox, crs, 2, 2, session=ses)
        assert img.shape == (2, 2, 4)
        return ses

    def test_epsg4326_invierte_ejes(self, png_bytes):
        layer = BaseLayer("wms", "http://servidor.test/wms", layer="capa_x")
        ses = self._fetch(layer, "EPSG:4326", (1.0, 40.0, 2.0, 41.0),
                          png_bytes)
        _, params = ses.peticiones[0]
        assert params["bbox"] == "40.0,1.0,41.0,2.0"
        assert params["version"] == "1.3.0"

    def test_epsg4258_invierte_ejes(self, png_bytes):
        layer = BaseLayer("wms", "http://servidor.test/wms", layer="capa_x")
        ses = self._fetch(layer, "EPSG:4258", (1.0, 40.0, 2.0, 41.0),
                          png_bytes)
        _, params = ses.peticiones[0]
        assert params["bbox"] == "40.0,1.0,41.0,2.0"

    def test_utm_no_invierte_ejes(self, png_bytes):
        layer = BaseLayer("wms", "http://servidor.test/wms", layer="capa_x")
        ses = self._fetch(layer, "EPSG:25830", (500000, 4400000, 510000,
                                              4410000), png_bytes)
        _, params = ses.peticiones[0]
        assert params["bbox"] == "500000,4400000,510000,4410000"

    def test_url_parameterizada_con_urlencode(self, png_bytes):
        # La URL de la base se conserva y los parametros (incluido un layer con
        # espacios) se pasan por separado para que requests los codifique.
        layer = BaseLayer("wms", "http://servidor.test/wms?base=1",
                        layer="capa & especial")
        ses = self._fetch(layer, "EPSG:25830", (0, 0, 1, 1), png_bytes)
        url, params = ses.peticiones[0]
        assert url == "http://servidor.test/wms?base=1"
        assert params["layers"] == "capa & especial"
        assert params["width"] == 2

    def test_respuesta_no_imagen_levanta_layer_error(self, png_bytes):
        from cartocanvas.exceptions import LayerError

        layer = BaseLayer("wms", "http://servidor.test/wms", layer="capa_x")
        ses = _SesionFalsa(b"no una imagen")
        with pytest.raises(LayerError):
            fetch_wms(layer, (0, 0, 1, 1), "EPSG:4326", 2, 2, session=ses)

    def test_error_red_levanta_layer_error(self, png_bytes):
        from cartocanvas.exceptions import LayerError

        class _SesionError(_SesionFalsa):
            def get(self, url, params=None, timeout=None):
                import requests

                raise requests.ConnectionError("sin red")

        layer = BaseLayer("wms", "http://servidor.test/wms", layer="capa_x")
        with pytest.raises(LayerError, match="WMS"):
            fetch_wms(layer, (0, 0, 1, 1), "EPSG:4326", 2, 2,
                      session=_SesionError(b"x"))


# ---------------------------------------------------------------------------
# URL de teselas y subdominios
# ---------------------------------------------------------------------------


class TestUrlTile:
    def test_placeholder_xyz(self):
        layer = BaseLayer("xyzvectortiles",
                        "http://x.test/{z}/{y}/{x}.pbf")
        assert _url_tile(layer, 3, 4, 5) == "http://x.test/5/4/3.pbf"

    def test_subdominio_s(self):
        layer = BaseLayer("xyzvectortiles",
                        "http://{s}.tile.test/{z}/{x}/{y}.pbf")
        url = _url_tile(layer, 1, 2, 3)
        assert url.startswith("http://")
        assert url.split("//")[1].split(".")[0] in ("a", "b", "c")
        assert "/3/1/2.pbf" in url

    def test_sin_placeholders(self):
        layer = BaseLayer("xyz", "http://fijo.test/img.png")
        assert _url_tile(layer, 1, 2, 3) == "http://fijo.test/img.png"