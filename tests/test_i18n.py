"""Tests de internacionalizacion y formato de textos."""

from __future__ import annotations

import pytest

from cartocanvas.i18n import (
    formatear,
    normalizar_idioma,
    traducir,
)


class TestNormalizarIdioma:
    def test_por_defecto(self):
        assert normalizar_idioma(None) == "EN"

    def test_case_insensitive(self):
        assert normalizar_idioma("es") == "ES"
        assert normalizar_idioma(" En ") == "EN"

    def test_no_soportado(self):
        with pytest.raises(ValueError):
            normalizar_idioma("FR")

    def test_tipo_invalido(self):
        with pytest.raises(ValueError):
            normalizar_idioma(123)


class TestTraducir:
    def test_traduccion_en(self):
        assert traducir("Escala", "EN") == "Scale"

    def test_traduccion_es(self):
        assert traducir("Escala", "ES") == "Escala"

    def test_fallback_a_original(self):
        assert traducir("Texto propio", "EN") == "Texto propio"

    def test_vacio(self):
        assert traducir(None) is None
        assert traducir("") == ""


class TestFormatear:
    def test_con_escala(self):
        out = formatear("SITUACIÓN 1:{escala}", "EN", escala=8000)
        assert out == "SITUATION MAP 1:8000"

    def test_corchetes_literales_no_rompen(self):
        # Antes, un texto con {} literal lanzaba ValueError por .format().
        assert formatear("100% {de} datos", "EN") is not None

    def test_llaves_vacias_no_rompen(self):
        assert formatear("a {} b", "EN") == "a { } b" or \
            formatear("a {} b", "EN") == "a {} b"

    def test_fallback_si_falta_la_clave(self):
        # Si el texto usa {algo} y no se pasa ese kwarg, no debe explotar.
        out = formatear("Valor {desconocido}", "EN")
        assert "desconocido" in out