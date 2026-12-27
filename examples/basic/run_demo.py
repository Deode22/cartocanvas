"""Offline demo: generate a map from a local raster with no basemaps/network."""

from pathlib import Path

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
RUSLE = EXAMPLES / "data" / "A_rusle_actual.tif"
OUT = EXAMPLES / "output" / "plano_demo.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    entradas = [
        cc.RasterRampa(
            str(RUSLE),
            colormap="RdYlGn_r",
            vmin=0,
            vmax=100,
            etiqueta="RUSLE (t/ha/año)",
        ),
    ]
    plano = cc.CartoMap(
        salida=str(OUT),
        titulo="Estudio de erosion",
        subtitulo="Perdida de suelo por erosion (RUSLE)",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(titulo="EROSION", entradas=entradas),
        datos=[cc.Dato("Superficie", ""), cc.Dato("Escenario", "Actual")],
        layout="normalized",
        formato="A4",
        crs="auto",
        capas_principales=[],
        capas_situacion=[],
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print(
        f"Escala 1:{plano.escala} | Area {plano.area_calculada or 0.0:.2f} km2 "
        f"| CRS {str(plano.crs_objetivo)[:40]}"
    )


if __name__ == "__main__":
    main()
