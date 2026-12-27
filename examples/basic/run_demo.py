"""Offline demo: generate a map from a local raster with no basemaps/network."""

from pathlib import Path

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
RUSLE = EXAMPLES / "data" / "A_rusle_actual.tif"
OUT = EXAMPLES / "output" / "plano_demo.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    entries = [
        cc.RasterRamp(
            str(RUSLE),
            colormap="RdYlGn_r",
            vmin=0,
            vmax=100,
            label="RUSLE (t/ha/año)",
        ),
    ]
    map_obj = cc.CartoMap(
        output=str(OUT),
        title="Estudio de erosion",
        subtitle="Perdida de suelo por erosion (RUSLE)",
        company="CartoCanvas S.L.",
        legend=cc.Legend(title="EROSION", entries=entries),
        metadata=[cc.DataRow("Superficie", ""), cc.DataRow("Escenario", "Actual")],
        layout="normalized",
        format="A4",
        crs="auto",
        main_layers=[],
        locator_layers=[],
    )
    path = map_obj.generate()
    print("Generado:", path)
    print(
        f"Escala 1:{map_obj.scale} | Area {map_obj.computed_area or 0.0:.2f} km2 "
        f"| CRS {str(map_obj.target_crs)[:40]}"
    )


if __name__ == "__main__":
    main()
