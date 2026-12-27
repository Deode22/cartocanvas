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


def _preparar_pendiente(
    transform, width: int, height: int, mup: gpd.GeoDataFrame
) -> None:
    if SLOPE_FILE.exists() and SLOPE_FILE.stat().st_size > 0:
        return
    dem = base._leer_raster_a_rejilla(
        base.MDT_10M_FILE, transform, width, height, Resampling.nearest
    ).astype("float64")
    if not np.isfinite(dem).all():
        dem = np.where(np.isfinite(dem), dem, np.nanmin(dem))
    dz_dy, dz_dx = np.gradient(
        dem, base.ANALYSIS_RES_M, base.ANALYSIS_RES_M
    )
    pendiente = np.sqrt(dz_dx * dz_dx + dz_dy * dz_dy) * 100.0
    mascara = rasterize(
        [(geom, 1) for geom in mup.geometry],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype="uint8",
    ).astype(bool)
    pendiente = np.where(mascara, pendiente, np.nan)
    filas, cols = np.where(mascara)
    if len(filas) == 0:
        raise RuntimeError("La mascara del MUP no tiene celdas validas.")
    r0, r1 = int(filas.min()), int(filas.max()) + 1
    c0, c1 = int(cols.min()), int(cols.max()) + 1
    recorte = pendiente[r0:r1, c0:c1]
    recorte_transform = window_transform(
        Window(c0, r0, c1 - c0, r1 - r0), transform
    )
    base._guardar_raster(SLOPE_FILE, recorte, recorte_transform)


def _colores_turbo() -> list[str]:
    cmap = matplotlib.colormaps["turbo"]
    return [
        to_hex(cmap(t))
        for t in (0.08, 0.30, 0.52, 0.74, 0.96)
    ]


def _estudio(mup: gpd.GeoDataFrame) -> base.Estudio:
    colores = _colores_turbo()
    return base.Estudio(
        clave="slope",
        titulo="Slope Classification",
        subtitulo=(
            "Slope percentage · 10 m DEM · "
            "MUP No. 132 Esparraguera"
        ),
        leyenda=cc.Leyenda(
            titulo="SLOPE (%)",
            entradas=[
                cc.RasterPaleta(
                    str(SLOPE_FILE),
                    clases=[
                        cc.Clase(
                            0, 15, rango="0 - 15 %",
                            etiqueta="0 - 15 %",
                            color=colores[0],
                        ),
                        cc.Clase(
                            15, 30, rango="15 - 30 %",
                            etiqueta="15 - 30 %",
                            color=colores[1],
                        ),
                        cc.Clase(
                            30, 45, rango="30 - 45 %",
                            etiqueta="30 - 45 %",
                            color=colores[2],
                        ),
                        cc.Clase(
                            45, 60, rango="45 - 60 %",
                            etiqueta="45 - 60 %",
                            color=colores[3],
                        ),
                        cc.Clase(
                            60, math.inf, rango="> 60 %",
                            etiqueta="> 60 %",
                            color=colores[4],
                        ),
                    ],
                    opacidad=0.80,
                ),
                dist._limite_mup(mup),
            ],
        ),
        datos=(
            cc.Dato("Area", "199.88 ha"),
            cc.Dato("Source", "2 m DEM"),
            cc.Dato("Resolution", "10 m"),
            cc.Dato("Scope", "MUP No. 132"),
        ),
        notas=(
            "Slope in percent derived from the 10 m DEM, clipped to the MUP "
            "geometry mask and classified into five groups: 0-15 %, "
            "15-30 %, 30-45 %, 45-60 % and > 60 %."
        ),
        fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
        codigo="CC-MUP132-SLOPE",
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
    base._preparar_terreno(transform, width, height)
    _preparar_pendiente(transform, width, height, mup)
    estudio = _estudio(mup)
    estilos = {
        "color": dist._estilo_corporativo(typewriter=False),
        "color_poster": dist._estilo_corporativo(typewriter=True),
    }
    for nombre, layout, orientacion, estilo_clave in CASES:
        png = OUT / f"{nombre}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_slope_") as tmp:
            plano = cc.CartoMap(
                salida=str(Path(tmp) / f"{nombre}.pdf"),
                salida_png=str(png),
                titulo=estudio.titulo,
                subtitulo=estudio.subtitulo,
                empresa="CartoCanvas",
                autor="CartoCanvas",
                aprobador="CartoCanvas",
                tipo_documento="Cartographic plan",
                estilo=estilos[estilo_clave],
                leyenda=estudio.leyenda,
                datos=list(estudio.datos),
                notas=estudio.notas,
                fuente_datos=estudio.fuente,
                codigo_plano=estudio.codigo,
                version="1.0",
                logo=str(dist.LOGO),
                layout=layout,
                formato="A4",
                orientacion=orientacion,
                capas_principales=None,
                capas_situacion=None,
                cache_dir=str(EXAMPLES / ".cache"),
                crs=base.CRS_TARGET,
                escala_situacion=8_000_000,
                lang="EN",
                dpi=DPI,
            )
            plano.generar()
        print(f"[OK] {png.relative_to(ROOT)}")
    print(f"\nSlope suite generated in: {OUT} ({len(CASES)} PNG)")


if __name__ == "__main__":
    main()
