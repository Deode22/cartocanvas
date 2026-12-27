"""Tests for the responsive template engine and switchable blocks."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest

from cartocanvas.canvas import CartoMap, DataRow
from cartocanvas.defaults import BODY_FONT
from cartocanvas.exceptions import LayoutError
from cartocanvas.export import export_map
from cartocanvas.layout import Layout, scale_bar
from cartocanvas.legend import MIN_ROW_MM, plan_legend
from cartocanvas.styles import Blocks

VERTICAL_TEMPLATES = (
    "vertical_normalized", "vertical_poster", "vertical_commercial",
)
HORIZONTAL_TEMPLATES = ("default", "normalized", "poster")
TEMPLATES = HORIZONTAL_TEMPLATES + VERTICAL_TEMPLATES
FORMATS = ("A4", "A3")
ORIENTATIONS = ("horizontal", "vertical")


def _native_orientation(template: str) -> str:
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


def _overlaps(a: dict, b: dict) -> bool:
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return ox > 1e-6 and oy > 1e-6


def _assert_layout_clean(lay: Layout, rows: dict | None = None) -> dict:
    if rows is None:
        rows = lay.resolve_title_block({}) if "cajetin" in lay.zones else {}
    for rid, r in rows.items():
        assert r["h"] > 0, rid
        assert r["x0"] >= -1e-6, rid
        assert r["y0"] >= -1e-6, rid
        assert r["x1"] <= lay.page_w + 1e-6, rid
        assert r["y1"] <= lay.page_h + 1e-6, rid
    items = list(rows.items())
    for i, (ida, a) in enumerate(items):
        for idb, b in items[i + 1:]:
            assert not _overlaps(a, b), f"{ida} solapa {idb}"
    mx0, my0, mx1, my1 = lay.zone_mm("mapa_principal")
    assert mx1 > mx0 and my1 > my0
    for name in ("banda_titulo", "panel_lateral"):
        z = lay.zones.get(name)
        if z:
            zone = {
                "x0": z["x"], "y0": z["y"], "x1": z["x"] + z["w"],
                "y1": z["y"] + z["h"],
            }
            assert not _overlaps(
                {"x0": mx0, "y0": my0, "x1": mx1, "y1": my1}, zone
            ), f"mapa solapa {name}"
    return rows


class TestTemplatesMatrix:
    @pytest.mark.parametrize("template", TEMPLATES)
    @pytest.mark.parametrize("format", FORMATS)
    def test_estres_sin_desbordes_ni_solapes(self, template, format):
        orientation = _native_orientation(template)
        lay = Layout.load(
            template, format, orientation=orientation,
            content=CONTENIDO_ESTRES,
        )
        assert lay.orientation == (
            "apaisado" if orientation == "horizontal" else "vertical"
        )
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("template", HORIZONTAL_TEMPLATES)
    @pytest.mark.parametrize("format", FORMATS)
    def test_legacy_vertical_redirige_a_familia_vertical(self, template, format):
        lay = Layout.load(template, format, orientation="vertical")
        assert lay.orientation == "vertical"
        assert lay.page_h > lay.page_w
        assert "cajetin" in lay.zones
        assert "panel_lateral" not in lay.zones
        cj = lay.title_block()
        rows = lay.resolve_title_block({})
        assert rows
        # All cartouche rows stay in the lower half / below the map.
        _, my0, _, _ = lay.zone_mm("mapa_principal")
        assert max(r["y1"] for r in rows.values()) <= my0 + 1e-6 or (
            cj["top"] <= my0 + 1e-6
        )

    @pytest.mark.parametrize("template", HORIZONTAL_TEMPLATES)
    def test_orientacion_por_defecto_horizontal(self, template):
        lay = Layout.load(template, "A4")
        assert lay.orientation == "apaisado"
        assert lay.page_w > lay.page_h

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_verticales_por_defecto_son_verticales(self, template):
        lay = Layout.load(template, "A4")
        assert lay.orientation == "vertical"
        assert lay.page_h > lay.page_w
        assert "cajetin" in lay.zones
        assert "panel_lateral" not in lay.zones
        with pytest.raises(LayoutError):
            Layout.load(template, "A4", orientation="horizontal")

    @pytest.mark.parametrize("format", FORMATS)
    def test_poster_proporcion_tres_cuartos_un_cuarto(self, format):
        lay = Layout.load("poster", format, orientation="horizontal")
        mx0, _, mx1, _ = lay.zone_mm("mapa_principal")
        panel = lay.zones["panel_lateral"]
        assert mx1 - mx0 == pytest.approx(panel["w"] * 3.0, rel=1e-3)
        assert panel["h"] > panel["w"]

    def test_poster_panel_izquierda(self):
        der = Layout.load("poster", "A4", orientation="horizontal")
        izq = Layout.load(
            "poster", "A4", orientation="horizontal", panel_position="left"
        )
        assert izq.zones["mapa_principal"]["x"] > der.zones["mapa_principal"]["x"]
        _assert_layout_clean(izq)

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_verticales_cajetin_siempre_abajo(self, template):
        lay = Layout.load(template, "A4")
        assert "panel_lateral" not in lay.zones
        caj = lay.title_block()
        rows = lay.resolve_title_block({})
        _, my0, _, my1 = lay.zone_mm("mapa_principal")
        # Map occupies the upper area and the cartouche sits in the bottom.
        assert (my1 - my0) > 0.30 * lay.page_h
        assert caj["bottom"] <= lay.margin + 1e-6
        assert max(r["y1"] for r in rows.values()) <= my0 + 1e-6

    def test_todos_los_bloques_desactivados_expanden_mapa(self):
        off = Blocks(
            title=False, subtitle=False, company=False, legend=False,
            locator=False, scale=False, north=False, metadata=False,
            sources=False, notes=False, logo=False,
        )
        lay_norm = Layout.load("normalized", "A4", blocks=off)
        _, my0, _, my1 = lay_norm.zone_mm("mapa_principal")
        base = Layout.load("normalized", "A4").zone_mm("mapa_principal")
        assert (my1 - my0) > (base[3] - base[1])
        assert "cajetin" not in lay_norm.zones
        lay_poster = Layout.load("poster", "A4", blocks=off)
        mx0, _, mx1, _ = lay_poster.zone_mm("mapa_principal")
        base_p = Layout.load("poster", "A4").zone_mm("mapa_principal")
        assert (mx1 - mx0) > (base_p[2] - base_p[0])
        assert "panel_lateral" not in lay_poster.zones
        lay_def = Layout.load("default", "A4", blocks=off)
        assert "banda_titulo" not in lay_def.zones
        _assert_layout_clean(lay_def)
        for template in VERTICAL_TEMPLATES:
            base_v = Layout.load(template, "A4").zone_mm("mapa_principal")
            lay_v = Layout.load(template, "A4", blocks=off)
            _, v0, _, v1 = lay_v.zone_mm("mapa_principal")
            assert "cajetin" not in lay_v.zones
            assert (v1 - v0) > (base_v[3] - base_v[1])
            assert lay_v.zones["mapa_principal"]["h"] == pytest.approx(
                lay_v.page_h - 2 * lay_v.margin, abs=1e-6
            )
            _assert_layout_clean(lay_v)

    def test_titulo_desactivado_expande_mapa_normalizado(self):
        base = Layout.load("normalized", "A4").zone_mm("mapa_principal")
        sin = Layout.load(
            "normalized", "A4", blocks={"titulo": False, "subtitulo": False,
                                          "empresa": False}
        ).zone_mm("mapa_principal")
        assert (sin[3] - sin[1]) > (base[3] - base[1])

    def test_bloques_dict_alias_y_desconocido(self):
        lay = Layout.load(
            "normalized", "A4", blocks={"leyenda": False, "situation": False}
        )
        rows = lay.resolve_title_block({})
        assert "leyenda" not in rows and "situacion" not in rows
        with pytest.raises(LayoutError):
            Layout.load("normalized", "A4", blocks={"inventado": False})

    @pytest.mark.parametrize("template", TEMPLATES)
    def test_leyenda_desactivada_libera_espacio(self, template):
        base = _assert_layout_clean(
            Layout.load(template, "A4", content={"n_leyenda": 12})
        )
        sin = _assert_layout_clean(
            Layout.load(
                template, "A4", blocks={"leyenda": False},
                content={"n_leyenda": 12},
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
        base = Layout.load("normalized", "A4")
        enc = Layout.load(
            "normalized", "A4", binding_margin=10.0
        )
        assert enc.zones["mapa_principal"]["x"] == pytest.approx(
            base.zones["mapa_principal"]["x"] + 10.0
        )
        assert enc.zones["mapa_principal"]["w"] == pytest.approx(
            base.zones["mapa_principal"]["w"] - 10.0
        )
        assert (
            enc.zones["mapa_principal"]["x"]
            + enc.zones["mapa_principal"]["w"]
        ) == pytest.approx(
            base.zones["mapa_principal"]["x"]
            + base.zones["mapa_principal"]["w"]
        )

    def test_validaciones_de_entrada(self):
        with pytest.raises(LayoutError):
            Layout.load("normalized", "A4", orientation="diagonal")
        with pytest.raises(LayoutError):
            Layout.load("normalized", "A5")
        with pytest.raises(LayoutError):
            Layout.load("poster", "A4", panel_position="arriba")
        with pytest.raises(LayoutError):
            Layout.load("normalized", "A4", binding_margin=-1)
        with pytest.raises(LayoutError):
            Layout.load("normalized", "A4", binding_margin=500)


class TestDynamicLegend:
    @pytest.mark.parametrize("n", [1, 2, 8, 20, 60, 150])
    @pytest.mark.parametrize("ancho,alto", [(60.0, 60.0), (130.0, 45.0),
                                            (45.0, 120.0)])
    def test_plan_no_desborda_y_conserva_filas(self, n, ancho, alto):
        plan = plan_legend(
            n, panel_width=ancho, panel_height=alto, typ=1.0,
            label_width=35.0, tolerant=True,
        )
        assert 1 <= plan.columns <= 4
        assert plan.visible + plan.extra == n
        assert plan.pitch >= MIN_ROW_MM - 1e-6
        assert plan.column_width > 0
        assert plan.used_height <= alto + 1e-6

    def test_mas_filas_usan_mas_columnas_o_mas_alto(self):
        p_peq = plan_legend(
            8, panel_width=130.0, panel_height=45.0, typ=1.0, tolerant=True
        )
        p_gr = plan_legend(
            40, panel_width=130.0, panel_height=45.0, typ=1.0, tolerant=True
        )
        assert p_gr.columns >= p_peq.columns
        assert p_gr.visible + p_gr.extra == 40
        assert p_gr.used_height >= p_peq.used_height - 1e-6

    def test_etiquetas_largas_aumentan_ancho_minimo(self):
        corto = plan_legend(
            20, panel_width=140.0, panel_height=45.0, typ=1.0,
            label_width=5.0, tolerant=True, max_cols=4,
        )
        largo = plan_legend(
            20, panel_width=140.0, panel_height=45.0, typ=1.0,
            label_width=120.0, tolerant=True, max_cols=4,
        )
        assert largo.column_width >= corto.column_width - 1e-6
        assert largo.columns <= corto.columns + 1

    def test_ancho_rango_evita_columnas_demasiado_estrechas(self):
        plan = plan_legend(
            36, panel_width=42.0, panel_height=100.0, typ=1.0,
            label_width=80.0, range_width=14.0, tolerant=True,
        )
        assert plan.columns == 1
        assert plan.column_width == pytest.approx(36.0)
        assert plan.visible + plan.extra == 36

    def test_extremo_trunca_con_resumen(self):
        lay = Layout.load(
            "poster", "A4", orientation="horizontal",
            content=CONTENIDO_ESTRES,
        )
        row = next(
            f for f in lay.title_block()["filas"] if f["id"] == "leyenda"
        )
        plan = row["extra"]["plan"]
        assert plan["visibles"] + plan["extra"] == 60
        assert plan["visibles"] >= 1


class TestEditableBlocks:
    def test_qr_eliminado_de_la_api(self):
        assert not hasattr(Blocks(), "qr")
        assert not hasattr(CartoMap(), "qr_texto")
        with pytest.raises(ValueError, match="Bloque desconocido"):
            Blocks.from_value({"qr": True})

    def test_logo_monograma_y_notas(self):
        lay = Layout.load("poster", "A4")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zone = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 14, "w": 60, "h": 14,
                "borde": False, "fondo": False,
            }
            m = CartoMap(company="CartoCanvas S.L.", date="24/12/2026")
            m._draw_logo(fig, lay, zone, m.style)
            assert fig.axes[-1].texts
            zona_n = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 30, "w": 60, "h": 30,
                "borde": False, "fondo": False, "titulo": "NOTAS",
                "extra": {"inicio": 7.2, "largo_fila": 3.7},
            }
            m2 = CartoMap(notes="Una nota de prueba " * 20)
            m2._draw_notes(fig, lay, zona_n, m2.style)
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
        path = tmp_path / "logo_padded.png"
        im.save(path)

        lay = Layout.load("poster", "A4")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zone = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 14, "w": 60, "h": 14,
                "borde": False, "fondo": False,
            }
            m = CartoMap(logo=str(path), company="Empresa")
            m._draw_logo(fig, lay, zone, m.style)
            extent = fig.axes[-1].images[0].get_extent()
            # Aspect ratio 160:20 must drive the width (~22 mm cap).
            assert (extent[1] - extent[0]) > 15.0
        finally:
            plt.close(fig)

    def test_barra_escala_nunca_sale_del_ancho(self):
        fig = plt.figure(figsize=(4, 2))
        try:
            ax = fig.add_subplot(111)
            scale_bar(
                ax, 14, 5, 20_000, max_width_mm=30, left_aligned=True, factor=1.0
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
            r_pdf, r_png = export_map(
                fig, str(pdf), dpi=100, output_png=str(png),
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
            _r_pdf, r_png = export_map(fig, str(tmp_path / "a.pdf"), dpi=150)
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
        for scale, ancho_max, factor in casos:
            fig = plt.figure(figsize=(6, 3), dpi=150)
            try:
                ax = fig.add_subplot(111)
                ax.set_xlim(0, 110)
                ax.set_ylim(0, 40)
                scale_bar(
                    ax, 10, 10, scale, max_width_mm=ancho_max,
                    left_aligned=True, factor=factor,
                )
                fig.canvas.draw()
                anchos = [p.get_width() for p in ax.patches]
                assert 4 * max(anchos) <= ancho_max + 1e-6
                boxes = [
                    t.get_window_extent(fig.canvas.get_renderer())
                    for t in ax.texts
                ]
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        assert (
                            a.x1 <= b.x0 + 0.5 or b.x1 <= a.x0 + 0.5
                        ), f"etiquetas solapadas a 1:{scale}"
            finally:
                plt.close(fig)

    def test_fuentes_se_ajustan_a_una_caja_compacta(self):
        lay = Layout.load("poster", "A4", orientation="vertical")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zone = {
                "x0": 0, "y0": 0, "x1": 60, "y1": 5, "w": 60, "h": 5,
                "borde": False, "fondo": False,
                "extra": {"max_lineas": 4},
            }
            m = CartoMap(data_source="Fuente de datos muy extensa " * 12)
            m._draw_sources(fig, lay, zone, [], m.style)
            ax = fig.axes[-1]
            assert ax.texts
            for text in ax.texts:
                assert 0.0 <= text.get_position()[1] <= 5.0
        finally:
            plt.close(fig)

    def test_escala_numerica_junto_a_la_barra_y_fuera_de_datos(self):
        from cartocanvas.layout import Layout

        lay = Layout.load("normalized", "A4", orientation="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            rows = lay.resolve_title_block({})
            from pyproj import CRS

            m = CartoMap()
            m.target_crs = CRS.from_epsg(25830)
            metadata = m._data_rows(
                15_000, m.target_crs, (431000, 4093000, 432000, 4094000)
            )
            labels = [k for k, _ in metadata]
            assert "Escala" not in labels and "Scale" not in labels

            zona_ne = rows["norte_escala"]
            m._draw_north_and_scale(
                fig, lay, zona_ne, 15_000, m.style, Blocks()
            )
            ax = fig.axes[-1]
            textos = [t.get_text() for t in ax.texts]
            assert any("1:15,000" in t for t in textos), textos
            assert any("Scale" in t or "Escala" in t for t in textos)
        finally:
            plt.close(fig)

    def test_datos_estandar_caben_sin_truncar_en_normalizado(self):
        from pyproj import CRS

        lay = Layout.load("normalized", "A4", orientation="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            zone = lay.resolve_title_block({})["datos"]
            m = CartoMap(
                metadata=[
                    DataRow("Ámbito", "Vega de Granada"),
                    DataRow("Provincia", "Granada"),
                    DataRow("Municipios", "7"),
                    DataRow("Fuente límites", "OpenStreetMap"),
                ],
                drawing_code="CC-GR-2026-001",
                version="1.0",
                author="CartoCanvas",
            )
            m.target_crs = CRS.from_epsg(25830)
            m._draw_data(
                fig, lay, zone, 15_000, m.target_crs,
                (431000, 4093000, 432000, 4094000), None, m.style,
            )
            textos = [
                t.get_text() for t in fig.axes[-1].texts
                if t.get_text() != zone.get("titulo")
            ]
            assert len(textos) == 18  # 9 rows x label + value
            assert not any(t.startswith("…") for t in textos)
        finally:
            plt.close(fig)

    def test_estilo_titulo_configurable_y_por_defecto_poster(self):
        from matplotlib.colors import to_rgba

        from cartocanvas.styles import TitleStyle

        assert CartoMap()._effective_title_style() == TitleStyle()
        lay = Layout.load("poster", "A4", orientation="horizontal")
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                title="Título de prueba",
                subtitle="Subtítulo",
                company="CartoCanvas",
                date="24/12/2026",
                title_style=TitleStyle(
                    background_color="#112233",
                    background_opacity=0.5,
                    text_color="#FFEEDD",
                    subtitle_color="#AABBCC",
                ),
            )
            m._draw_title_band(
                fig, lay, m.style, m._effective_title_style()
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

        from cartocanvas.styles import Style

        orientation = _native_orientation(template)
        lay = Layout.load(
            template, "A4", orientation=orientation,
            content={"titulo": "Título", "subtitulo": "Subtítulo",
                       "empresa": "Empresa", "fecha": "24/12/2026"},
        )
        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                title="Título", subtitle="Subtítulo",
                company="Empresa", date="24/12/2026",
            )
            m._draw_title_band(
                fig, lay, Style(), m._effective_title_style()
            )
            style = Style()
            navy = tuple(
                round(c, 3) for c in to_rgba(style.corporate_color)[:3]
            )
            fondos = [
                p for p in fig.patches
                if tuple(round(c, 3) for c in p.get_facecolor()[:3]) == navy
            ]
            assert fondos and any(
                abs(p.get_alpha() - style.title_style.background_opacity) < 1e-6
                for p in fondos
            )
            assert any(
                tuple(round(c, 3) for c in to_rgba(t.get_color())[:3]) == navy
                for t in fig.texts
            )
        finally:
            plt.close(fig)

    def test_poster_titulo_panel_subtitulo_con_rol_y_sin_desbordar(self):
        from cartocanvas.metrics import text_width_mm

        lay = Layout.load(
            "poster", "A4", orientation="horizontal",
            content={
                "titulo": "Estudio de erosión de suelos",
                "subtitulo": "Comarca de Granada · escenario actual",
                "empresa": "CartoCanvas S.L.",
                "fecha": "24/12/2026",
                "fuentes": "Modelo RUSLE 2026",
            },
        )
        zone = lay.zones["banda_titulo"]
        lines = zone["render"]["lineas"]
        subtitles = [
            ln for ln in lines if ln["size"] == pytest.approx(8.5)
        ]
        titles = [ln for ln in lines if ln["size"] == pytest.approx(15.0)]
        assert titles and all(
            ln.get("rol") == "titulo" for ln in titles
        )
        assert subtitles and all(
            ln.get("rol") == "subtitulo" for ln in subtitles
        )
        assert all(
            ln.get("weight") == "normal" for ln in subtitles
        )
        ancho_util = zone["w"] - 6.0
        for line in lines:
            assert text_width_mm(
                line["texto"], line["size"], BODY_FONT,
                weight=line["weight"],
            ) <= ancho_util + 0.05

        fig = plt.figure(figsize=(8, 6))
        try:
            fig.cc_layout = lay
            m = CartoMap(
                title="Estudio de erosión de suelos",
                subtitle="Comarca de Granada · escenario actual",
                company="CartoCanvas S.L.",
                date="24/12/2026",
            )
            m._draw_title_band(
                fig, lay, m.style, m._effective_title_style()
            )
            from matplotlib.colors import to_rgba

            subs = [
                t for t in fig.texts
                if t.get_text() in {ln["texto"] for ln in subtitles}
            ]
            assert subs
            assert all(t.get_fontweight() == "normal" for t in subs)
            muted = tuple(
                round(c, 3) for c in to_rgba(m.style.muted_color)[:3]
            )
            assert all(
                tuple(round(c, 3) for c in to_rgba(t.get_color())[:3])
                == muted
                for t in subs
            )
        finally:
            plt.close(fig)

    def test_poster_pocos_bloques_encoge_el_panel(self):
        off = Blocks(
            title=True, subtitle=False, company=False, legend=True,
            locator=False, scale=True, north=False, metadata=False,
            sources=False, notes=False, logo=False,
        )
        lay = Layout.load(
            "poster", "A4", orientation="horizontal", blocks=off,
            content={"titulo": "Plano mínimo", "n_leyenda": 1},
        )
        panel = lay.zones["panel_lateral"]
        assert panel["h"] < lay.page_h - 2 * lay.margin - 20.0
        _, my0, _, my1 = lay.zone_mm("mapa_principal")
        assert my1 - my0 == pytest.approx(
            lay.page_h - 2 * lay.margin, abs=1e-6
        )
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("template", VERTICAL_TEMPLATES)
    def test_vertical_pocos_bloques_expanden_mapa(self, template):
        off = Blocks(
            title=True, subtitle=False, company=False, legend=True,
            locator=False, scale=True, north=False, metadata=False,
            sources=False, notes=False, logo=False,
        )
        base = Layout.load(template, "A4")
        lay = Layout.load(
            template, "A4", blocks=off,
            content={"titulo": "Plano mínimo", "n_leyenda": 1},
        )
        _, my0, _, my1 = lay.zone_mm("mapa_principal")
        _, b0, _, b1 = base.zone_mm("mapa_principal")
        assert (my1 - my0) > (b1 - b0)
        assert lay.title_block()["top"] <= my0
        _assert_layout_clean(lay)

    @pytest.mark.parametrize("format", FORMATS)
    def test_normalizado_horizontal_mapa_dos_tercios(self, format):
        lay = Layout.load(
            "normalized", format, orientation="horizontal",
            content={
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
        _, my0, _, my1 = lay.zone_mm("mapa_principal")
        assert my1 - my0 == pytest.approx(lay.page_h * 2.0 / 3.0, abs=0.15)
        _assert_layout_clean(lay)

    def test_normalizado_minimo_compacta_la_banda(self):
        base = Layout.load(
            "normalized", "A4",
            content={"n_leyenda": 1, "n_datos": 0},
        )
        compacto = Layout.load(
            "normalized", "A4",
            blocks={
                "situacion": False, "datos": False, "norte": False,
                "fuentes": False, "subtitulo": False, "empresa": False,
                "notas": False, "logo": False,
            },
            content={"n_leyenda": 1, "n_datos": 0},
        )
        _, b0, _, b1 = base.zone_mm("mapa_principal")
        _, c0, _, c1 = compacto.zone_mm("mapa_principal")
        assert c1 - c0 > b1 - b0
        _assert_layout_clean(compacto)

    def test_margen_encuadernacion_en_render(self, make_tiff, tmp_path):
        import numpy as np

        from cartocanvas.styles import Legend, LegendClass, RasterPalette

        metadata = np.arange(64, dtype="float32").reshape(8, 8)
        path = make_tiff(metadata, (0, 0, 4000, 4000))
        map_obj = CartoMap(
            output=str(tmp_path / "encuadernado.pdf"),
            title="Plano encuadernado",
            legend=Legend(entries=[
                RasterPalette(str(path), classes=[LegendClass(0, 64)])
            ]),
            main_layers=[], locator_layers=[],
            layout="normalized", format="A4", orientation="horizontal",
            binding_margin=10.0, dpi=72,
        )
        ruta_pdf = map_obj.generate()
        assert (tmp_path / "encuadernado.pdf").exists()
        assert ruta_pdf.endswith(".pdf")
        assert math.isclose(
            map_obj._get_layout.zones["mapa_principal"]["x"], 17.0
        )
