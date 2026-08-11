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


def formatear(texto: str | None, lang: str | None = None,
              **kwargs) -> str:
    """Traduce y luego aplica ``.format`` (para textos con ``{escala}``)."""
    traducido = traducir(texto, lang) or ""
    return traducido.format(**kwargs)
