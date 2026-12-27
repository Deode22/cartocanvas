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
    plano = cc.CartoMap(
        salida=str(OUT),
        titulo="Ambito de estudio",
        subtitulo="Delimitacion del area de trabajo",
        empresa="CartoCanvas S.L.",
        leyenda=cc.Leyenda(
            titulo="AMBITO",
            entradas=[
                cc.Geometria(
                    str(POLIGONO),
                    relleno="#3b6ea5",
                    borde="#1f3864",
                    etiqueta="Zona de estudio",
                ),
            ],
        ),
        datos=[cc.Dato("Provincia", "")],
        layout="normalized",
        formato="A4",
        cache_dir=str(EXAMPLES / ".cache"),
    )
    ruta = plano.generar()
    print("Generado:", ruta)
    print(
        f"Escala 1:{plano.escala} | "
        f"Proyeccion {plano.crs_objetivo.to_string()[:40]}"
    )


if __name__ == "__main__":
    main()
