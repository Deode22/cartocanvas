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


def _estilo_monocromo() -> cc.Estilo:
    """Flat black-and-white institutional identity (no shadows)."""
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


def _estudios_monocromo(
    mup: gpd.GeoDataFrame,
    meta: dict,
) -> list[base.Estudio]:
    base_por_clave = {
        e.clave: e for e in base._estudios(mup, meta)
    }
    return [base_por_clave[clave] for clave in CONCEPTOS]


def main() -> None:
    base.CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    mup = gpd.read_file(base.MUP_FILE).to_crs(base.CRS_TARGET)
    transform, width, height, bounds = base._target_grid(mup)
    meta = base._preparar_sentinel(transform, width, height, bounds)
    base._preparar_terreno(transform, width, height)
    estudios = _estudios_monocromo(mup, meta)

    for old in list(OUT.glob("*.png")) + list(OUT.glob("*.pdf")):
        old.unlink()

    for estudio in estudios:
        png = OUT / f"{estudio.clave}_monocromo.png"
        with tempfile.TemporaryDirectory(
            prefix="cartocanvas_monocromo_"
        ) as tmp:
            plano = cc.CartoMap(
                salida=str(Path(tmp) / f"{estudio.clave}.pdf"),
                salida_png=str(png),
                titulo=estudio.titulo,
                subtitulo=estudio.subtitulo,
                empresa="Estudio",
                autor="Estudio · Cartografía Aplicada",
                estilo=_estilo_monocromo(),
                leyenda=estudio.leyenda,
                datos=list(estudio.datos),
                notas=estudio.notas,
                fuente_datos=estudio.fuente,
                codigo_plano=estudio.codigo,
                version="1.0",
                logo=str(base.LOGO),
                layout="normalized",
                formato="A4",
                orientacion="horizontal",
                capas_principales=None,
                capas_situacion=None,
                cache_dir=str(EXAMPLES / ".cache"),
                crs=base.CRS_TARGET,
                escala_situacion=8_000_000,
                lang="ES",
                dpi=DPI,
            )
            plano.generar()
        print(f"[OK] {png.relative_to(ROOT)}")

    print(f"\nMonochrome examples generated in: {OUT} ({len(estudios)} PNG)")


if __name__ == "__main__":
    main()
