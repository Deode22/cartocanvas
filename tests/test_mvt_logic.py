"""Tests de logica pura del renderer MVT (sin red, hermeticos)."""

from __future__ import annotations

import pytest
from shapely.geometry import Point

from cartocanvas.mvt import (
    _colisiona,
    _evaluar_expresion,
    _evaluar_filtro,
    _evaluar_zoom,
    _expandir_subdominio,
    _hsl_a_rgb,
    _interpolar,
    _interpolar_exp,
    _normalizar,
    _punto_etiqueta,
    _resolver_color_alpha,
    _resolver_color_rgb,
    _texto_etiqueta,
)


class TestSubdominios:
    def test_sustituye_subdominio(self):
        out = _expandir_subdominio("http://{s}.tile.test/{z}/{x}/{y}.pbf")
        host = out.split("//")[1].split(".")[0]
        assert host in ("a", "b", "c")

    def test_sin_subdominio_queda_igual(self):
        assert _expandir_subdominio("http://x.test/{z}/{x}/{y}") == \
            "http://x.test/{z}/{x}/{y}"

    def test_subdominio_en_host(self):
        out = _expandir_subdominio("http://{s}.servicio.test/wms")
        assert out.startswith("http://") and ".servicio.test/wms" in out


class TestColores:
    def test_rgba(self):
        assert _resolver_color_rgb("rgba(10,20,30,0.5)") == (10, 20, 30)

    def test_rgb(self):
        assert _resolver_color_rgb("rgb(1,2,3)") == (1, 2, 3)

    def test_hex(self):
        assert _resolver_color_rgb("#ff0000") == (255, 0, 0)

    def test_tupla(self):
        assert _resolver_color_rgb((4, 5, 6)) == (4, 5, 6)

    def test_none(self):
        assert _resolver_color_rgb(None) == (0, 0, 0)

    def test_hsl_rojo(self):
        assert _hsl_a_rgb("hsl(0,100,50)") == (255, 0, 0)

    def test_alpha_de_rgba(self):
        assert _resolver_color_alpha("rgba(10,20,30,0.5)") == 128

    def test_alpha_por_defecto(self):
        assert _resolver_color_alpha("#ff0000") == 255


class TestExpresiones:
    def test_get(self):
        assert _evaluar_expresion(["get", "a"], 0, {"a": 5}) == 5

    def test_get_falta(self):
        assert _evaluar_expresion(["get", "nope"], 0, {}) is None

    def test_literal(self):
        assert _evaluar_expresion(["literal", [1, 2, 3]], 0, {}) == [1, 2, 3]

    def test_to_string(self):
        assert _evaluar_expresion(["to-string", 42], 0, {}) == "42"

    def test_coalesce(self):
        assert _evaluar_expresion(
            ["coalesce", ["get", "x"], "def"], 0, {}
        ) == "def"

    def test_concat(self):
        assert _evaluar_expresion(
            ["concat", "Rio ", ["get", "n"]], 0, {"n": "X"}
        ) == "Rio X"

    def test_format(self):
        assert _evaluar_expresion(
            ["format", ["get", "a"], ["get", "b"]], 0, {"a": "A", "b": "B"}
        ) == "AB"

    def test_match(self):
        expr = ["match", ["get", "k"], "x", "X", "y", "Y", "Z"]
        assert _evaluar_expresion(expr, 0, {"k": "y"}) == "Y"
        assert _evaluar_expresion(expr, 0, {"k": "z"}) == "Z"

    def test_step(self):
        expr = ["step", ["get", "n"], "a", 1, "b", 2, "c"]
        assert _evaluar_expresion(expr, 0, {"n": 0}) == "a"
        assert _evaluar_expresion(expr, 0, {"n": 1}) == "b"
        assert _evaluar_expresion(expr, 0, {"n": 5}) == "c"

    def test_interpolate_color(self):
        expr = ["interpolate", ["linear"], ["zoom"], 0, "#ff0000",
                10, "#0000ff"]
        out = _evaluar_expresion(expr, 5, {})
        assert isinstance(out, tuple) and len(out) == 3

    def test_evaluar_zoom_stops(self):
        valor = {"base": 1, "stops": [[0, 0], [10, 10]]}
        assert _evaluar_zoom(valor, 5) == pytest.approx(5.0, abs=1e-6)


class TestFiltros:
    def test_none_pasa(self):
        assert _evaluar_filtro(None, {}) is True

    def test_all(self):
        f = ["all", ["==", "a", 1], ["<", "b", 5]]
        assert _evaluar_filtro(f, {"a": 1, "b": 3}) is True
        assert _evaluar_filtro(f, {"a": 1, "b": 9}) is False

    def test_any(self):
        f = ["any", ["==", "a", 1], [">", "a", 10]]
        assert _evaluar_filtro(f, {"a": 20}) is True
        assert _evaluar_filtro(f, {"a": 5}) is False

    def test_none_op(self):
        f = ["none", ["==", "a", 1]]
        assert _evaluar_filtro(f, {"a": 2}) is True
        assert _evaluar_filtro(f, {"a": 1}) is False

    def test_not(self):
        assert _evaluar_filtro(["!", ["==", "a", 1]], {"a": 2}) is True

    def test_has(self):
        assert _evaluar_filtro(["has", "x"], {"x": 1}) is True
        assert _evaluar_filtro(["!has", "x"], {"y": 1}) is True

    def test_in(self):
        f = ["in", "k", "a", "b", "c"]
        assert _evaluar_filtro(f, {"k": "b"}) is True
        assert _evaluar_filtro(f, {"k": "z"}) is False

    def test_comparaciones(self):
        assert _evaluar_filtro([">", "n", 5], {"n": 9}) is True
        assert _evaluar_filtro(["<=", "n", 5], {"n": 5}) is True
        assert _evaluar_filtro(["==", "n", 5], {"n": 6}) is False


class TestUtilidades:
    def test_interpolar(self):
        assert _interpolar(0, 10, 0.5) == 5

    def test_interpolar_exp_lineal(self):
        assert _interpolar_exp([(0, 0), (10, 10)], 5) == 5

    def test_punto_etiqueta(self):
        g = Point(2048, 2048)  # centro de extent 4096
        px = _punto_etiqueta(g, 4096, 256)
        assert px == (128, 128)

    def test_colisiona(self):
        assert _colisiona((0, 0, 10, 10), (5, 5, 15, 15)) is True
        assert _colisiona((0, 0, 10, 10), (11, 11, 15, 15)) is False

    def test_normalizar(self):
        assert _normalizar(5) == 5
        assert _normalizar("x") == "x"

    def test_texto_etiqueta_cadena(self):
        assert _texto_etiqueta("Rio {n}", {"n": "Ebro"}) == "Rio Ebro"


class TestZoomStopsExponencial:
    def test_evaluar_zoom_exponencial(self):
        spec = {"base": 2, "stops": [[0, 0], [10, 10]]}
        assert _evaluar_zoom(spec, 5) == pytest.approx(0.303, abs=1e-3)
