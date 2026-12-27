"""Tests de la retícula (grid) y el calculo de escala del mapa."""

from __future__ import annotations

import pytest

from cartocanvas.canvas import _escala_y_extent
from cartocanvas.defaults import ESCALAS, PASOS_RETICULA, PASOS_RETICULA_SITUACION
from cartocanvas.exceptions import CartoCanvasError
from cartocanvas.grid import (
    _elegir_paso,
    _elegir_pasos,
    _paso,
    reticula_principal,
    reticula_situacion,
)


class TestPasosRetícula:
    def test_selecciona_paso_mas_grueso_si_ancho_grande(self):
        # 26 km de ancho: el paso mas grueso que cabe en 5 tramos es 10000 m.
        assert _paso(26_000, PASOS_RETICULA, 5) == 10_000

    def test_escala_200000_no_explota(self):
        assert _paso(200_000, PASOS_RETICULA, 5) == 50_000

    def test_situacion_ancho_4000km(self):
        assert _paso(4_000_000, PASOS_RETICULA_SITUACION, 6) == 1_000_000

    def test_selecciona_paso_fino_cuando_cabe(self):
        # 1000 m / 250 m = 4 tramos (<=5); 250 es el mas grueso valido.
        assert _paso(1000, PASOS_RETICULA, 5) in (200, 250)

    def test_paso_final_para_ancho_pequeno(self):
        assert _paso(300, PASOS_RETICULA, 5) == 100

    def test_ancho_extremo_usa_ultimo_paso(self):
        # Sin StopIteration: con un ancho enorme se usa el paso mas grueso.
        assert _paso(10_000_000, PASOS_RETICULA, 5) == PASOS_RETICULA[-1]


def _axes():
    import matplotlib.pyplot as plt

    return plt.figure().add_subplot(111)


class TestRetículas:
    def test_principal_ancho_grande_no_rompe(self):
        ax = _axes()
        reticula_principal(ax, (0, 0, 200_000, 150_000))

    def test_situacion_ancho_grande_no_rompe(self):
        ax = _axes()
        reticula_situacion(ax, (0, 0, 4_000_000, 3_000_000))


class TestReticulaResponsiva:
    def test_cada_eje_apunta_al_mismo_numero_de_etiquetas(self):
        # Un mapa ancho (56 km) y otro mucho mas bajo (17 km) deben mostrar
        # un numero de coordenadas parecido en sus bordes.
        _, xs = _elegir_paso(425_000, 481_000, objetivo=6, max_etiquetas=20)
        _, ys = _elegir_paso(4_100_000, 4_117_000, objetivo=6, max_etiquetas=20)
        assert 5 <= len(xs) <= 8
        assert 5 <= len(ys) <= 8
        assert abs(len(xs) - len(ys)) <= 2

    def test_span_grande_no_se_queda_con_dos_puntos(self):
        _, posiciones = _elegir_paso(
            0, 4_000_000, objetivo=6, max_etiquetas=20
        )
        assert len(posiciones) >= 5

    def test_par_de_ejes_equilibra_los_dos_bordes(self):
        xs, ys = _elegir_pasos(
            (425_000, 4_100_000, 464_000, 4_140_000),
            objetivo=6, max_x=24, max_y=20,
        )
        assert 5 <= len(xs) <= 8
        assert 5 <= len(ys) <= 8
        assert abs(len(xs) - len(ys)) <= 1

    def test_span_pequeno_usa_paso_fino(self):
        paso, posiciones = _elegir_paso(
            430_000, 430_300, objetivo=6, max_etiquetas=20
        )
        assert paso <= 100
        assert 5 <= len(posiciones) <= 8

    def test_panel_muy_estrecho_limita_etiquetas(self):
        # En un panel de 25 mm no caben 6 etiquetas UTM sin solaparse.
        _, posiciones = _elegir_paso(
            430_000, 435_000, objetivo=6, max_etiquetas=3
        )
        assert 1 <= len(posiciones) <= 3

    def test_reticula_principal_mismo_numero_en_ambos_bordes(self):
        ax = _axes()
        reticula_principal(
            ax, (425_000, 4_100_000, 481_000, 4_117_000),
            ancho_mm=240, alto_mm=120,
        )
        etiquetas_x = [t for t in ax.texts if t.get_rotation() == 0]
        etiquetas_y = [t for t in ax.texts if t.get_rotation() == 90]
        assert 5 <= len(etiquetas_x) <= 8
        assert 5 <= len(etiquetas_y) <= 8
        assert abs(len(etiquetas_x) - len(etiquetas_y)) <= 2

    def test_etiqueta_x_junto_al_borde_no_sale_del_marco(self):
        ax = _axes()
        reticula_principal(
            ax, (439_500, 4_100_000, 495_500, 4_117_000),
            ancho_mm=180, alto_mm=140,
        )
        etiquetas_x = sorted(
            [t for t in ax.texts if t.get_rotation() == 0],
            key=lambda t: t.xy[0],
        )
        assert etiquetas_x[0].xy[0] == pytest.approx(440_000)
        assert etiquetas_x[0].get_ha() == "left"


class TestEscalaYExtent:
    def test_escala_redonda_normal(self):
        # 10 x 8 km en una caja de 100 x 80 mm con holgura 1.1.
        esc, ext = _escala_y_extent((0, 0, 10_000, 8_000), 100, 80)
        assert esc in ESCALAS
        x0, _, x1, _ = ext
        assert round(x1 - x0) == round(esc * 100 / 1000)

    def test_sobre_maxima_escala_levanta_cartocanvas_error(self):
        # Datos de ~500 km no caben en ninguna escala de ESCALAS.
        with pytest.raises(CartoCanvasError):
            _escala_y_extent((0, 0, 600_000, 400_000), 100, 80)

    def test_centrado(self):
        _, ext = _escala_y_extent((1000, 2000, 11_000, 10_000), 100, 80)
        cx, cy = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2
        assert cx == pytest.approx(6000)
        assert cy == pytest.approx(6000)