"""Tests de estilos, clases de leyenda y CRS."""

from __future__ import annotations

import pytest
from pyproj import CRS

from cartocanvas.crs import auto_utm_crs, proyeccion_nombre, resolve_crs
from cartocanvas.exceptions import CRSError
from cartocanvas.styles import (
    Clase,
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
    TextoLeyenda,
    filas_leyenda,
    rango_leyenda,
)


class TestClase:
    def test_rango_texto_con_cota(self):
        assert Clase(0, 5).rango_texto() == "0 - 5"

    def test_rango_texto_infinito(self):
        assert Clase(5).rango_texto() == "> 5"

    def test_rango_personalizado(self):
        assert Clase(0, 5, rango="0 a 5").rango_texto() == "0 a 5"

    def test_inmutable(self):
        c = Clase(0, 5)
        with pytest.raises(AttributeError):
            c.minimo = 1


class TestRangoLeyenda:
    def test_vmin_obligatorio(self):
        r = RasterRampa("x", vmin=0, vmax=100)
        assert rango_leyenda(r) == "0 - 100"
        assert rango_leyenda(RasterRampa("x")) is None


class TestFilasLeyenda:
    def test_clases(self):
        paleta = RasterPaleta("x", clases=[Clase(0, 1, "<= 1", "Bajo"),
                                           Clase(1, 2, ">1<=2", "Alto")])
        filas = filas_leyenda(Leyenda(entradas=[paleta]))
        assert [f["tipo"] for f in filas] == ["clase", "clase"]
        assert filas[0]["etiqueta"] == "Bajo"

    def test_gradiente(self):
        rampa = RasterRampa("x", colormap="viridis", etiqueta="RUSLE")
        filas = filas_leyenda(Leyenda(entradas=[rampa]))
        assert filas[0]["tipo"] == "gradiente"
        assert filas[0]["colormap"] == "viridis"

    def test_geometria_y_texto(self):
        ley = Leyenda(entradas=[
            Geometria(object(), etiqueta="Poligono"),
            TextoLeyenda("Nota", color="#111111"),
        ])
        filas = filas_leyenda(ley)
        assert [f["tipo"] for f in filas] == ["color", "texto"]
        assert filas[0]["etiqueta"] == "Poligono"


class TestEstiloFrozen:
    def test_inmutable(self):
        e = Estilo()
        with pytest.raises(AttributeError):
            e.color_corporativo = "#000000"


class TestCrs:
    def test_auto_utm_norte(self):
        crs = auto_utm_crs((0, 30, 0, 31), "EPSG:4326")
        assert "utm" in crs.to_proj4().lower()

    def test_auto_utm_lat_negativo(self):
        crs = auto_utm_crs((0, -30, 0, -31), "EPSG:4326")
        assert "south" in crs.to_proj4().lower() or "S" in crs.name

    def test_resolve_auto(self):
        crs = resolve_crs("auto", (0, 0, 1, 1), "EPSG:4326")
        assert isinstance(crs, CRS)

    def test_resolve_epsg_explicito(self):
        crs = resolve_crs("EPSG:25830", (0, 0, 1, 1), "EPSG:4326")
        assert crs.to_epsg() == 25830

    def test_resolve_invalido_levanta_crs_error(self):
        with pytest.raises(CRSError):
            resolve_crs("EPSG:99999", (0, 0, 1, 1), "EPSG:4326")

    def test_resolve_none_cae_a_auto(self):
        crs = resolve_crs(None, (0, 0, 1, 1), "EPSG:4326")
        assert isinstance(crs, CRS)

    def test_proyeccion_nombre(self):
        nombre = proyeccion_nombre(CRS.from_epsg(25830))
        assert "EPSG:25830" in nombre

    def test_proyeccion_auto_utm_tiene_nombre_legible(self):
        crs = auto_utm_crs((0, 30, 0, 31), "EPSG:4326")
        nombre = proyeccion_nombre(crs)
        assert "unknown" not in nombre.lower()
        assert "EPSG:" in nombre