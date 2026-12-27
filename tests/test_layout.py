"""Tests de layout: validacion JSON, cajetin y barra de escala."""

from __future__ import annotations

import pytest

from cartocanvas.exceptions import LayoutError
from cartocanvas.layout import Layout, _validar_layout, barra_escala


class TestValidacionLayout:
    def _layout_dict(self, **sobres) -> dict:
        datos = {
            "formato": "A4",
            "orientacion": "apaisado",
            "pagina_mm": [297.0, 210.0],
            "margen": 7.0,
            "zonas": {
                "mapa_principal": {"x": 10, "y": 10, "w": 186, "h": 176},
                "cajetin": {
                    "x": 202,
                    "w": 85,
                    "top": 200,
                    "bottom": 10,
                    "gap": 3,
                    "filas": [
                        {"id": "situacion", "h": "restante"},
                    ],
                },
            },
        }
        return datos

    def test_layout_valido_pasa(self):
        _validar_layout(self._layout_dict())

    def test_sin_formato(self):
        with pytest.raises(LayoutError):
            _validar_layout({k: v for k, v in self._layout_dict().items()
                             if k != "formato"})

    def test_pagina_negativa(self):
        d = self._layout_dict()
        d["pagina_mm"] = [297.0, -210.0]
        with pytest.raises(LayoutError, match="pagina_mm"):
            _validar_layout(d)

    def test_zona_fuera_de_pagina(self):
        d = self._layout_dict()
        d["zonas"]["mapa_principal"] = {"x": 300, "y": 10, "w": 100, "h": 50}
        with pytest.raises(LayoutError, match="pagina"):
            _validar_layout(d)

    def test_zona_dimension_negativa(self):
        d = self._layout_dict()
        d["zonas"]["mapa_principal"] = {"x": 10, "y": 10, "w": -5, "h": 50}
        with pytest.raises(LayoutError):
            _validar_layout(d)

    def test_cajetin_sin_filas(self):
        d = self._layout_dict()
        d["zonas"]["cajetin"]["filas"] = []
        with pytest.raises(LayoutError, match="cajetin"):
            _validar_layout(d)

    def test_benchmark_no_soportado(self):
        d = self._layout_dict()
        d["zonas"]["cajetin"]["filas"][0]["h"] = "extranyo"
        with pytest.raises(LayoutError, match="h"):
            _validar_layout(d)


class TestLayoutA4:
    def test_zonas_dentro_de_pagina(self):
        for nombre in ("default", "a4_landscape", "a4_portrait"):
            lay = Layout.cargar(nombre)
            for _, z in lay.zonas.items():
                if not isinstance(z, dict) or "x" not in z or "y" not in z:
                    continue
                assert z["x"] >= 0 and z["y"] >= 0
                assert z["x"] + z["w"] <= lay.page_w + 1e-6
                assert z["y"] + z["h"] <= lay.page_h + 1e-6

    def test_cajetin_resuelve_situacion(self):
        lay = Layout.cargar("default")
        alturas = {"datos": 30.0, "leyenda": 40.0}
        filas = lay.resolver_cajetin(alturas)
        assert "situacion" in filas
        assert filas["situacion"]["h"] > 1


class TestBarraEscala:
    def _ax(self):
        import matplotlib.pyplot as plt

        return plt.figure().add_subplot(111)

    def test_escala_normal(self):
        ax = self._ax()
        barra_escala(ax, 15, 10, 10_000)
        # No debe lanzar y debe dejar al menos un rectangulo.
        assert ax.patches

    def test_escala_muy_alta_no_rompe(self):
        ax = self._ax()
        barra_escala(ax, 15, 10, 8_000_000)
        assert ax.patches

    def test_no_explota_con_escala_pequena(self):
        ax = self._ax()
        barra_escala(ax, 15, 10, 1000)
        assert ax.patches