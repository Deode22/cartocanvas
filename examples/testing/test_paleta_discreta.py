"""Test: paleta discreta con pocas y con muchas clases de color."""

import math

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _build_map(name: str, classes: list[cc.LegendClass]) -> None:
    map_obj = plano_base(
        name,
        legend=cc.Legend(
            title="EROSION DISCRETA",
            entries=[cc.RasterPalette(RUSLE, classes=classes)],
        ),
    )
    print("Generado:", map_obj.generate())


def main() -> None:
    _build_map(
        "test_paleta_pocas",
        [
            cc.LegendClass(-9999, 0, range_label="Sin datos", color="#d9d9d9"),
            cc.LegendClass(0, 50, label="Baja", color="#fee08b"),
            cc.LegendClass(50, math.inf, label="Alta", color="#a50026"),
        ],
    )
    _build_map(
        "test_paleta_muchas",
        [
            cc.LegendClass(-9999, 0, range_label="Sin datos", color="#d9d9d9"),
            cc.LegendClass(0, 10, label="0 - 10", color="#ffffcc"),
            cc.LegendClass(10, 25, label="10 - 25", color="#c7e9b4"),
            cc.LegendClass(25, 50, label="25 - 50", color="#7fcdbb"),
            cc.LegendClass(50, 100, label="50 - 100", color="#41b6c4"),
            cc.LegendClass(100, 150, label="100 - 150", color="#2c7fb8"),
            cc.LegendClass(150, 200, label="150 - 200", color="#253494"),
            cc.LegendClass(200, math.inf, label="> 200", color="#081d58"),
        ],
    )


if __name__ == "__main__":
    main()
