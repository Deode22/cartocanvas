"""Test: escala del mapa de situacion (cercana y lejana)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _build_map(name: str, scale: int) -> None:
    map_obj = plano_base(
        name,
        locator_scale=scale,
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
    print("Generado:", map_obj.generate())


def main() -> None:
    _build_map("test_escala_situacion_2m", 2_000_000)
    _build_map("test_escala_situacion_30m", 30_000_000)


if __name__ == "__main__":
    main()
