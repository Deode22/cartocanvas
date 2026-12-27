"""Tests for the responsive template engine and switchable blocks."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest

from cartocanvas.canvas import CartoMap, Dato
from cartocanvas.defaults import FUENTE_CUERPO
from cartocanvas.exceptions import LayoutError
from cartocanvas.export import exportar
from cartocanvas.layout import Layout, barra_escala
from cartocanvas.legend import MIN_ROW_MM, planificar_leyenda
from cartocanvas.styles import Bloques

VERTICAL_TEMPLATES = (
    "vertical_normalized", "vertical_poster", "vertical_commercial",
)
HORIZONTAL_TEMPLATES = ("default", "normalized", "poster")
TEMPLATES = HORIZONTAL_TEMPLATES + VERTICAL_TEMPLATES
FORMATS = ("A4", "A3")
ORIENTATIONS = ("horizontal", "vertical")


def _orientacion_nativa(template: str) -> str:
    return "vertical" if template in VERTICAL_TEMPLATES else "horizontal"

CONTENIDO_ESTRES = {
    "titulo": (
        "Titulo extremadamente largo que ocupa varias lineas en el panel "
        "lateral y debe ajustarse sin desbordar jamas de su caja"
    ),
    "subtitulo": (
        "Subtitulo igualmente largo con contexto adicional del proyecto "
        "cartografico y detalles tecnicos"
    ),
    "empresa": "Organismo Publico de Cartografia y Estudios Territoriales",
    "fecha": "24/12/2026",
    "n_leyenda": 60,
    "filas_leyenda": [
        {
            "tipo": "clase",
            "rango": f"{i * 10} - {(i + 1) * 10}",
            "etiqueta": f"Categoria muy larga de uso del suelo numero {i}",
        }
        for i in range(60)
    ],
    "n_datos": 18,
    "notas": "Nota extensa de contexto " * 60,
    "logo": True,
    "fuentes": (
        "Fuente de datos extensa con multiples atribuciones de proveedores "
        "y organismos oficiales " * 5
    ),
}


def _solapan(a: dict, b: dict) -> bool:
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return ox > 1e-6 and oy > 1e-6


def _assert_layout_clean(lay: Layout, filas: dict | None = None) -> dict:
    if filas is None:
        filas = lay.resolver_cajetin({}) if "cajetin" in lay.zonas else {}
    for rid, r in filas.items():
        assert r["h"] > 0, rid
        assert r["x0"] >= -1e-6, rid
        assert r["y0"] >= -1e-6, rid
        assert r["x1"] <= lay.page_w + 1e-6, rid
        assert r["y1"] <= lay.page_h + 1e-6, rid
    items = list(filas.items())
    for i, (ida, a) in enumerate(items):
        for idb, b in items[i + 1:]:
            assert not _solapan(a, b), f"{ida} solapa {idb}"
    mx0, my0, mx1, my1 = lay.zona_mm("mapa_principal")
    assert mx1 > mx0 and my1 > my0
    for nombre in ("banda_titulo", "panel_lateral"):
        z = lay.zonas.get(nombre)
        if z:
            zona = {
                "x0": z["x"], "y0": z["y"], "x1": z["x"] + z["w"],
                "y1": z["y"] + z["h"],
            }
            assert not _solapan(
                {"x0": mx0, "y0": my0, "x1": mx1, "y1": my1}, zona
            ), f"mapa solapa {nombre}"
    return filas


class TestTemplatesMatrix:
    @pytest.mark.parametrize("template", TEMPLATES)
    @pytest.mark.parametrize("formato", FORMATS)
    def test_estres_sin_desbordes_ni_solapes(self, template, formato):
        orientacion = _orientacion_nativa(template)
        lay = Layout.cargar(
            template, formato, orientacion=orientacion,
            contenido=CONTENIDO_ESTRES,
        )
        assert lay.orientacion == (
            "apaisado" if orientacion == "horizontal" else "vertical"
        )
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("template", HORIZONTAL_TEMPLATES)
    @pytest.mark.parametrize("formato", FORMATS)
    def test_legacy_vertical_redirige_a_familia_vertical(self, template, formato):
        lay = Layout.cargar(template, formato, orientacion="vertical")
        assert lay.orientacion == "vertical"
        assert lay.page_h > lay.page_w
        assert "cajetin" in lay.zonas
        assert "panel_lateral" not in lay.zonas
        cj = lay.cajetin()
        rows = lay.resolver_cajetin({})
        assert rows
        # All cartouche rows stay in the lower half / below the map.
        _, my0, _, _ = lay.zona_mm("mapa_principal")
        assert max(r["y1"] for r in rows.values()) <= my0 + 1e-6 or (
            cj["top"] <= my0 + 1e-6
        )

    @pytest.mark.parametrize("template", HORIZONTAL_TEMPLATES)
    def test_orientacion_por_defecto_horizontal(self, template):
        lay = Layout.cargar(template, "A4")
        assert lay.orientacion == "apaisado"
        assert lay.page_w > lay.page_h

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_verticales_por_defecto_son_verticales(self, template):
        lay = Layout.cargar(template, "A4")
        assert lay.orientacion == "vertical"
        assert lay.page_h > lay.page_w
        assert "cajetin" in lay.zonas
        assert "panel_lateral" not in lay.zonas
        with pytest.raises(LayoutError):
            Layout.cargar(template, "A4", orientacion="horizontal")

    @pytest.mark.parametrize("formato", FORMATS)
    def test_poster_proporcion_tres_cuartos_un_cuarto(self, formato):
        lay = Layout.cargar("poster", formato, orientacion="horizontal")
        mx0, _, mx1, _ = lay.zona_mm("mapa_principal")
        panel = lay.zonas["panel_lateral"]
        assert mx1 - mx0 == pytest.approx(panel["w"] * 3.0, rel=1e-3)
        assert panel["h"] > panel["w"]

    def test_poster_panel_izquierda(self):
        der = Layout.cargar("poster", "A4", orientacion="horizontal")
        izq = Layout.cargar(
            "poster", "A4", orientacion="horizontal", panel_pos="left"
        )
        assert izq.zonas["mapa_principal"]["x"] > der.zonas["mapa_principal"]["x"]
        _assert_layout_clean(izq)

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_verticales_cajetin_siempre_abajo(self, template):
        lay = Layout.cargar(template, "A4")
        assert "panel_lateral" not in lay.zonas
        caj = lay.cajetin()
        filas = lay.resolver_cajetin({})
        _, my0, _, my1 = lay.zona_mm("mapa_principal")
        # Map occupies the upper area and the cartouche sits in the bottom.
        assert (my1 - my0) > 0.30 * lay.page_h
        assert caj["bottom"] <= lay.margen + 1e-6
        assert max(r["y1"] for r in filas.values()) <= my0 + 1e-6

    def test_todos_los_bloques_desactivados_expanden_mapa(self):
        off = Bloques(
            titulo=False, subtitulo=False, empresa=False, leyenda=False,
            situacion=False, escala=False, norte=False, datos=False,
            fuentes=False, notas=False, logo=False,
        )
        lay_norm = Layout.cargar("normalized", "A4", bloques=off)
        _, my0, _, my1 = lay_norm.zona_mm("mapa_principal")
        base = Layout.cargar("normalized", "A4").zona_mm("mapa_principal")
        assert (my1 - my0) > (base[3] - base[1])
        assert "cajetin" not in lay_norm.zonas
        lay_poster = Layout.cargar("poster", "A4", bloques=off)
        mx0, _, mx1, _ = lay_poster.zona_mm("mapa_principal")
        base_p = Layout.cargar("poster", "A4").zona_mm("mapa_principal")
        assert (mx1 - mx0) > (base_p[2] - base_p[0])
        assert "panel_lateral" not in lay_poster.zonas
        lay_def = Layout.cargar("default", "A4", bloques=off)
        assert "banda_titulo" not in lay_def.zonas
        _assert_layout_clean(lay_def)
        for template in VERTICAL_TEMPLATES:
            base_v = Layout.cargar(template, "A4").zona_mm("mapa_principal")
            lay_v = Layout.cargar(template, "A4", bloques=off)
            _, v0, _, v1 = lay_v.zona_mm("mapa_principal")
            assert "cajetin" not in lay_v.zonas
            assert (v1 - v0) > (base_v[3] - base_v[1])
            assert lay_v.zonas["mapa_principal"]["h"] == pytest.approx(
                lay_v.page_h - 2 * lay_v.margen, abs=1e-6
            )
            _assert_layout_clean(lay_v)

    def test_titulo_desactivado_expande_mapa_normalizado(self):
        base = Layout.cargar("normalized", "A4").zona_mm("mapa_principal")
        sin = Layout.cargar(
            "normalized", "A4", bloques={"titulo": False, "subtitulo": False,
                                          "empresa": False}
        ).zona_mm("mapa_principal")
        assert (sin[3] - sin[1]) > (base[3] - base[1])

    def test_bloques_dict_alias_y_desconocido(self):
        lay = Layout.cargar(
            "normalized", "A4", bloques={"legend": False, "situation": False}
        )
        filas = lay.resolver_cajetin({})
        assert "leyenda" not in filas and "situacion" not in filas
        with pytest.raises(LayoutError):
            Layout.cargar("normalized", "A4", bloques={"inventado": False})

    @pytest.mark.parametrize("template", TEMPLATES)
    def test_leyenda_desactivada_libera_espacio(self, template):
        base = _assert_layout_clean(
            Layout.cargar(template, "A4", contenido={"n_leyenda": 12})
        )
        sin = _assert_layout_clean(
            Layout.cargar(
                template, "A4", bloques={"leyenda": False},
                contenido={"n_leyenda": 12},
            )
        )
        assert "leyenda" not in sin
        if template == "normalized":
            # The other columns share the full width of the sheet.
            ancho_base = sum(
                f["w"] for rid, f in base.items()
                if rid in ("datos", "situacion")
            )
            ancho_sin = sum(
                f["w"] for rid, f in sin.items()
                if rid in ("datos", "situacion")
            )
            assert ancho_sin > ancho_base
        elif template == "poster":
            if "situacion" in base and "situacion" in sin:
                assert sin["situacion"]["h"] >= base["situacion"]["h"]

    def test_margen_encuadernacion(self):
        base = Layout.cargar("normalized", "A4")
        enc = Layout.cargar(
            "normalized", "A4", margen_encuadernacion=10.0
        )
        assert enc.zonas["mapa_principal"]["x"] == pytest.approx(
            base.zonas["mapa_principal"]["x"] + 10.0
        )
        assert enc.zonas["mapa_principal"]["w"] == pytest.approx(
            base.zonas["mapa_principal"]["w"] - 10.0
        )
        assert (
            enc.zonas["mapa_principal"]["x"]
            + enc.zonas["mapa_principal"]["w"]
        ) == pytest.approx(
            base.zonas["mapa_principal"]["x"]
            + base.zonas["mapa_principal"]["w"]
        )

    def test_validaciones_de_entrada(self):
        with pytest.raises(LayoutError):
            Layout.cargar("normalized", "A4", orientacion="diagonal")
        with pytest.raises(LayoutError):
            Layout.cargar("normalized", "A5")
        with pytest.raises(LayoutError):
            Layout.cargar("poster", "A4", panel_pos="arriba")
        with pytest.raises(LayoutError):
            Layout.cargar("normalized", "A4", margen_encuadernacion=-1)
        with pytest.raises(LayoutError):
            Layout.cargar("normalized", "A4", margen_encuadernacion=500)


class TestDynamicLegend:
    @pytest.mark.parametrize("n", [1, 2, 8, 20, 60, 150])
    @pytest.mark.parametrize("ancho,alto", [(60.0, 60.0), (130.0, 45.0),
                                            (45.0, 120.0)])
    def test_plan_no_desborda_y_conserva_filas(self, n, ancho, alto):
        plan = planificar_leyenda(
            n, ancho_panel=ancho, alto_panel=alto, typ=1.0,
            ancho_etiqueta=35.0, tolerante=True,
        )
        assert 1 <= plan.n_cols <= 4
        assert plan.visibles + plan.extra == n
        assert plan.paso >= MIN_ROW_MM - 1e-6
        assert plan.col_w > 0
        assert plan.alto_usado <= alto + 1e-6

    def test_mas_filas_usan_mas_columnas_o_mas_alto(self):
        p_peq = planificar_leyenda(
            8, ancho_panel=130.0, alto_panel=45.0, typ=1.0, tolerante=True
        )
        p_gr = planificar_leyenda(
            40, ancho_panel=130.0, alto_panel=45.0, typ=1.0, tolerante=True
        )
        assert p_gr.n_cols >= p_peq.n_cols
        assert p_gr.visibles + p_gr.extra == 40
        assert p_gr.alto_usado >= p_peq.alto_usado - 1e-6

    def test_etiquetas_largas_aumentan_ancho_minimo(self):
        corto = planificar_leyenda(
            20, ancho_panel=140.0, alto_panel=45.0, typ=1.0,
            ancho_etiqueta=5.0, tolerante=True, max_cols=4,
        )
        largo = planificar_leyenda(
            20, ancho_panel=140.0, alto_panel=45.0, typ=1.0,
            ancho_etiqueta=120.0, tolerante=True, max_cols=4,
        )
        assert largo.col_w >= corto.col_w - 1e-6
        assert largo.n_cols <= corto.n_cols + 1

    def test_ancho_rango_evita_columnas_demasiado_estrechas(self):
        plan = planificar_leyenda(
            36, ancho_panel=42.0, alto_panel=100.0, typ=1.0,
            ancho_etiqueta=80.0, ancho_rango=14.0, tolerante=True,
        )
        assert plan.n_cols == 1
        assert plan.col_w == pytest.approx(36.0)
        assert plan.visibles + plan.extra == 36

    def test_extremo_trunca_con_resumen(self):
        lay = Layout.cargar(
            "poster", "A4", orientacion="horizontal",
            contenido=CONTENIDO_ESTRES,
        )
        fila = next(
            f for f in lay.cajetin()["filas"] if f["id"] == "leyenda"
        )
        plan = fila["extra"]["plan"]
        assert plan["visibles"] + plan["extra"] == 60
        assert plan["visibles"] >= 1


class TestEditableBlocks:
    def test_qr_eliminado_de_la_api(self):
        assert not hasattr(Bloques(), "qr")
        assert not hasattr(CartoMap(), "qr_texto")
        with pytest.raises(ValueError, match="Bloque desconocido"):
            Bloques.desde({"qr": True})

    def test_logo_monograma_y_notas(self):
        lay = Layout.cargar("poster", "A4")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zona = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 14, "w": 60, "h": 14,
                "borde": False, "fondo": False,
            }
            m = CartoMap(empresa="CartoCanvas S.L.", fecha="24/12/2026")
            m._dibujar_logo(fig, lay, zona, m.estilo)
            assert fig.axes[-1].texts
            zona_n = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 30, "w": 60, "h": 30,
                "borde": False, "fondo": False, "titulo": "NOTAS",
                "extra": {"inicio": 7.2, "largo_fila": 3.7},
            }
            m2 = CartoMap(notas="Una nota de prueba " * 20)
            m2._dibujar_notas(fig, lay, zona_n, m2.estilo)
            assert fig.axes[-1].texts
        finally:
            plt.close(fig)

    def test_logo_imagen_recorta_padding_transparente(self, tmp_path):
        from PIL import Image

        # Wide visible mark inside a square transparent canvas.
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        for x in range(20, 180):
            for y in range(90, 110):
                im.putpixel((x, y), (40, 80, 60, 255))
        ruta = tmp_path / "logo_padded.png"
        im.save(ruta)

        lay = Layout.cargar("poster", "A4")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zona = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 14, "w": 60, "h": 14,
                "borde": False, "fondo": False,
            }
            m = CartoMap(logo=str(ruta), empresa="Empresa")
            m._dibujar_logo(fig, lay, zona, m.estilo)
            extent = fig.axes[-1].images[0].get_extent()
            # Aspect ratio 160:20 must drive the width (~22 mm cap).
            assert (extent[1] - extent[0]) > 15.0
        finally:
            plt.close(fig)

    def test_barra_escala_nunca_sale_del_ancho(self):
        fig = plt.figure(figsize=(4, 2))
        try:
            ax = fig.add_subplot(111)
            barra_escala(
                ax, 14, 5, 20_000, ancho_max_mm=30, izquierda=True, factor=1.0
            )
            anchos = [
                p.get_width() for p in ax.patches
            ]
            assert 4 * max(anchos) <= 30.0 + 1e-6
        finally:
            plt.close(fig)


class TestExportar:
    def test_pdf_y_png_a_dpi_configurado(self, tmp_path):
        fig = plt.figure(figsize=(4, 2), dpi=100)
        try:
            pdf = tmp_path / "salida.pdf"
            png = tmp_path / "salida_png.png"
            r_pdf, r_png = exportar(
                fig, str(pdf), dpi=100, salida_png=str(png),
                metadata={"Title": "Prueba"},
            )
            assert r_pdf == str(pdf) and r_png == str(png)
            assert pdf.read_bytes().startswith(b"%PDF")
            from PIL import Image

            with Image.open(png) as im:
                assert im.size == (400, 200)
        finally:
            plt.close(fig)

    def test_png_por_defecto_misma_resolucion_que_dpi(self, tmp_path):
        fig = plt.figure(figsize=(2, 1), dpi=300)
        try:
            _r_pdf, r_png = exportar(fig, str(tmp_path / "a.pdf"), dpi=150)
            from PIL import Image

            with Image.open(r_png) as im:
                assert im.size == (300, 150)
        finally:
            plt.close(fig)

    def test_barra_escala_etiquetas_sin_solape(self):
        casos = [
            (12_500, 52.0, 1.0),
            (20_000, 60.0, 1.0),
            (15_000, 100.0, 1.2),
            (5_000, 40.0, 1.0),
            (100_000, 60.0, 1.0),
            (8_000_000, 60.0, 1.0),
        ]
        for escala, ancho_max, factor in casos:
            fig = plt.figure(figsize=(6, 3), dpi=150)
            try:
                ax = fig.add_subplot(111)
                ax.set_xlim(0, 110)
                ax.set_ylim(0, 40)
                barra_escala(
                    ax, 10, 10, escala, ancho_max_mm=ancho_max,
                    izquierda=True, factor=factor,
                )
                fig.canvas.draw()
                anchos = [p.get_width() for p in ax.patches]
                assert 4 * max(anchos) <= ancho_max + 1e-6
                cajas = [
                    t.get_window_extent(fig.canvas.get_renderer())
                    for t in ax.texts
                ]
                for i, a in enumerate(cajas):
                    for b in cajas[i + 1:]:
                        assert (
                            a.x1 <= b.x0 + 0.5 or b.x1 <= a.x0 + 0.5
                        ), f"etiquetas solapadas a 1:{escala}"
            finally:
                plt.close(fig)

    def test_fuentes_se_ajustan_a_una_caja_compacta(self):
        lay = Layout.cargar("poster", "A4", orientacion="vertical")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zona = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 5, "w": 60, "h": 5,
                "borde": False, "fondo": False,
                "extra": {"max_lineas": 4},
            }
            m = CartoMap(fuente_datos="Fuente de datos muy extensa " * 12)
            m._dibujar_fuentes(fig, lay, zona, [], m.estilo)
            ax = fig.axes[-1]
            assert ax.texts
            for texto in ax.texts:
                assert 0.0 <= texto.get_position()[1] <= 5.0
        finally:
            plt.close(fig)

    def test_escala_numerica_junto_a_la_barra_y_fuera_de_datos(self):
        from cartocanvas.layout import Layout

        lay = Layout.cargar("normalized", "A4", orientacion="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            filas = lay.resolver_cajetin({})
            from pyproj import CRS

            m = CartoMap()
            m.crs_objetivo = CRS.from_epsg(25830)
            datos = m._filas_datos(
                15_000, m.crs_objetivo, (431000, 4093000, 432000, 4094000)
            )
            etiquetas = [k for k, _ in datos]
            assert "Escala" not in etiquetas and "Scale" not in etiquetas

            zona_ne = filas["norte_escala"]
            m._dibujar_norte_escala(
                fig, lay, zona_ne, 15_000, m.estilo, Bloques()
            )
            ax = fig.axes[-1]
            textos = [t.get_text() for t in ax.texts]
            assert any("1:15,000" in t for t in textos), textos
            assert any("Scale" in t or "Escala" in t for t in textos)
        finally:
            plt.close(fig)

    def test_datos_estandar_caben_sin_truncar_en_normalizado(self):
        from pyproj import CRS

        lay = Layout.cargar("normalized", "A4", orientacion="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zona = lay.resolver_cajetin({})["datos"]
            m = CartoMap(
                datos=[
                    Dato("Ámbito", "Vega de Granada"),
                    Dato("Provincia", "Granada"),
                    Dato("Municipios", "7"),
                    Dato("Fuente límites", "OpenStreetMap"),
                ],
                codigo_plano="CC-GR-2026-001",
                version="1.0",
                autor="CartoCanvas",
            )
            m.crs_objetivo = CRS.from_epsg(25830)
            m._dibujar_datos(
                fig, lay, zona, 15_000, m.crs_objetivo,
                (431000, 4093000, 432000, 4094000), None, m.estilo,
            )
            textos = [
                t.get_text() for t in fig.axes[-1].texts
                if t.get_text() != zona.get("titulo")
            ]
            assert len(textos) == 18  # 9 rows x label + value
            assert not any(t.startswith("…") for t in textos)
        finally:
            plt.close(fig)

    def test_estilo_titulo_configurable_y_por_defecto_poster(self):
        from matplotlib.colors import to_rgba

        from cartocanvas.styles import EstiloTitulo

        assert CartoMap()._estilo_titulo_efectivo() == EstiloTitulo()
        lay = Layout.cargar("poster", "A4", orientacion="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                titulo="Título de prueba",
                subtitulo="Subtítulo",
                empresa="CartoCanvas",
                fecha="24/12/2026",
                estilo_titulo=EstiloTitulo(
                    color_fondo="#112233",
                    opacidad_fondo=0.5,
                    color_texto="#FFEEDD",
                    color_subtitulo="#AABBCC",
                ),
            )
            m._dibujar_banda_titulo(
                fig, lay, m.estilo, m._estilo_titulo_efectivo()
            )
            fondos = [
                p for p in fig.patches
                if tuple(round(c, 3) for c in p.get_facecolor()[:3])
                == tuple(round(c, 3) for c in to_rgba("#112233")[:3])
            ]
            assert fondos and any(
                abs(p.get_alpha() - 0.5) < 1e-6 for p in fondos
            )
            colores_texto = [
                tuple(round(c, 3) for c in to_rgba(t.get_color())[:3])
                for t in fig.texts
            ]
            assert tuple(round(c, 3) for c in to_rgba("#FFEEDD")[:3]) in colores_texto
        finally:
            plt.close(fig)

    @pytest.mark.parametrize("template", TEMPLATES)
    def test_todos_los_titulos_usan_tarjeta_poster_por_defecto(self, template):
        from matplotlib.colors import to_rgba

        from cartocanvas.styles import Estilo

        orientacion = _orientacion_nativa(template)
        lay = Layout.cargar(
            template, "A4", orientacion=orientacion,
            contenido={"titulo": "Título", "subtitulo": "Subtítulo",
                       "empresa": "Empresa", "fecha": "24/12/2026"},
        )
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                titulo="Título", subtitulo="Subtítulo",
                empresa="Empresa", fecha="24/12/2026",
            )
            m._dibujar_banda_titulo(
                fig, lay, Estilo(), m._estilo_titulo_efectivo()
            )
            estilo = Estilo()
            navy = tuple(
                round(c, 3) for c in to_rgba(estilo.color_corporativo)[:3]
            )
            fondos = [
                p for p in fig.patches
                if tuple(round(c, 3) for c in p.get_facecolor()[:3]) == navy
            ]
            assert fondos and any(
                abs(p.get_alpha() - estilo.estilo_titulo.opacidad_fondo) < 1e-6
                for p in fondos
            )
            assert any(
                tuple(round(c, 3) for c in to_rgba(t.get_color())[:3]) == navy
                for t in fig.texts
            )
        finally:
            plt.close(fig)

    def test_poster_titulo_panel_subtitulo_con_rol_y_sin_desbordar(self):
        from cartocanvas.metrics import ancho_texto_mm

        lay = Layout.cargar(
            "poster", "A4", orientacion="horizontal",
            contenido={
                "titulo": "Estudio de erosión de suelos",
                "subtitulo": "Comarca de Granada · escenario actual",
                "empresa": "CartoCanvas S.L.",
                "fecha": "24/12/2026",
                "fuentes": "Modelo RUSLE 2026",
            },
        )
        zona = lay.zonas["banda_titulo"]
        lineas = zona["render"]["lineas"]
        subtitulos = [
            ln for ln in lineas if ln["size"] == pytest.approx(8.5)
        ]
        titulos = [ln for ln in lineas if ln["size"] == pytest.approx(15.0)]
        assert titulos and all(
            ln.get("rol") == "titulo" for ln in titulos
        )
        assert subtitulos and all(
            ln.get("rol") == "subtitulo" for ln in subtitulos
        )
        assert all(
            ln.get("weight") == "normal" for ln in subtitulos
        )
        ancho_util = zona["w"] - 6.0
        for linea in lineas:
            assert ancho_texto_mm(
                linea["texto"], linea["size"], FUENTE_CUERPO,
                weight=linea["weight"],
            ) <= ancho_util + 0.05

        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                titulo="Estudio de erosión de suelos",
                subtitulo="Comarca de Granada · escenario actual",
                empresa="CartoCanvas S.L.",
                fecha="24/12/2026",
            )
            m._dibujar_banda_titulo(
                fig, lay, m.estilo, m._estilo_titulo_efectivo()
            )
            from matplotlib.colors import to_rgba

            subs = [
                t for t in fig.texts
                if t.get_text() in {ln["texto"] for ln in subtitulos}
            ]
            assert subs
            assert all(t.get_fontweight() == "normal" for t in subs)
            muted = tuple(
                round(c, 3) for c in to_rgba(m.estilo.color_muted)[:3]
            )
            assert all(
                tuple(round(c, 3) for c in to_rgba(t.get_color())[:3])
                == muted
                for t in subs
            )
        finally:
            plt.close(fig)

    def test_poster_pocos_bloques_encoge_el_panel(self):
        off = Bloques(
            titulo=True, subtitulo=False, empresa=False, leyenda=True,
            situacion=False, escala=True, norte=False, datos=False,
            fuentes=False, notas=False, logo=False,
        )
        lay = Layout.cargar(
            "poster", "A4", orientacion="horizontal", bloques=off,
            contenido={"titulo": "Plano mínimo", "n_leyenda": 1},
        )
        panel = lay.zonas["panel_lateral"]
        assert panel["h"] < lay.page_h - 2 * lay.margen - 20.0
        _, my0, _, my1 = lay.zona_mm("mapa_principal")
        assert my1 - my0 == pytest.approx(
            lay.page_h - 2 * lay.margen, abs=1e-6
        )
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_vertical_pocos_bloques_expanden_mapa(self, template):
        off = Bloques(
            titulo=True, subtitulo=False, empresa=False, leyenda=True,
            situacion=False, escala=True, norte=False, datos=False,
            fuentes=False, notas=False, logo=False,
        )
        base = Layout.cargar(template, "A4")
        lay = Layout.cargar(
            template, "A4", bloques=off,
            contenido={"titulo": "Plano mínimo", "n_leyenda": 1},
        )
        _, my0, _, my1 = lay.zona_mm("mapa_principal")
        _, b0, _, b1 = base.zona_mm("mapa_principal")
        assert (my1 - my0) > (b1 - b0)
        assert lay.cajetin()["top"] <= my0
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("formato", FORMATS)
    def test_normalizado_horizontal_mapa_dos_tercios(self, formato):
        lay = Layout.cargar(
            "normalized", formato, orientacion="horizontal",
            contenido={
                "titulo": "Estudio de erosión de suelos",
                "subtitulo": "Comarca de Granada · escenario actual",
                "empresa": "CartoCanvas S.L.",
                "fecha": "24/12/2026",
                "n_leyenda": 2,
                "filas_leyenda": [
                    {"tipo": "gradiente", "colormap": "RdYlGn_r",
                     "rango": "0 - 100", "etiqueta": "RUSLE"},
                    {"tipo": "color", "relleno": "#1d4ed8",
                     "borde": "#1e3a8a", "etiqueta": "Zona de estudio"},
                ],
                "n_datos": 8,
                "notas": "Datos de ejemplo para revisión visual del plano.",
                "logo": True,
                "fuentes": "Fuente de datos: Modelo RUSLE 2026",
            },
        )
        _, my0, _, my1 = lay.zona_mm("mapa_principal")
        assert my1 - my0 == pytest.approx(lay.page_h * 2.0 / 3.0, abs=0.15)
        _assert_layout_clean(lay)

    def test_normalizado_minimo_compacta_la_banda(self):
        base = Layout.cargar(
            "normalized", "A4",
            contenido={"n_leyenda": 1, "n_datos": 0},
        )
        compacto = Layout.cargar(
            "normalized", "A4",
            bloques={
                "situacion": False, "datos": False, "norte": False,
                "fuentes": False, "subtitulo": False, "empresa": False,
                "notas": False, "logo": False,
            },
            contenido={"n_leyenda": 1, "n_datos": 0},
        )
        _, b0, _, b1 = base.zona_mm("mapa_principal")
        _, c0, _, c1 = compacto.zona_mm("mapa_principal")
        assert c1 - c0 > b1 - b0
        _assert_layout_clean(compacto)

    def test_margen_encuadernacion_en_render(self, hacer_tiff, tmp_path):
        import numpy as np

        from cartocanvas.styles import Clase, Leyenda, RasterPaleta

        datos = np.arange(64, dtype="float32").reshape(8, 8)
        ruta = hacer_tiff(datos, (0, 0, 4000, 4000))
        plano = CartoMap(
            salida=str(tmp_path / "encuadernado.pdf"),
            titulo="Plano encuadernado",
            leyenda=Leyenda(entradas=[
                RasterPaleta(str(ruta), clases=[Clase(0, 64)])
            ]),
            capas_principales=[], capas_situacion=[],
            layout="normalized", formato="A4", orientacion="horizontal",
            margen_encuadernacion=10.0, dpi=72,
        )
        ruta_pdf = plano.generar()
        assert (tmp_path / "encuadernado.pdf").exists()
        assert ruta_pdf.endswith(".pdf")
        assert math.isclose(
            plano._layout.zonas["mapa_principal"]["x"], 17.0
        )
