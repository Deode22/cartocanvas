"""Test: fuentes alternativas de titulos y cuerpo (Estilo)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    plano = plano_base(
        "test_fuentes",
        estilo=cc.Estilo(
            color_corporativo="#1f2937",
            fuente_titulos="Georgia",
            fuente_cuerpo="Verdana",
        ),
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
