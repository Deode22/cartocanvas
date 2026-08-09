"""Test: rampas de color y estiramiento de vmin/vmax."""

import cartocanvas as cc

from _comun import RUSLE, plano_base


def _plano(nombre: str, colormap: str, vmax: int) -> None:
    plano = plano_base(
        nombre,
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap=colormap, vmin=0, vmax=vmax,
                    etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    print("Generado:", plano.generar())


def main() -> None:
    _plano("test_rampa_terrain", "terrain", 100)
    _plano("test_rampa_estirar", "RdYlGn_r", 50)


if __name__ == "__main__":
    main()
