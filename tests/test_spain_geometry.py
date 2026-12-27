"""Hermetic checks with the real Spanish municipal geometries."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pytest

import cartocanvas as cc
from cartocanvas.defaults import ESCALAS

ROOT = Path(__file__).resolve().parent.parent
VEGA = ROOT / "examples" / "data" / "vega_granada_municipios.geojson"


def _gdf():
    return gpd.read_file(VEGA)


def test_datos_reales_espana_cargan():
    gdf = _gdf()
    assert len(gdf) == 7
    assert gdf.crs is not None
    assert "Granada" in set(gdf["name"])
    x0, y0, x1, y1 = gdf.total_bounds
    # Real Vega de Granada bounds in WGS 84.
    assert -4.0 < x0 < -3.2 and -3.7 < x1 < -3.0
    assert 36.9 < y0 < 37.3 and 37.1 < y1 < 37.6


@pytest.mark.parametrize(
    "template",
    ["normalized", "poster", "vertical_normalized", "vertical_poster",
     "vertical_commercial"],
)
def test_geometrias_reales_renderizan(template, tmp_path):
    gdf = _gdf()
    granada = gdf[gdf["name"] == "Granada"].copy()
    salida = tmp_path / f"espana_{template}.pdf"
    plano = cc.CartoMap(
        salida=str(salida),
        titulo="Vega de Granada",
        subtitulo="Geometrías reales de España",
        empresa="CartoCanvas",
        layout=template,
        formato="A4",
        leyenda=cc.Leyenda(
            titulo="TÉRMINOS MUNICIPALES",
            entradas=[
                cc.Geometria(
                    gdf, relleno="#f59e0b", borde="#78350f",
                    opacidad=0.1, etiqueta="Vega de Granada",
                ),
                cc.Geometria(
                    granada, relleno="#C8553D", borde="#7f1d1d",
                    opacidad=0.3, etiqueta="Granada",
                ),
            ],
        ),
        datos=[cc.Dato("Provincia", "Granada"),
               cc.Dato("Comunidad", "Andalucía")],
        notas="Límites municipales reales (OpenStreetMap).",
        fuente_datos="OpenStreetMap",
        codigo_plano="CC-ES-001",
        version="1.0",
        capas_principales=[],
        capas_situacion=[],
        crs="auto",
        escala_situacion=1_500_000,
        dpi=60,
    )
    ruta = plano.generar()
    assert ruta == str(salida)
    assert salida.exists() and salida.stat().st_size > 1000
    assert plano.escala in ESCALAS
    assert plano.crs_objetivo.to_epsg() == 32630
    lay = plano._layout
    assert "cajetin" in lay.zonas
    if template.startswith("vertical"):
        assert lay.orientacion == "vertical"
        assert lay.page_h > lay.page_w
        assert "panel_lateral" not in lay.zonas
        _, my0, _, _ = lay.zona_mm("mapa_principal")
        assert max(
            r["y1"] for r in lay.resolver_cajetin({}).values()
        ) <= my0 + 1e-6
