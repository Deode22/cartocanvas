"""Test: paleta discreta con pocas y con muchas clases de color."""

import math

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _plano(nombre: str, clases: list[cc.Clase]) -> None:
    plano = plano_base(
        nombre,
        leyenda=cc.Leyenda(
            titulo="EROSION DISCRETA",
            entradas=[cc.RasterPaleta(RUSLE, clases=clases)],
        ),
    )
    print("Generado:", plano.generar())


def main() -> None:
    _plano(
        "test_paleta_pocas",
        [
            cc.Clase(-9999, 0, rango="Sin datos", color="#d9d9d9"),
            cc.Clase(0, 50, etiqueta="Baja", color="#fee08b"),
            cc.Clase(50, math.inf, etiqueta="Alta", color="#a50026"),
        ],
    )
    _plano(
        "test_paleta_muchas",
        [
            cc.Clase(-9999, 0, rango="Sin datos", color="#d9d9d9"),
            cc.Clase(0, 10, etiqueta="0 - 10", color="#ffffcc"),
            cc.Clase(10, 25, etiqueta="10 - 25", color="#c7e9b4"),
            cc.Clase(25, 50, etiqueta="25 - 50", color="#7fcdbb"),
            cc.Clase(50, 100, etiqueta="50 - 100", color="#41b6c4"),
            cc.Clase(100, 150, etiqueta="100 - 150", color="#2c7fb8"),
            cc.Clase(150, 200, etiqueta="150 - 200", color="#253494"),
            cc.Clase(200, math.inf, etiqueta="> 200", color="#081d58"),
        ],
    )


if __name__ == "__main__":
    main()
