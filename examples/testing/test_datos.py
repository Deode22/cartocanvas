"""Test: filas personalizadas de 'Datos del plano' (nombres y valores)."""

import cartocanvas as cc

from _comun import RUSLE, plano_base


def main() -> None:
    plano = plano_base(
        "test_datos",
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
        datos=[
            cc.Dato("Superficie", ""),
            cc.Dato("Escenario", "Actual"),
            cc.Dato("Propietario", "Ayuntamiento de Granada"),
            cc.Dato("Referencia", "EXP-2026-001"),
        ],
    )
    ruta = plano.generar()
    print("Generado:", ruta)


if __name__ == "__main__":
    main()
