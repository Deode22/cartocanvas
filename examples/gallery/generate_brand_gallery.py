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


def _estilo_estudio() -> cc.Estilo:
    """Warm sunset-orange identity for Estudio."""
    return cc.Estilo(
        color_corporativo="#C8672F",
        color_texto="#2E2A26",
        color_muted="#76675D",
        color_linea="#E7D6C6",
        color_grilla="#CDBBB0",
        color_fondo="#FBF6F0",
        color_marcador="#C8672F",
        color_papel="#FFFDF9",
        color_panel="#FFFBF6",
        color_panel_suave="#FBF1E7",
        color_acento="#E6A15A",
        estilo_titulo=cc.EstiloTitulo(
            color_fondo="#C8672F",
            opacidad_fondo=0.12,
            color_texto="#8C3F18",
            color_subtitulo="#6F5D52",
            color_meta="#6F5D52",
            color_acento="#E6A15A",
        ),
    )


def _estilo_company() -> cc.Estilo:
    """Soft sage-green identity for Company Inc."""
    return cc.Estilo(
        color_corporativo="#4F7D5A",
        color_texto="#1F3A4D",
        color_muted="#64766A",
        color_linea="#D6E2D8",
        color_grilla="#AFC4B2",
        color_fondo="#F5F9F5",
        color_marcador="#4F7D5A",
        color_papel="#FBFDFB",
        color_panel="#FFFFFF",
        color_panel_suave="#F1F6F2",
        color_acento="#7FA98A",
        estilo_titulo=cc.EstiloTitulo(
            color_fondo="#4F7D5A",
            opacidad_fondo=0.12,
            color_texto="#2F5D40",
            color_subtitulo="#64766A",
            color_meta="#64766A",
            color_acento="#7FA98A",
        ),
    )


def _plano_estudio(
    template: str,
    orientacion: str,
    salida_pdf: Path,
    salida_png: Path,
) -> cc.CartoMap:
    return cc.CartoMap(
        salida=str(salida_pdf),
        salida_png=str(salida_png),
        titulo="Soil Loss Study",
        subtitulo="RUSLE erosion assessment · Granada Province · 10 m grid",
        empresa="Estudio",
        autor="Estudio · Cartografía Aplicada",
        estilo=_estilo_estudio(),
        leyenda=cc.Leyenda(
            titulo="SOIL LOSS",
            entradas=[
                cc.RasterRampa(
                    str(RUSLE),
                    colormap="OrRd",
                    vmin=0,
                    vmax=150,
                    opacidad=0.60,
                    etiqueta="Soil loss (t ha⁻¹ yr⁻¹)",
                ),
                cc.TextoLeyenda("RUSLE revised model · 10 m resolution"),
            ],
        ),
        datos=[
            cc.Dato("Surface", ""),
            cc.Dato("Scenario", "Current"),
            cc.Dato("Model", "RUSLE revised"),
            cc.Dato("Resolution", "10 m"),
        ],
        notas=(
            "Estimated annual soil loss using the revised RUSLE model. "
            "Higher values identify priority areas for erosion control."
        ),
        fuente_datos="RUSLE model output · 10 m sample raster (EPSG:32630)",
        codigo_plano="EST-RUSLE-2026-01",
        version="1.0",
        logo=str(ESTUDIO_LOGO),
        layout=template,
        formato="A4",
        orientacion=orientacion,
        bloques=cc.Bloques(
            titulo=True,
            subtitulo=True,
            empresa=True,
            leyenda=True,
            situacion=True,
            escala=True,
            norte=True,
            datos=True,
            fuentes=True,
            notas=True,
            logo=True,
        ),
        capas_principales=None,
        capas_situacion=None,
        cache_dir=str(EXAMPLES / ".cache"),
        crs="auto",
        escala_situacion=8_000_000,
        lang="EN",
        dpi=DPI,
    )


def _plano_company(
    template: str,
    orientacion: str,
    salida_pdf: Path,
    salida_png: Path,
) -> cc.CartoMap:
    municipios = gpd.read_file(MUNICIPIOS)
    granada = municipios[municipios["name"] == "Granada"].copy()
    return cc.CartoMap(
        salida=str(salida_pdf),
        salida_png=str(salida_png),
        titulo="Localization of Due Diligence",
        subtitulo="Vega de Granada · Preliminary site screening · Spain",
        empresa="Company Inc.",
        autor="Company Inc. · Due Diligence",
        estilo=_estilo_company(),
        leyenda=cc.Leyenda(
            titulo="SITE LOCALIZATION",
            entradas=[
                cc.Geometria(
                    municipios,
                    relleno="#BFD8C5",
                    borde="#4F7D5A",
                    borde_grosor=0.7,
                    opacidad=0.75,
                    etiqueta="Vega de Granada · 7 municipalities",
                ),
                cc.Geometria(
                    granada,
                    relleno="#4F7D5A",
                    borde="#234A34",
                    borde_grosor=1.0,
                    opacidad=0.90,
                    etiqueta="Target municipality · Granada",
                ),
                cc.TextoLeyenda("Screening scope: preliminary review"),
            ],
        ),
        datos=[
            cc.Dato("Region", "Vega de Granada"),
            cc.Dato("Province", "Granada, Spain"),
            cc.Dato("Municipalities", "7"),
            cc.Dato("Focus", "Granada"),
            cc.Dato("Reference", "DD-2026-04"),
        ],
        notas=(
            "Preliminary due-diligence localization across the Vega de Granada. "
            "The highlighted municipality marks the target area for initial "
            "site review."
        ),
        fuente_datos="© OpenStreetMap (ODbL)",
        codigo_plano="CMP-DD-2026-01",
        version="1.0",
        logo=str(COMPANY_LOGO),
        layout=template,
        formato="A4",
        orientacion=orientacion,
        bloques=cc.Bloques(
            titulo=True,
            subtitulo=True,
            empresa=True,
            leyenda=True,
            situacion=True,
            escala=True,
            norte=True,
            datos=True,
            fuentes=True,
            notas=True,
            logo=True,
        ),
        capas_principales=None,
        capas_situacion=None,
        cache_dir=str(EXAMPLES / ".cache"),
        crs="auto",
        escala_situacion=8_000_000,
        lang="EN",
        dpi=DPI,
    )


CASES = (
    (
        "estudio_normalized_A4_horizontal",
        "normalized",
        "horizontal",
        _plano_estudio,
    ),
    (
        "estudio_vertical_normalized_A4_vertical",
        "vertical_normalized",
        "vertical",
        _plano_estudio,
    ),
    (
        "company_poster_A4_horizontal",
        "poster",
        "horizontal",
        _plano_company,
    ),
    (
        "company_vertical_poster_A4_vertical",
        "vertical_poster",
        "vertical",
        _plano_company,
    ),
)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()

    for nombre, template, orientacion, factory in CASES:
        salida = OUT / f"{nombre}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_brand_") as tmp:
            # Generate the intermediate PDF in a temporary folder so only the
            # requested PNG previews remain in the review gallery folder.
            pdf = Path(tmp) / f"{nombre}.pdf"
            plano = factory(template, orientacion, pdf, salida)
            plano.generar()
        print(f"[OK] {salida.relative_to(ROOT)}")

    print(f"\nBrand gallery generated in: {OUT} ({len(CASES)} PNG files)")


if __name__ == "__main__":
    main()
