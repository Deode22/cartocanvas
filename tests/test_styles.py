"""Tests de estilos, clases de leyenda y CRS."""

from __future__ import annotations

import pytest
from pyproj import CRS

from cartocanvas.crs import auto_utm_crs, projection_name, resolve_crs
from cartocanvas.exceptions import CRSError
from cartocanvas.styles import (
    Geometry,
    Legend,
    LegendClass,
    LegendText,
    RasterPalette,
    RasterRamp,
    Style,
    legend_range,
    legend_rows,
)


class TestClase:
    def test_rango_texto_con_cota(self):
        assert LegendClass(0, 5).range_text() == "0 - 5"

    def test_rango_texto_infinito(self):
        assert LegendClass(5).range_text() == "> 5"

    def test_rango_personalizado(self):
        assert LegendClass(0, 5, range_label="0 a 5").range_text() == "0 a 5"

    def test_inmutable(self):
        c = LegendClass(0, 5)
        with pytest.raises(AttributeError):
            c.minimum = 1


class TestRangoLeyenda:
    def test_vmin_obligatorio(self):
        r = RasterRamp("x", vmin=0, vmax=100)
        assert legend_range(r) == "0 - 100"
        assert legend_range(RasterRamp("x")) is None


class TestFilasLeyenda:
    def test_clases(self):
        paleta = RasterPalette("x", classes=[LegendClass(0, 1, "<= 1", "Bajo"),
                                           LegendClass(1, 2, ">1<=2", "Alto")])
        rows = legend_rows(Legend(entries=[paleta]))
        assert [f["tipo"] for f in rows] == ["clase", "clase"]
        assert rows[0]["etiqueta"] == "Bajo"

    def test_gradiente(self):
        rampa = RasterRamp("x", colormap="viridis", label="RUSLE")
        rows = legend_rows(Legend(entries=[rampa]))
        assert rows[0]["tipo"] == "gradiente"
        assert rows[0]["colormap"] == "viridis"

    def test_geometria_y_texto(self):
        ley = Legend(entries=[
            Geometry(object(), label="Poligono"),
            LegendText("Nota", color="#111111"),
        ])
        rows = legend_rows(ley)
        assert [f["tipo"] for f in rows] == ["color", "texto"]
        assert rows[0]["etiqueta"] == "Poligono"


class TestEstiloFrozen:
    def test_inmutable(self):
        e = Style()
        with pytest.raises(AttributeError):
            e.corporate_color = "#000000"


class TestEstiloTitulo:
    def test_por_defecto_es_estilo_poster(self):
        from cartocanvas.styles import TitleStyle

        assert Style().title_style == TitleStyle()
        t = TitleStyle()
        # Editorial poster look: translucent tinted fill, colours inherited
        # from the Estilo palette (navy title, muted subtitle, terracotta bar).
        assert 0.0 < t.background_opacity < 1.0
        assert t.background_color is None
        assert t.text_color is None
        assert t.subtitle_color is None
        assert t.meta_color is None
        assert t.accent_color is None
        assert t.show_accent is True
        assert not hasattr(t, "sombra_opacidad")
        assert not hasattr(t, "sombra_offset_mm")

    def test_configurable_y_frozen(self):
        from cartocanvas.styles import TitleStyle

        t = TitleStyle(
            background_color="#112233",
            background_opacity=0.7,
            text_color="#FFEEDD",
            subtitle_color="#AABBCC",
            meta_color="#DDEEFF",
        )
        assert t.background_opacity == 0.7
        with pytest.raises(AttributeError):
            t.text_color = "#000000"

    @pytest.mark.parametrize(
        "kwargs", [
            {"background_opacity": 1.2},
            {"background_opacity": -0.1},
        ],
    )
    def test_valida_rangos(self, kwargs):
        from cartocanvas.styles import TitleStyle

        with pytest.raises(ValueError):
            TitleStyle(**kwargs)


class TestCrs:
    def test_auto_utm_norte(self):
        crs = auto_utm_crs((0, 30, 0, 31), "EPSG:4326")
        assert "utm" in crs.to_proj4().lower()

    def test_auto_utm_lat_negativo(self):
        crs = auto_utm_crs((0, -30, 0, -31), "EPSG:4326")
        assert "south" in crs.to_proj4().lower() or "S" in crs.name

    def test_resolve_auto(self):
        crs = resolve_crs("auto", (0, 0, 1, 1), "EPSG:4326")
        assert isinstance(crs, CRS)

    def test_resolve_epsg_explicito(self):
        crs = resolve_crs("EPSG:25830", (0, 0, 1, 1), "EPSG:4326")
        assert crs.to_epsg() == 25830

    def test_resolve_invalido_levanta_crs_error(self):
        with pytest.raises(CRSError):
            resolve_crs("EPSG:99999", (0, 0, 1, 1), "EPSG:4326")

    def test_resolve_none_cae_a_auto(self):
        crs = resolve_crs(None, (0, 0, 1, 1), "EPSG:4326")
        assert isinstance(crs, CRS)

    def test_proyeccion_nombre(self):
        name = projection_name(CRS.from_epsg(25830))
        assert "EPSG:25830" in name

    def test_proyeccion_auto_utm_tiene_nombre_legible(self):
        crs = auto_utm_crs((0, 30, 0, 31), "EPSG:4326")
        name = projection_name(crs)
        assert "unknown" not in name.lower()
        assert "EPSG:" in name