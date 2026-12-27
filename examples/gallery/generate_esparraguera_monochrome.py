"""Generate four monochrome Esparraguera examples (black, flat, no shadows).

Produces A4 normalized-horizontal PNGs in Spanish for four concepts:

* Localización del MUP Nº 132
* NDVI del verano de 2026
* NDMI y déficit hídrico del verano de 2026
* Altura de la vegetación (2017)

All four maps use the black corporate layout style, flat surfaces and no drop
shadows, while keeping the original coloured geometry overlays and raster
ramps/classes. The Estudio logo is kept.

Output: ``output_esparraguera/monocromo/<concept>_monocromo.png`` (300 DPI).
Run from the repository root::

    uv run python examples/gallery/generate_esparraguera_monochrome.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import generate_esparraguera_gallery as base
import geopandas as gpd

import cartocanvas as cc

EXAMPLES = base.EXAMPLES
ROOT = base.ROOT
OUT = ROOT / "output_esparraguera" / "monocromo"
DPI = 300

CONCEPTOS = (
    "localizacion",
    "ndvi_agosto_2026",
    "ndmi_agosto_2026",
    "altura_vegetacion_2017",
)


def _monochrome_style() -> cc.Style:
    """Flat black-and-white institutional identity (no shadows)."""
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


def _monochrome_studies(
    mup: gpd.GeoDataFrame,
    meta: dict,
) -> list[base.Study]:
    base_por_clave = {
        e.key: e for e in base._build_studies(mup, meta)
    }
    return [base_por_clave[key] for key in CONCEPTOS]


def main() -> None:
    base.CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    mup = gpd.read_file(base.MUP_FILE).to_crs(base.CRS_TARGET)
    transform, width, height, bounds = base._target_grid(mup)
    meta = base._prepare_sentinel(transform, width, height, bounds)
    base._prepare_terrain(transform, width, height)
    studies = _monochrome_studies(mup, meta)

    for old in list(OUT.glob("*.png")) + list(OUT.glob("*.pdf")):
        old.unlink()

    for study in studies:
        png = OUT / f"{study.key}_monocromo.png"
        with tempfile.TemporaryDirectory(
            prefix="cartocanvas_monocromo_"
        ) as tmp:
            map_obj = cc.CartoMap(
                output=str(Path(tmp) / f"{study.key}.pdf"),
                output_png=str(png),
                title=study.title,
                subtitle=study.subtitle,
                company="Estudio",
                author="Estudio · Cartografía Aplicada",
                style=_monochrome_style(),
                legend=study.legend,
                metadata=list(study.metadata),
                notes=study.notes,
                data_source=study.source,
                drawing_code=study.code,
                version="1.0",
                logo=str(base.LOGO),
                layout="normalized",
                format="A4",
                orientation="horizontal",
                main_layers=None,
                locator_layers=None,
                cache_dir=str(EXAMPLES / ".cache"),
                crs=base.CRS_TARGET,
                locator_scale=8_000_000,
                lang="ES",
                dpi=DPI,
            )
            map_obj.generate()
        print(f"[OK] {png.relative_to(ROOT)}")

    print(f"\nMonochrome examples generated in: {OUT} ({len(studies)} PNG)")


if __name__ == "__main__":
    main()
