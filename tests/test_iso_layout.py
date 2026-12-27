"""Hermetic checks for the ISO 5457 / ISO 7200 layout family."""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from cartocanvas.canvas import CartoMap, Dato
from cartocanvas.exceptions import LayoutError
from cartocanvas.layout import Layout
from cartocanvas.styles import (
    Clase,
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
)

ISO_TEMPLATES = (
    "iso_normalized",
    "vertical_iso_normalized",
)
FORMATS = ("A4", "A3")
VERTICAL = ("vertical_iso_normalized",)

CONTENIDO_ESTRES = {
    "titulo": (
        "Titulo extremadamente largo que ocupa varias lineas en el panel "
        "lateral y debe ajustarse sin desbordar jamas de su caja"
    ),
    "subtitulo": (
        "Subtitulo igualmente largo con contexto adicional del proyecto "
        "cartografico y detalles tecnicos"
    ),
    "empresa": "Organismo Publico de Cartografia y Estudios Territoriales",
    "fecha": "2026-12-24",
    "n_leyenda": 60,
    "filas_leyenda": [
        {
            "tipo": "clase",
            "rango": f"{i * 10} - {(i + 1) * 10}",
            "etiqueta": f"Categoria muy larga de uso del suelo numero {i}",
        }
        for i in range(60)
    ],
    "n_datos": 18,
    "notas": "Nota extensa de contexto " * 60,
    "logo": True,
    "fuentes": (
        "Fuente de datos extensa con multiples atribuciones de proveedores "
        "y organismos oficiales " * 5
    ),
}


def _solapan(a: dict, b: dict) -> bool:
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    return ox > 1e-6 and oy > 1e-6


def _rect(obj: dict) -> dict:
    if "y" in obj:
        return {
            "x0": obj["x"],
            "y0": obj["y"],
            "x1": obj["x"] + obj["w"],
            "y1": obj["y"] + obj["h"],
        }
    return {
        "x0": obj["x"],
        "y0": obj["bottom"],
        "x1": obj["x"] + obj["w"],
        "y1": obj["top"],
    }


def _native_orientation(template: str) -> str:
    return "vertical" if template in VERTICAL else "horizontal"


class TestIsoAliasesAndFlags:
    @pytest.mark.parametrize(
        "nombre,orientacion,esperado",
        [
            ("iso-norm", "horizontal", "iso_normalized"),
            ("iso-norm", "vertical", "vertical_iso_normalized"),
            ("iso_norm", "horizontal", "iso_normalized"),
            ("iso_normalized", "horizontal", "iso_normalized"),
            ("iso_normalized", "vertical", "vertical_iso_normalized"),
        ],
    )
    def test_aliases(self, nombre, orientacion, esperado):
        lay = Layout.cargar(nombre, "A4", orientacion=orientacion)
        assert lay.plantilla == esperado
        assert lay.iso

    @pytest.mark.parametrize(
        "base,iso_norm,esperado",
        [
            ("normalized", True, "iso_normalized"),
            ("normalized", False, "normalized"),
            ("poster", False, "poster"),
        ],
    )
    def test_iso_norm_flag_upgrades_normalized_only(
        self, base, iso_norm, esperado
    ):
        lay = Layout.cargar(
            base, "A4", orientacion="horizontal", iso_norm=iso_norm
        )
        assert lay.plantilla == esperado
        assert bool(lay.iso) is iso_norm

    def test_iso_norm_flag_vertical_dispatch(self):
        assert Layout.cargar(
            "normalized", "A4", orientacion="vertical", iso_norm=True
        ).plantilla == "vertical_iso_normalized"

    def test_poster_iso_variant_removed(self):
        with pytest.raises(LayoutError):
            Layout.cargar("iso-poster", "A4")
        with pytest.raises(LayoutError):
            Layout.cargar("poster", "A4", iso_norm=True)
        with pytest.raises(LayoutError):
            Layout.cargar("vertical_poster", "A4", iso_norm=True)

    def test_vertical_iso_template_rejects_horizontal(self):
        with pytest.raises(LayoutError):
            Layout.cargar(
                "vertical_iso_normalized", "A4", orientacion="horizontal"
            )

    def test_json_layout_with_iso_flag_rejected(self):
        with pytest.raises(LayoutError):
            Layout.cargar("a4_landscape", "A4", iso_norm=True)


class TestIsoGeometry:
    @pytest.mark.parametrize("template", ISO_TEMPLATES)
    @pytest.mark.parametrize("formato", FORMATS)
    @pytest.mark.parametrize("estres", (False, True))
    def test_frame_margins_and_title_block(self, template, formato, estres):
        lay = Layout.cargar(
            template,
            formato,
            orientacion=_native_orientation(template),
            contenido=CONTENIDO_ESTRES if estres else None,
        )
        iso = lay.iso
        marco = iso["marco"]
        assert iso["margen_izquierdo_mm"] == pytest.approx(20.0)
        assert iso["margen_resto_mm"] == pytest.approx(10.0)
        assert iso["marco_mm"] == pytest.approx(0.7)
        assert iso["cuadricula"] is False
        assert iso["marcas_centrado"] is False
        assert marco["x"] == pytest.approx(20.0)
        assert marco["y"] == pytest.approx(10.0)
        assert marco["w"] == pytest.approx(lay.page_w - 30.0)
        assert marco["h"] == pytest.approx(lay.page_h - 20.0)

        tb = _rect(iso["bloque_titulo"])
        assert tb["x1"] == pytest.approx(marco["x"] + marco["w"])
        assert tb["y0"] == pytest.approx(marco["y"])
        assert tb["x1"] - tb["x0"] <= 180.0 + 1e-6
        assert tb["x1"] - tb["x0"] > 20.0
        assert tb["y1"] - tb["y0"] > 20.0

        mx0, my0, mx1, my1 = lay.zona_mm("mapa_principal")
        mapa = {"x0": mx0, "y0": my0, "x1": mx1, "y1": my1}
        assert mx0 >= marco["x"] - 1e-6
        assert my0 >= marco["y"] - 1e-6
        assert mx1 <= marco["x"] + marco["w"] + 1e-6
        assert my1 <= marco["y"] + marco["h"] + 1e-6
        assert my1 > my0 + 20.0
        assert not _solapan(mapa, tb)

        filas = lay.resolver_cajetin({}) if "cajetin" in lay.zonas else {}
        items = list(filas.items())
        for rid, r in items:
            assert r["h"] > 0, rid
            assert r["x0"] >= marco["x"] - 1e-6, rid
            assert r["y0"] >= marco["y"] - 1e-6, rid
            assert r["x1"] <= marco["x"] + marco["w"] + 1e-6, rid
            assert r["y1"] <= marco["y"] + marco["h"] + 1e-6, rid
            assert not _solapan(r, tb), f"{rid} overlaps title block"
            assert not _solapan(r, mapa), f"{rid} overlaps map"
        for i, (ida, a) in enumerate(items):
            for idb, b in items[i + 1:]:
                assert not _solapan(a, b), f"{ida} overlaps {idb}"

    def test_title_block_keeps_map_dominant(self):
        for template in ISO_TEMPLATES:
            for formato in FORMATS:
                lay = Layout.cargar(
                    template, formato,
                    orientacion=_native_orientation(template),
                )
                _, my0, _, my1 = lay.zona_mm("mapa_principal")
                assert my1 - my0 > 0.30 * lay.page_h


def test_iso_projection_uses_compact_epsg_code():
    from pyproj import CRS

    assert CartoMap._proyeccion_corta(CRS.from_epsg(25831)) == "EPSG:25831"


def test_iso_chrome_is_monochrome():
    lay = Layout.cargar("iso-norm", "A4")
    plano = CartoMap(
        layout="iso-norm",
        estilo=Estilo(color_corporativo="#C8672F", color_acento="#E6A15A"),
    )
    estilo = plano._estilo_para_layout(lay)
    assert estilo.color_corporativo == "#111111"
    assert estilo.color_acento == "#111111"
    assert estilo.color_marcador == "#1A1A1A"
    assert estilo.color_papel == "#FFFFFF"
    assert estilo.sombra_placa is False


def test_iso_render_smoke(hacer_tiff, tmp_path):
    datos = np.linspace(0, 100, 32 * 32, dtype="float32").reshape(32, 32)
    ruta = hacer_tiff(datos, (431000, 4093000, 432000, 4094000))
    gdf = gpd.GeoDataFrame(
        geometry=[box(431150, 4093150, 431700, 4093700)],
        crs="EPSG:25830",
    )
    leyenda = Leyenda(
        titulo="USOS",
        entradas=[
            RasterPaleta(
                str(ruta),
                clases=[
                    Clase(0, 50, etiqueta="Bajo"),
                    Clase(50, 100, etiqueta="Alto"),
                ],
            ),
            Geometria(gdf, relleno="none", borde="#b3261e"),
        ],
    )
    for layout, orientacion in (
        ("iso-norm", "horizontal"),
        ("iso-norm", "vertical"),
    ):
        salida = tmp_path / f"{layout}_{orientacion}.png"
        plano = CartoMap(
            salida=str(tmp_path / f"{layout}_{orientacion}.pdf"),
            salida_png=str(salida),
            titulo="Study of soil erosion",
            subtitulo="Granada region - current scenario",
            empresa="CartoCanvas S.L.",
            autor="Mapping Unit",
            aprobador="Technical Director",
            tipo_documento="Cartographic plan",
            codigo_plano="CC-ER-2026-001",
            version="2.3",
            fecha="2026-12-24",
            leyenda=leyenda,
            datos=[Dato("Area", "16 km2")],
            notas="Sample note for the ISO title block.",
            fuente_datos="RUSLE 2026 (simulated data)",
            capas_principales=[],
            capas_situacion=[],
            layout=layout,
            formato="A4",
            orientacion=orientacion,
            dpi=60,
        )
        plano.generar()
        assert salida.exists() and salida.stat().st_size > 2000
        assert math.isfinite(plano.escala)
        assert plano._layout.iso
