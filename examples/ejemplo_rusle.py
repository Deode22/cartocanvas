"""Ejemplo 1: plano con un raster de erosion RUSLE.

Usa ``A_rusle_actual.tif`` (EPSG:32630) como capa de datos con rampa de
color continua.

Ejecutar desde la raiz del proyecto:

    python examples/ejemplo_rusle.py
"""

import os

import cartocanvas as cc

AQUI = os.path.dirname(os.path.abspath(__file__))
RUSLE = os.path.join(AQUI, "A_rusle_actual.tif")


def main() -> None:
    plano = cc.CartoMap(
        salida=os.path.join(AQUI, "plano_rusle.pdf"),
        titulo="Estudio de erosion",
        subtitulo="Perdida de suelo por erosion (RUSLE)",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE,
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
        layout="a4_landscape",
        cache_dir=os.path.join(AQUI, ".cache"),
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print(
        "Escala 1:%d | Area %.2f km2 | Proyeccion %s"
        % (plano.escala, plano.area_calculada or 0.0,
           plano.crs_objetivo.to_string()[:40])
    )


if __name__ == "__main__":
    main()
