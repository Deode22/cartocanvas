"""Demo offline: genera un plano con raster local, sin capas base (sin red)."""

import os

import cartocanvas as cc

AQUI = os.path.dirname(os.path.abspath(__file__))
RUSLE = os.path.join(AQUI, "A_rusle_actual.tif")
GEO = os.path.join(AQUI, "test.geojson")
OUT = os.path.join(AQUI, "output", "plano_demo.pdf")


def main() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    entradas = [
        cc.RasterRampa(
            RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
            etiqueta="RUSLE (t/ha/año)",
        ),
    ]
    plano = cc.CartoMap(
        salida=OUT,
        titulo="Estudio de erosion",
        subtitulo="Perdida de suelo por erosion (RUSLE)",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(titulo="EROSION", entradas=entradas),
        datos=[cc.Dato("Superficie", ""), cc.Dato("Escenario", "Actual")],
        layout="a4_landscape",
        crs="auto",
        capas_principales=[],
        capas_situacion=[],
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print("Escala 1:%d | Area %.2f km2 | CRS %s"
          % (plano.escala, plano.area_calculada or 0.0,
             str(plano.crs_objetivo)[:40]))


if __name__ == "__main__":
    main()
