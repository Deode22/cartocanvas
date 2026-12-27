"""Test: geometria con relleno azul al 30 % de opacidad y borde rojo."""

from _comun import POLIGONO, plano_base

import cartocanvas as cc


def main() -> None:
    map_obj = plano_base(
        "test_geometria",
        legend=cc.Legend(
            title="AMBITO",
            entries=[
                cc.Geometry(
                    POLIGONO,
                    fill="#1d4ed8",
                    stroke="#dc2626",
                    stroke_width=1.5,
                    opacity=0.3,
                    label="Zona de estudio",
                ),
            ],
        ),
    )
    path = map_obj.generate()
    print("Generado:", path)


if __name__ == "__main__":
    main()
