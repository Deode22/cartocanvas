"""Test: estilos de layout (default, normalized, poster) x formatos A4/A3.

Genera un plano por cada combinacion con datos ricos (raster + geometria +
situacion + filas personalizadas) para revisar visualmente las tres
disposiciones en ambos tamanos de pagina.
"""

from _comun import RUSLE, plano_base, zone_polygon

import cartocanvas as cc

LAYOUT_STYLES = ["default", "normalized", "poster"]
PAGE_FORMATS = ["A4", "A3"]


def _build_map(name: str, layout: str, format: str) -> None:
    polygon = zone_polygon()
    map_obj = plano_base(
        name,
        layout=layout,
        format=format,
        locator_scale=2_000_000,
        legend=cc.Legend(
            title="EROSION",
            entries=[
                cc.RasterRamp(
                    RUSLE, colormap="RdYlGn_r", vmin=0, vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
                cc.Geometry(
                    polygon,
                    fill="#1d4ed8",
                    stroke="#dc2626",
                    opacity=0.3,
                    label="Zona de estudio",
                ),
            ],
        ),
        metadata=[
            cc.DataRow("Superficie", ""),
            cc.DataRow("Escenario", "Actual"),
            cc.DataRow("Propietario", "Ayuntamiento de Granada"),
            cc.DataRow("Referencia", "EXP-2026-001"),
        ],
    )
    print("Generado:", map_obj.generate())


def main() -> None:
    for style in LAYOUT_STYLES:
        for format in PAGE_FORMATS:
            _build_map(f"test_estilos_{style}_{format}", style, format)


if __name__ == "__main__":
    main()
