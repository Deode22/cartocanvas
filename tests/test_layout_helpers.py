"""Tests de helpers de layout (sin red, hermeticos)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pytest

from cartocanvas.layout import (
    Layout,
    barra_escala,
    flecha_norte,
    nueva_caja,
    rect_fig,
    texto_fig,
)
from cartocanvas.styles import Estilo


@pytest.fixture
def fig():
    return plt.figure(figsize=(8, 6))


class TestHelpers:
    def test_rect_fig_crea_patch(self, fig):
        lay = Layout.cargar("default")
        fig.cc_layout = lay
        rect_fig(fig, 0, 0, 10, 10, ec="black")
        assert fig.patches

    def test_texto_fig_crea_texto(self, fig):
        lay = Layout.cargar("default")
        fig.cc_layout = lay
        t = texto_fig(fig, 5, 5, "Hola")
        assert t.get_text() == "Hola"

    def test_flecha_norte_crea_flecha(self, fig):
        ax = fig.add_subplot(111)
        flecha_norte(ax, 100, 100, 1.0)
        # Two symmetric halves + the N label, without the old accent pivot.
        assert len(ax.patches) == 2
        assert ax.texts

    def test_flecha_norte_sin_punto_de_acento(self, fig):
        from matplotlib.colors import to_rgba

        ax = fig.add_subplot(111)
        flecha_norte(ax, 10, 10, 1.0, acento="#C8553D")
        acento = tuple(round(c, 3) for c in to_rgba("#C8553D")[:3])
        for patch in ax.patches:
            color = patch.get_facecolor()
            assert tuple(round(c, 3) for c in color[:3]) != acento

    def test_nueva_caja_devuelve_axes(self, fig):
        lay = Layout.cargar("default")
        fig.cc_layout = lay
        zona = {"x0": 0, "y0": 0, "x1": 186, "y1": 176, "w": 186, "h": 176,
                "borde": True}
        ax = nueva_caja(fig, lay, zona, estilo=Estilo())
        assert ax is not None


class TestBarraEscala:
    def test_escala_normal_deja_patches(self, fig):
        ax = fig.add_subplot(111)
        barra_escala(ax, 15, 10, 10_000)
        assert ax.patches

    def test_escala_muy_alta_no_rompe(self, fig):
        ax = fig.add_subplot(111)
        barra_escala(ax, 15, 10, 8_000_000)
        assert ax.patches

    def test_escala_ancho_maximo(self, fig):
        ax = fig.add_subplot(111)
        barra_escala(ax, 0, 0, 5_000, ancho_max_mm=40.0)
        assert ax.patches


class TestResolverCajetin:
    def test_resuelve_situacion(self):
        lay = Layout.cargar("default")
        filas = lay.resolver_cajetin({"datos": 30.0, "leyenda": 40.0})
        assert "situacion" in filas
        assert filas["situacion"]["h"] > 1

    def test_resuelve_leyenda(self):
        lay = Layout.cargar("default")
        filas = lay.resolver_cajetin({"datos": 30.0, "leyenda": 40.0})
        assert "leyenda" in filas
        assert isinstance(filas, dict)
