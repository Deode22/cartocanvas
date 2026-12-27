"""Hermetic regression tests for the layout/composition refactor."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pytest

from cartocanvas.canvas import CartoMap, Dato
from cartocanvas.exceptions import LayoutError
from cartocanvas.i18n import formatear_entero
from cartocanvas.layout import (
    Layout,
    ajustar_texto,
    ancho_texto_mm,
    nueva_caja,
)
from cartocanvas.styles import (
    Clase,
    Estilo,
    Leyenda,
    RasterPaleta,
    descripcion_visible,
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


def _cargar(nombre: str, formato: str | None) -> Layout:
    return Layout.cargar(nombre, formato) if formato else Layout.cargar(nombre)


def _resolver(layout: Layout) -> dict[str, dict]:
    alturas = {"datos": layout.mm(30.0), "leyenda": layout.mm(40.0)}
    return layout.resolver_cajetin(alturas)


def _solapan(a: dict, b: dict) -> bool:
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return ox > 1e-6 and oy > 1e-6


class TestFactorTipografico:
    def test_a4_es_uno(self):
        assert Layout.cargar("default", "A4").factor_tipografico == 1.0

    def test_a3_se_limita_a_1_2(self):
        factor = Layout.cargar("default", "A3").factor_tipografico
        assert factor == pytest.approx(1.2)

    def test_a4_vertical_es_uno(self):
        assert Layout.cargar("a4_portrait").factor_tipografico == 1.0

    def test_helpers_escalan(self):
        lay = Layout.cargar("default", "A3")
        assert lay.pt(10.0) == pytest.approx(12.0)
        assert lay.mm(10.0) == pytest.approx(12.0)
        assert lay.cabecera_mm == pytest.approx(5.4)


class TestCargaLayout:
    def test_formato_desajustado_lanza(self):
        with pytest.raises(LayoutError, match="formato"):
            Layout.cargar("a4_landscape", "A3")

    def test_formato_coincidente_funciona(self):
        lay = Layout.cargar("a4_landscape", "A4")
        assert lay.formato == "A4"
        assert lay.page_w == pytest.approx(297.0)

    def test_a3_json_coincide(self):
        lay = Layout.cargar("a3_portrait", "A3")
        assert lay.formato == "A3"
        assert lay.orientacion == "vertical"


class TestTextMeasurement:
    def test_texto_vacio(self):
        assert ancho_texto_mm("", 6.0, "DejaVu Sans") == 0.0

    def test_texto_mas_largo_es_mas_ancho(self):
        corto = ancho_texto_mm("Escala", 6.0, "DejaVu Sans")
        largo = ancho_texto_mm("Escala grafica", 6.0, "DejaVu Sans")
        assert 0 < corto < largo

    def test_ajustar_texto_cabe(self):
        max_w = 18.0
        ajustado = ajustar_texto(
            "Proyeccion cartografica muy larga", max_w, 6.0, "DejaVu Sans",
            min_size=3.5,
        )
        assert ajustado.size <= 6.0
        assert ancho_texto_mm(
            str(ajustado), ajustado.size, "DejaVu Sans"
        ) <= max_w + 1e-6

    def test_ajustar_texto_trunca(self):
        ajustado = ajustar_texto(
            "Texto imposible de encajar", 2.0, 6.0, "DejaVu Sans",
            min_size=3.5,
        )
        assert str(ajustado).endswith("…")
        assert ancho_texto_mm(
            str(ajustado), ajustado.size, "DejaVu Sans"
        ) <= 2.0 + 1e-6


class TestFormatoNumeros:
    def test_entero_en(self):
        assert formatear_entero(15000, "EN") == "15,000"

    def test_entero_es(self):
        assert formatear_entero(15000, "ES") == "15.000"

    def test_entero_admite_float(self):
        assert formatear_entero(8000000.0, "EN") == "8,000,000"


class TestLegendDescription:
    def test_duplicado_se_suprime(self):
        assert descripcion_visible("0 - 10", "0 - 10") is None

    def test_distinto_se_conserva(self):
        assert descripcion_visible("0 - 10", "Bajo") == "Bajo"

    def test_vacio(self):
        assert descripcion_visible("0 - 10", "") is None
        assert descripcion_visible("0 - 10", None) is None


class TestEstiloTokens:
    def test_sigue_congelado(self):
        e = Estilo()
        with pytest.raises(AttributeError):
            e.color_papel = "#000000"  # type: ignore[misc]

    def test_nuevos_valores_por_defecto(self):
        e = Estilo()
        assert e.color_papel == "#FFFFFF"
        assert e.color_panel == "#FFFFFF"


class TestComposicionCajetin:
    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO + CASOS_JSON)
    def test_filas_dentro_y_sin_solapes(self, nombre, formato):
        lay = _cargar(nombre, formato)
        filas = _resolver(lay)
        assert filas
        for rid, fila in filas.items():
            assert fila["x0"] >= -1e-6, rid
            assert fila["y0"] >= -1e-6, rid
            assert fila["x1"] <= lay.page_w + 1e-6, rid
            assert fila["y1"] <= lay.page_h + 1e-6, rid
        items = list(filas.items())
        for i, (ida, a) in enumerate(items):
            for idb, b in items[i + 1:]:
                assert not _solapan(a, b), f"{nombre}: {ida} solapa {idb}"

    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO + CASOS_JSON)
    def test_mapa_y_banda_no_se_solapan(self, nombre, formato):
        lay = _cargar(nombre, formato)
        if "banda_titulo" not in lay.zonas:
            return
        mx0, my0, mx1, my1 = lay.zona_mm("mapa_principal")
        tx0, ty0, tx1, ty1 = lay.zona_mm("banda_titulo")
        solapa = (min(mx1, tx1) - max(mx0, tx0) > 1e-6
                  and min(my1, ty1) - max(my0, ty0) > 1e-6)
        assert not solapa, nombre

    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO)
    def test_collar_mapa_titulo(self, nombre, formato):
        if nombre == "normalized":
            lay = _cargar(nombre, formato)
            _, my0, _, _ = lay.zona_mm("mapa_principal")
            _, _, _, ty1 = lay.zona_mm("banda_titulo")
            assert my0 - ty1 >= 4.0 - 1e-6, f"{nombre}: collar {my0 - ty1}"
        elif nombre == "poster":
            lay = _cargar(nombre, formato)
            _, _, mx1, _ = lay.zona_mm("mapa_principal")
            tx0, _, _, _ = lay.zona_mm("banda_titulo")
            assert tx0 - mx1 >= 3.0 - 1e-6, f"{nombre}: gutter {tx0 - mx1}"

    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO + CASOS_JSON)
    def test_localizador_minimo_y_aspecto(self, nombre, formato):
        lay = _cargar(nombre, formato)
        filas = _resolver(lay)
        sit = filas["situacion"]
        if nombre == "normalized":
            # The landscape normalized band is capped so the map keeps 2/3 of
            # the sheet height; the locator stays a compact readable card.
            assert sit["w"] >= 34.0 - 1e-6, nombre
            assert sit["h"] >= 24.0 - 1e-6, nombre
        else:
            assert sit["w"] >= 55.0 - 1e-6, nombre
            assert sit["h"] >= 45.0 - 1e-6, nombre
        aspecto = sit["w"] / sit["h"]
        assert 0.55 <= aspecto <= 1.9, f"{nombre}: aspecto {aspecto}"

    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO + CASOS_JSON)
    def test_orientacion_existe_y_cabe(self, nombre, formato):
        lay = _cargar(nombre, formato)
        filas = _resolver(lay)
        norte = filas["norte_escala"]
        assert norte["w"] > 0 and norte["h"] > 0
        assert norte["y0"] >= -1e-6
        assert norte["y1"] <= lay.page_h + 1e-6

    def test_normalized_banda_ocupa_todo_el_mapa(self):
        lay = Layout.cargar("normalized", "A4")
        _, _, mx1, _ = lay.zona_mm("mapa_principal")
        tx0, _, tx1, _ = lay.zona_mm("banda_titulo")
        mx0, _, _, _ = lay.zona_mm("mapa_principal")
        assert tx0 == pytest.approx(mx0)
        assert tx1 == pytest.approx(mx1)

    def test_normalized_columnas_suman_ancho_mapa(self):
        lay = Layout.cargar("normalized", "A4")
        filas = {
            rid: f for rid, f in _resolver(lay).items() if rid != "fuentes"
        }
        from itertools import pairwise

        ordenadas = sorted(filas.values(), key=lambda f: f["x0"])
        for a, b in pairwise(ordenadas):
            assert a["x1"] <= b["x0"] + 1e-6
        _, _, mx1, _ = lay.zona_mm("mapa_principal")
        mx0, _, _, _ = lay.zona_mm("mapa_principal")
        assert max(f["x1"] for f in filas.values()) == pytest.approx(mx1)
        assert min(f["x0"] for f in filas.values()) == pytest.approx(mx0)

    def test_poster_sombra_es_unica(self):
        lay = Layout.cargar("poster", "A4")
        cajetin = lay.cajetin()
        assert cajetin.get("sombra") is True
        assert not any(fila.get("sombra") for fila in cajetin["filas"])


class TestLegendAdaptive:
    def _mapa(self, n: int, nombre: str = "normalized"):
        m = CartoMap(layout=nombre)
        m._n_leyenda = n
        lay = Layout.cargar(nombre, "A4")
        filas = lay.resolver_cajetin({"datos": 30.0, "leyenda": 40.0})
        return m, lay, filas["leyenda"]

    @pytest.mark.parametrize("n", [8, 20])
    def test_columnas_cubren_las_filas(self, n):
        m, lay, zona = self._mapa(n)
        n_cols, rows_per_col, paso, col_w = m._planificar_leyenda(
            lay, zona, n
        )
        assert 1 <= n_cols <= 3
        assert n_cols * rows_per_col >= n
        assert paso > 0 and col_w > 0

    def test_portrait_20_clases_caben(self):
        m, lay, zona = self._mapa(20, "a4_portrait")
        n_cols, rows_per_col, _, _ = m._planificar_leyenda(lay, zona, 20)
        assert n_cols * rows_per_col >= 20

    def test_desbordamiento_imposible_lanza(self):
        m, lay, zona = self._mapa(200, "a4_portrait")
        with pytest.raises(LayoutError, match="leyenda"):
            m._planificar_leyenda(lay, zona, 200)


class TestBandaTituloOpcional:
    def test_layout_sin_banda_no_rompe(self, caplog):
        lay = Layout(
            formato="A4",
            orientacion="apaisado",
            pagina_mm=(297.0, 210.0),
            margen=7.0,
            zonas={"mapa_principal": {"x": 10, "y": 10, "w": 100, "h": 100}},
        )
        fig = plt.figure(figsize=(4, 3))
        try:
            fig.cc_layout = lay
            m = CartoMap(titulo="Sin banda")
            m._dibujar_banda_titulo(fig, lay, Estilo())
            assert "banda_titulo" in caplog.text
        finally:
            plt.close(fig)


class TestNuevaCaja:
    def test_usa_color_panel(self):
        lay = Layout.cargar("default", "A4")
        fig = plt.figure(figsize=(4, 3))
        try:
            fig.cc_layout = lay
            zona = {
                "x0": 0, "y0": 0, "x1": 40, "y1": 20, "w": 40, "h": 20,
                "borde": True, "fondo": True, "titulo": "Eje",
            }
            estilo = Estilo(color_panel="#F5F0E8")
            ax = nueva_caja(fig, lay, zona, estilo=estilo)
            patches = [p for p in ax.patches if p.get_facecolor()[3] > 0.9]
            assert any(
                tuple(round(c, 3) for c in p.get_facecolor()[:3])
                == (0.961, 0.941, 0.910)
                for p in patches
            )
        finally:
            plt.close(fig)


class TestRenderSmoke:
    @pytest.mark.parametrize("nombre,formato", CASOS_ESTILO)
    def test_generar_sin_red(self, nombre, formato, hacer_tiff, tmp_path):
        datos = np.arange(64, dtype="float32").reshape(8, 8)
        ruta = hacer_tiff(datos, (0, 0, 4000, 4000))
        leyenda = Leyenda(
            titulo="USOS",
            entradas=[
                RasterPaleta(
                    str(ruta),
                    clases=[
                        Clase(0, 32, etiqueta="Bajo"),
                        Clase(32, 64, etiqueta="Alto"),
                    ],
                )
            ],
        )
        salida = tmp_path / f"{nombre}_{formato}.pdf"
        mapa = CartoMap(
            salida=str(salida),
            titulo="Plano de prueba",
            subtitulo="Subtitulo",
            empresa="CartoCanvas",
            leyenda=leyenda,
            capas_principales=[],
            capas_situacion=[],
            layout=nombre,
            formato=formato,
            datos=[Dato("Superficie", "16 km²")],
            dpi=72,
        )
        mapa.generar()
        assert salida.exists()
        assert salida.with_name(salida.stem + "_preview.png").exists()
        assert math.isfinite(mapa.escala)
