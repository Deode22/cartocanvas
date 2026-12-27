"""Test: filas personalizadas de 'Datos del plano' (nombres y valores)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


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
