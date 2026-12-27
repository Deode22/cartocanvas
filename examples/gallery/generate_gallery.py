"""Generate the hermetic visual review gallery for every template family.

The gallery builds a small synthetic GeoTIFF and a vector study area in a
temporary folder, disables basemaps, and renders every family template in A4
and A3 for the ``minimo`` / ``estandar`` / ``extremo`` scenarios in both PDF
and PNG:

* horizontal families: ``normalized``, ``poster`` and ``default``;
* vertical families (always bottom cartouche): ``vertical_normalized``,
  ``vertical_poster`` and ``vertical_commercial``.

Run with::

    uv run python examples/gallery/generate_gallery.py
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import Polygon

import cartocanvas as cc
from cartocanvas.canvas import _escala_y_extent

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "review"
DPI = 150

# (canonical layout, output slug, sheet orientation)
FAMILIES = (
    ("normalized", "normalizada", "horizontal"),
    ("poster", "poster", "horizontal"),
    ("default", "clasica", "horizontal"),
    ("vertical_normalized", "vertical_normalizada", "vertical"),
    ("vertical_poster", "vertical_poster", "vertical"),
    ("vertical_commercial", "vertical_comercial", "vertical"),
)
PAPERS = ("A4", "A3")
SCENARIOS = ("minimo", "estandar", "extremo")

PALETTE = [
    "#1f4e79", "#2e6da4", "#3c8dbc", "#5aa9d6", "#7fc0e0", "#a8d5e8",
    "#1b5e20", "#2e7d32", "#43a047", "#66bb6a", "#9ccc65", "#c5e1a5",
    "#7f6000", "#b8860b", "#d4a017", "#e0b84a", "#efd27a", "#f5e6b3",
    "#8d3b1f", "#b04a2b", "#c8553d", "#d97757", "#e8a08a", "#f2c4b5",
    "#4a235a", "#6c3483", "#8e44ad", "#a569bd", "#c39bd3", "#ddc6ea",
    "#5d4037", "#795548", "#8d6e63", "#a1887f", "#bcaaa4", "#d7ccc8",
]


def _zona_mapa(scenario: str, template: str, formato: str, orientacion: str):
    """Return the main map zone size in mm for the same configuration."""
    from cartocanvas.layout import Layout

    if scenario == "minimo":
        bloques = cc.Bloques(
            titulo=True, subtitulo=False, empresa=False, leyenda=True,
            situacion=False, escala=True, norte=False, datos=False,
            fuentes=False, notas=False, logo=False,
        )
        contenido = {
            "titulo": "Plano mínimo", "n_leyenda": 1, "n_datos": 2,
            "logo": False,
        }
    elif scenario == "estandar":
        bloques = None
        contenido = {
            "titulo": "Estudio de erosión de suelos",
            "subtitulo": "Comarca de Granada · escenario actual",
            "empresa": "CartoCanvas S.L.", "n_leyenda": 2, "n_datos": 9,
            "notas": "Datos de ejemplo para revisión visual del plano.",
            "logo": True,
            "fuentes": "Fuente de datos: Modelo RUSLE 2026 (datos simulados)",
        }
    else:
        bloques = None
        contenido = {
            "titulo": "Estudio integral de erosión de suelos y análisis "
                       "multitemporal de coberturas en la comarca de Granada",
            "subtitulo": "Escenario actual y proyecciones · documento "
                         "técnico de seguimiento con metodología RUSLE",
            "empresa": "Organismo Público de Cartografía y Estudios "
                       "Territoriales",
            "n_leyenda": 37, "n_datos": 20,
            "notas": "Nota metodológica extensa con supuestos, limitaciones "
                     "y advertencias de uso del modelo. " * 12,
            "logo": True,
            "fuentes": "Fuente de datos: Modelo RUSLE 2026, series oficiales "
                       "de coberturas y datos topográficos derivados de LiDAR",
        }
    lay = Layout.cargar(
        template, formato, orientacion=orientacion, bloques=bloques,
        contenido=contenido,
    )
    x0, y0, x1, y1 = lay.zona_mm("mapa_principal")
    return x1 - x0, y1 - y0


def _synthetic_data(tmp: Path, zona_w: float, zona_h: float, tag: str):
    """Create data whose extent matches the map zone aspect at 1:12,500."""
    base_w = 12_500 * (zona_w / 1000.0) / 1.1
    base_h = 12_500 * (zona_h / 1000.0) / 1.1
    escala, _ = _escala_y_extent(
        (0.0, 0.0, base_w, base_h), zona_w, zona_h
    )
    ancho_m = escala * (zona_w / 1000.0) / 1.1
    alto_m = escala * (zona_h / 1000.0) / 1.1
    cx, cy = 432000.0, 4094000.0
    bounds = (
        cx - ancho_m / 2, cy - alto_m / 2,
        cx + ancho_m / 2, cy + alto_m / 2,
    )
    nx = 280
    ny = max(140, min(560, round(nx * alto_m / ancho_m)))
    yy, xx = np.mgrid[0:ny, 0:nx]
    x = xx / (nx - 1)
    y = yy / (ny - 1)
    campo = (
        52
        + 24 * np.sin(2.8 * math.pi * x) * np.cos(1.7 * math.pi * y)
        + 14 * np.sin(5.4 * math.pi * (x + y))
        + 8 * np.cos(7.0 * math.pi * (x - y))
    )
    datos = np.clip(campo, 0, 100).astype("float32")
    ruta = tmp / f"erosion_{tag}.tif"
    transform = from_bounds(*bounds, nx, ny)
    with rasterio.open(
        ruta,
        "w",
        driver="GTiff",
        width=nx,
        height=ny,
        count=1,
        dtype="float32",
        crs="EPSG:25830",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(datos, 1)

    x0, y0, x1, y1 = bounds
    w, h = x1 - x0, y1 - y0
    gdf = gpd.GeoDataFrame(
        geometry=[
            Polygon(
                [
                    (x0 + 0.20 * w, y0 + 0.25 * h),
                    (x0 + 0.36 * w, y0 + 0.14 * h),
                    (x0 + 0.68 * w, y0 + 0.18 * h),
                    (x0 + 0.78 * w, y0 + 0.42 * h),
                    (x0 + 0.72 * w, y0 + 0.72 * h),
                    (x0 + 0.46 * w, y0 + 0.82 * h),
                    (x0 + 0.22 * w, y0 + 0.66 * h),
                    (x0 + 0.20 * w, y0 + 0.25 * h),
                ]
            )
        ],
        crs="EPSG:25830",
    )
    return ruta, gdf


def _legend(scenario: str, ruta: Path, gdf: gpd.GeoDataFrame) -> cc.Leyenda:
    if scenario == "minimo":
        return cc.Leyenda(
            titulo="USO DEL SUELO",
            entradas=[
                cc.RasterPaleta(
                    str(ruta),
                    clases=[
                        cc.Clase(
                            0, 100, etiqueta="Zona de estudio",
                            color="#9fbfae",
                        )
                    ],
                )
            ],
        )
    if scenario == "estandar":
        return cc.Leyenda(
            titulo="EROSIÓN",
            entradas=[
                cc.RasterRampa(
                    str(ruta),
                    colormap="RdYlGn_r",
                    vmin=0,
                    vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
                cc.Geometria(
                    gdf,
                    relleno="#1d4ed8",
                    borde="#1e3a8a",
                    opacidad=0.18,
                    etiqueta="Zona de estudio",
                ),
            ],
        )
    clases = [
        cc.Clase(
            i * 100 / 36,
            (i + 1) * 100 / 36,
            etiqueta=f"Cobertura {i + 1:02d} · clase temática de seguimiento",
            color=PALETTE[i],
        )
        for i in range(36)
    ]
    return cc.Leyenda(
        titulo="COBERTURAS DEL SUELO",
        entradas=[
            cc.RasterPaleta(str(ruta), clases=clases),
            cc.Geometria(
                gdf,
                relleno="#1d4ed8",
                borde="#dc2626",
                opacidad=0.22,
                etiqueta="Zona de estudio delimitada",
            ),
        ],
    )


def _plano(
    scenario: str,
    template: str,
    formato: str,
    orientacion: str,
    salida: Path,
    ruta: Path,
    gdf: gpd.GeoDataFrame,
) -> cc.CartoMap:
    comun = {
        "salida": str(salida),
        "leyenda": _legend(scenario, ruta, gdf),
        "capas_principales": [],
        "capas_situacion": [],
        "layout": template,
        "formato": formato,
        "orientacion": orientacion,
        "dpi": DPI,
        "salida_png": str(salida.with_suffix(".png")),
        "escala_situacion": 250_000,
    }
    if scenario == "minimo":
        return cc.CartoMap(
            **comun,
            titulo="Plano mínimo",
            bloques=cc.Bloques(
                titulo=True,
                subtitulo=False,
                empresa=False,
                leyenda=True,
                situacion=False,
                escala=True,
                norte=False,
                datos=False,
                fuentes=False,
                notas=False,
                logo=False,
            ),
        )
    if scenario == "estandar":
        return cc.CartoMap(
            **comun,
            titulo="Estudio de erosión de suelos",
            subtitulo="Comarca de Granada · escenario actual",
            empresa="CartoCanvas S.L.",
            datos=[
                cc.Dato("Superficie", ""),
                cc.Dato("Escenario", "Actual"),
                cc.Dato("Propietario", "Ayuntamiento de Granada"),
                cc.Dato("Referencia", "EXP-2026-001"),
            ],
            notas="Datos de ejemplo para revisión visual del plano.",
            fuente_datos="Modelo RUSLE 2026 (datos simulados)",
            codigo_plano="CC-ER-001",
            version="1.0",
        )
    return cc.CartoMap(
        **comun,
        titulo=(
            "Estudio integral de erosión de suelos y análisis multitemporal "
            "de coberturas en la comarca de Granada para el periodo 2020-2026"
        ),
        subtitulo=(
            "Escenario actual y proyecciones · documento técnico de "
            "seguimiento con metodología RUSLE revisada"
        ),
        empresa="Organismo Público de Cartografía y Estudios Territoriales",
        datos=[
            cc.Dato(f"Metadato de control número {i + 1}", f"Valor extenso {i + 1}")
            for i in range(14)
        ],
        notas=(
            "Nota metodológica extensa con supuestos, limitaciones y "
            "advertencias de uso del modelo. " * 12
        ),
        fuente_datos=(
            "Modelo RUSLE 2026, series oficiales de coberturas y datos "
            "topográficos derivados de LiDAR (documentación de ejemplo)"
        ),
        autor="Unidad de Cartografía",
        codigo_plano="CC-ER-2026-001",
        version="2.3",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.*"):
        old.unlink()
    total = 0
    total_expected = len(FAMILIES) * len(PAPERS) * len(SCENARIOS)
    with tempfile.TemporaryDirectory(prefix="cartocanvas_gallery_") as tmp:
        for template, slug, orientacion in FAMILIES:
            for formato in PAPERS:
                for scenario in SCENARIOS:
                    nombre = f"{slug}_{formato}_{orientacion}_{scenario}"
                    zona_w, zona_h = _zona_mapa(
                        scenario, template, formato, orientacion
                    )
                    ruta, gdf = _synthetic_data(
                        Path(tmp), zona_w, zona_h, nombre
                    )
                    salida = OUT / f"{nombre}.pdf"
                    plano = _plano(
                        scenario, template, formato, orientacion,
                        salida, ruta, gdf,
                    )
                    plano.generar()
                    total += 1
                    print(
                        f"[{total:02d}/{total_expected}] {nombre}.pdf + .png"
                    )
    print(f"\nGalería generada en: {OUT} ({total * 2} archivos)")


if __name__ == "__main__":
    main()
