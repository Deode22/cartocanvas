"""Test: titulo, subtitulo y empresa en la banda superior."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    plano = plano_base(
        "test_titulos",
        titulo="Estudio de erosion del suelo por RUSLE",
        subtitulo="Analisis multitemporal - escenario actual y proyecciones",
        empresa="CartoCanvas S.L. - Departamento de Cartografia",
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
