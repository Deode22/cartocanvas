"""Generate the English product showcase suite for Esparraguera.

Outputs only PNG files to ``examples/output_dist/``:

* Location map (poster horizontal/vertical, monochrome black layout) - uses
  the original coloured MUP polygon over Esri World Imagery and Esri Community Map.
* TRI map (normalized horizontal/vertical, corporate colour #BF935E, normal
  sans-serif typography, coloured data) - no title background shading.
* ISO-norm TRI map (ISO 5457/7200 technical sheet, clean margins, monochrome
  chrome, horizontal/vertical) with compact EPSG projection metadata.
* Preferential accumulation zones map (poster horizontal/vertical, corporate
  colour #BF935E, typewriter typography).

All maps use the CartoCanvas logo from ``assets/`` and English text.
Run from the repository root::

    uv run python examples/gallery/generate_dist_gallery.py
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

import generate_esparraguera_gallery as base
import geopandas as gpd

import cartocanvas as cc

EXAMPLES = base.EXAMPLES
ROOT = base.ROOT
OUT = EXAMPLES / "output_dist"
DPI = 300

LOGO_PNG = ROOT / "assets" / "logo.png"
LOGO_JPEG = ROOT / "assets" / "logo.jpeg"
LOGO_FALLBACK_PNG = ROOT / "docs" / "assets" / "logo.png"
LOGO_FALLBACK_JPEG = ROOT / "docs" / "assets" / "logo.jpeg"
LOGO = next(
    path
    for path in (LOGO_PNG, LOGO_JPEG, LOGO_FALLBACK_PNG, LOGO_FALLBACK_JPEG)
    if path.exists()
)


def _typewriter_font() -> str:
    from matplotlib import font_manager

    for candidate in ("Courier New", "DejaVu Sans Mono"):
        try:
            font_manager.findfont(candidate, fallback_to_default=False)
            return candidate
        except Exception:
            continue
    return "DejaVu Sans Mono"


def _corporate_style(typewriter: bool = False) -> cc.Style:
    source = _typewriter_font() if typewriter else "DejaVu Sans"
    return cc.Style(
        corporate_color="#BF935E",
        text_color="#2B2926",
        muted_color="#6E655B",
        line_color="#E7DCCD",
        grid_color="#CDBFA9",
        background_color="#FBF9F5",
        marker_color="#BF935E",
        paper_color="#FFFFFF",
        panel_color="#FFFFFF",
        soft_panel_color="#F7F1E8",
        accent_color="#BF935E",
        title_font=source,
        body_font=source,
        plate_shadow=True,
        title_style=cc.TitleStyle(
            background_color="#BF935E",
            background_opacity=0.0,
            text_color="#BF935E",
            subtitle_color="#6E655B",
            meta_color="#6E655B",
            accent_color="#BF935E",
        ),
    )


def _monochrome_style(typewriter: bool = True) -> cc.Style:
    source = _typewriter_font() if typewriter else "DejaVu Sans"
    return cc.Style(
        corporate_color="#000000",
        text_color="#1A1A1A",
        muted_color="#555555",
        line_color="#C8C8C8",
        grid_color="#A0A0A0",
        background_color="#F5F5F5",
        marker_color="#000000",
        paper_color="#FFFFFF",
        panel_color="#FFFFFF",
        soft_panel_color="#F2F2F2",
        accent_color="#000000",
        title_font=source,
        body_font=source,
        plate_shadow=False,
        title_style=cc.TitleStyle(
            background_color="#000000",
            background_opacity=0.0,
            text_color="#111111",
            subtitle_color="#555555",
            meta_color="#555555",
            accent_color="#000000",
        ),
    )


def _mup_boundary(mup: gpd.GeoDataFrame) -> cc.Geometry:
    return cc.Geometry(
        mup,
        fill="none",
        stroke="#6E2A0E",
        stroke_width=1.2,
        opacity=1.0,
        label="MUP No. 132 boundary",
    )


def _build_studies(mup: gpd.GeoDataFrame) -> dict[str, base.Study]:
    limite = _mup_boundary(mup)
    return {
        "location": base.Study(
            key="location",
            title="Location · MUP No. 132",
            subtitle=(
                "Esparraguera Public Forest · Castellón · 199.88 ha"
            ),
            legend=cc.Legend(
                title="LOCATION",
                entries=[
                    cc.Geometry(
                        mup,
                        fill="#C8672F",
                        stroke="#6E2A0E",
                        stroke_width=1.4,
                        opacity=0.35,
                        label="MUP No. 132 · Esparraguera",
                    ),
                    cc.LegendText("Area: 199.88 ha"),
                ],
            ),
            metadata=(
                cc.DataRow("Area", "199.88 ha"),
                cc.DataRow("Province", "Castellón"),
                cc.DataRow("Code", "UPES5220063"),
            ),
            notes=(
                "Public Utility Forest No. 132 in the Castellón Public "
                "Utility Forest Catalogue. Official forest boundary "
                "(199.88 ha)."
            ),
            source=(
                "Castellón Public Utility Forest Catalogue · "
                "Forest boundary"
            ),
            code="CC-MUP132-LOC",
        ),
        "tri": base.Study(
            key="tri",
            title="Terrain Ruggedness Index (TRI)",
            subtitle=(
                "Hydrological analysis · 10 m DEM · "
                "MUP No. 132 Esparraguera"
            ),
            legend=cc.Legend(
                title="RUGGEDNESS (TRI)",
                entries=[
                    cc.RasterRamp(
                        str(base.TRI_FILE),
                        colormap="YlOrBr",
                        vmin=0.0,
                        vmax=30.0,
                        opacity=0.78,
                        label="TRI (Riley et al.)",
                    ),
                    limite,
                ],
            ),
            metadata=(
                cc.DataRow("Area", "199.88 ha"),
                cc.DataRow("Source", "2 m DEM"),
                cc.DataRow("Resolution", "10 m"),
                cc.DataRow("Scope", "MUP No. 132"),
            ),
            notes=(
                "Terrain Ruggedness Index (TRI) of Riley et al. computed "
                "from the 10 m DEM; higher values indicate more rugged "
                "terrain."
            ),
            source="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
            code="CC-MUP132-TRI",
        ),
        "accumulation_zones": base.Study(
            key="accumulation_zones",
            title="Preferential Accumulation Zones",
            subtitle=(
                "Runoff corridors · 10 m DEM · "
                "MUP No. 132 Esparraguera"
            ),
            legend=cc.Legend(
                title="ACCUMULATION ZONES",
                entries=[
                    cc.RasterPalette(
                        str(base.ACC_FILE),
                        classes=[
                            cc.LegendClass(
                                1, 100, range_label="< 1 ha",
                                label="Low accumulation",
                                color="#DEEBF7",
                            ),
                            cc.LegendClass(
                                100, 1000, range_label="1 - 10 ha",
                                label="Medium accumulation",
                                color="#9ECAE1",
                            ),
                            cc.LegendClass(
                                1000, 5000, range_label="10 - 50 ha",
                                label="High accumulation",
                                color="#4292C6",
                            ),
                            cc.LegendClass(
                                5000, math.inf,
                                range_label="> 50 ha",
                                label="Preferential corridor",
                                color="#08306B",
                            ),
                        ],
                        opacity=0.80,
                    ),
                    limite,
                ],
            ),
            metadata=(
                cc.DataRow("Area", "199.88 ha"),
                cc.DataRow("Source", "2 m DEM"),
                cc.DataRow("Resolution", "10 m"),
                cc.DataRow("Scope", "MUP No. 132"),
            ),
            notes=(
                "D8 flow-accumulation classification by contributing "
                "area: low (< 1 ha), medium (1-10 ha), high (10-50 ha) "
                "and preferential corridors (> 50 ha)."
            ),
            source="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
            code="CC-MUP132-ACC",
        ),
    }


CASES = (
    (
        "location_poster_horizontal",
        "location",
        "poster",
        "horizontal",
        "mono",
    ),
    (
        "location_poster_vertical",
        "location",
        "vertical_poster",
        "vertical",
        "mono",
    ),
    (
        "tri_normalized_horizontal",
        "tri",
        "normalized",
        "horizontal",
        "color",
    ),
    (
        "tri_normalized_vertical",
        "tri",
        "vertical_normalized",
        "vertical",
        "color",
    ),
    (
        "esparraguera_tri_iso_norm_horizontal",
        "tri",
        "iso-norm",
        "horizontal",
        "color",
    ),
    (
        "esparraguera_tri_iso_norm_vertical",
        "tri",
        "iso-norm",
        "vertical",
        "color",
    ),
    (
        "accumulation_zones_poster_horizontal",
        "accumulation_zones",
        "poster",
        "horizontal",
        "color_poster",
    ),
    (
        "accumulation_zones_poster_vertical",
        "accumulation_zones",
        "vertical_poster",
        "vertical",
        "color_poster",
    ),
)


def main() -> None:
    base.CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    mup = gpd.read_file(base.MUP_FILE).to_crs(base.CRS_TARGET)
    transform, width, height, _bounds = base._target_grid(mup)
    base._prepare_terrain(transform, width, height)
    studies = _build_studies(mup)

    propios = {case[0] for case in CASES}
    for name in propios:
        for ext in (".png", ".pdf"):
            old = OUT / f"{name}{ext}"
            if old.exists():
                old.unlink()

    estilos = {
        "mono": _monochrome_style(typewriter=True),
        "color": _corporate_style(typewriter=False),
        "color_poster": _corporate_style(typewriter=True),
    }
    for name, key, layout, orientation, style_key in CASES:
        study = studies[key]
        png = OUT / f"{name}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_dist_") as tmp:
            map_obj = cc.CartoMap(
                output=str(Path(tmp) / f"{name}.pdf"),
                output_png=str(png),
                title=study.title,
                subtitle=study.subtitle,
                company="CartoCanvas",
                author="CartoCanvas",
                approver="CartoCanvas",
                document_type="Cartographic plan",
                style=estilos[style_key],
                legend=study.legend,
                metadata=list(study.metadata),
                notes=study.notes,
                data_source=study.source,
                drawing_code=study.code,
                version="1.0",
                logo=str(LOGO),
                layout=layout,
                format="A4",
                orientation=orientation,
                main_layers=None,
                locator_layers=None,
                cache_dir=str(EXAMPLES / ".cache"),
                crs=base.CRS_TARGET,
                locator_scale=8_000_000,
                lang="EN",
                dpi=DPI,
            )
            map_obj.generate()
        print(f"[OK] {png.relative_to(ROOT)}")

    print(f"\nProduct suite generated in: {OUT} ({len(CASES)} PNG)")


if __name__ == "__main__":
    main()
