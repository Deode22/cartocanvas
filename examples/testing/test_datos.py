"""Test: filas personalizadas de 'Datos del plano' (nombres y valores)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    map_obj = plano_base(
        "test_datos",
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
            ],
        ),
        metadata=[
            cc.DataRow("Superficie", ""),
            cc.DataRow("Escenario", "Actual"),
            cc.DataRow("Propietario", "Ayuntamiento de Granada"),
            cc.DataRow("Referencia", "EXP-2026-001"),
        ],
    )
    path = map_obj.generate()
    print("Generado:", path)


if __name__ == "__main__":
    main()
