"""Test: titulo, subtitulo y empresa en la banda superior."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    map_obj = plano_base(
        "test_titulos",
        title="Estudio de erosion del suelo por RUSLE",
        subtitle="Analisis multitemporal - escenario actual y proyecciones",
        company="CartoCanvas S.L. - Departamento de Cartografia",
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    path = map_obj.generate()
    print("Generado:", path)


if __name__ == "__main__":
    main()
