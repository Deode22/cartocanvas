"""Test: transparencia del raster (opacidad)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _plano(nombre: str, opacidad: float) -> None:
    plano = plano_base(
        nombre,
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    opacidad=opacidad, etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    print("Generado:", plano.generar())


def main() -> None:
    _plano("test_transparencia_30", 0.3)
    _plano("test_transparencia_100", 1.0)


if __name__ == "__main__":
    main()
