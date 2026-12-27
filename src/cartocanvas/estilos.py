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
PAGE_FORMATS: dict[str, dict[str, tuple[float, float]]] = {
    "A4": {"apaisado": (297.0, 210.0), "vertical": (210.0, 297.0)},
    "A3": {"apaisado": (420.0, 297.0), "vertical": (297.0, 420.0)},
}
DEFAULT_FORMAT = "A4"

# ---------------------------------------------------------------------------
# Estilo: "default" (identico al layout actual a4_landscape)
# ---------------------------------------------------------------------------

STYLE_DEFAULT: dict = {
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

STYLE_NORMALIZED: dict = {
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

STYLE_POSTER: dict = {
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

LAYOUT_STYLES: dict[str, dict] = {
    "default": STYLE_DEFAULT,
    "normalized": STYLE_NORMALIZED,
    "poster": STYLE_POSTER,
}


def _scale(obj, factor: float):
    """Recursively scale numeric values in a dict/list by ``factor``."""
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return obj * factor
    if isinstance(obj, list):
        return [_scale(x, factor) for x in obj]
    if isinstance(obj, dict):
        return {k: _scale(v, factor) for k, v in obj.items()}
    return obj


def page_size(format: str, orientation: str) -> tuple[float, float]:
    """Pagina (ancho, alto) en mm para un formato y orientacion dados."""
    f = format.upper()
    if f not in PAGE_FORMATS:
        raise ValueError(
            f"Formato no soportado: {format!r}. Usa 'A4' o 'A3'."
        )
    if orientation not in PAGE_FORMATS[f]:
        raise ValueError(
            f"Orientacion no soportada: {orientation!r}. Usa "
            "'apaisado' o 'vertical'."
        )
    return PAGE_FORMATS[f][orientation]


def format_factor(format: str, orientation: str) -> float:
    """Factor de escala de A4 al ``formato`` pedido (A3 = raiz de 2)."""
    pag = page_size(format, orientation)
    ref = PAGE_FORMATS["A4"][orientation]
    return pag[0] / ref[0]
