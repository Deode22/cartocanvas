"""Render real-data validation samples over Spanish basemaps.

Uses real municipal boundaries of the Vega de Granada (saved in
``examples/data/``) together with the default basemap stack (PNOA Máxima
Actualidad IGN WMS in the main map, Esri Community Map ArcGIS vector tiles in
the locator). The generated PDF/PNG files let a reviewer check real basemap
behaviour, label legibility and geometry overlays for every template family.

Run with::

    uv run python examples/gallery/generate_spain_gallery.py
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
ROOT = EXAMPLES.parent
DATA = EXAMPLES / "data"
OUT = ROOT / "output" / "review" / "espana"
DPI = 150


SAMPLES = [
    ("normalized", "A4", "horizontal", "estandar"),
    ("normalized", "A3", "horizontal", "estandar"),
    ("poster", "A4", "horizontal", "estandar"),
    ("vertical_normalized", "A4", "vertical", "estandar"),
    ("vertical_normalized", "A3", "vertical", "estandar"),
    ("vertical_poster", "A4", "vertical", "estandar"),
    ("vertical_commercial", "A4", "vertical", "estandar"),
    ("vertical_commercial", "A3", "vertical", "estandar"),
    ("vertical_poster", "A4", "vertical", "minimo"),
]


def _datos_reales():
    municipios = gpd.read_file(DATA / "vega_granada_municipios.geojson")
    granada = municipios[municipios["name"] == "Granada"].copy()
    return municipios, granada


def _plano(
    template: str,
    formato: str,
    orientacion: str,
    scenario: str,
    salida: Path,
    municipios: gpd.GeoDataFrame,
    granada: gpd.GeoDataFrame,
) -> cc.CartoMap:
    leyenda = cc.Leyenda(
        titulo="TÉRMINOS MUNICIPALES",
        entradas=[
            cc.Geometria(
                municipios,
                relleno="#f59e0b",
                borde="#7c2d12",
                borde_grosor=0.7,
                opacidad=0.10,
                etiqueta="Vega de Granada · 7 municipios reales",
            ),
            cc.Geometria(
                granada,
                relleno="#C8553D",
                borde="#7f1d1d",
                borde_grosor=1.0,
                opacidad=0.30,
                etiqueta="Término municipal de Granada",
            ),
        ],
    )
    comun = {
        "salida": str(salida),
        "salida_png": str(salida.with_suffix(".png")),
        "leyenda": leyenda,
        "layout": template,
        "formato": formato,
        "orientacion": orientacion,
        "dpi": DPI,
        "cache_dir": str(EXAMPLES / ".cache"),
        "escala_situacion": 1_500_000,
        "crs": "auto",
        "lang": "ES",
    }
    if scenario == "minimo":
        return cc.CartoMap(
            **comun,
            titulo="Vega de Granada",
            bloques=cc.Bloques(
                titulo=True, subtitulo=False, empresa=False, leyenda=True,
                situacion=False, escala=True, norte=False, datos=False,
                fuentes=False, notas=False, logo=False,
            ),
            fuente_datos="Límites municipales reales (OpenStreetMap)",
        )
    return cc.CartoMap(
        **comun,
        titulo="Términos municipales de la Vega de Granada",
        subtitulo="Granada · Andalucía · España",
        empresa="CartoCanvas · ejemplo con datos reales",
        datos=[
            cc.Dato("Ámbito", "Vega de Granada"),
            cc.Dato("Provincia", "Granada"),
            cc.Dato("Municipios", "7"),
            cc.Dato("Fuente límites", "OpenStreetMap"),
        ],
        notas=(
            "Prueba de integración con geometrías municipales reales de "
            "España sobre ortofoto Esri/IGN y teselas vectoriales en el "
            "mapa de situación."
        ),
        fuente_datos=(
            "Límites municipales reales (OpenStreetMap) · PNOA Máxima "
            "Actualidad (IGN WMS) · Localizador Esri Community Map (ArcGIS)"
        ),
        autor="CartoCanvas",
        codigo_plano="CC-GR-2026-001",
        version="1.0",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in list(OUT.glob("*.pdf")) + list(OUT.glob("*.png")):
        old.unlink()
    municipios, granada = _datos_reales()
    total = 0
    for template, formato, orientacion, scenario in SAMPLES:
        nombre = f"espana_{template}_{formato}_{orientacion}_{scenario}"
        salida = OUT / f"{nombre}.pdf"
        plano = _plano(
            template, formato, orientacion, scenario, salida,
            municipios, granada,
        )
        plano.generar()
        total += 1
        print(f"[{total:02d}/{len(SAMPLES)}] {nombre}.pdf + .png")
    print(f"\nMuestras reales generadas en: {OUT} ({total * 2} archivos)")


if __name__ == "__main__":
    main()
