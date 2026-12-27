"""Generate four branded A4 showcase maps (PNG) in the review gallery.

Two brand identities are rendered in horizontal and vertical A4 sheets:

* **Estudio** — ISO-style ``normalized`` and ``vertical_normalized`` layouts
  with a warm sunset-orange palette, using the RUSLE soil-loss raster
  (``Soil Loss Study``) over the PNOA Máxima Actualidad orthophoto.
* **Company Inc.** — editorial ``poster`` and ``vertical_poster`` layouts with
  a soft green palette, using the Vega de Granada municipal geometries for a
  due-diligence localization screen (``Localization of Due Diligence``) over
  the PNOA Máxima Actualidad orthophoto.

The situation map uses the ArcGIS Esri Community Map basemap at a provincial
context scale (1:8,000,000).

All four maps are written as PNG (300 DPI) to ``output/review/brand/``:

* ``estudio_normalized_A4_horizontal.png``
* ``estudio_vertical_normalized_A4_vertical.png``
* ``company_poster_A4_horizontal.png``
* ``company_vertical_poster_A4_vertical.png``

Run from the repository root::

    uv run python examples/gallery/generate_brand_gallery.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import geopandas as gpd

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
ROOT = EXAMPLES.parent
DATA = EXAMPLES / "data"
OUT = ROOT / "output" / "review" / "brand"
DPI = 300

ESTUDIO_LOGO = DATA / "logo_estudio.png"
COMPANY_LOGO = DATA / "logo_company.png"
RUSLE = DATA / "A_rusle_actual.tif"
MUNICIPIOS = DATA / "vega_granada_municipios.geojson"


def _studio_style() -> cc.Style:
    """Warm sunset-orange identity for Estudio."""
    return cc.Style(
        corporate_color="#C8672F",
        text_color="#2E2A26",
        muted_color="#76675D",
        line_color="#E7D6C6",
        grid_color="#CDBBB0",
        background_color="#FBF6F0",
        marker_color="#C8672F",
        paper_color="#FFFDF9",
        panel_color="#FFFBF6",
        soft_panel_color="#FBF1E7",
        accent_color="#E6A15A",
        title_style=cc.TitleStyle(
            background_color="#C8672F",
            background_opacity=0.12,
            text_color="#8C3F18",
            subtitle_color="#6F5D52",
            meta_color="#6F5D52",
            accent_color="#E6A15A",
        ),
    )


def _company_style() -> cc.Style:
    """Soft sage-green identity for Company Inc."""
    return cc.Style(
        corporate_color="#4F7D5A",
        text_color="#1F3A4D",
        muted_color="#64766A",
        line_color="#D6E2D8",
        grid_color="#AFC4B2",
        background_color="#F5F9F5",
        marker_color="#4F7D5A",
        paper_color="#FBFDFB",
        panel_color="#FFFFFF",
        soft_panel_color="#F1F6F2",
        accent_color="#7FA98A",
        title_style=cc.TitleStyle(
            background_color="#4F7D5A",
            background_opacity=0.12,
            text_color="#2F5D40",
            subtitle_color="#64766A",
            meta_color="#64766A",
            accent_color="#7FA98A",
        ),
    )


def _build_studio_map(
    template: str,
    orientation: str,
    output_pdf: Path,
    output_png: Path,
) -> cc.CartoMap:
    return cc.CartoMap(
        output=str(output_pdf),
        output_png=str(output_png),
        title="Soil Loss Study",
        subtitle="RUSLE erosion assessment · Granada Province · 10 m grid",
        company="Estudio",
        author="Estudio · Cartografía Aplicada",
        style=_studio_style(),
        legend=cc.Legend(
            title="SOIL LOSS",
            entries=[
                cc.RasterRamp(
                    str(RUSLE),
                    colormap="OrRd",
                    vmin=0,
                    vmax=150,
                    opacity=0.60,
                    label="Soil loss (t ha⁻¹ yr⁻¹)",
                ),
                cc.LegendText("RUSLE revised model · 10 m resolution"),
            ],
        ),
        metadata=[
            cc.DataRow("Surface", ""),
            cc.DataRow("Scenario", "Current"),
            cc.DataRow("Model", "RUSLE revised"),
            cc.DataRow("Resolution", "10 m"),
        ],
        notes=(
            "Estimated annual soil loss using the revised RUSLE model. "
            "Higher values identify priority areas for erosion control."
        ),
        data_source="RUSLE model output · 10 m sample raster (EPSG:32630)",
        drawing_code="EST-RUSLE-2026-01",
        version="1.0",
        logo=str(ESTUDIO_LOGO),
        layout=template,
        format="A4",
        orientation=orientation,
        blocks=cc.Blocks(
            title=True,
            subtitle=True,
            company=True,
            legend=True,
            locator=True,
            scale=True,
            north=True,
            metadata=True,
            sources=True,
            notes=True,
            logo=True,
        ),
        main_layers=None,
        locator_layers=None,
        cache_dir=str(EXAMPLES / ".cache"),
        crs="auto",
        locator_scale=8_000_000,
        lang="EN",
        dpi=DPI,
    )


def _build_company_map(
    template: str,
    orientation: str,
    output_pdf: Path,
    output_png: Path,
) -> cc.CartoMap:
    municipalities = gpd.read_file(MUNICIPIOS)
    granada = municipalities[municipalities["name"] == "Granada"].copy()
    return cc.CartoMap(
        output=str(output_pdf),
        output_png=str(output_png),
        title="Localization of Due Diligence",
        subtitle="Vega de Granada · Preliminary site screening · Spain",
        company="Company Inc.",
        author="Company Inc. · Due Diligence",
        style=_company_style(),
        legend=cc.Legend(
            title="SITE LOCALIZATION",
            entries=[
                cc.Geometry(
                    municipalities,
                    fill="#BFD8C5",
                    stroke="#4F7D5A",
                    stroke_width=0.7,
                    opacity=0.75,
                    label="Vega de Granada · 7 municipalities",
                ),
                cc.Geometry(
                    granada,
                    fill="#4F7D5A",
                    stroke="#234A34",
                    stroke_width=1.0,
                    opacity=0.90,
                    label="Target municipality · Granada",
                ),
                cc.LegendText("Screening scope: preliminary review"),
            ],
        ),
        metadata=[
            cc.DataRow("Region", "Vega de Granada"),
            cc.DataRow("Province", "Granada, Spain"),
            cc.DataRow("Municipalities", "7"),
            cc.DataRow("Focus", "Granada"),
            cc.DataRow("Reference", "DD-2026-04"),
        ],
        notes=(
            "Preliminary due-diligence localization across the Vega de Granada. "
            "The highlighted municipality marks the target area for initial "
            "site review."
        ),
        data_source="© OpenStreetMap (ODbL)",
        drawing_code="CMP-DD-2026-01",
        version="1.0",
        logo=str(COMPANY_LOGO),
        layout=template,
        format="A4",
        orientation=orientation,
        blocks=cc.Blocks(
            title=True,
            subtitle=True,
            company=True,
            legend=True,
            locator=True,
            scale=True,
            north=True,
            metadata=True,
            sources=True,
            notes=True,
            logo=True,
        ),
        main_layers=None,
        locator_layers=None,
        cache_dir=str(EXAMPLES / ".cache"),
        crs="auto",
        locator_scale=8_000_000,
        lang="EN",
        dpi=DPI,
    )


CASES = (
    (
        "estudio_normalized_A4_horizontal",
        "normalized",
        "horizontal",
        _build_studio_map,
    ),
    (
        "estudio_vertical_normalized_A4_vertical",
        "vertical_normalized",
        "vertical",
        _build_studio_map,
    ),
    (
        "company_poster_A4_horizontal",
        "poster",
        "horizontal",
        _build_company_map,
    ),
    (
        "company_vertical_poster_A4_vertical",
        "vertical_poster",
        "vertical",
        _build_company_map,
    ),
)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()

    for name, template, orientation, factory in CASES:
        output = OUT / f"{name}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_brand_") as tmp:
            # Generate the intermediate PDF in a temporary folder so only the
            # requested PNG previews remain in the review gallery folder.
            pdf = Path(tmp) / f"{name}.pdf"
            map_obj = factory(template, orientation, pdf, output)
            map_obj.generate()
        print(f"[OK] {output.relative_to(ROOT)}")

    print(f"\nBrand gallery generated in: {OUT} ({len(CASES)} PNG files)")


if __name__ == "__main__":
    main()
