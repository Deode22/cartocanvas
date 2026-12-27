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

IDIOMA_POR_DEFECTO = "EN"
IDIOMAS_SOPORTADOS = ("EN", "ES")

# catálogo: texto en español -> traducciones por idioma.
_CATALOGO: dict[str, dict[str, str]] = {
    # Títulos de zonas del cajetín
    "DATOS DEL PLANO": {"EN": "MAP DATA", "ES": "DATOS DEL PLANO"},
    "LEYENDA": {"EN": "LEGEND", "ES": "LEYENDA"},
    "SITUACIÓN 1:{escala}": {
        "EN": "SITUATION MAP 1:{escala}",
        "ES": "SITUACIÓN 1:{escala}",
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


def normalizar_idioma(lang: str | None = None) -> str:
    """Devuelve el idioma normalizado (``"EN"``/``"ES"``).

    Acepta ``None`` (usa el idioma por defecto), minúsculas, mayúsculas o
    formas mixtas. Lanza ``ValueError`` para idiomas no soportados.
    """
    if lang is None:
        return IDIOMA_POR_DEFECTO
    if not isinstance(lang, str):
        raise ValueError(f"El idioma debe ser 'EN' o 'ES', no {lang!r}")
    lang = lang.strip().upper()
    if lang not in IDIOMAS_SOPORTADOS:
        raise ValueError(
            f"Idioma no soportado: {lang!r}. Usa 'EN' o 'ES'."
        )
    return lang


def traducir(texto: str | None, lang: str | None = None) -> str | None:
    """Traduce un texto fijo del plano al idioma pedido.

    Si el texto no está en el catálogo se devuelve tal cual (fallback).
    """
    if not texto:
        return texto
    lang = normalizar_idioma(lang)
    traduccion = _CATALOGO.get(texto)
    if traduccion is None:
        return texto
    return traduccion.get(lang, texto)


def formatear_entero(valor: int | float, lang: str | None = None) -> str:
    """Format an integer with locale-aware thousands separators.

    ``EN`` uses commas (``15,000``) and ``ES`` uses dots (``15.000``). The
    helper is intentionally pure so it can be used by both the data panel and
    the situation-map title without pulling in any rendering dependency.
    """
    lang = normalizar_idioma(lang)
    numero = round(valor)
    if lang == "ES":
        return f"{numero:,}".replace(",", ".")
    return f"{numero:,}"


def formatear(texto: str | None, lang: str | None = None,
              **kwargs) -> str:
    """Traduce y luego aplica ``.format`` (para textos con ``{escala}``).

    Es tolerante: si falta una clave o hay llaves literales, devuelve el texto
    sin formatear en vez de lanzar ``ValueError``.
    """
    traducido = traducir(texto, lang) or ""

    class _CamposSeguros(dict):
        def __missing__(self, clave):
            return "{" + clave + "}"

    try:
        return string.Formatter().vformat(traducido, (), _CamposSeguros(kwargs))
    except Exception:
        return traducido
