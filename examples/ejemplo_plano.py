"""Ejemplo de generacion de un plano cartografico con CartoCanvas.

Usa los datos de ejemplo de esta carpeta:

- ``A_rusle_actual.tif``  capa RUSLE (rampa de color continua).
- ``test.geojson``        geometria vectorial (EPSG:25830).

Ejecutar desde la raiz del proyecto:

    python examples/ejemplo_plano.py

Requiere que el paquete cartocanvas este instalado o en el PYTHONPATH.
"""

import os

import cartocanvas as cc

AQUI = os.path.dirname(os.path.abspath(__file__))
RUSLE = os.path.join(AQUI, "A_rusle_actual.tif")
POLIGONO = os.path.join(AQUI, "test.geojson")


def main() -> None:
    plano = cc.CartoMap(
        salida=os.path.join(AQUI, "plano_ejemplo.pdf"),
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
                cc.Geometria(
                    POLIGONO,
                    relleno="#3b6ea5",
                    borde="#1f3864",
                    etiqueta="Zona de estudio",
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
