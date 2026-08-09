"""Test: leyenda con todos los tipos de fila (rampa, color, texto)."""

import cartocanvas as cc

from _comun import RUSLE, plano_base, poligono_zona


def main() -> None:
    plano = plano_base(
        "test_leyenda",
        leyenda=cc.Leyenda(
            titulo="LEYENDA DEL ESTUDIO",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
                cc.Geometria(
                    poligono_zona(),
                    relleno="#3b6ea5", borde="#1f3864",
                    etiqueta="Zona de estudio",
                ),
                cc.TextoLeyenda("Nota: datos simulados"),
                cc.TextoLeyenda(
                    "Clave: > 100 t/ha·año = critico", color="#a50026"
                ),
            ],
        ),
    )
    ruta = plano.generar()
    print("Generado:", ruta)


if __name__ == "__main__":
    main()
