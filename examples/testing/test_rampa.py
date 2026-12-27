"""Test: rampas de color y estiramiento de vmin/vmax."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _build_map(name: str, colormap: str, vmax: int) -> None:
    map_obj = plano_base(
        name,
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap=colormap, vmin=0, vmax=vmax,
                    label="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    print("Generado:", map_obj.generate())


def main() -> None:
    _build_map("test_rampa_terrain", "terrain", 100)
    _build_map("test_rampa_estirar", "RdYlGn_r", 50)


if __name__ == "__main__":
    main()
