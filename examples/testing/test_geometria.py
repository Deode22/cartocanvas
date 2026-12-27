"""Test: geometria con relleno azul al 30 % de opacidad y borde rojo."""

from _comun import POLIGONO, plano_base

import cartocanvas as cc


def main() -> None:
    plano = plano_base(
        "test_geometria",
        leyenda=cc.Leyenda(
            titulo="AMBITO",
            entradas=[
                cc.Geometria(
                    POLIGONO,
                    relleno="#1d4ed8",
                    borde="#dc2626",
                    borde_grosor=1.5,
                    opacidad=0.3,
                    etiqueta="Zona de estudio",
                ),
            ],
        ),
    )
    ruta = plano.generar()
    print("Generado:", ruta)


if __name__ == "__main__":
    main()
