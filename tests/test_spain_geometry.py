"""Hermetic checks with the real Spanish municipal geometries."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pytest

import cartocanvas as cc
from cartocanvas.defaults import SCALES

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
    output = tmp_path / f"espana_{template}.pdf"
    map_obj = cc.CartoMap(
        output=str(output),
        title="Vega de Granada",
        subtitle="Geometrías reales de España",
        company="CartoCanvas",
        layout=template,
        format="A4",
        legend=cc.Legend(
            title="TÉRMINOS MUNICIPALES",
            entries=[
                cc.Geometry(
                    gdf, fill="#f59e0b", stroke="#78350f",
                    opacity=0.1, label="Vega de Granada",
                ),
                cc.Geometry(
                    granada, fill="#C8553D", stroke="#7f1d1d",
                    opacity=0.3, label="Granada",
                ),
            ],
        ),
        metadata=[cc.DataRow("Provincia", "Granada"),
               cc.DataRow("Comunidad", "Andalucía")],
        notes="Límites municipales reales (OpenStreetMap).",
        data_source="OpenStreetMap",
        drawing_code="CC-ES-001",
        version="1.0",
        main_layers=[],
        locator_layers=[],
        crs="auto",
        locator_scale=1_500_000,
        dpi=60,
    )
    path = map_obj.generate()
    assert path == str(output)
    assert output.exists() and output.stat().st_size > 1000
    assert map_obj.scale in SCALES
    assert map_obj.target_crs.to_epsg() == 32630
    lay = map_obj._get_layout
    assert "cajetin" in lay.zones
    if template.startswith("vertical"):
        assert lay.orientation == "vertical"
        assert lay.page_h > lay.page_w
        assert "panel_lateral" not in lay.zones
        _, my0, _, _ = lay.zone_mm("mapa_principal")
        assert max(
            r["y1"] for r in lay.resolve_title_block({}).values()
        ) <= my0 + 1e-6
