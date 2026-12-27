"""Basic raster map example.

Uses ``examples/data/A_rusle_actual.tif`` (EPSG:32630) as a continuous colour
ramp layer. Downloading the default basemaps requires network access.

Run from the repository root::

    uv run python examples/basic/ejemplo_rusle.py
"""

from pathlib import Path

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
RUSLE = EXAMPLES / "data" / "A_rusle_actual.tif"
OUT = EXAMPLES / "output" / "ejemplo_rusle.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    plano = cc.CartoMap(
        salida=str(OUT),
        titulo="Estudio de erosion",
        subtitulo="Perdida de suelo por erosion (RUSLE)",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    str(RUSLE),
                    colormap="RdYlGn_r",
                    vmin=0,
                    vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
        datos=[
            cc.Dato("Superficie", ""),
            cc.Dato("Escenario", "Actual"),
        ],
        layout="normalized",
        formato="A4",
        cache_dir=str(EXAMPLES / ".cache"),
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print(
        f"Escala 1:{plano.escala} | Area {plano.area_calculada or 0.0:.2f} km2 "
        f"| Proyeccion {plano.crs_objetivo.to_string()[:40]}"
    )


if __name__ == "__main__":
    main()
