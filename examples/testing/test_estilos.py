"""Test: estilos de layout (default, normalized, poster) x formatos A4/A3.

Genera un plano por cada combinacion con datos ricos (raster + geometria +
situacion + filas personalizadas) para revisar visualmente las tres
disposiciones en ambos tamanos de pagina.
"""

from _comun import RUSLE, plano_base, poligono_zona

import cartocanvas as cc

ESTILOS = ["default", "normalized", "poster"]
FORMATOS = ["A4", "A3"]


def _plano(nombre: str, layout: str, formato: str) -> None:
    poligono = poligono_zona()
    plano = plano_base(
        nombre,
        layout=layout,
        formato=formato,
        escala_situacion=2_000_000,
        leyenda=cc.Leyenda(
            titulo="EROSION",
            entradas=[
                cc.RasterRampa(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
                cc.Geometria(
                    poligono,
                    relleno="#1d4ed8",
                    borde="#dc2626",
                    opacidad=0.3,
                    etiqueta="Zona de estudio",
                ),
            ],
        ),
        datos=[
            cc.Dato("Superficie", ""),
            cc.Dato("Escenario", "Actual"),
            cc.Dato("Propietario", "Ayuntamiento de Granada"),
            cc.Dato("Referencia", "EXP-2026-001"),
        ],
    )
    print("Generado:", plano.generar())


def main() -> None:
    for estilo in ESTILOS:
        for formato in FORMATOS:
            _plano(f"test_estilos_{estilo}_{formato}", estilo, formato)


if __name__ == "__main__":
    main()
