"""Internacionalización de los textos fijos del plano.

Solo afecta a las etiquetas que dibuja CartoCanvas (títulos del cajetín,
filas de "Datos del plano", fecha, letras de los puntos cardinales, ...).
Las capas base (teselas XYZ, WMS o MVT) no se traducen: se dejan tal cual.

El idioma por defecto es inglés (``"EN"``) y se cambia con ``lang="ES"``
en ``CartoMap``. ``traducir`` hace *fallback* al texto original si no está
en el catálogo, de modo que los layouts personalizados con títulos propios
siguen funcionando sin cambios.
"""

from __future__ import annotations

import string

DEFAULT_LANGUAGE = "EN"
SUPPORTED_LANGUAGES = ("EN", "ES")

# catálogo: texto en español -> traducciones por idioma.
_CATALOG: dict[str, dict[str, str]] = {
    # Títulos de zonas del cajetín
    "DATOS DEL PLANO": {"EN": "MAP DATA", "ES": "DATOS DEL PLANO"},
    "LEYENDA": {"EN": "LEGEND", "ES": "LEYENDA"},
    "SITUACIÓN 1:{escala}": {
        "EN": "SITUATION MAP 1:{scale}",
        "ES": "SITUACIÓN 1:{scale}",
    },
    # Filas de "Datos del plano"
    "Escala": {"EN": "Scale", "ES": "Escala"},
    "Proyección": {"EN": "Projection", "ES": "Proyección"},
    "Centro": {"EN": "Center", "ES": "Centro"},
    "Fecha:": {"EN": "Date:", "ES": "Fecha:"},
    "Código": {"EN": "Drawing no.", "ES": "Código"},
    "Versión": {"EN": "Version", "ES": "Versión"},
    "Autor": {"EN": "Author", "ES": "Autor"},
    # ISO 7200 title block fields
    "PROPIETARIO LEGAL": {"EN": "LEGAL OWNER", "ES": "PROPIETARIO LEGAL"},
    "NÚMERO DE IDENTIFICACIÓN": {
        "EN": "IDENTIFICATION NUMBER",
        "ES": "NÚMERO DE IDENTIFICACIÓN",
    },
    "ÍNDICE DE REVISIÓN": {
        "EN": "REVISION INDEX",
        "ES": "ÍNDICE DE REVISIÓN",
    },
    "FECHA DE EDICIÓN": {"EN": "DATE OF ISSUE", "ES": "FECHA DE EDICIÓN"},
    "HOJA": {"EN": "SHEET", "ES": "HOJA"},
    "IDIOMA": {"EN": "LANGUAGE", "ES": "IDIOMA"},
    "TÍTULO": {"EN": "TITLE", "ES": "TÍTULO"},
    "TÍTULO SUPLEMENTARIO": {
        "EN": "SUPPLEMENTARY TITLE",
        "ES": "TÍTULO SUPLEMENTARIO",
    },
    "CREADO POR": {"EN": "CREATOR", "ES": "CREADO POR"},
    "APROBADO POR": {"EN": "APPROVAL PERSON", "ES": "APROBADO POR"},
    "TIPO DE DOCUMENTO": {"EN": "DOCUMENT TYPE", "ES": "TIPO DE DOCUMENTO"},
    "PROYECCIÓN": {"EN": "PROJECTION", "ES": "PROYECCIÓN"},
    "ESCALA": {"EN": "SCALE", "ES": "ESCALA"},
    "TAMAÑO / ORIENTACIÓN": {
        "EN": "SHEET SIZE / ORIENTATION",
        "ES": "TAMAÑO / ORIENTACIÓN",
    },
    "NOTAS": {"EN": "NOTES", "ES": "NOTAS"},
    "FUENTES": {"EN": "SOURCES", "ES": "FUENTES"},
    "Fuente de datos:": {"EN": "Data source:", "ES": "Fuente de datos:"},
    "PLANO CARTOGRÁFICO": {
        "EN": "CARTOGRAPHIC PLAN",
        "ES": "PLANO CARTOGRÁFICO",
    },
    # Letras de los puntos cardinales
    "N": {"EN": "N", "ES": "N"},
    "S": {"EN": "S", "ES": "S"},
    "E": {"EN": "E", "ES": "E"},
    "O": {"EN": "W", "ES": "O"},
    # Unidades (auto-relleno de superficie)
    "km²": {"EN": "km²", "ES": "km²"},
}


def normalize_language(lang: str | None = None) -> str:
    """Devuelve el idioma normalizado (``"EN"``/``"ES"``).

    Acepta ``None`` (usa el idioma por defecto), minúsculas, mayúsculas o
    formas mixtas. Lanza ``ValueError`` para idiomas no soportados.
    """
    if lang is None:
        return DEFAULT_LANGUAGE
    if not isinstance(lang, str):
        raise ValueError(f"El idioma debe ser 'EN' o 'ES', no {lang!r}")
    lang = lang.strip().upper()
    if lang not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"Idioma no soportado: {lang!r}. Usa 'EN' o 'ES'."
        )
    return lang


def translate(text: str | None, lang: str | None = None) -> str | None:
    """Traduce un texto fijo del plano al idioma pedido.

    Si el texto no está en el catálogo se devuelve tal cual (fallback).
    """
    if not text:
        return text
    lang = normalize_language(lang)
    traduccion = _CATALOG.get(text)
    if traduccion is None:
        return text
    return traduccion.get(lang, text)


def format_integer(value: int | float, lang: str | None = None) -> str:
    """Format an integer with locale-aware thousands separators.

    ``EN`` uses commas (``15,000``) and ``ES`` uses dots (``15.000``). The
    helper is intentionally pure so it can be used by both the data panel and
    the situation-map title without pulling in any rendering dependency.
    """
    lang = normalize_language(lang)
    numero = round(value)
    if lang == "ES":
        return f"{numero:,}".replace(",", ".")
    return f"{numero:,}"


def format_text(text: str | None, lang: str | None = None,
                **kwargs) -> str:
    """Translate and then apply ``.format`` (for ``{scale}`` templates).

    Missing placeholders or literal braces are handled safely; the original
    translated text is returned instead of raising ``ValueError``.
    """
    if "scale" in kwargs and "escala" not in kwargs:
        kwargs["escala"] = kwargs["scale"]
    traducido = translate(text, lang) or ""

    class _SafeFields(dict):
        def __missing__(self, key):
            return "{" + key + "}"

    try:
        return string.Formatter().vformat(
            traducido, (), _SafeFields(kwargs)
        )
    except Exception:
        return traducido
