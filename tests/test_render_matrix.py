"""Full render matrix: every template x paper/orientation x scenario.

Each case renders both PDF and PNG hermetically (no basemap network), checks
the output files, verifies image pixel dimensions at the configured DPI and
inspects the generated layout for rows outside the page, overlaps and map
aspect distortion.
"""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest
from PIL import Image

from cartocanvas.canvas import CartoMap, DataRow
from cartocanvas.styles import (
    Blocks,
    Geometry,
    Legend,
    LegendClass,
    RasterPalette,
    RasterRamp,
    Style,
)

HORIZONTAL_TEMPLATES = ("default", "normalized", "poster")
VERTICAL_TEMPLATES = (
    "vertical_normalized", "vertical_poster", "vertical_commercial",
)
TEMPLATES = HORIZONTAL_TEMPLATES + VERTICAL_TEMPLATES
# Horizontal families keep accepting orientacion="vertical" (redirecting to a
# bottom-cartouche vertical composition); vertical families are vertical only.
RENDER_CASES = [
    (template, orientation)
    for template in HORIZONTAL_TEMPLATES
    for orientation in ("horizontal", "vertical")
] + [(template, "vertical") for template in VERTICAL_TEMPLATES]
PAPER_ORIENT = {
    ("A4", "horizontal"): (297.0, 210.0),
    ("A4", "vertical"): (210.0, 297.0),
    ("A3", "horizontal"): (420.0, 297.0),
    ("A3", "vertical"): (297.0, 420.0),
}
SCENARIOS = ("minimo", "estandar", "extremo")
DPI = 60


def _make_inputs(tmp_path, make_tiff):
    metadata = np.linspace(0, 100, 32 * 32, dtype="float32").reshape(32, 32)
    path = make_tiff(metadata, (431000, 4093000, 432000, 4094000))
    import geopandas as gpd
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        geometry=[box(431150, 4093150, 431700, 4093700)],
        crs="EPSG:25830",
    )
    return path, gdf


def _legend(scenario, path, gdf):
    if scenario == "minimo":
        return Legend(
            title="USO",
            entries=[
                RasterPalette(
                    str(path),
                    classes=[LegendClass(0, 100, label="Zona")],
                )
            ],
        )
    if scenario == "estandar":
        return Legend(
            title="EROSION",
            entries=[
                RasterRamp(
                    str(path), colormap="RdYlGn_r", vmin=0, vmax=100,
                    label="RUSLE (t/ha·año)",
                ),
                Geometry(
                    gdf, fill="#1d4ed8", stroke="#dc2626", opacity=0.25,
                    label="Zona de estudio",
                ),
            ],
        )
    colors = [
        "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
        "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
    ]
    classes = [
        LegendClass(
            i * 2.5, (i + 1) * 2.5,
            label=f"Clase de cobertura numero {i + 1} con etiqueta larga",
            color=colors[i % len(colors)],
        )
        for i in range(40)
    ]
    return Legend(
        title="COBERTURAS DEL SUELO",
        entries=[
            RasterPalette(str(path), classes=classes),
            Geometry(
                gdf, fill="#1d4ed8", stroke="#dc2626", opacity=0.25,
                label="Zona de estudio delimitada",
            ),
        ],
    )


def _build_map(scenario, template, format, orientation, root, path, gdf):
    output = root / f"{template}_{format}_{orientation}_{scenario}.pdf"
    if scenario == "minimo":
        return CartoMap(
            output=str(output),
            title="Plano minimo",
            legend=_legend(scenario, path, gdf),
            main_layers=[], locator_layers=[],
            layout=template, format=format, orientation=orientation,
            blocks=Blocks(
                title=True, subtitle=False, company=False, legend=True,
                locator=False, scale=True, north=False, metadata=False,
                sources=False, notes=False, logo=False,
            ),
            dpi=DPI,
        )
    if scenario == "estandar":
        return CartoMap(
            output=str(output),
            title="Estudio de erosion de suelos",
            subtitle="Comarca de Granada · escenario actual",
            company="CartoCanvas S.L.",
            legend=_legend(scenario, path, gdf),
            metadata=[
                DataRow("Superficie", ""),
                DataRow("Escenario", "Actual"),
                DataRow("Propietario", "Ayuntamiento de Granada"),
                DataRow("Referencia", "EXP-2026-001"),
            ],
            main_layers=[], locator_layers=[],
            layout=template, format=format, orientation=orientation,
            notes="Datos de ejemplo para revision visual del plano.",
            data_source="Modelo RUSLE 2026 (datos simulados)",
            drawing_code="CC-ER-001",
            version="1.0",
            dpi=DPI,
        )
    return CartoMap(
        output=str(output),
        title=(
            "Estudio integral de erosion de suelos y analisis multitemporal "
            "de coberturas en la comarca de Granada para el periodo 2020-2026"
        ),
        subtitle=(
            "Escenario actual y proyecciones · documento tecnico de "
            "seguimiento con metodologia RUSLE revisada"
        ),
        company="Organismo Publico de Cartografia y Estudios Territoriales",
        legend=_legend(scenario, path, gdf),
        metadata=[
            DataRow(f"Metadato de control numero {i + 1}", f"Valor extenso {i + 1}")
            for i in range(14)
        ],
        main_layers=[], locator_layers=[],
        layout=template, format=format, orientation=orientation,
        notes=(
            "Nota metodologica extensa con supuestos, limitaciones y "
            "advertencias de uso del modelo. " * 12
        ),
        data_source=(
            "Modelo RUSLE 2026, series oficiales de coberturas y datos "
            "topograficos derivados de LiDAR (documentacion de ejemplo)"
        ),
        author="Unidad de Cartografia",
        drawing_code="CC-ER-2026-001",
        version="2.3",
        dpi=DPI,
    )


def _check_layout(map_obj, page_w, page_h):
    lay = map_obj._get_layout
    mx0, my0, mx1, my1 = lay.zone_mm("mapa_principal")
    w_mm, h_mm = mx1 - mx0, my1 - my0
    x0, y0, x1, y1 = map_obj.ext
    assert math.isclose(
        (x1 - x0) / (y1 - y0), w_mm / h_mm, rel_tol=1e-6
    ), "el extent del mapa se distorsiona respecto a su zona"
    rows = (
        lay.resolve_title_block({}) if "cajetin" in lay.zones else {}
    )
    for rid, r in rows.items():
        assert r["h"] > 0, rid
        assert r["x0"] >= -1e-6 and r["y0"] >= -1e-6, rid
        assert r["x1"] <= page_w + 1e-6, rid
        assert r["y1"] <= page_h + 1e-6, rid
    items = list(rows.items())
    for i, (ida, a) in enumerate(items):
        for idb, b in items[i + 1:]:
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            assert not (ox > 1e-6 and oy > 1e-6), f"{ida} solapa {idb}"


@pytest.mark.parametrize("template,orientation", RENDER_CASES)
@pytest.mark.parametrize("format", ("A4", "A3"))
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_render_matrix(
    template, orientation, format, scenario, make_tiff, tmp_path,
):
    page_w, page_h = PAPER_ORIENT[(format, orientation)]
    path, gdf = _make_inputs(tmp_path, make_tiff)
    map_obj = _build_map(
        scenario, template, format, orientation, tmp_path, path, gdf
    )
    output_pdf = map_obj.generate()
    pdf = tmp_path / f"{template}_{format}_{orientation}_{scenario}.pdf"
    png = tmp_path / f"{template}_{format}_{orientation}_{scenario}_preview.png"
    assert output_pdf == str(pdf)
    assert pdf.exists() and pdf.stat().st_size > 1000
    assert pdf.read_bytes().startswith(b"%PDF")
    assert png.exists() and png.stat().st_size > 2000
    esperado = (
        round(page_w / 25.4 * DPI), round(page_h / 25.4 * DPI)
    )
    with Image.open(png) as im:
        assert abs(im.size[0] - esperado[0]) <= 2
        assert abs(im.size[1] - esperado[1]) <= 2
    _check_layout(map_obj, page_w, page_h)
    assert map_obj.scale > 0


@pytest.mark.parametrize("template", TEMPLATES)
def test_render_bloques_alternados(template, make_tiff, tmp_path):
    """A second stress pass with half the blocks switched off."""
    path, gdf = _make_inputs(tmp_path, make_tiff)
    orientation = (
        "vertical" if template in VERTICAL_TEMPLATES else "horizontal"
    )
    map_obj = CartoMap(
        output=str(tmp_path / f"{template}_alternos.png"),
        title="Plano con bloques alternados",
        subtitle="Solo algunos cajetines activos",
        company="CartoCanvas",
        legend=_legend("extremo", path, gdf),
        metadata=[DataRow(f"Dato {i}", f"Valor {i}") for i in range(8)],
        main_layers=[], locator_layers=[],
        layout=template, format="A4", orientation=orientation,
        blocks={
            "titulo": True, "subtitulo": False, "leyenda": True,
            "locator": True, "scale": False, "north": True,
            "datos": True, "sources": False, "notes": True,
            "logo": False,
        },
        notes="Nota breve con bloques alternados.",
        data_source="Fuente que no debe dibujarse",
        dpi=DPI,
    )
    ruta_png = map_obj.generate()
    assert ruta_png.endswith(".png")
    assert (tmp_path / f"{template}_alternos.png").exists()
    assert (tmp_path / f"{template}_alternos.pdf").exists()
    page_w, page_h = PAPER_ORIENT[("A4", orientation)]
    _check_layout(map_obj, page_w, page_h)
    assert map_obj._get_layout.zones["mapa_principal"]["x"] >= 0


def test_paleta_de_estilo_moderna():
    style = Style()
    assert style.accent_color == "#C8553D"
    assert style.soft_panel_color == "#F4F6FA"
