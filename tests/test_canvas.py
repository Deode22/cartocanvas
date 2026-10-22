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


class TestWmsTam:
    def test_tam_positivo(self):
        assert _wms_tam((0, 0, 1000, 1000)) == (1200, 1200)

    def test_tam_recorta_2500(self):
        # ~5000 m * 1.2 = 6000 -> recortado a 2500.
        out = _wms_tam((0, 0, 5000, 5000))
        assert max(out) == 2500

    def test_tam_invalido(self):
        assert _wms_tam((0, 0, 0, 0)) is None