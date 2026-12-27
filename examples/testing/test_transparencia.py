"""Test: transparencia del raster (opacidad)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _build_map(name: str, opacity: float) -> None:
    map_obj = plano_base(
        name,
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    opacity=opacity, label="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    print("Generado:", map_obj.generate())


def main() -> None:
    _build_map("test_transparencia_30", 0.3)
    _build_map("test_transparencia_100", 1.0)


if __name__ == "__main__":
    main()
