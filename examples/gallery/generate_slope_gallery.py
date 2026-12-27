"""Generate the Esparraguera slope-classification showcase suite.

Outputs six English PNG maps to ``examples/output_dist/`` for MUP No. 132
(Esparraguera, Castellón): slope percentage classified into five groups,
using the three presentation models (normalized, poster and iso-norm) in
horizontal and vertical orientations.

Run from the repository root::

    uv run python examples/gallery/generate_slope_gallery.py
"""

from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
from matplotlib.colors import to_hex
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.windows import Window
from rasterio.windows import transform as window_transform

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_dist_gallery as dist
import generate_esparraguera_gallery as base

import cartocanvas as cc

EXAMPLES = base.EXAMPLES
ROOT = base.ROOT
OUT = EXAMPLES / "output_dist"
DPI = 150
SLOPE_FILE = base.CACHE / "pendiente_pct_masked.tif"


def _prepare_slope(
    transform, width: int, height: int, mup: gpd.GeoDataFrame
) -> None:
    if SLOPE_FILE.exists() and SLOPE_FILE.stat().st_size > 0:
        return
    dem = base._read_raster_to_grid(
        base.MDT_10M_FILE, transform, width, height, Resampling.nearest
    ).astype("float64")
    if not np.isfinite(dem).all():
        dem = np.where(np.isfinite(dem), dem, np.nanmin(dem))
    dz_dy, dz_dx = np.gradient(
        dem, base.ANALYSIS_RES_M, base.ANALYSIS_RES_M
    )
    pendiente = np.sqrt(dz_dx * dz_dx + dz_dy * dz_dy) * 100.0
    mask = rasterize(
        [(geom, 1) for geom in mup.geometry],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype="uint8",
    ).astype(bool)
    pendiente = np.where(mask, pendiente, np.nan)
    rows, cols = np.where(mask)
    if len(rows) == 0:
        raise RuntimeError("La mascara del MUP no tiene celdas validas.")
    r0, r1 = int(rows.min()), int(rows.max()) + 1
    c0, c1 = int(cols.min()), int(cols.max()) + 1
    recorte = pendiente[r0:r1, c0:c1]
    recorte_transform = window_transform(
        Window(c0, r0, c1 - c0, r1 - r0), transform
    )
    base._save_raster(SLOPE_FILE, recorte, recorte_transform)


def _turbo_colors() -> list[str]:
    cmap = matplotlib.colormaps["turbo"]
    return [
        to_hex(cmap(t))
        for t in (0.08, 0.30, 0.52, 0.74, 0.96)
    ]


def _build_study(mup: gpd.GeoDataFrame) -> base.Study:
    colors = _turbo_colors()
    return base.Study(
        key="slope",
        title="Slope Classification",
        subtitle=(
            "Slope percentage · 10 m DEM · "
            "MUP No. 132 Esparraguera"
        ),
        legend=cc.Legend(
            title="SLOPE (%)",
            entries=[
                cc.RasterPalette(
                    str(SLOPE_FILE),
                    classes=[
                        cc.LegendClass(
                            0, 15, range_label="0 - 15 %",
                            label="0 - 15 %",
                            color=colors[0],
                        ),
                        cc.LegendClass(
                            15, 30, range_label="15 - 30 %",
                            label="15 - 30 %",
                            color=colors[1],
                        ),
                        cc.LegendClass(
                            30, 45, range_label="30 - 45 %",
                            label="30 - 45 %",
                            color=colors[2],
                        ),
                        cc.LegendClass(
                            45, 60, range_label="45 - 60 %",
                            label="45 - 60 %",
                            color=colors[3],
                        ),
                        cc.LegendClass(
                            60, math.inf, range_label="> 60 %",
                            label="> 60 %",
                            color=colors[4],
                        ),
                    ],
                    opacity=0.80,
                ),
                dist._mup_boundary(mup),
            ],
        ),
        metadata=(
            cc.DataRow("Area", "199.88 ha"),
            cc.DataRow("Source", "2 m DEM"),
            cc.DataRow("Resolution", "10 m"),
            cc.DataRow("Scope", "MUP No. 132"),
        ),
        notes=(
            "Slope in percent derived from the 10 m DEM, clipped to the MUP "
            "geometry mask and classified into five groups: 0-15 %, "
            "15-30 %, 30-45 %, 45-60 % and > 60 %."
        ),
        source="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
        code="CC-MUP132-SLOPE",
    )


CASES = (
    (
        "esparraguera_slope_normalized_horizontal",
        "normalized",
        "horizontal",
        "color",
    ),
    (
        "esparraguera_slope_normalized_vertical",
        "vertical_normalized",
        "vertical",
        "color",
    ),
    (
        "esparraguera_slope_poster_horizontal",
        "poster",
        "horizontal",
        "color_poster",
    ),
    (
        "esparraguera_slope_poster_vertical",
        "vertical_poster",
        "vertical",
        "color_poster",
    ),
    (
        "esparraguera_slope_iso_norm_horizontal",
        "iso-norm",
        "horizontal",
        "color",
    ),
    (
        "esparraguera_slope_iso_norm_vertical",
        "iso-norm",
        "vertical",
        "color",
    ),
)


def main() -> None:
    base.CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    mup = gpd.read_file(base.MUP_FILE).to_crs(base.CRS_TARGET)
    transform, width, height, _bounds = base._target_grid(mup)
    base._prepare_terrain(transform, width, height)
    _prepare_slope(transform, width, height, mup)
    study = _build_study(mup)
    estilos = {
        "color": dist._corporate_style(typewriter=False),
        "color_poster": dist._corporate_style(typewriter=True),
    }
    for name, layout, orientation, style_key in CASES:
        png = OUT / f"{name}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_slope_") as tmp:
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
                logo=str(dist.LOGO),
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
    print(f"\nSlope suite generated in: {OUT} ({len(CASES)} PNG)")


if __name__ == "__main__":
    main()
