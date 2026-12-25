"""Text measurement, auto-fit and wrapping helpers.

These helpers are shared by the layout engine, the template builder and the
canvas renderers. They measure text with the same font machinery matplotlib
uses to draw it, so a width computed here matches the final PDF/PNG output.
"""

from __future__ import annotations

from functools import lru_cache

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextToPath

_PT_A_MM = 25.4 / 72.0
_TEXTPATH = TextToPath()
# With unhinted text rendering, renderer advances match font metrics closely;
# a tiny margin still covers sub-pixel rounding at any output DPI.
_ANCHO_MARGEN = 1.02


@lru_cache(maxsize=8192)
def _ancho_texto_cache(
    texto: str,
    size: float,
    family: str,
    weight: str,
) -> float:
    """Measure with matplotlib's real font advance metrics, memoised.

    ``TextPath`` ink extents ignore advance widths/bearings and under-measure
    real lines (especially with spaces), while ``TextToPath`` returns the
    advance box used by the renderer. A small conservative margin covers
    Agg hinting differences across output DPI.
    """
    prop = FontProperties(family=family, weight=weight, size=float(size))
    ancho_pt, _alto, _desc = _TEXTPATH.get_text_width_height_descent(
        texto, prop, False
    )
    return float(ancho_pt) * _PT_A_MM * _ANCHO_MARGEN


class TextoAjustado(str):
    """A string that also carries the font size used to make it fit.

    Subclassing ``str`` keeps it usable anywhere a plain string is expected
    (``ancho_texto_mm``, ``Axes.text``, f-strings) while exposing ``.size`` for
    callers that need the reduced font size.
    """

    size: float

    def __new__(cls, texto: str, size: float) -> TextoAjustado:
        obj = super().__new__(cls, texto)
        obj.size = float(size)
        return obj


def ancho_texto_mm(
    texto: str | None,
    size: float,
    family: str,
    weight: str = "normal",
) -> float:
    """Width of ``texto`` in millimetres at ``size`` points.

    Uses ``matplotlib.textpath.TextPath`` so the measurement matches the
    font actually used by the renderer. Empty text measures zero. If the
    font backend cannot measure a glyph, a conservative DejaVu-like fallback
    is used instead of raising during composition.
    """
    if not texto:
        return 0.0
    try:
        return _ancho_texto_cache(str(texto), float(size), family, weight)
    except Exception:
        return len(str(texto)) * size * 0.55 * _PT_A_MM


def ajustar_texto(
    texto: str | None,
    max_w_mm: float,
    size: float,
    family: str,
    weight: str = "normal",
    min_size: float = 4.0,
) -> TextoAjustado:
    """Shrink and, if needed, truncate ``texto`` so it fits ``max_w_mm``.

    The font size is reduced in 0.25 pt steps down to ``min_size``. If the
    text still does not fit, it is truncated with an ellipsis at the minimum
    size. The returned ``TextoAjustado`` behaves like ``str`` and exposes the
    final size through ``.size``.
    """
    texto = "" if texto is None else str(texto)
    if not texto or max_w_mm <= 0:
        return TextoAjustado("", size)
    min_size = min(min_size, size)

    def _ancho(valor: str, tam: float) -> float:
        return ancho_texto_mm(valor, tam, family, weight)

    if _ancho(texto, size) <= max_w_mm:
        return TextoAjustado(texto, size)

    tam = size
    while tam > min_size + 1e-9:
        tam = max(min_size, tam - 0.25)
        if _ancho(texto, tam) <= max_w_mm:
            return TextoAjustado(texto, tam)

    if _ancho(texto, min_size) <= max_w_mm:
        return TextoAjustado(texto, min_size)

    elipsis = "…"
    if _ancho(elipsis, min_size) > max_w_mm:
        return TextoAjustado("", min_size)

    lo, hi = 0, len(texto)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidato = texto[:mid].rstrip() + elipsis
        if _ancho(candidato, min_size) <= max_w_mm:
            lo = mid
        else:
            hi = mid - 1
    return TextoAjustado(texto[:lo].rstrip() + elipsis, min_size)


def envolver_texto(
    texto: str | None,
    max_w_mm: float,
    size: float,
    family: str,
    weight: str = "normal",
    max_lines: int | None = None,
    min_size: float = 4.0,
) -> list[TextoAjustado]:
    """Word-wrap ``texto`` into lines that fit ``max_w_mm``.

    The text is first wrapped at ``size``. If ``max_lines`` is given and the
    result is longer, the font is reduced in 0.25 pt steps down to
    ``min_size``. If it still does not fit, the last allowed line is truncated
    with an ellipsis. Every line is returned as a :class:`TextoAjustado` so
    callers can read the common font size from any line.
    """
    limpio = " ".join(str(texto or "").split())
    if not limpio or max_w_mm <= 0:
        return []
    min_size = min(min_size, size)
    if max_lines is not None:
        max_lines = max(1, int(max_lines))

    def _wrap(tam: float) -> list[str]:
        lineas: list[str] = []
        actual = ""
        for palabra in limpio.split(" "):
            candidato = palabra if not actual else f"{actual} {palabra}"
            if ancho_texto_mm(candidato, tam, family, weight) <= max_w_mm:
                actual = candidato
                continue
            if actual:
                lineas.append(actual)
                actual = ""
            if ancho_texto_mm(palabra, tam, family, weight) <= max_w_mm:
                actual = palabra
                continue
            # A single word wider than the box: split it by characters.
            trozo = ""
            for ch in palabra:
                if (
                    ancho_texto_mm(trozo + ch, tam, family, weight) <= max_w_mm
                    or not trozo
                ):
                    trozo += ch
                else:
                    lineas.append(trozo)
                    trozo = ch
            actual = trozo
        if actual:
            lineas.append(actual)
        return lineas

    tam = float(size)
    lineas = _wrap(tam)
    if max_lines is None:
        return [TextoAjustado(linea, tam) for linea in lineas]

    while len(lineas) > max_lines and tam > min_size + 1e-9:
        tam = max(min_size, tam - 0.25)
        lineas = _wrap(tam)

    if len(lineas) > max_lines:
        lineas = lineas[:max_lines]
        lineas[-1] = str(
            ajustar_texto(
                lineas[-1] + "…",
                max_w_mm,
                tam,
                family,
                weight,
                min_size=min_size,
            )
        )
    return [TextoAjustado(linea, tam) for linea in lineas]
