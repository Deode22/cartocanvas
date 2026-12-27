"""Tests de internacionalizacion y formato de textos."""

from __future__ import annotations

import pytest

from cartocanvas.i18n import (
    format_text,
    normalize_language,
    translate,
)


class TestNormalizarIdioma:
    def test_por_defecto(self):
        assert normalize_language(None) == "EN"

    def test_case_insensitive(self):
        assert normalize_language("es") == "ES"
        assert normalize_language(" En ") == "EN"

    def test_no_soportado(self):
        with pytest.raises(ValueError):
            normalize_language("FR")

    def test_tipo_invalido(self):
        with pytest.raises(ValueError):
            normalize_language(123)


class TestTraducir:
    def test_traduccion_en(self):
        assert translate("Escala", "EN") == "Scale"

    def test_traduccion_es(self):
        assert translate("Escala", "ES") == "Escala"

    def test_fallback_a_original(self):
        assert translate("Texto propio", "EN") == "Texto propio"

    def test_vacio(self):
        assert translate(None) is None
        assert translate("") == ""


class TestFormatear:
    def test_con_escala(self):
        out = format_text("SITUACIÓN 1:{escala}", "EN", scale=8000)
        assert out == "SITUATION MAP 1:8000"

    def test_corchetes_literales_no_rompen(self):
        # Antes, un texto con {} literal lanzaba ValueError por .format().
        assert format_text("100% {de} datos", "EN") is not None

    def test_llaves_vacias_no_rompen(self):
        assert format_text("a {} b", "EN") == "a { } b" or \
            format_text("a {} b", "EN") == "a {} b"

    def test_fallback_si_falta_la_clave(self):
        # Si el texto usa {algo} y no se pasa ese kwarg, no debe explotar.
        out = format_text("Valor {desconocido}", "EN")
        assert "desconocido" in out