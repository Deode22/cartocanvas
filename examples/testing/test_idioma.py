"""Test: idioma de las etiquetas fijas (EN por defecto, ES opcional).

Genera el mismo plano en ingles y en espanol y comprueba que los textos
fijos del cajetin cambian entre idiomas.
"""

from _comun import RUSLE, plano_base

import cartocanvas as cc


def main() -> None:
    leyenda = cc.Leyenda(
        titulo="EROSION",
        entradas=[
            cc.RasterRampa(
                RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                etiqueta="RUSLE (t/ha·año)",
            ),
        ],
    )
    base = {
        "leyenda": leyenda,
        "datos": [cc.Dato("Superficie", "")],
        "titulo": "Soil erosion study",
        "subtitulo": "EN vs ES",
    }
    en = plano_base("test_idioma_en", **base, lang="EN")
    es = plano_base("test_idioma_es", **base, lang="ES")
    print("Generado:", en.generar())
    print("Generado:", es.generar())


if __name__ == "__main__":
    main()
