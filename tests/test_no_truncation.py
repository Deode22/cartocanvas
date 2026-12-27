"""Regression checks against visible legend/metadata/notes truncation."""

from __future__ import annotations

import math

from cartocanvas.layout import Layout
from cartocanvas.styles import (
    Geometry,
    Legend,
    LegendClass,
    RasterPalette,
    legend_rows,
)
from cartocanvas.templates import (
    _legend_label_width,
    _notes_height,
    _sources_height,
)


def _slope_content() -> dict:
    legend = Legend(
        title="SLOPE (%)",
        entries=[
            RasterPalette(
                "slope.tif",
                classes=[
                    LegendClass(0, 15, range_label="0 - 15 %", label="0 - 15 %"),
                    LegendClass(15, 30, range_label="15 - 30 %", label="15 - 30 %"),
                    LegendClass(30, 45, range_label="30 - 45 %", label="30 - 45 %"),
                    LegendClass(45, 60, range_label="45 - 60 %", label="45 - 60 %"),
                    LegendClass(60, math.inf, range_label="> 60 %", label="> 60 %"),
                ],
            ),
            Geometry(
                "boundary.geojson",
                fill="none",
                stroke="#6E2A0E",
                label="MUP No. 132 boundary",
            ),
        ],
    )
    rows = legend_rows(legend)
    notes = (
        "Slope in percent derived from the 10 m DEM, clipped to the MUP "
        "geometry mask and classified into five groups: 0-15 %, 15-30 %, "
        "30-45 %, 45-60 % and > 60 %."
    )
    sources = (
        "Data source: MDT_esparraguera.tif (2 m, EPSG:25831) · "
        "Own analysis · © IGN · PNOA MA · (C) Esri Community Map"
    )
    return {
        "titulo": "Slope Classification",
        "subtitulo": "Slope percentage · 10 m DEM · MUP No. 132 Esparraguera",
        "empresa": "CartoCanvas",
        "fecha": "27/12/2026",
        "n_leyenda": len(rows),
        "filas_leyenda": rows,
        "n_datos": 9,
        "notas": notes,
        "logo": True,
        "fuentes": sources,
        "fuente_titulos": "DejaVu Sans",
        "fuente_cuerpo": "DejaVu Sans",
    }


def test_iso_norm_horizontal_legend_fits_widest_label():
    content = _slope_content()
    lay = Layout.load(
        "iso-norm", "A4", orientation="horizontal", content=content
    )
    row = lay.resolve_title_block({})["leyenda"]
    plan = row["extra"]["plan"]
    assert plan["extra"] == 0
    assert plan["visibles"] == content["n_leyenda"]
    ancho_necesario = (
        plan["swatch_w"]
        + plan["gap"]
        + _legend_label_width(content["filas_leyenda"], 1.0)
    )
    assert plan["col_w"] >= ancho_necesario - 1e-6


def test_poster_horizontal_shows_full_metadata_notes_and_sources():
    content = _slope_content()
    lay = Layout.load(
        "poster", "A4", orientation="horizontal", content=content
    )
    rows = lay.resolve_title_block({})
    n = content["n_datos"]
    datos_h = (
        lay.header_mm + 2 * lay.mm(2.35) + (n - 1) * lay.mm(2.6)
    )
    assert rows["datos"]["h"] >= datos_h - 1e-6
    notas_h, _ = _notes_height(
        content["notas"], rows["notas"]["w"], lay.typography_factor,
        max_lines=8,
    )
    assert rows["notas"]["h"] >= notas_h - 1e-6
    fuentes_h, _ = _sources_height(
        content["fuentes"], rows["fuentes"]["w"],
        lay.typography_factor, max_lines=4,
    )
    assert rows["fuentes"]["h"] >= fuentes_h - 1e-6
