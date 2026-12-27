"""Basic raster map example.

Uses ``examples/data/A_rusle_actual.tif`` (EPSG:32630) as a continuous colour
ramp layer. Downloading the default basemaps requires network access.

Run from the repository root::

    uv run python examples/basic/ejemplo_rusle.py
"""

from pathlib import Path

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
RUSLE = EXAMPLES / "data" / "A_rusle_actual.tif"
OUT = EXAMPLES / "output" / "ejemplo_rusle.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    map_obj = cc.CartoMap(
        output=str(OUT),
        title="Estudio de erosion",
        subtitle="Perdida de suelo por erosion (RUSLE)",
        company="CartoCanvas S.L.",
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    str(RUSLE),
                    colormap="RdYlGn_r",
                    vmin=0,
                    vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
            ],
        ),
        metadata=[
            cc.DataRow("Superficie", ""),
            cc.DataRow("Escenario", "Actual"),
        ],
        layout="normalized",
        format="A4",
        cache_dir=str(EXAMPLES / ".cache"),
    )
    path = map_obj.generate()
    print("Generado:", path)
    print(
        f"Escala 1:{map_obj.scale} | Area {map_obj.computed_area or 0.0:.2f} km2 "
        f"| Proyeccion {map_obj.target_crs.to_string()[:40]}"
    )


if __name__ == "__main__":
    main()
