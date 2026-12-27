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

from cartocanvas.canvas import CartoMap, Dato
from cartocanvas.styles import (
    Bloques,
    Clase,
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
)

HORIZONTAL_TEMPLATES = ("default", "normalized", "poster")
VERTICAL_TEMPLATES = (
    "vertical_normalized", "vertical_poster", "vertical_commercial",
)
TEMPLATES = HORIZONTAL_TEMPLATES + VERTICAL_TEMPLATES
# Horizontal families keep accepting orientacion="vertical" (redirecting to a
# bottom-cartouche vertical composition); vertical families are vertical only.
RENDER_CASES = [
    (template, orientacion)
    for template in HORIZONTAL_TEMPLATES
    for orientacion in ("horizontal", "vertical")
] + [(template, "vertical") for template in VERTICAL_TEMPLATES]
PAPER_ORIENT = {
    ("A4", "horizontal"): (297.0, 210.0),
    ("A4", "vertical"): (210.0, 297.0),
    ("A3", "horizontal"): (420.0, 297.0),
    ("A3", "vertical"): (297.0, 420.0),
}
SCENARIOS = ("minimo", "estandar", "extremo")
DPI = 60


def _make_inputs(tmp_path, hacer_tiff):
    datos = np.linspace(0, 100, 32 * 32, dtype="float32").reshape(32, 32)
    ruta = hacer_tiff(datos, (431000, 4093000, 432000, 4094000))
    import geopandas as gpd
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        geometry=[box(431150, 4093150, 431700, 4093700)],
        crs="EPSG:25830",
    )
    return ruta, gdf


def _legend(scenario, ruta, gdf):
    if scenario == "minimo":
        return Leyenda(
            titulo="USO",
            entradas=[
                RasterPaleta(
                    str(ruta),
                    clases=[Clase(0, 100, etiqueta="Zona")],
                )
            ],
        )
    if scenario == "estandar":
        return Leyenda(
            titulo="EROSION",
            entradas=[
                RasterRampa(
                    str(ruta), colormap="RdYlGn_r", vmin=0, vmax=100,
                    etiqueta="RUSLE (t/ha·año)",
                ),
                Geometria(
                    gdf, relleno="#1d4ed8", borde="#dc2626", opacidad=0.25,
                    etiqueta="Zona de estudio",
                ),
            ],
        )
    colores = [
        "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
        "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
    ]
    clases = [
        Clase(
            i * 2.5, (i + 1) * 2.5,
            etiqueta=f"Clase de cobertura numero {i + 1} con etiqueta larga",
            color=colores[i % len(colores)],
        )
        for i in range(40)
    ]
    return Leyenda(
        titulo="COBERTURAS DEL SUELO",
        entradas=[
            RasterPaleta(str(ruta), clases=clases),
            Geometria(
                gdf, relleno="#1d4ed8", borde="#dc2626", opacidad=0.25,
                etiqueta="Zona de estudio delimitada",
            ),
        ],
    )


def _plano(scenario, template, formato, orientacion, root, ruta, gdf):
    salida = root / f"{template}_{formato}_{orientacion}_{scenario}.pdf"
    if scenario == "minimo":
        return CartoMap(
            salida=str(salida),
            titulo="Plano minimo",
            leyenda=_legend(scenario, ruta, gdf),
            capas_principales=[], capas_situacion=[],
            layout=template, formato=formato, orientacion=orientacion,
            bloques=Bloques(
                titulo=True, subtitulo=False, empresa=False, leyenda=True,
                situacion=False, escala=True, norte=False, datos=False,
                fuentes=False, notas=False, logo=False,
            ),
            dpi=DPI,
        )
    if scenario == "estandar":
        return CartoMap(
            salida=str(salida),
            titulo="Estudio de erosion de suelos",
            subtitulo="Comarca de Granada · escenario actual",
            empresa="CartoCanvas S.L.",
            leyenda=_legend(scenario, ruta, gdf),
            datos=[
                Dato("Superficie", ""),
                Dato("Escenario", "Actual"),
                Dato("Propietario", "Ayuntamiento de Granada"),
                Dato("Referencia", "EXP-2026-001"),
            ],
            capas_principales=[], capas_situacion=[],
            layout=template, formato=formato, orientacion=orientacion,
            notas="Datos de ejemplo para revision visual del plano.",
            fuente_datos="Modelo RUSLE 2026 (datos simulados)",
            codigo_plano="CC-ER-001",
            version="1.0",
            dpi=DPI,
        )
    return CartoMap(
        salida=str(salida),
        titulo=(
            "Estudio integral de erosion de suelos y analisis multitemporal "
            "de coberturas en la comarca de Granada para el periodo 2020-2026"
        ),
        subtitulo=(
            "Escenario actual y proyecciones · documento tecnico de "
            "seguimiento con metodologia RUSLE revisada"
        ),
        empresa="Organismo Publico de Cartografia y Estudios Territoriales",
        leyenda=_legend(scenario, ruta, gdf),
        datos=[
            Dato(f"Metadato de control numero {i + 1}", f"Valor extenso {i + 1}")
            for i in range(14)
        ],
        capas_principales=[], capas_situacion=[],
        layout=template, formato=formato, orientacion=orientacion,
        notas=(
            "Nota metodologica extensa con supuestos, limitaciones y "
            "advertencias de uso del modelo. " * 12
        ),
        fuente_datos=(
            "Modelo RUSLE 2026, series oficiales de coberturas y datos "
            "topograficos derivados de LiDAR (documentacion de ejemplo)"
        ),
        autor="Unidad de Cartografia",
        codigo_plano="CC-ER-2026-001",
        version="2.3",
        dpi=DPI,
    )


def _check_layout(plano, page_w, page_h):
    lay = plano._layout
    mx0, my0, mx1, my1 = lay.zona_mm("mapa_principal")
    w_mm, h_mm = mx1 - mx0, my1 - my0
    x0, y0, x1, y1 = plano.ext
    assert math.isclose(
        (x1 - x0) / (y1 - y0), w_mm / h_mm, rel_tol=1e-6
    ), "el extent del mapa se distorsiona respecto a su zona"
    filas = (
        lay.resolver_cajetin({}) if "cajetin" in lay.zonas else {}
    )
    for rid, r in filas.items():
        assert r["h"] > 0, rid
        assert r["x0"] >= -1e-6 and r["y0"] >= -1e-6, rid
        assert r["x1"] <= page_w + 1e-6, rid
        assert r["y1"] <= page_h + 1e-6, rid
    items = list(filas.items())
    for i, (ida, a) in enumerate(items):
        for idb, b in items[i + 1:]:
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            assert not (ox > 1e-6 and oy > 1e-6), f"{ida} solapa {idb}"


@pytest.mark.parametrize("template,orientacion", RENDER_CASES)
@pytest.mark.parametrize("formato", ("A4", "A3"))
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_render_matrix(
    template, orientacion, formato, scenario, hacer_tiff, tmp_path,
):
    page_w, page_h = PAPER_ORIENT[(formato, orientacion)]
    ruta, gdf = _make_inputs(tmp_path, hacer_tiff)
    plano = _plano(
        scenario, template, formato, orientacion, tmp_path, ruta, gdf
    )
    salida_pdf = plano.generar()
    pdf = tmp_path / f"{template}_{formato}_{orientacion}_{scenario}.pdf"
    png = tmp_path / f"{template}_{formato}_{orientacion}_{scenario}_preview.png"
    assert salida_pdf == str(pdf)
    assert pdf.exists() and pdf.stat().st_size > 1000
    assert pdf.read_bytes().startswith(b"%PDF")
    assert png.exists() and png.stat().st_size > 2000
    esperado = (
        round(page_w / 25.4 * DPI), round(page_h / 25.4 * DPI)
    )
    with Image.open(png) as im:
        assert abs(im.size[0] - esperado[0]) <= 2
        assert abs(im.size[1] - esperado[1]) <= 2
    _check_layout(plano, page_w, page_h)
    assert plano.escala > 0


@pytest.mark.parametrize("template", TEMPLATES)
def test_render_bloques_alternados(template, hacer_tiff, tmp_path):
    """A second stress pass with half the blocks switched off."""
    ruta, gdf = _make_inputs(tmp_path, hacer_tiff)
    orientacion = (
        "vertical" if template in VERTICAL_TEMPLATES else "horizontal"
    )
    plano = CartoMap(
        salida=str(tmp_path / f"{template}_alternos.png"),
        titulo="Plano con bloques alternados",
        subtitulo="Solo algunos cajetines activos",
        empresa="CartoCanvas",
        leyenda=_legend("extremo", ruta, gdf),
        datos=[Dato(f"Dato {i}", f"Valor {i}") for i in range(8)],
        capas_principales=[], capas_situacion=[],
        layout=template, formato="A4", orientacion=orientacion,
        bloques={
            "title": True, "subtitle": False, "legend": True,
            "locator": True, "scale": False, "north": True,
            "metadata": True, "sources": False, "notes": True,
            "logo": False,
        },
        notas="Nota breve con bloques alternados.",
        fuente_datos="Fuente que no debe dibujarse",
        dpi=DPI,
    )
    ruta_png = plano.generar()
    assert ruta_png.endswith(".png")
    assert (tmp_path / f"{template}_alternos.png").exists()
    assert (tmp_path / f"{template}_alternos.pdf").exists()
    page_w, page_h = PAPER_ORIENT[("A4", orientacion)]
    _check_layout(plano, page_w, page_h)
    assert plano._layout.zonas["mapa_principal"]["x"] >= 0


def test_paleta_de_estilo_moderna():
    estilo = Estilo()
    assert estilo.color_acento == "#C8553D"
    assert estilo.color_panel_suave == "#F4F6FA"
