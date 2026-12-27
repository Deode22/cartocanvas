"""Test: leyenda con todos los tipos de fila (rampa, color, texto)."""

from _comun import RUSLE, plano_base, zone_polygon

import cartocanvas as cc


def main() -> None:
    map_obj = plano_base(
        "test_leyenda",
        legend=cc.Legend(
            title="LEYENDA DEL ESTUDIO",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
                cc.Geometry(
                    zone_polygon(),
                    fill="#3b6ea5", stroke="#1f3864",
                    label="Zona de estudio",
                ),
                cc.LegendText("Nota: datos simulados"),
                cc.LegendText(
                    "Clave: > 100 t/ha·año = critico", color="#a50026"
                ),
            ],
        ),
    )
    path = map_obj.generate()
    print("Generado:", path)


if __name__ == "__main__":
    main()
