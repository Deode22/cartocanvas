"""Test: escala del mapa de situacion (cercana y lejana)."""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def _plano(nombre: str, escala: int) -> None:
    plano = plano_base(
        nombre,
        escala_situacion=escala,
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
            ],
        ),
    )
    print("Generado:", plano.generar())


def main() -> None:
    _plano("test_escala_situacion_2m", 2_000_000)
    _plano("test_escala_situacion_30m", 30_000_000)


if __name__ == "__main__":
    main()
