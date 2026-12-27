"""Tests de CartoMap: autocompletado de superficie y pipeline."""

from __future__ import annotations

import pytest

from cartocanvas.canvas import CartoMap, Dato, _wms_tam
from cartocanvas.exceptions import CartoCanvasError
from cartocanvas.styles import Leyenda


class TestAutofillSuperficie:
    def test_mutacion_a_inmutable_devuelve_nueva_instancia(self):
        # Dato es frozen; _autofill debe sustituir el dato, no mutarlo.
        m = CartoMap(datos=[Dato("Superficie", "")])
        m._autofill_superficie(2.5)
        assert m.datos[0].valor == "2.50 km²"

    def test_sin_area_no_toca(self):
        m = CartoMap(datos=[Dato("Superficie", "")])
        m._autofill_superficie(None)
        assert m.datos[0].valor == ""

    def test_con_valor_no_sobrescribe(self):
        m = CartoMap(datos=[Dato("Superficie", "manual")])
        m._autofill_superficie(2.5)
        assert m.datos[0].valor == "manual"


class TestPipelineValidacion:
    def test_sin_capas_de_datos(self):
        m = CartoMap(leyenda=Leyenda(entradas=[]))
        with pytest.raises(CartoCanvasError, match="leyenda"):
            m.generar()

    def test_mapa_con_etiqueta_vacia(self):
        from cartocanvas.styles import TextoLeyenda

        m = CartoMap(leyenda=Leyenda(entradas=[TextoLeyenda("x")]))
        with pytest.raises(CartoCanvasError, match="leyenda"):
            m.generar()

    def test_crs_invalido_propaga_error_limpiado(self, hacer_tiff, tmp_path):
        import numpy as np

        from cartocanvas.styles import Clase, RasterPaleta

        datos = np.ones((4, 4), dtype="float32")
        ruta = hacer_tiff(datos, (0, 0, 400, 400))
        leyenda = Leyenda(entradas=[
            RasterPaleta(str(ruta), clases=[Clase(0, 2)])
        ])
        m = CartoMap(leyenda=leyenda, crs="EPSG:99999",
                     salida=str(tmp_path / "plano.pdf"))
        with pytest.raises(CartoCanvasError):
            m.generar()


class TestResolucionCrs:
    def test_geometria_shapely_usa_crs_explicito(self):
        from shapely.geometry import Polygon

        from cartocanvas.styles import Geometria

        poligono = Polygon([
            (431000, 4093000), (432000, 4093000),
            (432000, 4094000), (431000, 4094000),
        ])
        ref = CartoMap._scan(
            Geometria(poligono, crs="EPSG:25830")
        )
        assert ref is not None
        assert ref[0].to_epsg() == 25830
        assert ref[1][0] == pytest.approx(431000)
        assert ref[1][2] == pytest.approx(432000)

    def test_geometria_vacia_lanza_geometry_error(self):
        from shapely.geometry import Polygon

        from cartocanvas.exceptions import GeometryError
        from cartocanvas.styles import Geometria

        with pytest.raises(GeometryError, match="vacia"):
            CartoMap._scan(
                Geometria(Polygon(), crs="EPSG:25830")
            )

    def test_raster_inexistente_lanza_raster_error(self, tmp_path):
        from cartocanvas.exceptions import RasterError
        from cartocanvas.styles import RasterRampa

        with pytest.raises(RasterError, match="no encontrado"):
            CartoMap._scan(
                RasterRampa(str(tmp_path / "no_existe.tif"))
            )


class TestWmsTam:
    def test_tam_positivo(self):
        assert _wms_tam((0, 0, 1000, 1000)) == (1200, 1200)

    def test_tam_recorta_2500(self):
        # ~5000 m * 1.2 = 6000 -> recortado a 2500.
        out = _wms_tam((0, 0, 5000, 5000))
        assert max(out) == 2500

    def test_tam_invalido(self):
        assert _wms_tam((0, 0, 0, 0)) is None


class TestSituationMapCrs:
    def test_ext_situacion_centrado_en_ext_principal(self):
        from cartocanvas.layout import Layout

        lay = Layout.cargar("normalized", "A4", orientacion="horizontal")
        zona = lay.resolver_cajetin({})["situacion"]
        mapa = CartoMap(escala_situacion=8_000_000)
        ext = (237079.0, 4465375.0, 239912.0, 4467983.0)
        e2 = mapa._ext_situacion(zona, ext, lay)
        assert (e2[0] + e2[2]) / 2 == pytest.approx((ext[0] + ext[2]) / 2)
        assert (e2[1] + e2[3]) / 2 == pytest.approx((ext[1] + ext[3]) / 2)
        assert e2[2] > e2[0] and e2[3] > e2[1]

    def test_situacion_pasa_el_crs_principal_a_las_capas_base(
        self, monkeypatch
    ):
        import matplotlib.pyplot as plt
        from pyproj import CRS

        from cartocanvas.layers import CapaBase
        from cartocanvas.layout import Layout

        lay = Layout.cargar("poster", "A4", orientacion="horizontal")
        zona = lay.resolver_cajetin({})["situacion"]
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            capturado: dict = {}

            def fake_mvt(self, ax, capa, crs_obj, ext, *, zorder, w_mm, h_mm):
                capturado["crs"] = crs_obj
                capturado["ext"] = ext
                ax.set_xlim(ext[0], ext[2])
                ax.set_ylim(ext[1], ext[3])

            monkeypatch.setattr(CartoMap, "_basemap_mvt", fake_mvt)
            mapa = CartoMap(escala_situacion=8_000_000)
            crs = CRS.from_epsg(25831)
            ext = (237079.0, 4465375.0, 239912.0, 4467983.0)
            mapa._dibujar_situacion(
                fig,
                lay,
                zona,
                crs,
                ext,
                [CapaBase("xyzvectortiles", "http://example.test/{z}/{y}/{x}")],
                mapa.estilo,
            )
            assert capturado["crs"] == crs
            e2 = capturado["ext"]
            assert (e2[0] + e2[2]) / 2 == pytest.approx((ext[0] + ext[2]) / 2)
            assert (e2[1] + e2[3]) / 2 == pytest.approx((ext[1] + ext[3]) / 2)
        finally:
            plt.close(fig)

    def test_basemap_mvt_reproyecta_al_crs_principal(self, monkeypatch):
        import matplotlib.pyplot as plt
        import numpy as np
        from pyproj import CRS
        from rasterio.warp import transform_bounds

        from cartocanvas.layers import CapaBase

        crs = CRS.from_epsg(25831)
        ext = (237079.0, 4465375.0, 239912.0, 4467983.0)
        src_ext = transform_bounds(crs, "EPSG:3857", *ext)
        src_ext = (
            src_ext[0] - 1000.0, src_ext[1] - 1000.0,
            src_ext[2] + 1000.0, src_ext[3] + 1000.0,
        )
        rgba = np.zeros((32, 32, 4), dtype="uint8")
        rgba[..., 0] = 220
        rgba[..., 3] = 255

        monkeypatch.setattr(
            "cartocanvas.canvas.fetch_xyzvectortiles",
            lambda *a, **k: (rgba, src_ext),
        )
        mapa = CartoMap(dpi=60)
        capa = CapaBase(
            "xyzvectortiles",
            "http://example.test/{z}/{y}/{x}.pbf",
            max_zoom=10,
        )
        fig, ax = plt.subplots()
        try:
            mapa._basemap_mvt(
                ax, capa, crs, ext, zorder=1, w_mm=40.0, h_mm=30.0
            )
            assert ax.images
            x0, x1, y0, y1 = ax.images[0].get_extent()
            # Destination bounds must be in the main projected CRS (metres),
            # not left in Web Mercator coordinates.
            assert x0 < ext[0] and x1 > ext[2]
            assert y0 < ext[1] and y1 > ext[3]
            assert x0 > 100_000.0
            assert x0 != pytest.approx(src_ext[0])
        finally:
            plt.close(fig)