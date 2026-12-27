"""Basic vector map example.

Uses ``examples/data/zona_estudio.geojson`` as a filled and outlined vector
layer. Downloading the default basemaps requires network access.

Run from the repository root::

    uv run python examples/basic/ejemplo_geometria.py
"""

from pathlib import Path

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
POLIGONO = EXAMPLES / "data" / "zona_estudio.geojson"
OUT = EXAMPLES / "output" / "ejemplo_geometria.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    map_obj = cc.CartoMap(
        output=str(OUT),
        title="Ambito de estudio",
        subtitle="Delimitacion del area de trabajo",
        company="CartoCanvas S.L.",
        legend=cc.Legend(
            title="AMBITO",
            entries=[
                cc.Geometry(
                    str(POLIGONO),
                    fill="#3b6ea5",
                    stroke="#1f3864",
                    label="Zona de estudio",
                ),
            ],
        ),
        metadata=[cc.DataRow("Provincia", "")],
        layout="normalized",
        format="A4",
        cache_dir=str(EXAMPLES / ".cache"),
    )
    path = map_obj.generate()
    print("Generado:", path)
    print(
        f"Escala 1:{map_obj.scale} | "
        f"Proyeccion {map_obj.target_crs.to_string()[:40]}"
    )


if __name__ == "__main__":
    main()
