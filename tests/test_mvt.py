"""Tests de la maquinaria MVT (expresiones Mapbox GL y renderizado).

Son funciones puras del modulo ``cartocanvas.mvt``; no requieren red.
"""

from __future__ import annotations

import numpy as np
import pytest

from cartocanvas.mvt import (
    _color_alpha,
    _color_rgb,
    _evaluate_filter,
    _evaluate_zoom,
    _expand_subdomain,
    _interpolate,
    _label_text,
)


class TestEvaluarZoom:
    def test_valor_simple(self):
        assert _evaluate_zoom(10, 5) == 10
        assert _evaluate_zoom("red", 5) == "red"

    def test_stops_clamp(self):
        spec = {"stops": [[10, 1], [15, 5]]}
        assert _evaluate_zoom(spec, 8) == 1
        assert _evaluate_zoom(spec, 20) == 5

    def test_stops_interpola(self):
        spec = {"stops": [[10, 0], [20, 100]]}
        assert _evaluate_zoom(spec, 15) == 50

    def test_stops_interpola_colores(self):
        spec = {"stops": [[0, "#000000"], [10, "#ffffff"]]}
        assert _evaluate_zoom(spec, 5) == (128, 128, 128)

    def test_stops_base_exponencial(self):
        spec = {"base": 2, "stops": [[0, 0], [10, 10]]}
        # t = (2^5 - 1)/(2^10 - 1) = 31/1023 ~= 0.0303 -> valor ~0.303
        assert _evaluate_zoom(spec, 5) == pytest.approx(0.303, abs=1e-3)

    def test_stops_vacios(self):
        assert _evaluate_zoom({"stops": []}, 5) is None


class TestTextoEtiqueta:
    def test_cadena_con_llaves(self):
        assert _label_text("Hola {nombre}", {"nombre": "Mundo"}) == \
            "Hola Mundo"

    def test_get(self):
        assert _label_text(["get", "name"], {"name": "Madrid"}) == "Madrid"

    def test_get_ausente(self):
        assert _label_text(["get", "name"], {}) == ""

    def test_to_string(self):
        assert _label_text(["to-string", 42], {}) == "42"

    def test_coalesce(self):
        spec = ["coalesce", ["get", "a"], ["get", "b"]]
        assert _label_text(spec, {"b": "fallback"}) == "fallback"
        assert _label_text(spec, {}) == ""

    def test_concat(self):
        spec = ["concat", ["get", "a"], " ", ["get", "b"]]
        assert _label_text(spec, {"a": "x", "b": "y"}) == "x y"

    def test_format(self):
        spec = ["format", ["get", "a"], ["get", "b"]]
        assert _label_text(spec, {"a": "A", "b": "B"}) == "AB"

    def test_literal(self):
        assert _label_text(["literal", "fijo"], {}) == "fijo"

    def test_valor_plano(self):
        assert _label_text(123, {}) == "123"
        assert _label_text(None, {}) == ""


class TestFiltros:
    def test_sin_filtro(self):
        assert _evaluate_filter(None, {}) is True

    def test_comparacion(self):
        assert _evaluate_filter(["==", "tipo", "agua"], {"tipo": "agua"})
        assert not _evaluate_filter(["==", "tipo", "agua"], {"tipo": "suelo"})
        assert _evaluate_filter(["!=", "tipo", "agua"], {"tipo": "suelo"})

    def test_numerica(self):
        assert _evaluate_filter([">", "pob", 1000], {"pob": "5000"})
        assert not _evaluate_filter([">", "pob", 1000], {"pob": "500"})
        assert _evaluate_filter(["<=", "pob", 1000], {"pob": "500"})

    def test_has(self):
        assert _evaluate_filter(["has", "name"], {"name": "x"})
        assert not _evaluate_filter(["has", "name"], {})

    def test_in(self):
        assert _evaluate_filter(["in", "clase", "1", "2"], {"clase": "2"})
        assert not _evaluate_filter(["in", "clase", "1", "2"], {"clase": "3"})
        assert _evaluate_filter(["!in", "clase", "1", "2"], {"clase": "3"})

    def test_combinadores(self):
        f = ["all", ["==", "a", 1], ["==", "b", 2]]
        assert _evaluate_filter(f, {"a": 1, "b": 2})
        assert not _evaluate_filter(f, {"a": 1, "b": 3})
        f2 = ["any", ["==", "a", 1], ["==", "b", 2]]
        assert _evaluate_filter(f2, {"a": 1, "b": 3})
        f3 = ["none", ["==", "a", 1], ["==", "b", 2]]
        assert _evaluate_filter(f3, {"a": 3, "b": 3})

    def test_negacion(self):
        assert _evaluate_filter(["!", ["==", "a", 1]], {"a": 2})


class TestColores:
    def test_hex(self):
        assert _color_rgb("#ff0000", 5) == (255, 0, 0)

    def test_rgb(self):
        assert _color_rgb("rgb(10, 20, 30)", 5) == (10, 20, 30)

    def test_rgba_ignora_alfa(self):
        assert _color_rgb("rgba(10, 20, 30, 0.5)", 5) == (10, 20, 30)

    def test_nombre(self):
        assert _color_rgb("red", 5) == (255, 0, 0)

    def test_hsl(self):
        # hsl(0, 100%, 50%) = rojo.
        assert _color_rgb("hsl(0, 100%, 50%)", 5) == (255, 0, 0)

    def test_hsla_alfa(self):
        assert _color_alpha("hsla(0, 100%, 50%, 0.4)", 5) == 102

    def test_alpha_rgba(self):
        assert _color_alpha("rgba(0, 0, 0, 0.5)", 5) == 128
        assert _color_alpha("#ff0000", 5) == 255

    def test_color_simple_via_stops(self):
        spec = {"stops": [[0, "#000000"], [10, "#ff0000"]]}
        assert _color_rgb(spec, 5) == (255, 0, 0) or _color_rgb(spec, 5) == (
            128, 0, 0)


class TestInterpolar:
    def test_numeros(self):
        assert _interpolate(0, 10, 0.5) == 5

    def test_colores(self):
        assert _interpolate("#000000", "#ffffff", 0.5) == (128, 128, 128)


class TestSubdominio:
    def test_expande_s(self):
        assert _expand_subdomain("http://{s}.tile/x", 0) == \
            "http://a.tile/x"
        assert _expand_subdomain("http://{s}.tile/x", 1) == \
            "http://b.tile/x"
        assert _expand_subdomain("http://{s}.tile/x", 2) == \
            "http://c.tile/x"
        assert _expand_subdomain("http://{s}.tile/x", 3) == \
            "http://a.tile/x"

    def test_sin_s(self):
        assert _expand_subdomain("http://tile.test/x", 0) == \
            "http://tile.test/x"


class TestRenderizado:
    def test_renderizar_tile_fill(self):
        from mapbox_vector_tile import encode
        from shapely.geometry import Polygon

        from cartocanvas.mvt import _TILE_SIZE, _render_tile

        pbf = encode(
            [
                {
                    "name": "agua",
                    "extent": 4096,
                    "features": [
                        {
                            "geometry": Polygon(
                                [(0, 0), (0, 4096), (4096, 4096), (4096, 0)]
                            ),
                            "properties": {"clase": "rio"},
                        }
                    ],
                }
            ]
        )
        style = {
            "layers": [
                {
                    "id": "agua",
                    "source-layer": "agua",
                    "type": "fill",
                    "paint": {"fill-color": "#ff0000", "fill-opacity": 0.5},
                }
            ]
        }
        out = _render_tile(pbf, style, 0)
        assert out.shape == (_TILE_SIZE, _TILE_SIZE, 4)
        # El centro debe estar pintado de rojo semitransparente.
        r, g, b, a = (int(v) for v in out[_TILE_SIZE // 2, _TILE_SIZE // 2])
        assert r > g and r > b
        assert a > 0

    def test_renderizar_tile_con_filtro_descarta(self):
        from mapbox_vector_tile import encode
        from shapely.geometry import Polygon

        from cartocanvas.mvt import _render_tile

        pbf = encode(
            [
                {
                    "name": "agua",
                    "extent": 4096,
                    "features": [
                        {
                            "geometry": Polygon(
                                [(0, 0), (0, 4096), (4096, 4096), (4096, 0)]
                            ),
                            "properties": {"clase": "suelo"},
                        }
                    ],
                }
            ]
        )
        style = {
            "layers": [
                {
                    "id": "agua",
                    "source-layer": "agua",
                    "type": "fill",
                    "filter": ["==", "clase", "rio"],
                    "paint": {"fill-color": "#ff0000"},
                }
            ]
        }
        out = _render_tile(pbf, style, 0)
        assert not out[..., 3].any()

    def test_componer_respeto_tamano(self):
        from cartocanvas.mvt import _compose

        base = np.zeros((4, 4, 4), dtype="uint8")
        layer = np.zeros((4, 4, 4), dtype="uint8")
        layer[:, :, 3] = 255
        layer[:, :, :3] = 255
        out = _compose(base, layer)
        assert np.asarray(out).shape == (4, 4, 4)
        assert tuple(int(v) for v in np.asarray(out)[0, 0]) == (255, 255, 255, 255)