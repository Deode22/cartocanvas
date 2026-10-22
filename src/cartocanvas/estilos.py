"""Estilos de layout configurables (en Python).

Cada estilo define la geometria del plano en milimetros para el formato A4.
Al pedir A3, ``Layout.desde_estilo`` escala la geometria por raiz de 2, ya que
A4 y A3 comparten proporciones. La tipografia usa un factor propio (1.2) para
que el texto siga siendo legible sin crecer como un cartel. De este modo el
mismo estilo sirve para ambos formatos sin duplicar layouts.

Los estilos se editan aqui mismo (es un modulo Python): se puede tocar
cualquier zona, fila o titulo igual que se editaba el JSON por defecto.
"""

from __future__ import annotations

# Paginas (ancho, alto) en mm por formato y orientacion.
FORMATOS: dict[str, dict[str, tuple[float, float]]] = {
    "A4": {"apaisado": (297.0, 210.0), "vertical": (210.0, 297.0)},
    "A3": {"apaisado": (420.0, 297.0), "vertical": (297.0, 420.0)},
}
FORMATO_POR_DEFECTO = "A4"

# ---------------------------------------------------------------------------
# Estilo: "default" (identico al layout actual a4_landscape)
# ---------------------------------------------------------------------------

ESTILO_DEFAULT: dict = {
    "orientacion": "apaisado",
    "margen": 7.0,
    "zonas": {
        "banda_titulo": {"x": 10.0, "y": 188.0, "w": 186.0, "h": 12.0},
        "mapa_principal": {"x": 10.0, "y": 10.0, "w": 186.0, "h": 176.0},
        "cajetin": {
            "x": 202.0,
            "w": 85.0,
            "top": 200.0,
            "bottom": 10.0,
            "gap": 3.0,
            "filas": [
                {
                    "id": "norte_escala",
                    "h": 10,
                    "borde": True,
                    "fondo": True,
                    "ancla": "top",
                },
                {
                    "id": "datos",
                    "h": "auto",
                    "borde": True,
                    "fondo": True,
                    "titulo": "DATOS DEL PLANO",
                    "extra": {
                        "largo_fila": 4.8,
                        "inicio": 7.0,
                        "max_alto": 55,
                    },
                },
                {
                    "id": "leyenda",
                    "h": "auto",
                    "borde": True,
                    "fondo": True,
                    "titulo": "LEYENDA",
                    "extra": {
                        "largo_fila": 5.0,
                        "inicio": 7.0,
                        "max_alto": 70,
                    },
                },
                {
                    "id": "situacion",
                    "h": "restante",
                    "borde": True,
                    "fondo": True,
                    "titulo": "SITUACIÓN 1:{escala}",
                },
                {
                    "id": "fuentes",
                    "h": 6,
                    "borde": True,
                    "fondo": True,
                    "ancla": "bottom",
                },
            ],
        },
    },
}

# ---------------------------------------------------------------------------
# Estilo: "normalized" (apaisado)
#
# Full-width map, a full-width title band with a 4 mm collar (so graticule
# labels never touch it) and a coherent three-column bottom band:
# data | legend | locator. The locator is a near-square 57 x 45 mm panel.
# ---------------------------------------------------------------------------

ESTILO_NORMALIZED: dict = {
    "orientacion": "apaisado",
    "margen": 7.0,
    "zonas": {
        "banda_titulo": {"x": 7.0, "y": 60.0, "w": 283.0, "h": 12.0},
        "mapa_principal": {"x": 7.0, "y": 76.0, "w": 283.0, "h": 127.0},
        "cajetin": {
            "x": 7.0,
            "w": 283.0,
            "top": 57.0,
            # Columns start at 12 mm; the sources strip occupies 7..12 mm.
            "bottom": 12.0,
            "gap": 3.0,
            "filas": [
                {
                    "id": "norte_escala",
                    "h": 9.0,
                    "borde": True,
                    "fondo": True,
                    "ancla": "top",
                    "x": 7.0,
                    "w": 90.0,
                    "columna": "datos",
                },
                {
                    "id": "datos",
                    "h": "restante",
                    "borde": True,
                    "fondo": True,
                    "titulo": "DATOS DEL PLANO",
                    "x": 7.0,
                    "w": 90.0,
                    "columna": "datos",
                    "extra": {"largo_fila": 4.2, "inicio": 7.0},
                },
                {
                    "id": "leyenda",
                    "h": "restante",
                    "borde": True,
                    "fondo": True,
                    "titulo": "LEYENDA",
                    "x": 100.0,
                    "w": 130.0,
                    "columna": "leyenda",
                    "extra": {"largo_fila": 4.6, "inicio": 7.0},
                },
                {
                    "id": "situacion",
                    "h": "restante",
                    "borde": True,
                    "fondo": True,
                    "titulo": "SITUACIÓN 1:{escala}",
                    "x": 233.0,
                    "w": 57.0,
                    "columna": "situacion",
                },
                {
                    "id": "fuentes",
                    "y0": 7.0,
                    "y1": 12.0,
                    "borde": True,
                    "fondo": True,
                    "x": 7.0,
                    "w": 283.0,
                },
            ],
        },
    },
}

# ---------------------------------------------------------------------------
# Estilo: "poster" (apaisado, mapa a toda pagina y panel en esquina)
# ---------------------------------------------------------------------------

ESTILO_POSTER: dict = {
    "orientacion": "apaisado",
    "margen": 7.0,
    "zonas": {
        "banda_titulo": {"x": 7.0, "y": 10.0, "w": 283.0, "h": 12.0},
        "mapa_principal": {"x": 7.0, "y": 26.0, "w": 283.0, "h": 177.0},
        "cajetin": {
            "x": 210.0,
            "w": 80.0,
            "top": 198.0,
            "bottom": 30.0,
            "gap": 3.0,
            "sombra": True,
            "filas": [
                {
                    "id": "norte_escala",
                    "h": 10.0,
                    "borde": True,
                    "ancla": "top",
                    "fondo": True,
                },
                {
                    "id": "situacion",
                    "h": "restante",
                    "borde": True,
                    "titulo": "SITUACIÓN 1:{escala}",
                    "fondo": True,
                },
                {
                    "id": "datos",
                    "h": "auto",
                    "borde": True,
                    "titulo": "DATOS DEL PLANO",
                    "extra": {
                        "largo_fila": 4.8,
                        "inicio": 7.0,
                        "max_alto": 55,
                    },
                    "fondo": True,
                },
                {
                    "id": "leyenda",
                    "h": "auto",
                    "borde": True,
                    "titulo": "LEYENDA",
                    "extra": {
                        "largo_fila": 5.0,
                        "inicio": 7.0,
                        "max_alto": 60,
                    },
                    "fondo": True,
                },
                {
                    "id": "fuentes",
                    "h": 6,
                    "borde": True,
                    "ancla": "bottom",
                    "fondo": True,
                },
            ],
        },
    },
}

ESTILOS: dict[str, dict] = {
    "default": ESTILO_DEFAULT,
    "normalized": ESTILO_NORMALIZED,
    "poster": ESTILO_POSTER,
}


def _escalar(obj, factor: float):
    """Escala recursivamente los numeros de un dict/listas por ``factor``.

    Las cadenas (``"auto"``, ``"restante"``, ids, titulos, ...) se conservan.
    """
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return obj * factor
    if isinstance(obj, list):
        return [_escalar(x, factor) for x in obj]
    if isinstance(obj, dict):
        return {k: _escalar(v, factor) for k, v in obj.items()}
    return obj


def formato_pagina(formato: str, orientacion: str) -> tuple[float, float]:
    """Pagina (ancho, alto) en mm para un formato y orientacion dados."""
    f = formato.upper()
    if f not in FORMATOS:
        raise ValueError(
            f"Formato no soportado: {formato!r}. Usa 'A4' o 'A3'."
        )
    if orientacion not in FORMATOS[f]:
        raise ValueError(
            f"Orientacion no soportada: {orientacion!r}. Usa "
            "'apaisado' o 'vertical'."
        )
    return FORMATOS[f][orientacion]


def factor_formato(formato: str, orientacion: str) -> float:
    """Factor de escala de A4 al ``formato`` pedido (A3 = raiz de 2)."""
    pag = formato_pagina(formato, orientacion)
    ref = FORMATOS["A4"][orientacion]
    return pag[0] / ref[0]
