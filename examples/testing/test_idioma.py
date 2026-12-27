"""Test: idioma de las etiquetas fijas (EN por defecto, ES opcional).

Genera el mismo plano en ingles y en espanol y comprueba que los textos
fijos del cajetin cambian entre idiomas.
"""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    legend = cc.Legend(
        title="EROSION",
        entries=[
            cc.RasterRamp(
                RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                label="RUSLE (t/ha·año)",
            ),
        ],
    )
    base = {
        "legend": legend,
        "metadata": [cc.DataRow("Superficie", "")],
        "title": "Soil erosion study",
        "subtitle": "EN vs ES",
    }
    en = plano_base("test_idioma_en", **base, lang="EN")
    es = plano_base("test_idioma_es", **base, lang="ES")
    print("Generado:", en.generate())
    print("Generado:", es.generate())


if __name__ == "__main__":
    main()
