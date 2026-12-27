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
def _text_width_cache(
    text: str,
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
        text, prop, False
    )
    return float(ancho_pt) * _PT_A_MM * _ANCHO_MARGEN


class FittedText(str):
    """A string that also carries the font size used to make it fit.

    Subclassing ``str`` keeps it usable anywhere a plain string is expected
    (``ancho_texto_mm``, ``Axes.text``, f-strings) while exposing ``.size`` for
    callers that need the reduced font size.
    """

    size: float

    def __new__(cls, text: str, size: float) -> FittedText:
        obj = super().__new__(cls, text)
        obj.size = float(size)
        return obj


def text_width_mm(
    text: str | None,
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
    if not text:
        return 0.0
    try:
        return _text_width_cache(str(text), float(size), family, weight)
    except Exception:
        return len(str(text)) * size * 0.55 * _PT_A_MM


def fit_text(
    text: str | None,
    max_w_mm: float,
    size: float,
    family: str,
    weight: str = "normal",
    min_size: float = 4.0,
) -> FittedText:
    """Shrink and, if needed, truncate ``texto`` so it fits ``max_w_mm``.

    The font size is reduced in 0.25 pt steps down to ``min_size``. If the
    text still does not fit, it is truncated with an ellipsis at the minimum
    size. The returned ``TextoAjustado`` behaves like ``str`` and exposes the
    final size through ``.size``.
    """
    text = "" if text is None else str(text)
    if not text or max_w_mm <= 0:
        return FittedText("", size)
    min_size = min(min_size, size)

    def _ancho(value: str, tam: float) -> float:
        return text_width_mm(value, tam, family, weight)

    if _ancho(text, size) <= max_w_mm:
        return FittedText(text, size)

    tam = size
    while tam > min_size + 1e-9:
        tam = max(min_size, tam - 0.25)
        if _ancho(text, tam) <= max_w_mm:
            return FittedText(text, tam)

    if _ancho(text, min_size) <= max_w_mm:
        return FittedText(text, min_size)

    elipsis = "…"
    if _ancho(elipsis, min_size) > max_w_mm:
        return FittedText("", min_size)

    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidato = text[:mid].rstrip() + elipsis
        if _ancho(candidato, min_size) <= max_w_mm:
            lo = mid
        else:
            hi = mid - 1
    return FittedText(text[:lo].rstrip() + elipsis, min_size)


def wrap_text(
    text: str | None,
    max_w_mm: float,
    size: float,
    family: str,
    weight: str = "normal",
    max_lines: int | None = None,
    min_size: float = 4.0,
) -> list[FittedText]:
    """Word-wrap ``texto`` into lines that fit ``max_w_mm``.

    The text is first wrapped at ``size``. If ``max_lines`` is given and the
    result is longer, the font is reduced in 0.25 pt steps down to
    ``min_size``. If it still does not fit, the last allowed line is truncated
    with an ellipsis. Every line is returned as a :class:`TextoAjustado` so
    callers can read the common font size from any line.
    """
    limpio = " ".join(str(text or "").split())
    if not limpio or max_w_mm <= 0:
        return []
    min_size = min(min_size, size)
    if max_lines is not None:
        max_lines = max(1, int(max_lines))

    def _wrap(tam: float) -> list[str]:
        lines: list[str] = []
        actual = ""
        for palabra in limpio.split(" "):
            candidato = palabra if not actual else f"{actual} {palabra}"
            if text_width_mm(candidato, tam, family, weight) <= max_w_mm:
                actual = candidato
                continue
            if actual:
                lines.append(actual)
                actual = ""
            if text_width_mm(palabra, tam, family, weight) <= max_w_mm:
                actual = palabra
                continue
            # A single word wider than the box: split it by characters.
            trozo = ""
            for ch in palabra:
                if (
                    text_width_mm(trozo + ch, tam, family, weight) <= max_w_mm
                    or not trozo
                ):
                    trozo += ch
                else:
                    lines.append(trozo)
                    trozo = ch
            actual = trozo
        if actual:
            lines.append(actual)
        return lines

    tam = float(size)
    lines = _wrap(tam)
    if max_lines is None:
        return [FittedText(line, tam) for line in lines]

    while len(lines) > max_lines and tam > min_size + 1e-9:
        tam = max(min_size, tam - 0.25)
        lines = _wrap(tam)

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = str(
            fit_text(
                lines[-1] + "…",
                max_w_mm,
                tam,
                family,
                weight,
                min_size=min_size,
            )
        )
    return [FittedText(line, tam) for line in lines]
