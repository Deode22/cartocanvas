"""Hermetic regression tests for the layout/composition refactor."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pytest

from cartocanvas.canvas import CartoMap, DataRow
from cartocanvas.exceptions import LayoutError
from cartocanvas.i18n import format_integer
from cartocanvas.layout import (
    Layout,
    fit_text,
    new_box,
    text_width_mm,
)
from cartocanvas.styles import (
    Legend,
    LegendClass,
    RasterPalette,
    Style,
    visible_description,
)

CASOS_ESTILO = [
    ("default", "A4"),
    ("default", "A3"),
    ("normalized", "A4"),
    ("normalized", "A3"),
    ("poster", "A4"),
    ("poster", "A3"),
]

CASOS_JSON = [
    ("a4_landscape", None),
    ("a4_portrait", None),
    ("a3_landscape", None),
    ("a3_portrait", None),
]


def _load_layout(name: str, format: str | None) -> Layout:
    return Layout.load(name, format) if format else Layout.load(name)


def _resolve_rows(layout: Layout) -> dict[str, dict]:
    heights = {"datos": layout.mm(30.0), "leyenda": layout.mm(40.0)}
    return layout.resolve_title_block(heights)


def _overlaps(a: dict, b: dict) -> bool:
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return ox > 1e-6 and oy > 1e-6


class TestFactorTipografico:
    def test_a4_es_uno(self):
        assert Layout.load("default", "A4").typography_factor == 1.0

    def test_a3_se_limita_a_1_2(self):
        factor = Layout.load("default", "A3").typography_factor
        assert factor == pytest.approx(1.2)

    def test_a4_vertical_es_uno(self):
        assert Layout.load("a4_portrait").typography_factor == 1.0

    def test_helpers_escalan(self):
        lay = Layout.load("default", "A3")
        assert lay.pt(10.0) == pytest.approx(12.0)
        assert lay.mm(10.0) == pytest.approx(12.0)
        assert lay.header_mm == pytest.approx(5.4)


class TestCargaLayout:
    def test_formato_desajustado_lanza(self):
        with pytest.raises(LayoutError, match="formato"):
            Layout.load("a4_landscape", "A3")

    def test_formato_coincidente_funciona(self):
        lay = Layout.load("a4_landscape", "A4")
        assert lay.format == "A4"
        assert lay.page_w == pytest.approx(297.0)

    def test_a3_json_coincide(self):
        lay = Layout.load("a3_portrait", "A3")
        assert lay.format == "A3"
        assert lay.orientation == "vertical"


class TestTextMeasurement:
    def test_texto_vacio(self):
        assert text_width_mm("", 6.0, "DejaVu Sans") == 0.0

    def test_texto_mas_largo_es_mas_ancho(self):
        corto = text_width_mm("Escala", 6.0, "DejaVu Sans")
        largo = text_width_mm("Escala grafica", 6.0, "DejaVu Sans")
        assert 0 < corto < largo

    def test_ajustar_texto_cabe(self):
        max_w = 18.0
        ajustado = fit_text(
            "Proyeccion cartografica muy larga", max_w, 6.0, "DejaVu Sans",
            min_size=3.5,
        )
        assert ajustado.size <= 6.0
        assert text_width_mm(
            str(ajustado), ajustado.size, "DejaVu Sans"
        ) <= max_w + 1e-6

    def test_ajustar_texto_trunca(self):
        ajustado = fit_text(
            "Texto imposible de encajar", 2.0, 6.0, "DejaVu Sans",
            min_size=3.5,
        )
        assert str(ajustado).endswith("…")
        assert text_width_mm(
            str(ajustado), ajustado.size, "DejaVu Sans"
        ) <= 2.0 + 1e-6


class TestFormatoNumeros:
    def test_entero_en(self):
        assert format_integer(15000, "EN") == "15,000"

    def test_entero_es(self):
        assert format_integer(15000, "ES") == "15.000"

    def test_entero_admite_float(self):
        assert format_integer(8000000.0, "EN") == "8,000,000"


class TestLegendDescription:
    def test_duplicado_se_suprime(self):
        assert visible_description("0 - 10", "0 - 10") is None

    def test_distinto_se_conserva(self):
        assert visible_description("0 - 10", "Bajo") == "Bajo"

    def test_vacio(self):
        assert visible_description("0 - 10", "") is None
        assert visible_description("0 - 10", None) is None


class TestEstiloTokens:
    def test_sigue_congelado(self):
        e = Style()
        with pytest.raises(AttributeError):
            e.paper_color = "#000000"  # type: ignore[misc]

    def test_nuevos_valores_por_defecto(self):
        e = Style()
        assert e.paper_color == "#FFFFFF"
        assert e.panel_color == "#FFFFFF"


class TestComposicionCajetin:
    @pytest.mark.parametrize("name,format", CASOS_ESTILO + CASOS_JSON)
    def test_filas_dentro_y_sin_solapes(self, name, format):
        lay = _load_layout(name, format)
        rows = _resolve_rows(lay)
        assert rows
        for rid, row in rows.items():
            assert row["x0"] >= -1e-6, rid
            assert row["y0"] >= -1e-6, rid
            assert row["x1"] <= lay.page_w + 1e-6, rid
            assert row["y1"] <= lay.page_h + 1e-6, rid
        items = list(rows.items())
        for i, (ida, a) in enumerate(items):
            for idb, b in items[i + 1:]:
                assert not _overlaps(a, b), f"{name}: {ida} solapa {idb}"

    @pytest.mark.parametrize("name,format", CASOS_ESTILO + CASOS_JSON)
    def test_mapa_y_banda_no_se_solapan(self, name, format):
        lay = _load_layout(name, format)
        if "banda_titulo" not in lay.zones:
            return
        mx0, my0, mx1, my1 = lay.zone_mm("mapa_principal")
        tx0, ty0, tx1, ty1 = lay.zone_mm("banda_titulo")
        solapa = (min(mx1, tx1) - max(mx0, tx0) > 1e-6
                  and min(my1, ty1) - max(my0, ty0) > 1e-6)
        assert not solapa, name

    @pytest.mark.parametrize("name,format", CASOS_ESTILO)
    def test_collar_mapa_titulo(self, name, format):
        if name == "normalized":
            lay = _load_layout(name, format)
            _, my0, _, _ = lay.zone_mm("mapa_principal")
            _, _, _, ty1 = lay.zone_mm("banda_titulo")
            assert my0 - ty1 >= 4.0 - 1e-6, f"{name}: collar {my0 - ty1}"
        elif name == "poster":
            lay = _load_layout(name, format)
            _, _, mx1, _ = lay.zone_mm("mapa_principal")
            tx0, _, _, _ = lay.zone_mm("banda_titulo")
            assert tx0 - mx1 >= 3.0 - 1e-6, f"{name}: gutter {tx0 - mx1}"

    @pytest.mark.parametrize("name,format", CASOS_ESTILO + CASOS_JSON)
    def test_localizador_minimo_y_aspecto(self, name, format):
        lay = _load_layout(name, format)
        rows = _resolve_rows(lay)
        sit = rows["situacion"]
        if name == "normalized":
            # The landscape normalized band is capped so the map keeps 2/3 of
            # the sheet height; the locator stays a compact readable card.
            assert sit["w"] >= 34.0 - 1e-6, name
            assert sit["h"] >= 24.0 - 1e-6, name
        else:
            assert sit["w"] >= 55.0 - 1e-6, name
            assert sit["h"] >= 45.0 - 1e-6, name
        aspecto = sit["w"] / sit["h"]
        assert 0.55 <= aspecto <= 1.9, f"{name}: aspecto {aspecto}"

    @pytest.mark.parametrize("name,format", CASOS_ESTILO + CASOS_JSON)
    def test_orientacion_existe_y_cabe(self, name, format):
        lay = _load_layout(name, format)
        rows = _resolve_rows(lay)
        north = rows["norte_escala"]
        assert north["w"] > 0 and north["h"] > 0
        assert north["y0"] >= -1e-6
        assert north["y1"] <= lay.page_h + 1e-6

    def test_normalized_banda_ocupa_todo_el_mapa(self):
        lay = Layout.load("normalized", "A4")
        _, _, mx1, _ = lay.zone_mm("mapa_principal")
        tx0, _, tx1, _ = lay.zone_mm("banda_titulo")
        mx0, _, _, _ = lay.zone_mm("mapa_principal")
        assert tx0 == pytest.approx(mx0)
        assert tx1 == pytest.approx(mx1)

    def test_normalized_columnas_suman_ancho_mapa(self):
        lay = Layout.load("normalized", "A4")
        rows = {
            rid: f for rid, f in _resolve_rows(lay).items() if rid != "fuentes"
        }
        from itertools import pairwise

        ordenadas = sorted(rows.values(), key=lambda f: f["x0"])
        for a, b in pairwise(ordenadas):
            assert a["x1"] <= b["x0"] + 1e-6
        _, _, mx1, _ = lay.zone_mm("mapa_principal")
        mx0, _, _, _ = lay.zone_mm("mapa_principal")
        assert max(f["x1"] for f in rows.values()) == pytest.approx(mx1)
        assert min(f["x0"] for f in rows.values()) == pytest.approx(mx0)

    def test_poster_sombra_es_unica(self):
        lay = Layout.load("poster", "A4")
        title_block = lay.title_block()
        assert title_block.get("sombra") is True
        assert not any(row.get("sombra") for row in title_block["filas"])


class TestLegendAdaptive:
    def _map_fixture(self, n: int, name: str = "normalized"):
        m = CartoMap(layout=name)
        m._n_leyenda = n
        lay = Layout.load(name, "A4")
        rows = lay.resolve_title_block({"datos": 30.0, "leyenda": 40.0})
        return m, lay, rows["leyenda"]

    @pytest.mark.parametrize("n", [8, 20])
    def test_columnas_cubren_las_filas(self, n):
        m, lay, zone = self._map_fixture(n)
        columns, rows_per_column, pitch, column_width = m._plan_legend_panel(
            lay, zone, n
        )
        assert 1 <= columns <= 3
        assert columns * rows_per_column >= n
        assert pitch > 0 and column_width > 0

    def test_portrait_20_clases_caben(self):
        m, lay, zone = self._map_fixture(20, "a4_portrait")
        columns, rows_per_column, _, _ = m._plan_legend_panel(lay, zone, 20)
        assert columns * rows_per_column >= 20

    def test_desbordamiento_imposible_lanza(self):
        m, lay, zone = self._map_fixture(200, "a4_portrait")
        with pytest.raises(LayoutError, match="leyenda"):
            m._plan_legend_panel(lay, zone, 200)


class TestBandaTituloOpcional:
    def test_layout_sin_banda_no_rompe(self, caplog):
        lay = Layout(
            format="A4",
            orientation="apaisado",
            page_mm=(297.0, 210.0),
            margin=7.0,
            zones={"mapa_principal": {"x": 10, "y": 10, "w": 100, "h": 100}},
        )
        fig = plt.figure(figsize=(4, 3))
        try:
            fig.cc_layout = lay
            m = CartoMap(title="Sin banda")
            m._draw_title_band(fig, lay, Style())
            assert "banda_titulo" in caplog.text
        finally:
            plt.close(fig)


class TestNuevaCaja:
    def test_usa_color_panel(self):
        lay = Layout.load("default", "A4")
        fig = plt.figure(figsize=(4, 3))
        try:
            fig.cc_layout = lay
            zone = {
                "x0": 0, "y0": 0, "x1": 40, "y1": 20, "w": 40, "h": 20,
                "borde": True, "fondo": True, "titulo": "Eje",
            }
            style = Style(panel_color="#F5F0E8")
            ax = new_box(fig, lay, zone, style=style)
            patches = [p for p in ax.patches if p.get_facecolor()[3] > 0.9]
            assert any(
                tuple(round(c, 3) for c in p.get_facecolor()[:3])
                == (0.961, 0.941, 0.910)
                for p in patches
            )
        finally:
            plt.close(fig)


class TestRenderSmoke:
    @pytest.mark.parametrize("name,format", CASOS_ESTILO)
    def test_generar_sin_red(self, name, format, make_tiff, tmp_path):
        metadata = np.arange(64, dtype="float32").reshape(8, 8)
        path = make_tiff(metadata, (0, 0, 4000, 4000))
        legend = Legend(
            title="USOS",
            entries=[
                RasterPalette(
                    str(path),
                    classes=[
                        LegendClass(0, 32, label="Bajo"),
                        LegendClass(32, 64, label="Alto"),
                    ],
                )
            ],
        )
        output = tmp_path / f"{name}_{format}.pdf"
        map_obj = CartoMap(
            output=str(output),
            title="Plano de prueba",
            subtitle="Subtitulo",
            company="CartoCanvas",
            legend=legend,
            main_layers=[],
            locator_layers=[],
            layout=name,
            format=format,
            metadata=[DataRow("Superficie", "16 km²")],
            dpi=72,
        )
        map_obj.generate()
        assert output.exists()
        assert output.with_name(output.stem + "_preview.png").exists()
        assert math.isfinite(map_obj.scale)
