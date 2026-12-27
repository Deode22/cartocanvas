"""Test: fuentes alternativas de titulos y cuerpo (Estilo)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    map_obj = plano_base(
        "test_fuentes",
        style=cc.Style(
            corporate_color="#1f2937",
            title_font="Georgia",
            body_font="Verdana",
        ),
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
