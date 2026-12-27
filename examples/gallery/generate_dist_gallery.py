"""Generate the English product showcase suite for Esparraguera.

Outputs only PNG files to ``examples/output_dist/``:

* Location map (poster horizontal/vertical, monochrome black layout) - uses
  the original coloured MUP polygon over PNOA and Esri Community Map.
* TRI map (normalized horizontal/vertical, corporate colour #BF935E, normal
  sans-serif typography, coloured data) - no title background shading.
* ISO-norm TRI map (ISO 5457/7200 technical sheet, clean margins, monochrome
  chrome, horizontal/vertical) with compact EPSG projection metadata.
* Preferential accumulation zones map (poster horizontal/vertical, corporate
  colour #BF935E, typewriter typography).

All maps use the CartoCanvas logo from ``docs/assets/`` and English text.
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

LOGO_PNG = ROOT / "docs" / "assets" / "logo.png"
LOGO_JPEG = ROOT / "docs" / "assets" / "logo.jpeg"
LOGO = LOGO_PNG if LOGO_PNG.exists() else LOGO_JPEG


def _typewriter_font() -> str:
    from matplotlib import font_manager

    for candidate in ("Courier New", "DejaVu Sans Mono"):
        try:
            font_manager.findfont(candidate, fallback_to_default=False)
            return candidate
        except Exception:
            continue
    return "DejaVu Sans Mono"


def _estilo_corporativo(typewriter: bool = False) -> cc.Estilo:
    fuente = _typewriter_font() if typewriter else "DejaVu Sans"
    return cc.Estilo(
        color_corporativo="#BF935E",
        color_texto="#2B2926",
        color_muted="#6E655B",
        color_linea="#E7DCCD",
        color_grilla="#CDBFA9",
        color_fondo="#FBF9F5",
        color_marcador="#BF935E",
        color_papel="#FFFFFF",
        color_panel="#FFFFFF",
        color_panel_suave="#F7F1E8",
        color_acento="#BF935E",
        fuente_titulos=fuente,
        fuente_cuerpo=fuente,
        sombra_placa=True,
        estilo_titulo=cc.EstiloTitulo(
            color_fondo="#BF935E",
            opacidad_fondo=0.0,
            color_texto="#BF935E",
            color_subtitulo="#6E655B",
            color_meta="#6E655B",
            color_acento="#BF935E",
        ),
    )


def _estilo_monocromo(typewriter: bool = True) -> cc.Estilo:
    fuente = _typewriter_font() if typewriter else "DejaVu Sans"
    return cc.Estilo(
        color_corporativo="#000000",
        color_texto="#1A1A1A",
        color_muted="#555555",
        color_linea="#C8C8C8",
        color_grilla="#A0A0A0",
        color_fondo="#F5F5F5",
        color_marcador="#000000",
        color_papel="#FFFFFF",
        color_panel="#FFFFFF",
        color_panel_suave="#F2F2F2",
        color_acento="#000000",
        fuente_titulos=fuente,
        fuente_cuerpo=fuente,
        sombra_placa=False,
        estilo_titulo=cc.EstiloTitulo(
            color_fondo="#000000",
            opacidad_fondo=0.0,
            color_texto="#111111",
            color_subtitulo="#555555",
            color_meta="#555555",
            color_acento="#000000",
        ),
    )


def _limite_mup(mup: gpd.GeoDataFrame) -> cc.Geometria:
    return cc.Geometria(
        mup,
        relleno="none",
        borde="#6E2A0E",
        borde_grosor=1.2,
        opacidad=1.0,
        etiqueta="MUP No. 132 boundary",
    )


def _estudios(mup: gpd.GeoDataFrame) -> dict[str, base.Estudio]:
    limite = _limite_mup(mup)
    return {
        "location": base.Estudio(
            clave="location",
            titulo="Location · MUP No. 132",
            subtitulo=(
                "Esparraguera Public Forest · Castellón · 199.88 ha"
            ),
            leyenda=cc.Leyenda(
                titulo="LOCATION",
                entradas=[
                    cc.Geometria(
                        mup,
                        relleno="#C8672F",
                        borde="#6E2A0E",
                        borde_grosor=1.4,
                        opacidad=0.35,
                        etiqueta="MUP No. 132 · Esparraguera",
                    ),
                    cc.TextoLeyenda("Area: 199.88 ha"),
                ],
            ),
            datos=(
                cc.Dato("Area", "199.88 ha"),
                cc.Dato("Province", "Castellón"),
                cc.Dato("Code", "UPES5220063"),
            ),
            notas=(
                "Public Utility Forest No. 132 in the Castellón Public "
                "Utility Forest Catalogue. Official forest boundary "
                "(199.88 ha)."
            ),
            fuente=(
                "Castellón Public Utility Forest Catalogue · "
                "Forest boundary"
            ),
            codigo="CC-MUP132-LOC",
        ),
        "tri": base.Estudio(
            clave="tri",
            titulo="Terrain Ruggedness Index (TRI)",
            subtitulo=(
                "Hydrological analysis · 10 m DEM · "
                "MUP No. 132 Esparraguera"
            ),
            leyenda=cc.Leyenda(
                titulo="RUGGEDNESS (TRI)",
                entradas=[
                    cc.RasterRampa(
                        str(base.TRI_FILE),
                        colormap="YlOrBr",
                        vmin=0.0,
                        vmax=30.0,
                        opacidad=0.78,
                        etiqueta="TRI (Riley et al.)",
                    ),
                    limite,
                ],
            ),
            datos=(
                cc.Dato("Area", "199.88 ha"),
                cc.Dato("Source", "2 m DEM"),
                cc.Dato("Resolution", "10 m"),
                cc.Dato("Scope", "MUP No. 132"),
            ),
            notas=(
                "Terrain Ruggedness Index (TRI) of Riley et al. computed "
                "from the 10 m DEM; higher values indicate more rugged "
                "terrain."
            ),
            fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
            codigo="CC-MUP132-TRI",
        ),
        "accumulation_zones": base.Estudio(
            clave="accumulation_zones",
            titulo="Preferential Accumulation Zones",
            subtitulo=(
                "Runoff corridors · 10 m DEM · "
                "MUP No. 132 Esparraguera"
            ),
            leyenda=cc.Leyenda(
                titulo="ACCUMULATION ZONES",
                entradas=[
                    cc.RasterPaleta(
                        str(base.ACC_FILE),
                        clases=[
                            cc.Clase(
                                1, 100, rango="< 1 ha",
                                etiqueta="Low accumulation",
                                color="#DEEBF7",
                            ),
                            cc.Clase(
                                100, 1000, rango="1 - 10 ha",
                                etiqueta="Medium accumulation",
                                color="#9ECAE1",
                            ),
                            cc.Clase(
                                1000, 5000, rango="10 - 50 ha",
                                etiqueta="High accumulation",
                                color="#4292C6",
                            ),
                            cc.Clase(
                                5000, math.inf,
                                rango="> 50 ha",
                                etiqueta="Preferential corridor",
                                color="#08306B",
                            ),
                        ],
                        opacidad=0.80,
                    ),
                    limite,
                ],
            ),
            datos=(
                cc.Dato("Area", "199.88 ha"),
                cc.Dato("Source", "2 m DEM"),
                cc.Dato("Resolution", "10 m"),
                cc.Dato("Scope", "MUP No. 132"),
            ),
            notas=(
                "D8 flow-accumulation classification by contributing "
                "area: low (< 1 ha), medium (1-10 ha), high (10-50 ha) "
                "and preferential corridors (> 50 ha)."
            ),
            fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Own analysis",
            codigo="CC-MUP132-ACC",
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
    base._preparar_terreno(transform, width, height)
    estudios = _estudios(mup)

    propios = {case[0] for case in CASES}
    for nombre in propios:
        for ext in (".png", ".pdf"):
            old = OUT / f"{nombre}{ext}"
            if old.exists():
                old.unlink()

    estilos = {
        "mono": _estilo_monocromo(typewriter=True),
        "color": _estilo_corporativo(typewriter=False),
        "color_poster": _estilo_corporativo(typewriter=True),
    }
    for nombre, clave, layout, orientacion, estilo_clave in CASES:
        estudio = estudios[clave]
        png = OUT / f"{nombre}.png"
        with tempfile.TemporaryDirectory(prefix="cartocanvas_dist_") as tmp:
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
                logo=str(LOGO),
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

    print(f"\nProduct suite generated in: {OUT} ({len(CASES)} PNG)")


if __name__ == "__main__":
    main()
