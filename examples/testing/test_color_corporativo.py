"""Test: color corporativo personalizado (Estilo)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    plano = plano_base(
        "test_color_corporativo",
        estilo=cc.Estilo(color_corporativo="#0b8043"),
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    ruta = plano.generar()
    print("Generado:", ruta)


if __name__ == "__main__":
    main()
