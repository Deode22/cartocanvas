"""Render real-data validation samples over Spanish basemaps.

Uses real municipal boundaries of the Vega de Granada (saved in
``examples/data/``) together with the default basemap stack (Esri World
Imagery XYZ satellite tiles in the main map, Esri Community Map ArcGIS vector
tiles in the locator). The generated PDF/PNG files let a reviewer check real basemap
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


def _load_real_data():
    municipalities = gpd.read_file(DATA / "vega_granada_municipios.geojson")
    granada = municipalities[municipalities["name"] == "Granada"].copy()
    return municipalities, granada


def _build_map(
    template: str,
    format: str,
    orientation: str,
    scenario: str,
    output: Path,
    municipalities: gpd.GeoDataFrame,
    granada: gpd.GeoDataFrame,
) -> cc.CartoMap:
    legend = cc.Legend(
        title="TÉRMINOS MUNICIPALES",
        entries=[
            cc.Geometry(
                municipalities,
                fill="#f59e0b",
                stroke="#7c2d12",
                stroke_width=0.7,
                opacity=0.10,
                label="Vega de Granada · 7 municipios reales",
            ),
            cc.Geometry(
                granada,
                fill="#C8553D",
                stroke="#7f1d1d",
                stroke_width=1.0,
                opacity=0.30,
                label="Término municipal de Granada",
            ),
        ],
    )
    comun = {
        "output": str(output),
        "output_png": str(output.with_suffix(".png")),
        "legend": legend,
        "layout": template,
        "format": format,
        "orientation": orientation,
        "dpi": DPI,
        "cache_dir": str(EXAMPLES / ".cache"),
        "locator_scale": 1_500_000,
        "crs": "auto",
        "lang": "ES",
    }
    if scenario == "minimo":
        return cc.CartoMap(
            **comun,
            title="Vega de Granada",
            blocks=cc.Blocks(
                title=True, subtitle=False, company=False, legend=True,
                locator=False, scale=True, north=False, metadata=False,
                sources=False, notes=False, logo=False,
            ),
            data_source="Límites municipales reales (OpenStreetMap)",
        )
    return cc.CartoMap(
        **comun,
        title="Términos municipales de la Vega de Granada",
        subtitle="Granada · Andalucía · España",
        company="CartoCanvas · ejemplo con datos reales",
        metadata=[
            cc.DataRow("Ámbito", "Vega de Granada"),
            cc.DataRow("Provincia", "Granada"),
            cc.DataRow("Municipios", "7"),
            cc.DataRow("Fuente límites", "OpenStreetMap"),
        ],
        notes=(
            "Prueba de integración con geometrías municipales reales de "
            "España sobre imagen satélite Esri World Imagery y teselas vectoriales en el "
            "mapa de situación."
        ),
        data_source=(
            "Límites municipales reales (OpenStreetMap) · Esri World "
            "Imagery (XYZ) · Localizador Esri Community Map (ArcGIS)"
        ),
        author="CartoCanvas",
        drawing_code="CC-GR-2026-001",
        version="1.0",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in list(OUT.glob("*.pdf")) + list(OUT.glob("*.png")):
        old.unlink()
    municipalities, granada = _load_real_data()
    total = 0
    for template, format, orientation, scenario in SAMPLES:
        name = f"espana_{template}_{format}_{orientation}_{scenario}"
        output = OUT / f"{name}.pdf"
        map_obj = _build_map(
            template, format, orientation, scenario, output,
            municipalities, granada,
        )
        map_obj.generate()
        total += 1
        print(f"[{total:02d}/{len(SAMPLES)}] {name}.pdf + .png")
    print(f"\nMuestras reales generadas en: {OUT} ({total * 2} archivos)")


if __name__ == "__main__":
    main()
