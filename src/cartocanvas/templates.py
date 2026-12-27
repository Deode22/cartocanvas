"""Deterministic template layouts for every CartoCanvas sheet family.

Templates are defined in A4 reference millimetres and scaled uniformly for A3
(``sqrt(2)``) while typography uses the independent ``factor_typography``.

Horizontal (landscape) families:

* ``normalized`` — technical/official sheet: map on top, title band and a
  measured three-column cartouche band at the bottom.
* ``poster`` — editorial poster: map 3/4 of the content width and a vertical
  side cartouche 1/4, configurable left or right.
* ``default`` — classic map + side cartouche, with the title band above the
  map. Kept for backwards compatibility.

Portrait families (composed specifically for portrait sheets, always with the
cartouche/information panel at the bottom — never a squashed landscape):

* ``vertical_normalized`` — technical portrait sheet with bottom title band
  and a two-column cartouche (metadata / legend / locator / notes).
* ``vertical_poster`` — editorial portrait poster with a large top title,
  hero map and a two-column bottom cartouche card.
* ``vertical_commercial`` — commercial/infographic portrait sheet with a bold
  top title card, map and a bottom panel with notes strip and logo row.

Requesting a landscape family with ``orientacion="vertical"`` dispatches to
its portrait counterpart (normalized -> vertical_normalized, poster/default
-> vertical_poster) so old calls keep working, but the resulting composition
is always the dedicated bottom-cartouche portrait family.
"""

from __future__ import annotations

from .defaults import (
    FUENTE_CUERPO,
    FUENTE_TITULOS,
    PANEL_PADDING_MM,
)
from .estilos import FORMATO_POR_DEFECTO, factor_formato, formato_pagina
from .exceptions import LayoutError
from .legend import (
    DATA_ROW_MM,
    LEGEND_ROW_MM,
    ROW_BOTTOM_MM,
    ROW_TOP_MM,
    planificar_leyenda,
)
from .metrics import ancho_texto_mm, envolver_texto
from .styles import Bloques

_ORIENT_ALIASES = {
    "horizontal": "apaisado",
    "landscape": "apaisado",
    "apaisado": "apaisado",
    "h": "apaisado",
    "vertical": "vertical",
    "portrait": "vertical",
    "v": "vertical",
}
_PANEL_ALIASES = {
    "right": "derecha",
    "derecha": "derecha",
    "derecho": "derecha",
    "left": "izquierda",
    "izquierda": "izquierda",
    "izquierdo": "izquierda",
}

_TEMPLATE_ALIASES = {
    "default": "default",
    "clasica": "default",
    "clásica": "default",
    "classic": "default",
    "normalized": "normalized",
    "normalizada": "normalized",
    "normativa": "normalized",
    "poster": "poster",
    "cartel": "poster",
    "póster": "poster",
    "editorial": "poster",
    "vertical_normalized": "vertical_normalized",
    "vertical_normalizada": "vertical_normalized",
    "vertical-normalizada": "vertical_normalized",
    "normalized_vertical": "vertical_normalized",
    "normalizada_vertical": "vertical_normalized",
    "vertical": "vertical_normalized",
    "vertical_poster": "vertical_poster",
    "vertical_póster": "vertical_poster",
    "poster_vertical": "vertical_poster",
    "vertical_editorial": "vertical_poster",
    "editorial_vertical": "vertical_poster",
    "vertical_commercial": "vertical_commercial",
    "vertical_comercial": "vertical_commercial",
    "commercial_vertical": "vertical_commercial",
    "comercial_vertical": "vertical_commercial",
    "commercial": "vertical_commercial",
    "comercial": "vertical_commercial",
    # ISO 5457 / ISO 7200 sheet variants.
    "iso_normalized": "iso_normalized",
    "iso-normalized": "iso_normalized",
    "iso_norm": "iso_normalized",
    "iso-norm": "iso_normalized",
    "iso": "iso_normalized",
    "iso_norm_normalized": "iso_normalized",
    "normalized_iso": "iso_normalized",
    "normalized_iso_norm": "iso_normalized",
    "iso_poster": "iso_poster",
    "iso-poster": "iso_poster",
    "iso_norm_poster": "iso_poster",
    "poster_iso": "iso_poster",
    "poster_iso_norm": "iso_poster",
    "vertical_iso_normalized": "vertical_iso_normalized",
    "vertical-iso-normalized": "vertical_iso_normalized",
    "vertical_iso_norm": "vertical_iso_normalized",
    "vertical-iso-norm": "vertical_iso_normalized",
    "iso_norm_vertical": "vertical_iso_normalized",
    "iso_normalized_vertical": "vertical_iso_normalized",
    "vertical_iso_poster": "vertical_iso_poster",
    "vertical-iso-poster": "vertical_iso_poster",
    "vertical_iso_norm_poster": "vertical_iso_poster",
    "iso_poster_vertical": "vertical_iso_poster",
    "iso_norm_poster_vertical": "vertical_iso_poster",
}

VERTICAL_TEMPLATES = (
    "vertical_normalized",
    "vertical_poster",
    "vertical_commercial",
    "vertical_iso_normalized",
    "vertical_iso_poster",
)
HORIZONTAL_TEMPLATES = (
    "default", "normalized", "poster", "iso_normalized", "iso_poster",
)
ISO_TEMPLATES = (
    "iso_normalized",
    "iso_poster",
    "vertical_iso_normalized",
    "vertical_iso_poster",
)

TITLE_PANEL_PT = 15.0
SUBTITLE_PANEL_PT = 8.5
META_PANEL_PT = 6.2


def normalizar_orientacion(orientacion: str | None) -> str | None:
    """Normalize orientation aliases to ``apaisado`` / ``vertical``."""
    if orientacion is None:
        return None
    clave = str(orientacion).strip().lower()
    if clave not in _ORIENT_ALIASES:
        raise LayoutError(
            f"Orientacion no soportada: {orientacion!r}. Usa 'horizontal' "
            "(apaisado) o 'vertical'."
        )
    return _ORIENT_ALIASES[clave]


def normalizar_panel_pos(valor: str | None) -> str:
    if valor is None:
        return "derecha"
    clave = str(valor).strip().lower()
    if clave not in _PANEL_ALIASES:
        raise LayoutError(
            f"Posicion de panel no soportada: {valor!r}. Usa 'right'/'derecha' "
            "o 'left'/'izquierda'."
        )
    return _PANEL_ALIASES[clave]


def normalizar_plantilla(nombre: str | None) -> str:
    """Resolve a template name or alias to its canonical family key."""
    if nombre is None:
        return "default"
    clave = str(nombre).strip().lower()
    if clave not in _TEMPLATE_ALIASES:
        raise LayoutError(
            f"Plantilla desconocida: {nombre!r}. Usa default, normalized, "
            "poster, vertical_normalized, vertical_poster, "
            "vertical_commercial, iso-norm, iso-poster o sus variantes "
            "verticales."
        )
    return _TEMPLATE_ALIASES[clave]


def es_plantilla_estilo(nombre: str | None) -> bool:
    """True when ``nombre`` is a built-in family template or alias."""
    if not nombre:
        return False
    return str(nombre).strip().lower() in _TEMPLATE_ALIASES


def es_plantilla(nombre: str | None) -> bool:
    """Alias used by ``Layout.cargar`` to detect built-in families."""
    return es_plantilla_estilo(nombre)


def _typ_factor(page_w: float, page_h: float) -> float:
    import math

    return min(1.2, math.sqrt(page_w * page_h / (297.0 * 210.0)))


def _default_contenido() -> dict:
    filas = [
        {
            "tipo": "clase",
            "rango": f"{i * 10} - {(i + 1) * 10}",
            "etiqueta": f"Clase {i + 1}",
        }
        for i in range(8)
    ]
    return {
        "titulo": "Plano de prueba",
        "subtitulo": "Subtitulo",
        "empresa": "CartoCanvas",
        "fecha": "01/01/2026",
        "n_leyenda": 8,
        "filas_leyenda": filas,
        "n_datos": 6,
        "notas": None,
        "logo": True,
        "fuentes": "PNOA Máxima Actualidad · IGN",
        "fuente_titulos": FUENTE_TITULOS,
        "fuente_cuerpo": FUENTE_CUERPO,
    }


def _merge_contenido(contenido: dict | None) -> dict:
    base = _default_contenido()
    if contenido:
        base.update(contenido)
    if base.get("n_leyenda") is None:
        base["n_leyenda"] = len(base.get("filas_leyenda") or [])
    return base


def _medir_titulo_panel(
    contenido: dict,
    ancho_in: float,
    typ: float,
    *,
    mostrar_empresa: bool = True,
) -> dict:
    """Wrap the poster title panel text and compute its exact height."""
    mm = lambda v: v * typ  # noqa: E731
    ft = contenido.get("fuente_titulos") or FUENTE_TITULOS
    fc = contenido.get("fuente_cuerpo") or FUENTE_CUERPO
    lineas: list[dict] = []
    cursor = mm(3.4)

    titulo = (contenido.get("titulo") or "").strip()
    if titulo:
        tam = TITLE_PANEL_PT * typ
        wrapped = envolver_texto(
            titulo, ancho_in, tam, ft, weight="bold", max_lines=4,
            min_size=9.0 * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.16
            lineas.append({
                "rol": "titulo", "texto": str(line), "size": line.size,
                "weight": "bold", "color": "#FFFFFF", "y_top": cursor,
                "h": lh,
            })
            cursor += lh + mm(0.35)

    subtitulo = (contenido.get("subtitulo") or "").strip()
    if subtitulo:
        if lineas:
            cursor += mm(1.0)
        tam = SUBTITLE_PANEL_PT * typ
        wrapped = envolver_texto(
            subtitulo, ancho_in, tam, fc, max_lines=2, min_size=6.0 * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.2
            lineas.append({
                "rol": "subtitulo", "texto": str(line), "size": line.size,
                "weight": "normal", "color": "#D6E0EE", "y_top": cursor,
                "h": lh,
            })
            cursor += lh + mm(0.25)

    meta = None
    empresa = (contenido.get("empresa") or "").strip()
    fecha = (contenido.get("fecha") or "").strip()
    if mostrar_empresa and (empresa or fecha):
        if lineas:
            cursor += mm(1.6)
        elif not lineas:
            cursor = mm(3.4)
        tam = META_PANEL_PT * typ
        lh = tam * 0.3528 * 1.25
        meta = {
            "empresa": empresa, "fecha": fecha, "size": tam,
            "color": "#D6E0EE", "y_top": cursor, "h": lh,
        }
        cursor += lh

    height = cursor + mm(3.2)
    return {"lineas": lineas, "meta": meta, "height": height}


def _medir_titulo_hero(
    contenido: dict,
    ancho_in: float,
    typ: float,
    *,
    grande: bool = True,
    mostrar_empresa: bool = True,
) -> dict:
    """Measure a full-width poster-style title card (top of portrait)."""
    mm = lambda v: v * typ  # noqa: E731
    ft = contenido.get("fuente_titulos") or FUENTE_TITULOS
    fc = contenido.get("fuente_cuerpo") or FUENTE_CUERPO
    lineas: list[dict] = []
    cursor = mm(3.0)

    titulo = (contenido.get("titulo") or "").strip()
    subtitulo = (contenido.get("subtitulo") or "").strip()
    empresa = (contenido.get("empresa") or "").strip()
    fecha = (contenido.get("fecha") or "").strip()
    hay_texto = bool(titulo or subtitulo or (mostrar_empresa and (empresa or fecha)))
    if not hay_texto:
        return {"lineas": [], "meta": None, "height": 0.0}

    # Small uppercase eyebrow; keeps the hierarchy unmistakably editorial.
    kicker = "PLANO CARTOGRÁFICO"
    k_size = (5.4 if grande else 5.2) * typ
    k_h = k_size * 0.3528 * 1.25
    lineas.append({
        "rol": "kicker", "texto": kicker, "size": k_size,
        "weight": "bold", "y_top": cursor, "h": k_h,
    })
    cursor += k_h + mm(1.3)

    if titulo:
        tam = (20.0 if grande else 17.0) * typ
        wrapped = envolver_texto(
            titulo, ancho_in, tam, ft, weight="bold", max_lines=3,
            min_size=(11.0 if grande else 9.5) * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.12
            lineas.append({
                "rol": "titulo", "texto": str(line), "size": line.size,
                "weight": "bold", "y_top": cursor, "h": lh,
            })
            cursor += lh + mm(0.25)
        cursor += mm(0.7)

    if subtitulo:
        tam = (8.6 if grande else 7.8) * typ
        wrapped = envolver_texto(
            subtitulo, ancho_in, tam, fc, max_lines=2,
            min_size=(5.8 if grande else 5.4) * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.22
            lineas.append({
                "rol": "subtitulo", "texto": str(line), "size": line.size,
                "weight": "normal", "y_top": cursor, "h": lh,
            })
            cursor += lh + mm(0.2)
        cursor += mm(0.6)

    meta = None
    if mostrar_empresa and (empresa or fecha):
        tam = 6.3 * typ
        lh = tam * 0.3528 * 1.25
        meta = {
            "empresa": empresa, "fecha": fecha, "size": tam,
            "y_top": cursor, "h": lh,
        }
        cursor += lh

    height = cursor + mm(3.0)
    return {"lineas": lineas, "meta": meta, "height": height}


def _data_height(n: int, typ: float) -> float:
    n = max(1, int(n))
    return (
        ROW_TOP_MM * typ
        + max(0, n - 1) * DATA_ROW_MM * typ
        + max(ROW_BOTTOM_MM * typ, DATA_ROW_MM * typ * 0.55)
    )


def _notes_height(
    texto: str, ancho_panel: float, typ: float, max_lines: int = 8
) -> tuple[float, int]:
    if not texto or not str(texto).strip():
        return 0.0, 0
    w_in = max(1.0, ancho_panel - 2 * PANEL_PADDING_MM * typ)
    lineas = envolver_texto(
        texto, w_in, 6.0 * typ, FUENTE_CUERPO, max_lines=max_lines,
        min_size=4.2 * typ,
    )
    if not lineas:
        return 0.0, 0
    pitch = 3.7 * typ
    h = ROW_TOP_MM * typ + (len(lineas) - 1) * pitch + ROW_BOTTOM_MM * typ
    return h, len(lineas)


def _sources_height(
    texto: str, ancho_panel: float, typ: float, max_lines: int
) -> tuple[float, int]:
    if not texto or not str(texto).strip():
        return 0.0, 0
    w_in = max(1.0, ancho_panel - 2 * PANEL_PADDING_MM * typ)
    lineas = envolver_texto(
        texto, w_in, 5.4 * typ, FUENTE_CUERPO, max_lines=max_lines,
        min_size=3.8 * typ,
    )
    if not lineas:
        return 0.0, 0
    line_h = lineas[0].size * 0.3528 * 1.28
    h = 1.2 * typ * 2 + len(lineas) * line_h
    return h, len(lineas)


def _legend_label_width(filas: list[dict], typ: float) -> float:
    max_w = 0.0
    for fila in filas or []:
        texto = fila.get("etiqueta") or fila.get("rango") or ""
        if texto:
            max_w = max(
                max_w,
                ancho_texto_mm(str(texto), 6.0 * typ, FUENTE_CUERPO),
            )
    return max_w


def _legend_range_width(filas: list[dict], typ: float) -> float:
    """Width of the widest class range, which should stay fully readable."""
    max_w = 0.0
    for fila in filas or []:
        texto = fila.get("rango") or ""
        if texto:
            max_w = max(
                max_w,
                ancho_texto_mm(
                    str(texto), 6.0 * typ, FUENTE_CUERPO, weight="bold"
                ),
            )
    return max_w


def _allocate_widths(
    cols: list[str],
    weights: dict[str, float],
    mins: dict[str, float],
    total: float,
    gap: float,
) -> dict[str, float]:
    if not cols:
        return {}
    if len(cols) == 1:
        return {cols[0]: total}
    avail = total - gap * (len(cols) - 1)
    if avail <= 1.0:
        return {c: max(1.0, total / len(cols)) for c in cols}
    width = {c: (weights.get(c, 1.0 / len(cols)) * avail) for c in cols}
    min_w = {c: mins.get(c, 0.0) for c in cols}
    if sum(min_w.values()) > avail:
        factor = avail / sum(min_w.values())
        min_w = {c: v * factor for c, v in min_w.items()}
    for _ in range(len(cols) + 1):
        bajos = [c for c in cols if width[c] < min_w[c] - 1e-9]
        if not bajos:
            break
        for c in bajos:
            width[c] = min_w[c]
        libres = [c for c in cols if c not in bajos]
        if not libres:
            break
        restante = avail - sum(width[c] for c in bajos)
        peso = sum(weights.get(c, 1.0) for c in libres) or 1.0
        for c in libres:
            width[c] = restante * weights.get(c, 1.0) / peso
    return width


def _filter_content(contenido: dict, bloques: Bloques) -> dict:
    """Resolve which blocks have real content after toggles."""
    titulo = (contenido.get("titulo") or "").strip()
    subtitulo = (contenido.get("subtitulo") or "").strip()
    empresa = (contenido.get("empresa") or "").strip()
    notas = contenido.get("notas")
    fuentes = (contenido.get("fuentes") or "").strip()
    return {
        "titulo": titulo if bloques.titulo else "",
        "subtitulo": subtitulo if bloques.subtitulo else "",
        "empresa": empresa if bloques.empresa else "",
        "fecha": (contenido.get("fecha") or "").strip(),
        "leyenda": bool(bloques.leyenda and contenido.get("n_leyenda", 0) > 0),
        "situacion": bool(bloques.situacion),
        "escala": bool(bloques.escala),
        "norte": bool(bloques.norte),
        "norte_escala": bool(bloques.norte or bloques.escala),
        "datos": bool(bloques.datos),
        "notas": str(notas).strip() if (bloques.notas and notas) else "",
        "logo": bool(bloques.logo and contenido.get("logo")),
        "fuentes": fuentes if bloques.fuentes else "",
    }


def _has_title_block(c: dict) -> bool:
    return bool(c["titulo"] or c["subtitulo"] or c["empresa"])


def _has_no_blocks(c: dict) -> bool:
    """True when every switchable block is empty/disabled."""
    return not any(
        (
            c["titulo"], c["subtitulo"], c["empresa"], c["leyenda"],
            c["situacion"], c["norte_escala"], c["datos"], c["notas"],
            c["logo"], c["fuentes"],
        )
    )


# ---------------------------------------------------------------------------
# Responsive stacking helpers shared by portrait families
# ---------------------------------------------------------------------------


def _fit_stack(
    items: list[dict], total_h: float, gap: float
) -> tuple[dict[str, float], float]:
    """Fit a vertical stack of measured items into ``total_h``.

    Each item has ``id``, ``nat`` (natural height), ``min``, optional ``max``
    and optional ``flex``. Flex items absorb slack; when space is tight the
    natural headroom is reduced proportionally down to the minimum. Returns
    the final heights and the effective gap.
    """
    if not items:
        return {}, gap
    n = len(items)
    gap = max(0.0, gap)
    avail = max(1.0, total_h - gap * (n - 1))
    mins = {it["id"]: max(1.0, float(it["min"])) for it in items}
    nats = {
        it["id"]: max(mins[it["id"]], float(it["nat"])) for it in items
    }
    if sum(mins.values()) > avail:
        factor = avail / sum(mins.values())
        return {k: v * factor for k, v in mins.items()}, gap
    heights = dict(nats)
    total = sum(heights.values())
    if total > avail:
        excess = total - avail
        for only_flex in (True, False):
            if excess <= 1e-9:
                break
            heads = {
                it["id"]: max(0.0, heights[it["id"]] - mins[it["id"]])
                for it in items
                if (not only_flex or it.get("flex"))
            }
            room = sum(heads.values())
            if room <= 1e-9:
                continue
            take = min(excess, room)
            for key, head in heads.items():
                if head > 0:
                    heights[key] -= take * head / room
            excess = sum(heights.values()) - avail
    else:
        slack = avail - total

        def _expand(group: list[dict]) -> None:
            nonlocal slack
            for it in group:
                if slack <= 1e-9:
                    break
                default_max = (
                    float(it["nat"]) * 1.35 + 4.0
                    if it.get("flex")
                    else float(it["nat"]) * 1.6
                )
                maxv = float(it.get("max", default_max))
                room = max(0.0, maxv - heights[it["id"]])
                if room > 0:
                    take = min(room, slack)
                    heights[it["id"]] += take
                    slack -= take

        # Flexible panels may grow a little, then fixed panels up to their
        # cap, and only the remaining slack becomes breathing gap between
        # rows (never a giant empty card).
        _expand([it for it in items if it.get("flex")])
        _expand([it for it in items if not it.get("flex")])
        if slack > 1e-9:
            if n == 1 and "max" not in items[0]:
                heights[items[0]["id"]] += slack
            elif n > 1:
                gap += slack / (n - 1)
    return heights, gap


def _legend_natural_height(
    contenido: dict, panel_w: float, typ: float, cap: float
) -> float:
    filas = contenido.get("filas_leyenda") or []
    n = int(contenido.get("n_leyenda") or len(filas))
    if n <= 0:
        return 0.0
    plan = planificar_leyenda(
        n,
        ancho_panel=max(4.0, panel_w),
        alto_panel=max(8.0, cap),
        typ=typ,
        ancho_etiqueta=_legend_label_width(filas, typ),
        ancho_rango=_legend_range_width(filas, typ),
        tolerante=True,
    )
    return float(plan.alto_usado)


def _legend_row(
    contenido: dict, x: float, w: float, y0: float, y1: float, typ: float
) -> dict | None:
    if y1 - y0 <= 0.5:
        return None
    filas = contenido.get("filas_leyenda") or []
    n = int(contenido.get("n_leyenda") or len(filas))
    plan = planificar_leyenda(
        n,
        ancho_panel=max(4.0, w),
        alto_panel=max(1.0, y1 - y0),
        typ=typ,
        ancho_etiqueta=_legend_label_width(filas, typ),
        ancho_rango=_legend_range_width(filas, typ),
        tolerante=True,
    )
    return _fila_rect(
        "leyenda", x, w, y0, y1, titulo="LEYENDA",
        extra={
            "inicio": ROW_TOP_MM * typ,
            "largo_fila": LEGEND_ROW_MM * typ,
            "plan": plan.as_dict(),
        },
    )


def _fila_rect(
    ident: str,
    x: float,
    w: float,
    y0: float,
    y1: float,
    *,
    titulo: str | None = None,
    extra: dict | None = None,
    borde: bool = True,
    fondo: bool = True,
    sombra: bool = False,
    ancla: str | None = None,
) -> dict:
    fila: dict = {
        "id": ident,
        "h": max(0.1, y1 - y0),
        "x": x,
        "w": w,
        "y0": y0,
        "y1": y1,
        "borde": borde,
        "fondo": fondo,
        "extra": dict(extra or {}),
    }
    if titulo is not None:
        fila["titulo"] = titulo
    if sombra:
        fila["sombra"] = True
    if ancla is not None:
        fila["ancla"] = ancla
    return fila


def _panel_row(
    ident: str,
    x: float,
    w: float,
    y0: float,
    y1: float,
    contenido: dict,
    typ: float,
    *,
    fuentes_lineas: int = 2,
) -> dict | None:
    if y1 - y0 <= 0.5 or w <= 0.5:
        return None
    if ident == "leyenda":
        return _legend_row(contenido, x, w, y0, y1, typ)
    if ident == "datos":
        return _fila_rect(
            "datos", x, w, y0, y1, titulo="DATOS DEL PLANO",
            extra={
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": DATA_ROW_MM * typ,
                "compacidad": True,
            },
        )
    if ident == "situacion":
        return _fila_rect(
            "situacion", x, w, y0, y1, titulo="SITUACIÓN 1:{escala}",
        )
    if ident == "notas":
        return _fila_rect(
            "notas", x, w, y0, y1, titulo="NOTAS",
            extra={
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": 3.7 * typ,
                "compacidad": True,
            },
        )
    if ident == "fuentes":
        return _fila_rect(
            "fuentes", x, w, y0, y1,
            extra={"max_lineas": max(1, int(fuentes_lineas))},
        )
    if ident in ("norte_escala", "logo"):
        return _fila_rect(ident, x, w, y0, y1)
    return None


def _place_stack(
    items: list[dict],
    x: float,
    w: float,
    top: float,
    bottom: float,
    gap: float,
    contenido: dict,
    typ: float,
    *,
    fuentes_lineas: int = 2,
) -> tuple[list[dict], dict[str, tuple[float, float]], float]:
    """Place a vertical stack top-down and return its rows and rects."""
    if not items:
        return [], {}, gap
    heights, gap_final = _fit_stack(items, top - bottom, gap)
    rows: list[dict] = []
    rects: dict[str, tuple[float, float]] = {}
    y = top
    for it in items:
        h = heights[it["id"]]
        y0, y1 = y - h, y
        rects[it["id"]] = (y0, y1)
        row = _panel_row(
            it["id"], x, w, y0, y1, contenido, typ,
            fuentes_lineas=fuentes_lineas,
        )
        if row is not None:
            rows.append(row)
        y = y0 - gap_final
    return rows, rects, gap_final


def _add_fuentes(
    rows: list[dict], contenido: dict, left: float, width: float,
    margin: float, fuentes_h: float, fuentes_lineas: int,
) -> None:
    if fuentes_h <= 0:
        return
    row = _panel_row(
        "fuentes", left, width, margin, margin + fuentes_h, contenido,
        1.0, fuentes_lineas=fuentes_lineas,
    )
    if row is not None:
        rows.append(row)


# ---------------------------------------------------------------------------
# Plantilla normalizada (tecnica/oficial, apaisada)
# ---------------------------------------------------------------------------


def _build_normalized(
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    """Technical landscape sheet: map on top (two thirds of sheet height),
    title band, bottom cartouche band and sources strip.

    The cartouche band is capped so the main map keeps at least two thirds of
    the page height with the standard set of blocks. When blocks are disabled
    the band tightens and the map grows beyond that share. The representative
    fraction is drawn with the scale bar, so the metadata panel only carries
    projection, centre and user metadata/codes.
    """
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    margin = g(7.0)
    left = margin + margen_encuadernacion
    right = page_w - margin
    width = max(40.0, right - left)
    content_h = page_h - 2 * margin

    zonas: dict = {}
    if _has_no_blocks(c):
        zonas["mapa_principal"] = {
            "x": left, "y": margin, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "plantilla": "normalized",
            "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    has_title = _has_title_block(c)
    title_h = g(12.0) if has_title else 0.0
    gap = g(2.4)
    collar = g(4.2)
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = max(g(5.0), fuentes_h)
    fuentes_block = (fuentes_h + g(1.6)) if fuentes_h > 0 else 0.0

    # The logo lives in the title band when there is one; otherwise it shares
    # the north/scale column.
    logo_en_col = bool(c["logo"] and not has_title)

    cols: list[str] = []
    if c["datos"]:
        cols.append("datos")
    if c["leyenda"]:
        cols.append("leyenda")
    elif c["notas"]:
        cols.append("notas")
    if c["situacion"]:
        cols.append("situacion")
    if c["norte_escala"] or logo_en_col:
        cols.append("norte")

    weights = {
        "datos": 0.30, "leyenda": 0.42, "notas": 0.42,
        "situacion": 0.15, "norte": 0.13,
    }
    mins = {
        "datos": g(46.0), "leyenda": g(42.0), "notas": g(42.0),
        "situacion": g(34.0), "norte": g(26.0),
    }
    widths = _allocate_widths(cols, weights, mins, width, gap)
    col_x: dict[str, float] = {}
    x_acc = left
    for col in cols:
        col_x[col] = x_acc
        x_acc += widths[col] + gap

    column_items: dict[str, list[dict]] = {}
    for col in cols:
        wcol = widths[col]
        items: list[dict] = []
        if col == "datos":
            nat = min(
                _data_height(int(contenido.get("n_datos", 3)), typ),
                g(60.0),
            )
            items.append({
                "id": "datos", "nat": nat, "min": g(13.0),
                "flex": True,
                "max": min(g(70.0), nat * 1.3 + g(4.0)),
            })
        elif col in ("leyenda", "notas"):
            if col == "leyenda":
                lnat = _legend_natural_height(
                    contenido, wcol, typ, g(70.0)
                )
                lnat = max(g(12.0), lnat)
                items.append({
                    "id": "leyenda", "nat": lnat, "min": g(11.0),
                    "flex": True,
                    "max": min(g(70.0), lnat * 1.3 + g(4.0)),
                })
            if c["notas"]:
                nhim, _ = _notes_height(
                    c["notas"], wcol, typ, max_lines=4
                )
                nh = min(max(g(9.5), nhim), g(19.0))
                items.append({
                    "id": "notas", "nat": nh, "min": g(9.5),
                    "flex": True, "max": min(g(23.0), nh * 1.25 + g(3.0)),
                })
        elif col == "situacion":
            items.append({
                "id": "situacion", "nat": g(44.0), "min": g(24.0),
                "flex": True, "max": min(g(60.0), g(44.0) * 1.25 + g(4.0)),
            })
        elif col == "norte":
            if logo_en_col:
                items.append({
                    "id": "logo", "nat": g(11.0), "min": g(8.5),
                    "max": g(15.0),
                })
            if c["norte_escala"]:
                items.append({
                    "id": "norte_escala", "nat": g(11.0), "min": g(9.0),
                    "max": g(16.0),
                })
        column_items[col] = items

    def _need(items: list[dict], which: str) -> float:
        if not items:
            return 0.0
        return sum(float(it[which]) for it in items) + gap * (len(items) - 1)

    band_nat = max(
        (_need(column_items[col], "nat") for col in cols), default=0.0
    )
    band_min = max(
        (_need(column_items[col], "min") for col in cols), default=0.0
    )

    # Cap the cartouche band so the map keeps two thirds of the page height
    # (its lower edge moves up as far as the cartouche needs).
    map_top = page_h - margin
    map_target_h = page_h * 2.0 / 3.0
    map_bottom_target = map_top - map_target_h
    title_block = (title_h + gap) if has_title else 0.0
    cart_bottom = margin + fuentes_block
    band_cap_target = map_bottom_target - collar - title_block - cart_bottom
    band_cap = max(
        g(12.0),
        min(g(70.0), 0.48 * content_h, band_cap_target),
    )
    band_h = (
        min(max(band_nat, band_min, g(12.0)), band_cap) if cols else 0.0
    )

    rows: list[dict] = []
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, contenido,
            typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    soporte_top = margin + fuentes_block
    cart_bottom = soporte_top
    cart_top = cart_bottom + band_h if cols else soporte_top
    for col in cols:
        items = column_items[col]
        if not items:
            continue
        xcol, wcol = col_x[col], widths[col]
        heights, gap_col = _fit_stack(items, band_h, gap)
        if len(items) == 1:
            ident = items[0]["id"]
            h = (
                band_h
                if ident == "norte_escala"
                else max(1.0, heights[ident])
            )
            y0 = cart_bottom + (band_h - h) / 2.0
            row = _panel_row(
                ident, xcol, wcol, y0, y0 + h, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
            if row is not None:
                rows.append(row)
            continue
        y = cart_top
        for it in items:
            h = max(1.0, heights[it["id"]])
            y0, y1 = y - h, y
            row = _panel_row(
                it["id"], xcol, wcol, y0, y1, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
            if row is not None:
                rows.append(row)
            y = y0 - gap_col

    stack_top = cart_top
    if has_title:
        title_y0 = stack_top + gap
        title_y1 = title_y0 + title_h
        zonas["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "banda",
        }
        map_bottom = title_y1 + collar
    else:
        map_bottom = stack_top + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(margin, map_top - 20.0)
    zonas["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width, "top": cart_top, "bottom": cart_bottom,
            "gap": gap, "filas": rows, "responsiva": True,
            "tolerante": True, "plantilla": "normalized",
            "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt,
        "plantilla": "normalized",
        "orientacion": orientacion,
        "pagina_mm": (page_w, page_h),
        "margen": margin,
        "zonas": zonas,
    }


# ---------------------------------------------------------------------------
# Plantilla póster / editorial (3/4 mapa + 1/4 panel lateral, apaisada)
# ---------------------------------------------------------------------------


def _sidebar_specs(c: dict, contenido: dict, panel_w: float, typ: float,
                   g, s: float, landscape: bool) -> list[dict]:
    specs: list[dict] = []
    if c["logo"]:
        specs.append({"id": "logo", "nat": g(11.5), "min": g(10.5)})
    if c["norte_escala"]:
        specs.append({"id": "norte_escala", "nat": g(10.5), "min": g(9.5)})
    if c["leyenda"]:
        specs.append({"id": "leyenda", "nat": None, "min": g(15.0), "flex": True})
    if c["situacion"]:
        specs.append({
            "id": "situacion", "nat": None,
            "min": g(45.0) if landscape else g(40.0), "flex": True,
        })
    if c["datos"]:
        nat_datos = _data_height(int(contenido.get("n_datos", 3)), typ)
        specs.append({
            "id": "datos", "nat": nat_datos,
            "min": _data_height(2, typ), "flex": True,
        })
    if c["notas"]:
        nat_notas, _ = _notes_height(c["notas"], panel_w, typ, max_lines=8)
        specs.append({
            "id": "notas", "nat": nat_notas,
            "min": g(14.0), "flex": True,
        })
    if c["fuentes"]:
        nat_f, lineas_f = _sources_height(
            contenido.get("fuentes") or "", panel_w, typ, max_lines=4
        )
        specs.append({
            "id": "fuentes", "nat": max(g(6.0), nat_f),
            "min": g(5.0), "lineas_max": lineas_f,
        })
    return specs


def _allocate_sidebar(
    specs: list[dict],
    panel_w: float,
    panel_h: float,
    typ: float,
    gap_base: float,
    contenido: dict,
    *,
    landscape: bool,
) -> tuple[dict[str, float], float, dict[str, object]]:
    """Fit sidebar rows into ``panel_h`` and distribute slack elegantly."""
    if not specs:
        return {}, gap_base, {}
    heights = {sp["id"]: float(sp["min"]) for sp in specs}
    metas: dict[str, object] = {}
    n_gaps = max(0, len(specs) - 1)
    available = panel_h - gap_base * n_gaps

    for _ in range(12):
        total = sum(heights.values())
        if total <= available + 1e-6:
            break
        reducible = [
            sp for sp in specs
            if heights[sp["id"]] > sp["min"] * 0.55 + 1e-6
        ]
        if reducible:
            for sp in reducible:
                heights[sp["id"]] = max(
                    sp["min"] * 0.55, heights[sp["id"]] - (total - available) / len(reducible)
                )
        else:
            factor = max(0.2, available / max(1e-6, total))
            heights = {k: v * factor for k, v in heights.items()}
            break
    heights = {k: max(4.0, v) for k, v in heights.items()}
    total = sum(heights.values())
    if total > available and total > 0:
        factor = max(0.05, available / total)
        heights = {k: max(2.0, v * factor) for k, v in heights.items()}

    extra = max(0.0, available - sum(heights.values()))

    by_id = {sp["id"]: sp for sp in specs}
    if "leyenda" in by_id and extra > 0:
        sp = by_id["leyenda"]
        max_h = heights["leyenda"] + extra
        plan = planificar_leyenda(
            int(contenido.get("n_leyenda", 0)),
            ancho_panel=panel_w,
            alto_panel=max_h,
            typ=typ,
            ancho_etiqueta=_legend_label_width(
                contenido.get("filas_leyenda") or [], typ
            ),
            ancho_rango=_legend_range_width(
                contenido.get("filas_leyenda") or [], typ
            ),
            tolerante=True,
        )
        take = max(0.0, min(extra, plan.alto_usado - heights["leyenda"]))
        heights["leyenda"] += take
        extra -= take
    for rid in ("datos", "notas"):
        if rid in by_id and extra > 0:
            sp = by_id[rid]
            take = max(0.0, min(extra, sp["nat"] - heights[rid]))
            heights[rid] += take
            extra -= take
    if "situacion" in by_id:
        cap_loco = max(heights["situacion"], panel_w / 0.72)
        take = max(0.0, min(extra, cap_loco - heights["situacion"]))
        heights["situacion"] += take
        extra -= take
    for rid, factor in (("leyenda", 1.35), ("datos", 1.25), ("notas", 1.25)):
        if rid in by_id and extra > 0:
            max_h = min(by_id[rid]["min"] * factor, heights[rid] * factor)
            take = max(0.0, min(extra, max_h - heights[rid]))
            heights[rid] += take
            extra -= take
    gap_final = gap_base
    if n_gaps > 0 and extra > 1e-6:
        add = min(extra / n_gaps, gap_base * 2.6)
        gap_final = gap_base + add

    if "leyenda" in by_id:
        plan = planificar_leyenda(
            int(contenido.get("n_leyenda", 0)),
            ancho_panel=panel_w,
            alto_panel=heights["leyenda"],
            typ=typ,
            ancho_etiqueta=_legend_label_width(
                contenido.get("filas_leyenda") or [], typ
            ),
            ancho_rango=_legend_range_width(
                contenido.get("filas_leyenda") or [], typ
            ),
            tolerante=True,
        )
        metas["plan_leyenda"] = plan.as_dict()
    if "fuentes" in by_id:
        metas["fuentes_lineas"] = by_id["fuentes"].get("lineas_max", 2)
    return heights, gap_final, metas


def _build_sidebar_template(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    panel_pos: str,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    es_poster = plantilla == "poster"
    landscape = orientacion == "apaisado"
    margin = g(9.0 if es_poster else 7.0)
    left = margin + margen_encuadernacion
    right = page_w - margin
    bottom = margin
    top = page_h - margin
    width = max(40.0, right - left)
    height = max(40.0, top - bottom)

    zonas: dict = {}
    gap_col = g(4.0 if es_poster else 5.0)
    usable_w = max(20.0, width - gap_col)
    ratio_panel = 0.25 if es_poster else 0.30
    panel_w = usable_w * ratio_panel
    main_w = usable_w - panel_w
    pos = normalizar_panel_pos(panel_pos)
    if pos == "derecha":
        main_x = left
        panel_x = left + main_w + gap_col
    else:
        panel_x = left
        main_x = left + panel_w + gap_col

    has_title = _has_title_block(c)
    specs = _sidebar_specs(c, contenido, panel_w, typ, g, s, landscape)
    has_sidebar = has_title or bool(specs)

    if not has_sidebar:
        zonas["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": height,
        }
        return {
            "formato": fmt, "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    if es_poster:
        zonas["mapa_principal"] = {
            "x": main_x, "y": bottom, "w": main_w, "h": height,
        }
        if has_title:
            show_company = not c["logo"]
            tit = _medir_titulo_panel(
                contenido, panel_w - 2 * PANEL_PADDING_MM * typ, typ,
                mostrar_empresa=show_company,
            )
            title_h = min(tit["height"], max(g(18.0), height * 0.55))
            title_zone = {
                "x": panel_x, "y": top - title_h, "w": panel_w, "h": title_h,
                "estilo": "panel", "render": tit, "altura_real": tit["height"],
            }
            zonas["banda_titulo"] = title_zone
            rows_top = top - title_h - (g(1.5) if specs else 0.0)
        else:
            rows_top = top
        rows_bottom = bottom
        rows_h = max(10.0, rows_top - rows_bottom)
        gap_base = g(2.4)
        heights, gap_final, metas = _allocate_sidebar(
            specs, panel_w, rows_h, typ, gap_base, contenido,
            landscape=landscape,
        )
        filas = _make_sidebar_rows(
            specs, heights, metas, panel_x, panel_w, contenido, typ,
            borde=False, fondo=False, poster=True,
        )
        if filas:
            alto_filas = sum(
                float(f["h"]) for f in filas
            ) + gap_final * max(0, len(filas) - 1)
            usado = (top - rows_top) + alto_filas
            if usado < height - g(10.0):
                rows_bottom = top - usado
            zonas["cajetin"] = {
                "x": panel_x, "w": panel_w, "top": rows_top,
                "bottom": rows_bottom, "gap": gap_final, "filas": filas,
                "sombra": True, "responsiva": True, "tolerante": True,
                "plantilla": plantilla, "estilo_panel": "editorial",
            }
        panel_bottom = rows_bottom if filas else (top - title_h)
        zonas["panel_lateral"] = {
            "x": panel_x, "y": panel_bottom,
            "w": panel_w, "h": top - panel_bottom,
            "fondo": True, "borde": True,
        }
        return {
            "formato": fmt, "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    # Classic "default": title band above the map, sidebar as separate cards.
    title_h = g(12.0) if has_title else 0.0
    if has_title:
        zonas["banda_titulo"] = {
            "x": main_x, "y": top - title_h, "w": main_w, "h": title_h,
            "estilo": "banda",
        }
    map_top = top - title_h - (g(3.0) if has_title else 0.0)
    zonas["mapa_principal"] = {
        "x": main_x, "y": bottom, "w": main_w,
        "h": max(20.0, map_top - bottom),
    }
    gap_base = g(3.0)
    rows_h = max(10.0, height)
    heights, gap_final, metas = _allocate_sidebar(
        specs, panel_w, rows_h, typ, gap_base, contenido,
        landscape=landscape,
    )
    filas = _make_sidebar_rows(
        specs, heights, metas, panel_x, panel_w, contenido, typ,
        borde=True, fondo=True, poster=False,
    )
    if filas:
        zonas["cajetin"] = {
            "x": panel_x, "w": panel_w, "top": top, "bottom": bottom,
            "gap": gap_final, "filas": filas, "sombra": False,
            "responsiva": True, "tolerante": True, "plantilla": plantilla,
            "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt, "orientacion": orientacion,
        "pagina_mm": (page_w, page_h), "margen": margin, "zonas": zonas,
    }


def _make_sidebar_rows(
    specs: list[dict],
    heights: dict[str, float],
    metas: dict[str, object],
    panel_x: float,
    panel_w: float,
    contenido: dict,
    typ: float,
    *,
    borde: bool,
    fondo: bool,
    poster: bool,
) -> list[dict]:
    filas: list[dict] = []
    for sp in specs:
        rid = sp["id"]
        h = float(heights.get(rid, sp["min"]))
        fila: dict = {
            "id": rid, "h": h, "x": panel_x, "w": panel_w,
            "borde": borde, "fondo": fondo,
        }
        if rid == "norte_escala":
            pass
        elif rid == "leyenda":
            fila["titulo"] = "LEYENDA"
            fila["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": LEGEND_ROW_MM * typ,
                "plan": metas.get("plan_leyenda"),
            }
        elif rid == "datos":
            fila["titulo"] = "DATOS DEL PLANO"
            fila["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": DATA_ROW_MM * typ,
                "compacidad": True,
            }
        elif rid == "situacion":
            fila["titulo"] = "SITUACIÓN 1:{escala}"
        elif rid == "notas":
            fila["titulo"] = "NOTAS"
            fila["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": 3.7 * typ,
                "compacidad": True,
            }
        elif rid == "fuentes":
            fila["ancla"] = "bottom"
            fila["extra"] = {"max_lineas": metas.get("fuentes_lineas", 2)}
        filas.append(fila)
    return filas


# ---------------------------------------------------------------------------
# Portrait family: technical normalized sheet (cajetin at the bottom)
# ---------------------------------------------------------------------------


def _build_vertical_normalized(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    margin = g(7.0)
    left = margin + margen_encuadernacion
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zonas: dict = {}
    if _has_no_blocks(c):
        zonas["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    gap = g(2.8)
    collar = g(4.8)
    has_title = _has_title_block(c)
    title_h = g(14.0) if has_title else 0.0
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(5.5), fuentes_h), g(9.0))

    # Active blocks, split into a metadata column and a content column.
    left_ids: list[str] = []
    if c["logo"] and not has_title:
        left_ids.append("logo")
    if c["norte_escala"]:
        left_ids.append("norte_escala")
    if c["datos"]:
        left_ids.append("datos")
    right_ids: list[str] = []
    if c["leyenda"]:
        right_ids.append("leyenda")
    if c["notas"]:
        right_ids.append("notas")
    has_situ = bool(c["situacion"])
    has_bottom = has_situ
    has_left = bool(left_ids)
    has_right = bool(right_ids or has_bottom)
    has_panels = has_left or has_right

    if has_left and has_right:
        avail_w = max(20.0, width - gap)
        left_w = avail_w * 0.36
        right_w = avail_w - left_w
        left_x = left
        right_x = left + left_w + gap
    elif has_left:
        left_w = width
        right_w = 0.0
        left_x = left
        right_x = left
    else:
        left_w = 0.0
        right_w = width
        left_x = left
        right_x = left

    g_fixed = gap
    left_items: list[dict] = []
    if "logo" in left_ids:
        left_items.append({
            "id": "logo", "nat": g(11.5), "min": g(8.5), "max": g(16.0),
        })
    if "norte_escala" in left_ids:
        left_items.append({
            "id": "norte_escala", "nat": g(11.5), "min": g(8.5),
            "max": g(16.0),
        })
    if "datos" in left_ids:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ), g(58.0)
        )
        left_items.append({
            "id": "datos", "nat": nat_datos, "min": g(16.0), "flex": True,
            "max": min(g(64.0), nat_datos * 1.3 + g(5.0)),
        })
    # Right column: legend, natural-height notes strip and the locator panel.
    right_items: list[dict] = []
    if "leyenda" in right_ids:
        legend_nat = _legend_natural_height(
            contenido, right_w, typ, g(58.0)
        )
        legend_nat = max(g(12.0), legend_nat)
        right_items.append({
            "id": "leyenda", "nat": legend_nat, "min": g(13.0),
            "flex": True, "max": min(g(72.0), legend_nat * 1.12 + g(2.5)),
        })
    if "notas" in right_ids:
        notes_nat, _ = _notes_height(
            c["notas"], right_w, typ, max_lines=5
        )
        notes_base = min(max(g(14.0), notes_nat), g(28.0))
        right_items.append({
            "id": "notas", "nat": notes_base, "min": g(12.0),
            "flex": True,
            "max": min(g(32.0), notes_base * 1.25 + g(4.0)),
        })
    sit_nat = g(44.0)
    bottom_nat = sit_nat if c["situacion"] else g(24.0)
    bottom_min = g(34.0) if c["situacion"] else g(14.0)
    if has_bottom:
        right_items.append({
            "id": "bottom", "nat": bottom_nat, "min": bottom_min,
            "flex": True,
            "max": min(g(60.0), bottom_nat * 1.25 + g(4.0)),
        })

    def _need(items: list[dict], which: str) -> float:
        if not items:
            return 0.0
        return sum(float(it[which]) for it in items) + g_fixed * (len(items) - 1)

    left_nat = _need(left_items, "nat") if has_left else 0.0
    right_nat = _need(right_items, "nat") if has_right else 0.0
    left_min = _need(left_items, "min") if has_left else 0.0
    right_min = _need(right_items, "min") if has_right else 0.0

    # Reserve room for the map: it must stay the dominant element.
    fuentes_block = fuentes_h + (g_fixed if fuentes_h else 0.0)
    title_block = title_h + (g_fixed if has_title else 0.0)
    min_map = max(g(70.0), 0.36 * content_h)
    max_band = max(
        g(24.0),
        content_h - fuentes_block - title_block - collar - g_fixed - min_map,
    )
    band_nat = max(left_nat, right_nat)
    band_min = max(g(16.0), left_min, right_min)
    band_h = min(max(band_nat, band_min), max_band) if has_panels else 0.0

    # Vertical stack from the bottom: sources strip, cartouche, title, map.
    y_cursor = margin
    rows: list[dict] = []
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, contenido,
            typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
        y_cursor = margin + fuentes_h
    if has_panels:
        cart_bottom = y_cursor + (g_fixed if fuentes_h > 0 else 0.0)
        band_bottom = cart_bottom
        band_top = band_bottom + band_h
        # Left column
        if has_left:
            l_rows, _, _ = _place_stack(
                left_items, left_x, left_w, band_top, band_bottom, g_fixed,
                contenido, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(l_rows)
        # Right column
        if has_right:
            heights, gap_r = _fit_stack(
                right_items, band_top - band_bottom, g_fixed
            )
            y = band_top
            for it in right_items:
                rid = it["id"]
                if rid not in heights:
                    continue
                h = heights[rid]
                y0, y1 = y - h, y
                if rid == "leyenda":
                    row = _panel_row(
                        "leyenda", right_x, right_w, y0, y1, contenido,
                        typ, fuentes_lineas=fuentes_lines,
                    )
                    if row is not None:
                        rows.append(row)
                elif rid == "notas":
                    row = _panel_row(
                        "notas", right_x, right_w, y0, y1, contenido, typ,
                        fuentes_lineas=fuentes_lines,
                    )
                    if row is not None:
                        rows.append(row)
                elif rid == "bottom" and has_situ:
                    row_s = _panel_row(
                        "situacion", right_x, right_w, y0, y1, contenido,
                        typ, fuentes_lineas=fuentes_lines,
                    )
                    if row_s is not None:
                        rows.append(row_s)
                y = y0 - gap_r
        stack_top = band_top
        caj_top = band_top
    else:
        stack_top = margin + fuentes_h + (g_fixed if fuentes_h > 0 else 0.0)
        caj_top = margin + fuentes_h
        cart_bottom = caj_top

    if has_title:
        title_y0 = stack_top + (g_fixed if (has_panels or fuentes_h > 0) else 0.0)
        title_y1 = title_y0 + title_h
        zonas["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "banda",
        }
        stack_top = title_y1
    map_bottom = stack_top + collar
    if top - map_bottom < 20.0:
        map_bottom = max(margin, top - 20.0)
    zonas["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
    }

    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width,
            "top": caj_top, "bottom": margin,
            "gap": g_fixed, "filas": rows,
            "sombra": False, "responsiva": True, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt, "orientacion": orientacion,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zonas,
    }


# ---------------------------------------------------------------------------
# Portrait family: editorial poster (title on top, cajetin at the bottom)
# ---------------------------------------------------------------------------


def _build_vertical_poster(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    margin = g(8.5)
    left = margin + margen_encuadernacion
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zonas: dict = {}
    if _has_no_blocks(c):
        zonas["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    gap = g(3.0)
    collar = g(4.8)
    has_title = _has_title_block(c)
    pad_title = g(4.5)
    tit = (
        _medir_titulo_hero(
            contenido, max(10.0, width - 2 * pad_title), typ, grande=True,
            mostrar_empresa=not c["logo"],
        )
        if has_title
        else {"lineas": [], "meta": None, "height": 0.0}
    )
    title_h = tit["height"]
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(5.5), fuentes_h), g(9.0))

    left_ids: list[str] = []
    if c["leyenda"]:
        left_ids.append("leyenda")
    if c["datos"]:
        left_ids.append("datos")
    if c["notas"]:
        left_ids.append("notas")
    right_ids: list[str] = []
    if c["logo"]:
        right_ids.append("logo")
    if c["norte_escala"]:
        right_ids.append("norte_escala")
    if c["situacion"]:
        right_ids.append("situacion")

    has_left = bool(left_ids)
    has_right = bool(right_ids)
    has_panels = has_left or has_right
    if has_left and has_right:
        avail_w = max(20.0, width - gap)
        left_w = avail_w * 0.58
        right_w = avail_w - left_w
        left_x = left
        right_x = left + left_w + gap
    elif has_left:
        left_w = width
        right_w = 0.0
        left_x = left
        right_x = left
    else:
        left_w = 0.0
        right_w = width
        left_x = left
        right_x = left

    left_items: list[dict] = []
    if "leyenda" in left_ids:
        legend_nat = _legend_natural_height(contenido, left_w, typ, g(62.0))
        legend_nat = max(g(12.0), legend_nat)
        left_items.append({
            "id": "leyenda", "nat": legend_nat, "min": g(13.0),
            "flex": True, "max": min(g(72.0), legend_nat * 1.12 + g(2.5)),
        })
    if "datos" in left_ids:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ), g(54.0)
        )
        left_items.append({
            "id": "datos", "nat": nat_datos, "min": g(16.0), "flex": True,
            "max": min(g(62.0), nat_datos * 1.3 + g(6.0)),
        })
    if "notas" in left_ids:
        notes_nat, _ = _notes_height(
            c["notas"], left_w, typ, max_lines=6
        )
        notes_base = min(max(g(14.0), notes_nat), g(28.0))
        left_items.append({
            "id": "notas", "nat": notes_base,
            "min": g(14.0), "flex": True,
            "max": min(g(34.0), notes_base * 1.25 + g(4.0)),
        })

    right_items: list[dict] = []
    if "logo" in right_ids:
        right_items.append({
            "id": "logo", "nat": g(11.5), "min": g(8.5), "max": g(16.0),
        })
    if "norte_escala" in right_ids:
        right_items.append({
            "id": "norte_escala", "nat": g(11.5), "min": g(8.5),
            "max": g(16.0),
        })
    if "situacion" in right_ids:
        right_items.append({
            "id": "situacion", "nat": g(44.0), "min": g(34.0),
            "flex": True, "max": g(58.0),
        })

    def _need(items: list[dict], which: str) -> float:
        if not items:
            return 0.0
        return sum(float(it[which]) for it in items) + gap * (len(items) - 1)

    left_nat = _need(left_items, "nat") if has_left else 0.0
    right_nat = _need(right_items, "nat") if has_right else 0.0
    left_min = _need(left_items, "min") if has_left else 0.0
    right_min = _need(right_items, "min") if has_right else 0.0

    fuentes_block = fuentes_h + (gap if fuentes_h else 0.0)
    title_block = title_h + (gap if has_title else 0.0)
    min_map = max(g(80.0), 0.36 * content_h)
    max_band = max(
        g(24.0),
        content_h - fuentes_block - title_block - collar - gap - min_map,
    )
    band_nat = max(left_nat, right_nat)
    band_min = max(g(16.0), left_min, right_min)
    band_h = min(max(band_nat, band_min), max_band) if has_panels else 0.0

    # Top title hero.
    title_y0 = top - title_h
    if has_title:
        zonas["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "editorial", "render": tit,
        }
    map_top = title_y0 - (gap if has_title else 0.0)

    # Bottom stack.
    rows: list[dict] = []
    y_cursor = margin
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, contenido,
            typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
        y_cursor = margin + fuentes_h
    caj_top = margin + fuentes_h
    if has_panels:
        band_bottom = y_cursor + (gap if fuentes_h > 0 else 0.0)
        band_top = band_bottom + band_h
        if has_left:
            l_rows, _, _ = _place_stack(
                left_items, left_x, left_w, band_top, band_bottom, gap,
                contenido, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(l_rows)
        if has_right:
            r_rows, _, _ = _place_stack(
                right_items, right_x, right_w, band_top, band_bottom, gap,
                contenido, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(r_rows)
        caj_top = band_top
        map_bottom = band_top + collar
    else:
        map_bottom = y_cursor + (gap if fuentes_h > 0 else 0.0) + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(margin, map_top - 20.0)
    zonas["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width, "top": caj_top, "bottom": margin,
            "gap": gap, "filas": rows, "sombra": True,
            "responsiva": True, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "editorial",
        }
    return {
        "formato": fmt, "orientacion": orientacion,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zonas,
    }


# ---------------------------------------------------------------------------
# Portrait family: commercial / infographic sheet (title banner on top,
# map, bottom cartouche with notes strip and logo contact row)
# ---------------------------------------------------------------------------


def _build_vertical_commercial(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    margin = g(8.0)
    left = margin + margen_encuadernacion
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zonas: dict = {}
    if _has_no_blocks(c):
        zonas["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientacion,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zonas,
        }

    gap = g(2.8)
    collar = g(4.8)
    has_title = _has_title_block(c)
    pad_title = g(4.5)
    deco_w = g(18.0)
    tit = (
        _medir_titulo_hero(
            contenido, max(10.0, width - 2 * pad_title - deco_w), typ,
            grande=False, mostrar_empresa=not c["logo"],
        )
        if has_title
        else {"lineas": [], "meta": None, "height": 0.0}
    )
    title_h = tit["height"]
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(5.5), fuentes_h), g(9.0))

    left_ids: list[str] = []
    if c["leyenda"]:
        left_ids.append("leyenda")
    if c["datos"]:
        left_ids.append("datos")
    right_ids: list[str] = []
    if c["norte_escala"]:
        right_ids.append("norte_escala")
    if c["situacion"]:
        right_ids.append("situacion")
    has_contact = bool(c["logo"])
    has_notes = bool(c["notas"])
    has_left = bool(left_ids)
    has_right = bool(right_ids or has_contact)
    has_panels = has_left or has_right or has_notes

    if has_left and has_right:
        avail_w = max(20.0, width - gap)
        left_w = avail_w * 0.55
        right_w = avail_w - left_w
        left_x = left
        right_x = left + left_w + gap
    elif has_left:
        left_w = width
        right_w = 0.0
        left_x = left
        right_x = left
    else:
        left_w = 0.0
        right_w = width
        left_x = left
        right_x = left

    left_items: list[dict] = []
    if "leyenda" in left_ids:
        legend_nat = _legend_natural_height(contenido, left_w, typ, g(58.0))
        legend_nat = max(g(12.0), legend_nat)
        left_items.append({
            "id": "leyenda", "nat": legend_nat, "min": g(13.0),
            "flex": True, "max": min(g(68.0), legend_nat * 1.12 + g(2.5)),
        })
    if "datos" in left_ids:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ), g(50.0)
        )
        left_items.append({
            "id": "datos", "nat": nat_datos, "min": g(16.0), "flex": True,
            "max": min(g(62.0), nat_datos * 1.3 + g(6.0)),
        })

    right_items: list[dict] = []
    if "norte_escala" in right_ids:
        right_items.append({
            "id": "norte_escala", "nat": g(11.5), "min": g(8.5),
            "max": g(16.0),
        })
    if "situacion" in right_ids:
        right_items.append({
            "id": "situacion", "nat": g(44.0), "min": g(34.0),
            "flex": True, "max": g(58.0),
        })
    if has_contact:
        contact_nat = max(g(11.5) if c["logo"] else 0.0, g(10.0))
        right_items.append({
            "id": "contact", "nat": contact_nat, "min": g(10.0),
            "max": contact_nat * 1.35,
        })

    notes_nat = g(14.0)
    if has_notes:
        n_h, _ = _notes_height(c["notas"], width, typ, max_lines=6)
        notes_nat = min(max(g(14.0), n_h), g(28.0))

    def _need(items: list[dict], which: str) -> float:
        if not items:
            return 0.0
        return sum(float(it[which]) for it in items) + gap * (len(items) - 1)

    left_nat = _need(left_items, "nat") if has_left else 0.0
    right_nat = _need(right_items, "nat") if has_right else 0.0
    left_min = _need(left_items, "min") if has_left else 0.0
    right_min = _need(right_items, "min") if has_right else 0.0
    main_nat = max(left_nat, right_nat)
    main_min = max(left_min, right_min, g(16.0) if has_right else g(13.0))

    notes_block_nat = (notes_nat + gap) if has_notes else 0.0
    notes_block_min = (g(14.0) + gap) if has_notes else 0.0
    band_nat = main_nat + notes_block_nat if has_panels else 0.0
    band_min = main_min + notes_block_min if has_panels else 0.0

    fuentes_block = fuentes_h + (gap if fuentes_h else 0.0)
    title_block = title_h + (gap if has_title else 0.0)
    min_map = max(g(80.0), 0.36 * content_h)
    max_band = max(
        g(24.0),
        content_h - fuentes_block - title_block - collar - gap - min_map,
    )
    band_h = (
        min(max(band_nat, band_min), max_band) if has_panels else 0.0
    )

    title_y0 = top - title_h
    if has_title:
        zonas["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "commercial", "render": tit,
        }
    map_top = title_y0 - (gap if has_title else 0.0)

    rows: list[dict] = []
    y_cursor = margin
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, contenido,
            typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
        y_cursor = margin + fuentes_h
    caj_top = margin + fuentes_h
    if has_panels:
        band_bottom = y_cursor + (gap if fuentes_h > 0 else 0.0)
        band_top = band_bottom + band_h
        if has_notes:
            notes_h = min(
                notes_nat,
                max(g(14.0), band_h - gap - main_min),
            )
            notes_h = max(g(12.0), min(notes_h, band_h - main_min - gap))
            notes_row = _panel_row(
                "notas", left, width, band_bottom, band_bottom + notes_h,
                contenido, typ, fuentes_lineas=fuentes_lines,
            )
            if notes_row is not None:
                rows.append(notes_row)
            main_bottom = band_bottom + notes_h + gap
        else:
            main_bottom = band_bottom
        main_top = band_top
        if has_left:
            l_rows, _, _ = _place_stack(
                left_items, left_x, left_w, main_top, main_bottom, gap,
                contenido, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(l_rows)
        if has_right:
            heights, gap_r = _fit_stack(
                right_items, main_top - main_bottom, gap
            )
            y = main_top
            for it in right_items:
                rid = it["id"]
                h = heights.get(rid, it["min"])
                y0, y1 = y - h, y
                if rid == "contact":
                    if c["logo"]:
                        l_row = _panel_row(
                            "logo", right_x, right_w, y0, y1, contenido,
                            typ, fuentes_lineas=fuentes_lines,
                        )
                        if l_row is not None:
                            rows.append(l_row)
                else:
                    row = _panel_row(
                        rid, right_x, right_w, y0, y1, contenido, typ,
                        fuentes_lineas=fuentes_lines,
                    )
                    if row is not None:
                        rows.append(row)
                y = y0 - gap_r
        caj_top = band_top
        map_bottom = band_top + collar
    else:
        map_bottom = y_cursor + (gap if fuentes_h > 0 else 0.0) + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(margin, map_top - 20.0)
    zonas["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width, "top": caj_top, "bottom": margin,
            "gap": gap, "filas": rows, "sombra": True,
            "responsiva": True, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "comercial",
        }
    return {
        "formato": fmt, "orientacion": orientacion,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zonas,
    }


# ---------------------------------------------------------------------------
# ISO 5457 / ISO 7200 sheet family (iso_normalized / iso_poster)
# ---------------------------------------------------------------------------

ISO_MARGIN_LEFT_MM = 20.0
ISO_MARGIN_OTHER_MM = 10.0


def _iso_bounds(
    page_w: float, page_h: float, margen_encuadernacion: float
) -> dict[str, float]:
    left = ISO_MARGIN_LEFT_MM
    right = page_w - ISO_MARGIN_OTHER_MM
    bottom = ISO_MARGIN_OTHER_MM
    top = page_h - ISO_MARGIN_OTHER_MM
    content_left = left + margen_encuadernacion
    if right - content_left < 40.0:
        raise LayoutError(
            "margen_encuadernacion demasiado grande para el ancho de pagina"
        )
    return {
        "left": content_left,
        "right": right,
        "bottom": bottom,
        "top": top,
        "width": right - content_left,
        "height": top - bottom,
        "frame_x": left,
        "frame_y": bottom,
        "frame_w": right - left,
        "frame_h": top - bottom,
    }


def _iso_meta(
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    bounds: dict[str, float],
    tb: dict[str, float],
    familia: str,
) -> dict:
    return {
        "familia": familia,
        "formato": fmt,
        "orientacion": orientacion,
        "marco": {
            "x": bounds["frame_x"],
            "y": bounds["frame_y"],
            "w": bounds["frame_w"],
            "h": bounds["frame_h"],
        },
        "bloque_titulo": dict(tb),
        "margen_izquierdo_mm": ISO_MARGIN_LEFT_MM,
        "margen_resto_mm": ISO_MARGIN_OTHER_MM,
        "marco_mm": 0.7,
        "cuadricula_mm": 50.0,
        "pagina_mm": (page_w, page_h),
    }


def _iso_tb_height(fmt: str) -> float:
    return 44.0 if fmt == "A4" else 50.0


def _iso_place_items(
    items: list[dict],
    x: float,
    w: float,
    top: float,
    bottom: float,
    gap: float,
    contenido: dict,
    typ: float,
    *,
    fuentes_lineas: int = 2,
) -> list[dict]:
    """Place a vertical stack of measured panel items into a fixed slot."""
    if not items or top - bottom <= 0.5:
        return []
    heights, gap_final = _fit_stack(items, top - bottom, gap)
    rows: list[dict] = []
    if len(items) == 1:
        ident = items[0]["id"]
        h = (
            top - bottom
            if ident == "norte_escala"
            else max(1.0, heights[ident])
        )
        y0 = bottom + (top - bottom - h) / 2.0
        row = _panel_row(
            ident, x, w, y0, y0 + h, contenido, typ,
            fuentes_lineas=fuentes_lineas,
        )
        if row is not None:
            rows.append(row)
        return rows
    y = top
    for it in items:
        ident = it["id"]
        h = max(1.0, heights[ident])
        y0, y1 = y - h, y
        row = _panel_row(
            ident, x, w, y0, y1, contenido, typ,
            fuentes_lineas=fuentes_lineas,
        )
        if row is not None:
            rows.append(row)
        y = y0 - gap_final
    return rows


def _iso_need(items: list[dict], which: str, gap: float) -> float:
    if not items:
        return 0.0
    return sum(float(it[which]) for it in items) + gap * (len(items) - 1)


def _iso_contenido_columns(
    c: dict,
    contenido: dict,
    typ: float,
    g,
    *,
    include_logo: bool,
    include_situacion: bool,
    include_norte: bool,
    include_datos: bool = True,
    include_legend: bool = True,
    include_notes: bool = True,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Return item specs for the three ISO info columns."""
    datos_items: list[dict] = []
    if include_logo and c["logo"]:
        datos_items.append({
            "id": "logo", "nat": g(11.0), "min": g(8.0), "max": g(14.0),
        })
    if include_datos and c["datos"]:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ),
            g(48.0),
        )
        datos_items.append({
            "id": "datos", "nat": max(g(12.0), nat_datos),
            "min": g(11.0), "flex": True,
            "max": min(g(58.0), nat_datos * 1.3 + g(4.0)),
        })

    contenido_items: list[dict] = []
    if include_legend and c["leyenda"]:
        # Natural height is width-dependent; populated by the caller.
        contenido_items.append({
            "id": "leyenda", "nat": g(18.0), "min": g(11.0),
            "flex": True, "max": g(62.0),
        })
    if include_notes and c["notas"]:
        notas_nat, _ = _notes_height(c["notas"], g(50.0), typ, max_lines=4)
        nh = min(max(g(9.5), notas_nat), g(20.0))
        contenido_items.append({
            "id": "notas", "nat": nh, "min": g(9.0), "flex": True,
            "max": min(g(24.0), nh * 1.25 + g(3.0)),
        })

    apoyo_items: list[dict] = []
    if include_norte and c["norte_escala"]:
        apoyo_items.append({
            "id": "norte_escala", "nat": g(12.0), "min": g(9.0),
            "max": g(15.0),
        })
    if include_situacion and c["situacion"]:
        apoyo_items.append({
            "id": "situacion", "nat": g(42.0), "min": g(24.0),
            "flex": True, "max": min(g(56.0), g(42.0) * 1.25 + g(4.0)),
        })
    return datos_items, contenido_items, apoyo_items


def _iso_legend_natural(
    contenido: dict, width: float, typ: float, cap: float
) -> float:
    filas = contenido.get("filas_leyenda") or []
    n = int(contenido.get("n_leyenda") or len(filas))
    if n <= 0:
        return 0.0
    plan = planificar_leyenda(
        n,
        ancho_panel=max(4.0, width),
        alto_panel=max(8.0, cap),
        typ=typ,
        ancho_etiqueta=_legend_label_width(filas, typ),
        ancho_rango=_legend_range_width(filas, typ),
        tolerante=True,
    )
    return float(plan.alto_usado)


def _build_iso_normalized_horizontal(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    b = _iso_bounds(page_w, page_h, margen_encuadernacion)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(2.8)
    collar = g(4.0)
    tb_h_min = _iso_tb_height(fmt)
    tb_w = min(180.0, max(90.0, width * 0.50))
    tb_x = right - tb_w
    panel_w = max(30.0, tb_x - gap - left)

    datos_items, contenido_items, apoyo_items = _iso_contenido_columns(
        c, contenido, typ, g,
        include_logo=True,
        include_situacion=True,
        include_norte=True,
    )

    # Columns: data/logo | legend/notes | north-scale/situation.
    col_specs: list[tuple[str, list[dict], float, float]] = []
    if datos_items:
        col_specs.append(("datos", datos_items, 0.28, g(28.0)))
    if contenido_items:
        wcol_guess = panel_w * 0.40
        for it in contenido_items:
            if it["id"] == "leyenda":
                lnat = max(
                    g(12.0),
                    _iso_legend_natural(contenido, wcol_guess, typ, g(62.0)),
                )
                it["nat"] = lnat
                it["max"] = min(g(70.0), lnat * 1.3 + g(4.0))
        col_specs.append(("contenido", contenido_items, 0.40, g(36.0)))
    if apoyo_items:
        col_specs.append(("apoyo", apoyo_items, 0.32, g(30.0)))

    weights = {"datos": 0.28, "contenido": 0.40, "apoyo": 0.32}
    mins = {"datos": g(28.0), "contenido": g(36.0), "apoyo": g(30.0)}
    widths = _allocate_widths(
        [n for n, _, _, _ in col_specs], weights, mins, panel_w, gap
    )
    col_x: dict[str, float] = {}
    x_acc = left
    for name, _, _, _ in col_specs:
        col_x[name] = x_acc
        x_acc += widths[name] + gap

    # Recompute width-sensitive legend/notes natural heights now that the
    # real column width is known.
    for name, items, _, _ in col_specs:
        for it in items:
            if it["id"] == "leyenda":
                lnat = max(
                    g(12.0),
                    _iso_legend_natural(
                        contenido, widths[name], typ, g(62.0)
                    ),
                )
                it["nat"] = lnat
                it["max"] = min(g(70.0), lnat * 1.3 + g(4.0))
            elif it["id"] == "notas":
                nh, _ = _notes_height(
                    c["notas"], widths[name], typ, max_lines=4
                )
                nh = min(max(g(9.5), nh), g(20.0))
                it["nat"] = nh
                it["min"] = g(9.0)
                it["max"] = min(g(24.0), nh * 1.25 + g(3.0))

    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", panel_w, typ, max_lines=2
        )
        fuentes_h = max(g(6.0), fuentes_h)
    fuentes_block = (fuentes_h + gap) if fuentes_h > 0 else 0.0

    band_nat = max(
        (_iso_need(items, "nat", gap) for _, items, _, _ in col_specs),
        default=0.0,
    ) + fuentes_block
    band_min = max(
        (_iso_need(items, "min", gap) for _, items, _, _ in col_specs),
        default=0.0,
    ) + fuentes_block
    min_map_h = max(g(60.0), 0.52 * height)
    band_cap = max(tb_h_min, height - min_map_h - collar)
    band_cap = min(band_cap, 62.0 if fmt == "A4" else 74.0)
    band_h = max(tb_h_min, min(max(band_nat, band_min), band_cap))

    rows: list[dict] = []
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, panel_w, bottom, bottom + fuentes_h,
            contenido, typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    cols_bottom = bottom + fuentes_block
    cols_top = bottom + band_h
    for name, items, _, _ in col_specs:
        rows.extend(
            _iso_place_items(
                items, col_x[name], widths[name], cols_top, cols_bottom,
                gap, contenido, typ, fuentes_lineas=fuentes_lines,
            )
        )

    map_bottom = bottom + band_h + collar
    if top - map_bottom < 20.0:
        map_bottom = max(bottom, top - 20.0)
    zonas: dict = {
        "mapa_principal": {
            "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
        },
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": panel_w, "top": cols_top,
            "bottom": bottom, "gap": gap, "filas": rows,
            "sombra": False, "responsiva": False, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "iso",
        }
    tb = {"x": tb_x, "y": bottom, "w": tb_w, "h": band_h}
    return {
        "formato": fmt,
        "plantilla": plantilla,
        "orientacion": orientacion,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zonas,
        "iso": _iso_meta(
            fmt, orientacion, page_w, page_h, b, tb, "normalized"
        ),
    }


def _build_iso_normalized_vertical(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    b = _iso_bounds(page_w, page_h, margen_encuadernacion)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(3.0)
    collar = g(4.0)
    tb_h = _iso_tb_height(fmt)
    tb_w = min(180.0, max(95.0, width * 0.72))
    tb_x = right - tb_w
    strip_w = max(22.0, tb_x - gap - left)

    # Left strip beside the title block: logo + north/scale.
    strip_items: list[dict] = []
    if c["logo"]:
        strip_items.append({
            "id": "logo", "nat": g(11.0), "min": g(8.0), "max": g(15.0),
        })
    if c["norte_escala"]:
        strip_items.append({
            "id": "norte_escala", "nat": g(12.0), "min": g(9.0),
            "max": g(15.0),
        })
    rows = _iso_place_items(
        strip_items, left, strip_w, bottom + tb_h, bottom,
        gap, contenido, typ,
    )

    # Upper band: left column (data/legend/notes), right column (locator).
    upper_bottom = bottom + tb_h + gap
    avail_w = max(20.0, width - gap)
    left_items: list[dict] = []
    if c["datos"]:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ), g(46.0)
        )
        left_items.append({
            "id": "datos", "nat": max(g(12.0), nat_datos),
            "min": g(12.0), "flex": True,
            "max": min(g(58.0), nat_datos * 1.3 + g(4.0)),
        })
    if c["leyenda"]:
        left_items.append({
            "id": "leyenda", "nat": g(18.0), "min": g(11.0),
            "flex": True, "max": g(64.0),
        })
    if c["notas"]:
        notas_nat, _ = _notes_height(
            c["notas"], avail_w * 0.58, typ, max_lines=4
        )
        nh = min(max(g(10.0), notas_nat), g(22.0))
        left_items.append({
            "id": "notas", "nat": nh, "min": g(9.5), "flex": True,
            "max": min(g(26.0), nh * 1.25 + g(4.0)),
        })
    right_items: list[dict] = []
    if c["situacion"]:
        right_items.append({
            "id": "situacion", "nat": g(44.0), "min": g(30.0),
            "flex": True, "max": min(g(60.0), g(44.0) * 1.25 + g(4.0)),
        })

    if left_items and right_items:
        left_w = avail_w * 0.58
        right_w = avail_w - left_w
        left_x = left
        right_x = left + left_w + gap
    elif left_items:
        left_w = width
        right_w = 0.0
        left_x = left
        right_x = left
    else:
        left_w = 0.0
        right_w = width
        left_x = left
        right_x = left
    for it in left_items:
        if it["id"] == "leyenda":
            lnat = max(
                g(12.0),
                _iso_legend_natural(contenido, left_w, typ, g(64.0)),
            )
            it["nat"] = lnat
            it["max"] = min(g(72.0), lnat * 1.3 + g(4.0))
        elif it["id"] == "notas":
            nh, _ = _notes_height(
                c["notas"], left_w, typ, max_lines=4
            )
            nh = min(max(g(10.0), nh), g(22.0))
            it["nat"] = nh
            it["max"] = min(g(26.0), nh * 1.25 + g(4.0))

    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(6.0), fuentes_h), g(9.0))
    fuentes_block = (fuentes_h + gap) if fuentes_h > 0 else 0.0

    upper_nat = max(
        _iso_need(left_items, "nat", gap),
        _iso_need(right_items, "nat", gap),
    )
    upper_min = max(
        _iso_need(left_items, "min", gap),
        _iso_need(right_items, "min", gap),
    )
    min_map = max(g(72.0), 0.34 * height)
    upper_cap = max(
        g(18.0),
        top - upper_bottom - fuentes_block - collar - min_map,
    )
    upper_h = max(
        g(18.0),
        min(max(upper_nat, upper_min, g(18.0)), upper_cap),
    )

    if left_items:
        rows.extend(
            _iso_place_items(
                left_items, left_x, left_w, upper_bottom + upper_h,
                upper_bottom, gap, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    if right_items:
        rows.extend(
            _iso_place_items(
                right_items, right_x, right_w, upper_bottom + upper_h,
                upper_bottom, gap, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    fuentes_y = upper_bottom + upper_h
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, fuentes_y, fuentes_y + fuentes_h,
            contenido, typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    map_bottom = fuentes_y + fuentes_block + collar
    if top - map_bottom < 20.0:
        map_bottom = max(bottom, top - 20.0)
    zonas: dict = {
        "mapa_principal": {
            "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
        },
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width, "top": fuentes_y + fuentes_h,
            "bottom": bottom, "gap": gap, "filas": rows,
            "sombra": False, "responsiva": False, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "iso",
        }
    tb = {"x": tb_x, "y": bottom, "w": tb_w, "h": tb_h}
    return {
        "formato": fmt,
        "plantilla": plantilla,
        "orientacion": orientacion,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zonas,
        "iso": _iso_meta(
            fmt, orientacion, page_w, page_h, b, tb, "normalized"
        ),
    }


def _build_iso_poster_horizontal(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    panel_pos: str,
    margen_encuadernacion: float,
) -> dict:
    del panel_pos  # ISO title block is always anchored bottom-right.
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    b = _iso_bounds(page_w, page_h, margen_encuadernacion)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(4.0)
    tb_h = _iso_tb_height(fmt)
    panel_w = min(170.0, max(82.0, width * 0.33))
    panel_x = right - panel_w
    main_w = max(40.0, panel_x - gap - left)
    sidebar_top = top
    sidebar_bottom = bottom + tb_h + gap
    sidebar_h = max(20.0, sidebar_top - sidebar_bottom)

    has_title = _has_title_block(c)
    specs = _sidebar_specs(c, contenido, panel_w, typ, g, s, True)
    has_sidebar = has_title or bool(specs)
    zonas: dict = {
        "mapa_principal": {
            "x": left, "y": bottom, "w": main_w, "h": height,
        },
    }
    if has_sidebar:
        if has_title:
            show_company = not c["logo"]
            tit = _medir_titulo_panel(
                contenido, panel_w - 2 * PANEL_PADDING_MM * typ, typ,
                mostrar_empresa=show_company,
            )
            title_h = min(tit["height"], max(g(18.0), sidebar_h * 0.50))
            zonas["banda_titulo"] = {
                "x": panel_x, "y": sidebar_top - title_h,
                "w": panel_w, "h": title_h, "estilo": "panel",
                "render": tit, "altura_real": tit["height"],
            }
            rows_top = sidebar_top - title_h - (g(1.5) if specs else 0.0)
        else:
            rows_top = sidebar_top
        rows_h = max(10.0, rows_top - sidebar_bottom)
        heights, gap_final, metas = _allocate_sidebar(
            specs, panel_w, rows_h, typ, g(2.4), contenido,
            landscape=True,
        )
        filas = _make_sidebar_rows(
            specs, heights, metas, panel_x, panel_w, contenido, typ,
            borde=True, fondo=True, poster=False,
        )
        if filas:
            alto_filas = sum(float(f["h"]) for f in filas) + (
                gap_final * max(0, len(filas) - 1)
            )
            rows_bottom = max(sidebar_bottom, rows_top - alto_filas)
            zonas["cajetin"] = {
                "x": panel_x, "w": panel_w, "top": rows_top,
                "bottom": rows_bottom, "gap": gap_final, "filas": filas,
                "sombra": False, "responsiva": True, "tolerante": True,
                "plantilla": plantilla, "estilo_panel": "iso",
            }
    tb = {"x": panel_x, "y": bottom, "w": panel_w, "h": tb_h}
    return {
        "formato": fmt,
        "plantilla": plantilla,
        "orientacion": orientacion,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zonas,
        "iso": _iso_meta(
            fmt, orientacion, page_w, page_h, b, tb, "poster"
        ),
    }


def _build_iso_poster_vertical(
    plantilla: str,
    fmt: str,
    orientacion: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    contenido: dict,
    bloques: Bloques,
    margen_encuadernacion: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(contenido, bloques)
    b = _iso_bounds(page_w, page_h, margen_encuadernacion)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(3.0)
    collar = g(4.0)
    tb_h = _iso_tb_height(fmt)
    tb_w = min(180.0, max(95.0, width * 0.70))
    tb_x = right - tb_w
    strip_w = max(22.0, tb_x - gap - left)

    has_title = _has_title_block(c)
    pad_title = g(4.5)
    tit = (
        _medir_titulo_hero(
            contenido, max(10.0, width - 2 * pad_title), typ,
            grande=True, mostrar_empresa=not c["logo"],
        )
        if has_title
        else {"lineas": [], "meta": None, "height": 0.0}
    )
    title_h = tit["height"]
    zonas: dict = {}
    if has_title:
        zonas["banda_titulo"] = {
            "x": left, "y": top - title_h, "w": width, "h": title_h,
            "estilo": "editorial", "render": tit,
        }
    map_top = top - title_h - (gap if has_title else 0.0)

    # Left strip beside the title block: logo + north/scale.
    strip_items: list[dict] = []
    if c["logo"]:
        strip_items.append({
            "id": "logo", "nat": g(11.0), "min": g(8.0), "max": g(15.0),
        })
    if c["norte_escala"]:
        strip_items.append({
            "id": "norte_escala", "nat": g(12.0), "min": g(9.0),
            "max": g(15.0),
        })
    rows = _iso_place_items(
        strip_items, left, strip_w, bottom + tb_h, bottom,
        gap, contenido, typ,
    )

    upper_bottom = bottom + tb_h + gap
    avail_w = max(20.0, width - gap)
    left_items: list[dict] = []
    if c["leyenda"]:
        left_items.append({
            "id": "leyenda", "nat": g(18.0), "min": g(11.0),
            "flex": True, "max": g(64.0),
        })
    if c["datos"]:
        nat_datos = min(
            _data_height(int(contenido.get("n_datos", 3)), typ), g(46.0)
        )
        left_items.append({
            "id": "datos", "nat": max(g(12.0), nat_datos),
            "min": g(12.0), "flex": True,
            "max": min(g(58.0), nat_datos * 1.3 + g(6.0)),
        })
    if c["notas"]:
        notas_nat, _ = _notes_height(
            c["notas"], avail_w * 0.56, typ, max_lines=6
        )
        nh = min(max(g(12.0), notas_nat), g(26.0))
        left_items.append({
            "id": "notas", "nat": nh, "min": g(10.0), "flex": True,
            "max": min(g(30.0), nh * 1.25 + g(4.0)),
        })
    right_items: list[dict] = []
    if c["situacion"]:
        right_items.append({
            "id": "situacion", "nat": g(44.0), "min": g(30.0),
            "flex": True, "max": min(g(60.0), g(44.0) * 1.25 + g(4.0)),
        })

    if left_items and right_items:
        left_w = avail_w * 0.56
        right_w = avail_w - left_w
        left_x = left
        right_x = left + left_w + gap
    elif left_items:
        left_w = width
        right_w = 0.0
        left_x = left
        right_x = left
    else:
        left_w = 0.0
        right_w = width
        left_x = left
        right_x = left
    for it in left_items:
        if it["id"] == "leyenda":
            lnat = max(
                g(12.0),
                _iso_legend_natural(contenido, left_w, typ, g(64.0)),
            )
            it["nat"] = lnat
            it["max"] = min(g(72.0), lnat * 1.3 + g(4.0))
        elif it["id"] == "notas":
            nh, _ = _notes_height(
                c["notas"], left_w, typ, max_lines=6
            )
            nh = min(max(g(12.0), nh), g(26.0))
            it["nat"] = nh
            it["max"] = min(g(30.0), nh * 1.25 + g(4.0))

    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            contenido.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(6.0), fuentes_h), g(9.0))
    fuentes_block = (fuentes_h + gap) if fuentes_h > 0 else 0.0

    upper_nat = max(
        _iso_need(left_items, "nat", gap),
        _iso_need(right_items, "nat", gap),
    )
    upper_min = max(
        _iso_need(left_items, "min", gap),
        _iso_need(right_items, "min", gap),
    )
    min_map = max(g(72.0), 0.32 * height)
    upper_cap = max(
        g(18.0),
        map_top - upper_bottom - fuentes_block - collar - min_map,
    )
    upper_h = max(
        g(18.0),
        min(max(upper_nat, upper_min, g(18.0)), upper_cap),
    )

    if left_items:
        rows.extend(
            _iso_place_items(
                left_items, left_x, left_w, upper_bottom + upper_h,
                upper_bottom, gap, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    if right_items:
        rows.extend(
            _iso_place_items(
                right_items, right_x, right_w, upper_bottom + upper_h,
                upper_bottom, gap, contenido, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    fuentes_y = upper_bottom + upper_h
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, fuentes_y, fuentes_y + fuentes_h,
            contenido, typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    map_bottom = fuentes_y + fuentes_block + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(bottom, map_top - 20.0)
    zonas["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zonas["cajetin"] = {
            "x": left, "w": width, "top": fuentes_y + fuentes_h,
            "bottom": bottom, "gap": gap, "filas": rows,
            "sombra": False, "responsiva": False, "tolerante": True,
            "plantilla": plantilla, "estilo_panel": "iso",
        }
    tb = {"x": tb_x, "y": bottom, "w": tb_w, "h": tb_h}
    return {
        "formato": fmt,
        "plantilla": plantilla,
        "orientacion": orientacion,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zonas,
        "iso": _iso_meta(
            fmt, orientacion, page_w, page_h, b, tb, "poster"
        ),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_layout(
    template: str,
    formato: str | None = None,
    orientacion: str | None = None,
    bloques: object = None,
    contenido: dict | None = None,
    panel_pos: str | None = "right",
    margen_encuadernacion: float = 0.0,
    iso_norm: bool = False,
) -> dict:
    """Build the deterministic layout dictionary for a family template."""
    plantilla = normalizar_plantilla(template)
    if iso_norm:
        equivalente = {
            "default": "iso_poster",
            "normalized": "iso_normalized",
            "poster": "iso_poster",
            "iso_normalized": "iso_normalized",
            "iso_poster": "iso_poster",
            "vertical_normalized": "vertical_iso_normalized",
            "vertical_poster": "vertical_iso_poster",
            "vertical_iso_normalized": "vertical_iso_normalized",
            "vertical_iso_poster": "vertical_iso_poster",
        }.get(plantilla)
        if equivalente is None:
            raise LayoutError(
                "iso_norm solo se aplica a normalized, poster o iso-norm."
            )
        plantilla = equivalente
    fmt = (formato or FORMATO_POR_DEFECTO).upper()
    orient_pedida = normalizar_orientacion(orientacion)
    if plantilla in VERTICAL_TEMPLATES:
        if orient_pedida == "apaisado":
            raise LayoutError(
                f"La plantilla '{plantilla}' es vertical (cajetin inferior); "
                "no admite orientacion horizontal. Usa 'normalized', "
                "'poster', 'iso-norm' o 'iso-poster' para hojas apaisadas."
            )
        orient = "vertical"
    else:
        if orient_pedida == "vertical":
            plantilla = {
                "normalized": "vertical_normalized",
                "poster": "vertical_poster",
                "default": "vertical_poster",
                "iso_normalized": "vertical_iso_normalized",
                "iso_poster": "vertical_iso_poster",
            }[plantilla]
            orient = "vertical"
        else:
            orient = "apaisado"
    try:
        page_w, page_h = formato_pagina(fmt, orient)
        scale = factor_formato(fmt, orient)
    except ValueError as exc:
        raise LayoutError(str(exc)) from exc
    typ = _typ_factor(page_w, page_h)
    try:
        bloques_obj = Bloques.desde(bloques)
    except (TypeError, ValueError) as exc:
        raise LayoutError(str(exc)) from exc
    datos = _merge_contenido(contenido)
    try:
        margen_enc = float(margen_encuadernacion or 0.0)
    except (TypeError, ValueError) as exc:
        raise LayoutError("margen_encuadernacion debe ser numerico") from exc
    if margen_enc < 0:
        raise LayoutError("margen_encuadernacion no puede ser negativo")
    if plantilla not in ISO_TEMPLATES:
        margen_base = scale * (
            9.0 if plantilla in ("poster", "vertical_poster")
            else 8.5 if plantilla == "vertical_commercial"
            else 7.0
        )
        if page_w - 2 * margen_base - margen_enc < 40.0:
            raise LayoutError(
                "margen_encuadernacion demasiado grande para el ancho de "
                "pagina"
            )
    if plantilla == "normalized":
        return _build_normalized(
            fmt, orient, page_w, page_h, scale, typ, datos, bloques_obj,
            margen_enc,
        )
    if plantilla in ("poster", "default"):
        return _build_sidebar_template(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, panel_pos or "right", margen_enc,
        )
    if plantilla == "vertical_normalized":
        return _build_vertical_normalized(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    if plantilla == "vertical_poster":
        return _build_vertical_poster(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    if plantilla == "vertical_commercial":
        return _build_vertical_commercial(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    if plantilla == "iso_normalized":
        return _build_iso_normalized_horizontal(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    if plantilla == "iso_poster":
        return _build_iso_poster_horizontal(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, panel_pos or "right", margen_enc,
        )
    if plantilla == "vertical_iso_normalized":
        return _build_iso_normalized_vertical(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    if plantilla == "vertical_iso_poster":
        return _build_iso_poster_vertical(
            plantilla, fmt, orient, page_w, page_h, scale, typ, datos,
            bloques_obj, margen_enc,
        )
    raise LayoutError(f"Plantilla desconocida: {template!r}")
