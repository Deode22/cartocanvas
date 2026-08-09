"""Ejemplo 2: plano con una geometria vectorial.

Usa ``test.geojson`` (EPSG:25830) como capa de datos con relleno y borde.

Ejecutar desde la raiz del proyecto:

    python examples/ejemplo_geometria.py
"""

import os

import cartocanvas as cc

AQUI = os.path.dirname(os.path.abspath(__file__))
POLIGONO = os.path.join(AQUI, "test.geojson")


def main() -> None:
    plano = cc.CartoMap(
        salida=os.path.join(AQUI, "plano_geometria.pdf"),
        titulo="Ambito de estudio",
        subtitulo="Delimitacion del area de trabajo",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(
            titulo="AMBITO",
            entradas=[
                cc.Geometria(
                    POLIGONO,
                    relleno="#3b6ea5",
                    borde="#1f3864",
                    etiqueta="Zona de estudio",
                ),
            ],
        ),
        datos=[
            cc.Dato("Provincia", ""),
        ],
        layout="a4_landscape",
        cache_dir=os.path.join(AQUI, ".cache"),
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print(
        "Escala 1:%d | Proyeccion %s"
        % (plano.escala, plano.crs_objetivo.to_string()[:40])
    )


if __name__ == "__main__":
    main()
