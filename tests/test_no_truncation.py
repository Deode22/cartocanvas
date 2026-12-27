"""Regression checks against visible legend/metadata/notes truncation."""

from __future__ import annotations

import math

from cartocanvas.layout import Layout
from cartocanvas.styles import (
    Clase,
    Geometria,
    Leyenda,
    RasterPaleta,
    filas_leyenda,
)
from cartocanvas.templates import (
    _legend_label_width,
    _notes_height,
    _sources_height,
)


def _slope_content() -> dict:
    leyenda = Leyenda(
        titulo="SLOPE (%)",
        entradas=[
            RasterPaleta(
                "slope.tif",
                clases=[
                    Clase(0, 15, rango="0 - 15 %", etiqueta="0 - 15 %"),
                    Clase(15, 30, rango="15 - 30 %", etiqueta="15 - 30 %"),
                    Clase(30, 45, rango="30 - 45 %", etiqueta="30 - 45 %"),
                    Clase(45, 60, rango="45 - 60 %", etiqueta="45 - 60 %"),
                    Clase(60, math.inf, rango="> 60 %", etiqueta="> 60 %"),
                ],
            ),
            Geometria(
                "boundary.geojson",
                relleno="none",
                borde="#6E2A0E",
                etiqueta="MUP No. 132 boundary",
            ),
        ],
    )
    filas = filas_leyenda(leyenda)
    notas = (
        "Slope in percent derived from the 10 m DEM, clipped to the MUP "
        "geometry mask and classified into five groups: 0-15 %, 15-30 %, "
        "30-45 %, 45-60 % and > 60 %."
    )
    fuentes = (
        "Data source: MDT_esparraguera.tif (2 m, EPSG:25831) · "
        "Own analysis · © IGN · PNOA MA · (C) Esri Community Map"
    )
    return {
        "titulo": "Slope Classification",
        "subtitulo": "Slope percentage · 10 m DEM · MUP No. 132 Esparraguera",
        "empresa": "CartoCanvas",
        "fecha": "27/12/2026",
        "n_leyenda": len(filas),
        "filas_leyenda": filas,
        "n_datos": 9,
        "notas": notas,
        "logo": True,
        "fuentes": fuentes,
        "fuente_titulos": "DejaVu Sans",
        "fuente_cuerpo": "DejaVu Sans",
    }


def test_iso_norm_horizontal_legend_fits_widest_label():
    contenido = _slope_content()
    lay = Layout.cargar(
        "iso-norm", "A4", orientacion="horizontal", contenido=contenido
    )
    fila = lay.resolver_cajetin({})["leyenda"]
    plan = fila["extra"]["plan"]
    assert plan["extra"] == 0
    assert plan["visibles"] == contenido["n_leyenda"]
    ancho_necesario = (
        plan["swatch_w"]
        + plan["gap"]
        + _legend_label_width(contenido["filas_leyenda"], 1.0)
    )
    assert plan["col_w"] >= ancho_necesario - 1e-6


def test_poster_horizontal_shows_full_metadata_notes_and_sources():
    contenido = _slope_content()
    lay = Layout.cargar(
        "poster", "A4", orientacion="horizontal", contenido=contenido
    )
    rows = lay.resolver_cajetin({})
    n = contenido["n_datos"]
    datos_h = (
        lay.cabecera_mm + 2 * lay.mm(2.35) + (n - 1) * lay.mm(2.6)
    )
    assert rows["datos"]["h"] >= datos_h - 1e-6
    notas_h, _ = _notes_height(
        contenido["notas"], rows["notas"]["w"], lay.factor_tipografico,
        max_lines=8,
    )
    assert rows["notas"]["h"] >= notas_h - 1e-6
    fuentes_h, _ = _sources_height(
        contenido["fuentes"], rows["fuentes"]["w"],
        lay.factor_tipografico, max_lines=4,
    )
    assert rows["fuentes"]["h"] >= fuentes_h - 1e-6
