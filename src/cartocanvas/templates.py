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
    BODY_FONT,
    PANEL_PADDING_MM,
    TITLE_FONT,
)
from .estilos import DEFAULT_FORMAT, format_factor, page_size
from .exceptions import LayoutError
from .legend import (
    DATA_ROW_MM,
    LEGEND_ROW_MM,
    ROW_BOTTOM_MM,
    ROW_TOP_MM,
    plan_legend,
)
from .metrics import text_width_mm, wrap_text
from .styles import Blocks, visible_description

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
    "vertical_iso_normalized": "vertical_iso_normalized",
    "vertical-iso-normalized": "vertical_iso_normalized",
    "vertical_iso_norm": "vertical_iso_normalized",
    "vertical-iso-norm": "vertical_iso_normalized",
    "iso_norm_vertical": "vertical_iso_normalized",
    "iso_normalized_vertical": "vertical_iso_normalized",
}

VERTICAL_TEMPLATES = (
    "vertical_normalized",
    "vertical_poster",
    "vertical_commercial",
    "vertical_iso_normalized",
)
HORIZONTAL_TEMPLATES = (
    "default", "normalized", "poster", "iso_normalized",
)
ISO_TEMPLATES = (
    "iso_normalized",
    "vertical_iso_normalized",
)

TITLE_PANEL_PT = 15.0
SUBTITLE_PANEL_PT = 8.5
META_PANEL_PT = 6.2


def normalize_orientation(orientation: str | None) -> str | None:
    """Normalize orientation aliases to ``apaisado`` / ``vertical``."""
    if orientation is None:
        return None
    key = str(orientation).strip().lower()
    if key not in _ORIENT_ALIASES:
        raise LayoutError(
            f"Orientacion no soportada: {orientation!r}. Usa 'horizontal' "
            "(apaisado) o 'vertical'."
        )
    return _ORIENT_ALIASES[key]


def normalize_panel_position(value: str | None) -> str:
    if value is None:
        return "derecha"
    key = str(value).strip().lower()
    if key not in _PANEL_ALIASES:
        raise LayoutError(
            f"Posicion de panel no soportada: {value!r}. Usa 'right'/'derecha' "
            "o 'left'/'izquierda'."
        )
    return _PANEL_ALIASES[key]


def normalize_template(name: str | None) -> str:
    """Resolve a template name or alias to its canonical family key."""
    if name is None:
        return "default"
    key = str(name).strip().lower()
    if key not in _TEMPLATE_ALIASES:
        raise LayoutError(
            f"Plantilla desconocida: {name!r}. Usa default, normalized, "
            "poster, vertical_normalized, vertical_poster, "
            "vertical_commercial, iso-norm o vertical_iso_normalized."
        )
    return _TEMPLATE_ALIASES[key]


def is_style_template(name: str | None) -> bool:
    """True when ``nombre`` is a built-in family template or alias."""
    if not name:
        return False
    return str(name).strip().lower() in _TEMPLATE_ALIASES


def is_template(name: str | None) -> bool:
    """Alias used by ``Layout.cargar`` to detect built-in families."""
    return is_style_template(name)


def _typ_factor(page_w: float, page_h: float) -> float:
    import math

    return min(1.2, math.sqrt(page_w * page_h / (297.0 * 210.0)))


def _default_content() -> dict:
    rows = [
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
        "filas_leyenda": rows,
        "n_datos": 6,
        "notas": None,
        "logo": True,
        "fuentes": "PNOA Máxima Actualidad · IGN",
        "fuente_titulos": TITLE_FONT,
        "fuente_cuerpo": BODY_FONT,
    }


def _merge_content(content: dict | None) -> dict:
    base = _default_content()
    if content:
        base.update(content)
    if base.get("n_leyenda") is None:
        base["n_leyenda"] = len(base.get("filas_leyenda") or [])
    return base


def _measure_panel_title(
    content: dict,
    ancho_in: float,
    typ: float,
    *,
    mostrar_empresa: bool = True,
) -> dict:
    """Wrap the poster title panel text and compute its exact height."""
    mm = lambda v: v * typ  # noqa: E731
    ft = content.get("fuente_titulos") or TITLE_FONT
    fc = content.get("fuente_cuerpo") or BODY_FONT
    lines: list[dict] = []
    cursor = mm(3.4)

    title = (content.get("titulo") or "").strip()
    if title:
        tam = TITLE_PANEL_PT * typ
        wrapped = wrap_text(
            title, ancho_in, tam, ft, weight="bold", max_lines=4,
            min_size=9.0 * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.16
            lines.append({
                "rol": "titulo", "texto": str(line), "size": line.size,
                "weight": "bold", "color": "#FFFFFF", "y_top": cursor,
                "h": lh,
            })
            cursor += lh + mm(0.35)

    subtitle = (content.get("subtitulo") or "").strip()
    if subtitle:
        if lines:
            cursor += mm(1.0)
        tam = SUBTITLE_PANEL_PT * typ
        wrapped = wrap_text(
            subtitle, ancho_in, tam, fc, max_lines=2, min_size=6.0 * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.2
            lines.append({
                "rol": "subtitulo", "texto": str(line), "size": line.size,
                "weight": "normal", "color": "#D6E0EE", "y_top": cursor,
                "h": lh,
            })
            cursor += lh + mm(0.25)

    meta = None
    company = (content.get("empresa") or "").strip()
    date = (content.get("fecha") or "").strip()
    if mostrar_empresa and (company or date):
        if lines:
            cursor += mm(1.6)
        elif not lines:
            cursor = mm(3.4)
        tam = META_PANEL_PT * typ
        lh = tam * 0.3528 * 1.25
        meta = {
            "empresa": company, "fecha": date, "size": tam,
            "color": "#D6E0EE", "y_top": cursor, "h": lh,
        }
        cursor += lh

    height = cursor + mm(3.2)
    return {"lineas": lines, "meta": meta, "height": height}


def _measure_hero_title(
    content: dict,
    ancho_in: float,
    typ: float,
    *,
    grande: bool = True,
    mostrar_empresa: bool = True,
) -> dict:
    """Measure a full-width poster-style title card (top of portrait)."""
    mm = lambda v: v * typ  # noqa: E731
    ft = content.get("fuente_titulos") or TITLE_FONT
    fc = content.get("fuente_cuerpo") or BODY_FONT
    lines: list[dict] = []
    cursor = mm(3.0)

    title = (content.get("titulo") or "").strip()
    subtitle = (content.get("subtitulo") or "").strip()
    company = (content.get("empresa") or "").strip()
    date = (content.get("fecha") or "").strip()
    hay_texto = bool(title or subtitle or (mostrar_empresa and (company or date)))
    if not hay_texto:
        return {"lineas": [], "meta": None, "height": 0.0}

    # Small uppercase eyebrow; keeps the hierarchy unmistakably editorial.
    kicker = "PLANO CARTOGRÁFICO"
    k_size = (5.4 if grande else 5.2) * typ
    k_h = k_size * 0.3528 * 1.25
    lines.append({
        "rol": "kicker", "texto": kicker, "size": k_size,
        "weight": "bold", "y_top": cursor, "h": k_h,
    })
    cursor += k_h + mm(1.3)

    if title:
        tam = (20.0 if grande else 17.0) * typ
        wrapped = wrap_text(
            title, ancho_in, tam, ft, weight="bold", max_lines=3,
            min_size=(11.0 if grande else 9.5) * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.12
            lines.append({
                "rol": "titulo", "texto": str(line), "size": line.size,
                "weight": "bold", "y_top": cursor, "h": lh,
            })
            cursor += lh + mm(0.25)
        cursor += mm(0.7)

    if subtitle:
        tam = (8.6 if grande else 7.8) * typ
        wrapped = wrap_text(
            subtitle, ancho_in, tam, fc, max_lines=2,
            min_size=(5.8 if grande else 5.4) * typ,
        )
        for line in wrapped:
            lh = line.size * 0.3528 * 1.22
            lines.append({
                "rol": "subtitulo", "texto": str(line), "size": line.size,
                "weight": "normal", "y_top": cursor, "h": lh,
            })
            cursor += lh + mm(0.2)
        cursor += mm(0.6)

    meta = None
    if mostrar_empresa and (company or date):
        tam = 6.3 * typ
        lh = tam * 0.3528 * 1.25
        meta = {
            "empresa": company, "fecha": date, "size": tam,
            "y_top": cursor, "h": lh,
        }
        cursor += lh

    height = cursor + mm(3.0)
    return {"lineas": lines, "meta": meta, "height": height}


def _data_height(n: int, typ: float) -> float:
    n = max(1, int(n))
    return (
        ROW_TOP_MM * typ
        + max(0, n - 1) * DATA_ROW_MM * typ
        + max(ROW_BOTTOM_MM * typ, DATA_ROW_MM * typ * 0.55)
    )


def _notes_height(
    text: str, panel_width: float, typ: float, max_lines: int = 8
) -> tuple[float, int]:
    if not text or not str(text).strip():
        return 0.0, 0
    w_in = max(1.0, panel_width - 2 * PANEL_PADDING_MM * typ)
    lines = wrap_text(
        text, w_in, 6.0 * typ, BODY_FONT, max_lines=max_lines,
        min_size=4.2 * typ,
    )
    if not lines:
        return 0.0, 0
    pitch = 3.7 * typ
    h = ROW_TOP_MM * typ + (len(lines) - 1) * pitch + ROW_BOTTOM_MM * typ
    return h, len(lines)


def _sources_height(
    text: str, panel_width: float, typ: float, max_lines: int
) -> tuple[float, int]:
    if not text or not str(text).strip():
        return 0.0, 0
    w_in = max(1.0, panel_width - 2 * PANEL_PADDING_MM * typ)
    lines = wrap_text(
        text, w_in, 5.4 * typ, BODY_FONT, max_lines=max_lines,
        min_size=3.8 * typ,
    )
    if not lines:
        return 0.0, 0
    line_h = lines[0].size * 0.3528 * 1.28
    h = 1.2 * typ * 2 + len(lines) * line_h
    return h, len(lines)


def _legend_label_width(rows: list[dict], typ: float) -> float:
    """Widest text footprint a legend row needs without truncation."""
    max_w = 0.0
    for row in rows or []:
        type = row.get("tipo")
        range_label = str(row.get("rango") or "")
        label = str(row.get("etiqueta") or "")
        if type in ("clase", "gradiente"):
            ancho = text_width_mm(range_label, 6.0 * typ, BODY_FONT)
            desc = visible_description(range_label, label)
            if desc:
                ancho += 1.8 * typ + text_width_mm(
                    desc, 6.0 * typ, BODY_FONT
                )
        elif label:
            ancho = text_width_mm(label, 6.0 * typ, BODY_FONT)
        else:
            ancho = 0.0
        max_w = max(max_w, ancho)
    return max_w


def _legend_range_width(rows: list[dict], typ: float) -> float:
    """Width of the widest class range, which should stay fully readable."""
    max_w = 0.0
    for row in rows or []:
        text = row.get("rango") or ""
        if text:
            max_w = max(
                max_w,
                text_width_mm(
                    str(text), 6.0 * typ, BODY_FONT, weight="bold"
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


def _filter_content(content: dict, blocks: Blocks) -> dict:
    """Resolve which blocks have real content after toggles."""
    title = (content.get("titulo") or "").strip()
    subtitle = (content.get("subtitulo") or "").strip()
    company = (content.get("empresa") or "").strip()
    notes = content.get("notas")
    sources = (content.get("fuentes") or "").strip()
    return {
        "titulo": title if blocks.title else "",
        "subtitulo": subtitle if blocks.subtitle else "",
        "empresa": company if blocks.company else "",
        "fecha": (content.get("fecha") or "").strip(),
        "leyenda": bool(blocks.legend and content.get("n_leyenda", 0) > 0),
        "situacion": bool(blocks.locator),
        "escala": bool(blocks.scale),
        "norte": bool(blocks.north),
        "norte_escala": bool(blocks.north or blocks.scale),
        "datos": bool(blocks.metadata),
        "notas": str(notes).strip() if (blocks.notes and notes) else "",
        "logo": bool(blocks.logo and content.get("logo")),
        "fuentes": sources if blocks.sources else "",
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
    content: dict, panel_w: float, typ: float, cap: float
) -> float:
    rows = content.get("filas_leyenda") or []
    n = int(content.get("n_leyenda") or len(rows))
    if n <= 0:
        return 0.0
    plan = plan_legend(
        n,
        panel_width=max(4.0, panel_w),
        panel_height=max(8.0, cap),
        typ=typ,
        label_width=_legend_label_width(rows, typ),
        range_width=_legend_range_width(rows, typ),
        tolerant=True,
    )
    return float(plan.used_height)


def _legend_row(
    content: dict, x: float, w: float, y0: float, y1: float, typ: float
) -> dict | None:
    if y1 - y0 <= 0.5:
        return None
    rows = content.get("filas_leyenda") or []
    n = int(content.get("n_leyenda") or len(rows))
    plan = plan_legend(
        n,
        panel_width=max(4.0, w),
        panel_height=max(1.0, y1 - y0),
        typ=typ,
        label_width=_legend_label_width(rows, typ),
        range_width=_legend_range_width(rows, typ),
        tolerant=True,
    )
    return _row_rect(
        "leyenda", x, w, y0, y1, title="LEYENDA",
        extra={
            "inicio": ROW_TOP_MM * typ,
            "largo_fila": LEGEND_ROW_MM * typ,
            "plan": plan.as_dict(),
        },
    )


def _row_rect(
    ident: str,
    x: float,
    w: float,
    y0: float,
    y1: float,
    *,
    title: str | None = None,
    extra: dict | None = None,
    stroke: bool = True,
    fondo: bool = True,
    sombra: bool = False,
    ancla: str | None = None,
) -> dict:
    row: dict = {
        "id": ident,
        "h": max(0.1, y1 - y0),
        "x": x,
        "w": w,
        "y0": y0,
        "y1": y1,
        "borde": stroke,
        "fondo": fondo,
        "extra": dict(extra or {}),
    }
    if title is not None:
        row["titulo"] = title
    if sombra:
        row["sombra"] = True
    if ancla is not None:
        row["ancla"] = ancla
    return row


def _panel_row(
    ident: str,
    x: float,
    w: float,
    y0: float,
    y1: float,
    content: dict,
    typ: float,
    *,
    fuentes_lineas: int = 2,
) -> dict | None:
    if y1 - y0 <= 0.5 or w <= 0.5:
        return None
    if ident == "leyenda":
        return _legend_row(content, x, w, y0, y1, typ)
    if ident == "datos":
        return _row_rect(
            "datos", x, w, y0, y1, title="DATOS DEL PLANO",
            extra={
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": DATA_ROW_MM * typ,
                "compacidad": True,
            },
        )
    if ident == "situacion":
        return _row_rect(
            "situacion", x, w, y0, y1, title="SITUACIÓN 1:{escala}",
        )
    if ident == "notas":
        return _row_rect(
            "notas", x, w, y0, y1, title="NOTAS",
            extra={
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": 3.7 * typ,
                "compacidad": True,
            },
        )
    if ident == "fuentes":
        return _row_rect(
            "fuentes", x, w, y0, y1,
            extra={"max_lineas": max(1, int(fuentes_lineas))},
        )
    if ident in ("norte_escala", "logo"):
        return _row_rect(ident, x, w, y0, y1)
    return None


def _place_stack(
    items: list[dict],
    x: float,
    w: float,
    top: float,
    bottom: float,
    gap: float,
    content: dict,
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
            it["id"], x, w, y0, y1, content, typ,
            fuentes_lineas=fuentes_lineas,
        )
        if row is not None:
            rows.append(row)
        y = y0 - gap_final
    return rows, rects, gap_final


def _add_sources(
    rows: list[dict], content: dict, left: float, width: float,
    margin: float, fuentes_h: float, fuentes_lineas: int,
) -> None:
    if fuentes_h <= 0:
        return
    row = _panel_row(
        "fuentes", left, width, margin, margin + fuentes_h, content,
        1.0, fuentes_lineas=fuentes_lineas,
    )
    if row is not None:
        rows.append(row)


# ---------------------------------------------------------------------------
# Plantilla normalizada (tecnica/oficial, apaisada)
# ---------------------------------------------------------------------------


def _build_normalized(
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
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
    c = _filter_content(content, blocks)
    margin = g(7.0)
    left = margin + binding_margin
    right = page_w - margin
    width = max(40.0, right - left)
    content_h = page_h - 2 * margin

    zones: dict = {}
    if _has_no_blocks(c):
        zones["mapa_principal"] = {
            "x": left, "y": margin, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "plantilla": "normalized",
            "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    has_title = _has_title_block(c)
    title_h = g(12.0) if has_title else 0.0
    gap = g(2.4)
    collar = g(4.2)
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            content.get("fuentes") or "", width, typ, max_lines=2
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
                _data_height(int(content.get("n_datos", 3)), typ),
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
                    content, wcol, typ, g(70.0)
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
            "fuentes", left, width, margin, margin + fuentes_h, content,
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
                ident, xcol, wcol, y0, y0 + h, content, typ,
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
                it["id"], xcol, wcol, y0, y1, content, typ,
                fuentes_lineas=fuentes_lines,
            )
            if row is not None:
                rows.append(row)
            y = y0 - gap_col

    stack_top = cart_top
    if has_title:
        title_y0 = stack_top + gap
        title_y1 = title_y0 + title_h
        zones["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "banda",
        }
        map_bottom = title_y1 + collar
    else:
        map_bottom = stack_top + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(margin, map_top - 20.0)
    zones["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zones["cajetin"] = {
            "x": left, "w": width, "top": cart_top, "bottom": cart_bottom,
            "gap": gap, "filas": rows, "responsiva": True,
            "tolerante": True, "plantilla": "normalized",
            "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt,
        "plantilla": "normalized",
        "orientacion": orientation,
        "pagina_mm": (page_w, page_h),
        "margen": margin,
        "zonas": zones,
    }


# ---------------------------------------------------------------------------
# Plantilla póster / editorial (3/4 mapa + 1/4 panel lateral, apaisada)
# ---------------------------------------------------------------------------


def _sidebar_specs(c: dict, content: dict, panel_w: float, typ: float,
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
            "min": g(38.5) if landscape else g(40.0), "flex": True,
        })
    if c["datos"]:
        nat_datos = _data_height(int(content.get("n_datos", 3)), typ)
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
            content.get("fuentes") or "", panel_w, typ, max_lines=4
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
    content: dict,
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
        plan = plan_legend(
            int(content.get("n_leyenda", 0)),
            panel_width=panel_w,
            panel_height=max_h,
            typ=typ,
            label_width=_legend_label_width(
                content.get("filas_leyenda") or [], typ
            ),
            range_width=_legend_range_width(
                content.get("filas_leyenda") or [], typ
            ),
            tolerant=True,
        )
        take = max(0.0, min(extra, plan.used_height - heights["leyenda"]))
        heights["leyenda"] += take
        extra -= take
    # Give notes and sources their natural (unclipped) height before
    # expanding the metadata table; metadata rows compress their pitch more
    # gracefully than wrapped prose or source attributions.
    for rid in ("notas", "fuentes", "datos"):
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
        plan = plan_legend(
            int(content.get("n_leyenda", 0)),
            panel_width=panel_w,
            panel_height=heights["leyenda"],
            typ=typ,
            label_width=_legend_label_width(
                content.get("filas_leyenda") or [], typ
            ),
            range_width=_legend_range_width(
                content.get("filas_leyenda") or [], typ
            ),
            tolerant=True,
        )
        metas["plan_leyenda"] = plan.as_dict()
    if "fuentes" in by_id:
        metas["fuentes_lineas"] = by_id["fuentes"].get("lineas_max", 2)
    return heights, gap_final, metas


def _build_sidebar_template(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    panel_position: str,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    es_poster = template == "poster"
    landscape = orientation == "apaisado"
    margin = g(9.0 if es_poster else 7.0)
    left = margin + binding_margin
    right = page_w - margin
    bottom = margin
    top = page_h - margin
    width = max(40.0, right - left)
    height = max(40.0, top - bottom)

    zones: dict = {}
    gap_col = g(4.0 if es_poster else 5.0)
    usable_w = max(20.0, width - gap_col)
    ratio_panel = 0.25 if es_poster else 0.30
    panel_w = usable_w * ratio_panel
    main_w = usable_w - panel_w
    pos = normalize_panel_position(panel_position)
    if pos == "derecha":
        main_x = left
        panel_x = left + main_w + gap_col
    else:
        panel_x = left
        main_x = left + panel_w + gap_col

    has_title = _has_title_block(c)
    specs = _sidebar_specs(c, content, panel_w, typ, g, s, landscape)
    has_sidebar = has_title or bool(specs)

    if not has_sidebar:
        zones["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": height,
        }
        return {
            "formato": fmt, "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    if es_poster:
        zones["mapa_principal"] = {
            "x": main_x, "y": bottom, "w": main_w, "h": height,
        }
        if has_title:
            show_company = not c["logo"]
            tit = _measure_panel_title(
                content, panel_w - 2 * PANEL_PADDING_MM * typ, typ,
                mostrar_empresa=show_company,
            )
            title_h = min(tit["height"], max(g(18.0), height * 0.55))
            title_zone = {
                "x": panel_x, "y": top - title_h, "w": panel_w, "h": title_h,
                "estilo": "panel", "render": tit, "altura_real": tit["height"],
            }
            zones["banda_titulo"] = title_zone
            rows_top = top - title_h - (g(1.5) if specs else 0.0)
        else:
            rows_top = top
        rows_bottom = bottom
        rows_h = max(10.0, rows_top - rows_bottom)
        gap_base = g(2.4)
        heights, gap_final, metas = _allocate_sidebar(
            specs, panel_w, rows_h, typ, gap_base, content,
            landscape=landscape,
        )
        rows = _make_sidebar_rows(
            specs, heights, metas, panel_x, panel_w, content, typ,
            stroke=False, fondo=False, poster=True,
        )
        if rows:
            alto_filas = sum(
                float(f["h"]) for f in rows
            ) + gap_final * max(0, len(rows) - 1)
            usado = (top - rows_top) + alto_filas
            if usado < height - g(10.0):
                rows_bottom = top - usado
            zones["cajetin"] = {
                "x": panel_x, "w": panel_w, "top": rows_top,
                "bottom": rows_bottom, "gap": gap_final, "filas": rows,
                "sombra": True, "responsiva": True, "tolerante": True,
                "plantilla": template, "estilo_panel": "editorial",
            }
        panel_bottom = rows_bottom if rows else (top - title_h)
        zones["panel_lateral"] = {
            "x": panel_x, "y": panel_bottom,
            "w": panel_w, "h": top - panel_bottom,
            "fondo": True, "borde": True,
        }
        return {
            "formato": fmt, "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    # Classic "default": title band above the map, sidebar as separate cards.
    title_h = g(12.0) if has_title else 0.0
    if has_title:
        zones["banda_titulo"] = {
            "x": main_x, "y": top - title_h, "w": main_w, "h": title_h,
            "estilo": "banda",
        }
    map_top = top - title_h - (g(3.0) if has_title else 0.0)
    zones["mapa_principal"] = {
        "x": main_x, "y": bottom, "w": main_w,
        "h": max(20.0, map_top - bottom),
    }
    gap_base = g(3.0)
    rows_h = max(10.0, height)
    heights, gap_final, metas = _allocate_sidebar(
        specs, panel_w, rows_h, typ, gap_base, content,
        landscape=landscape,
    )
    rows = _make_sidebar_rows(
        specs, heights, metas, panel_x, panel_w, content, typ,
        stroke=True, fondo=True, poster=False,
    )
    if rows:
        zones["cajetin"] = {
            "x": panel_x, "w": panel_w, "top": top, "bottom": bottom,
            "gap": gap_final, "filas": rows, "sombra": False,
            "responsiva": True, "tolerante": True, "plantilla": template,
            "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt, "orientacion": orientation,
        "pagina_mm": (page_w, page_h), "margen": margin, "zonas": zones,
    }


def _make_sidebar_rows(
    specs: list[dict],
    heights: dict[str, float],
    metas: dict[str, object],
    panel_x: float,
    panel_w: float,
    content: dict,
    typ: float,
    *,
    stroke: bool,
    fondo: bool,
    poster: bool,
) -> list[dict]:
    rows: list[dict] = []
    for sp in specs:
        rid = sp["id"]
        h = float(heights.get(rid, sp["min"]))
        row: dict = {
            "id": rid, "h": h, "x": panel_x, "w": panel_w,
            "borde": stroke, "fondo": fondo,
        }
        if rid == "norte_escala":
            pass
        elif rid == "leyenda":
            row["titulo"] = "LEYENDA"
            row["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": LEGEND_ROW_MM * typ,
                "plan": metas.get("plan_leyenda"),
            }
        elif rid == "datos":
            row["titulo"] = "DATOS DEL PLANO"
            row["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": DATA_ROW_MM * typ,
                "compacidad": True,
            }
        elif rid == "situacion":
            row["titulo"] = "SITUACIÓN 1:{escala}"
        elif rid == "notas":
            row["titulo"] = "NOTAS"
            row["extra"] = {
                "inicio": ROW_TOP_MM * typ,
                "largo_fila": 3.7 * typ,
                "compacidad": True,
            }
        elif rid == "fuentes":
            row["ancla"] = "bottom"
            row["extra"] = {"max_lineas": metas.get("fuentes_lineas", 2)}
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Portrait family: technical normalized sheet (cajetin at the bottom)
# ---------------------------------------------------------------------------


def _build_vertical_normalized(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    margin = g(7.0)
    left = margin + binding_margin
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zones: dict = {}
    if _has_no_blocks(c):
        zones["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    gap = g(2.8)
    collar = g(4.8)
    has_title = _has_title_block(c)
    title_h = g(14.0) if has_title else 0.0
    fuentes_h = 0.0
    fuentes_lines = 0
    if c["fuentes"]:
        fuentes_h, fuentes_lines = _sources_height(
            content.get("fuentes") or "", width, typ, max_lines=2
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
            _data_height(int(content.get("n_datos", 3)), typ), g(58.0)
        )
        left_items.append({
            "id": "datos", "nat": nat_datos, "min": g(16.0), "flex": True,
            "max": min(g(64.0), nat_datos * 1.3 + g(5.0)),
        })
    # Right column: legend, natural-height notes strip and the locator panel.
    right_items: list[dict] = []
    if "leyenda" in right_ids:
        legend_nat = _legend_natural_height(
            content, right_w, typ, g(58.0)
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
            "fuentes", left, width, margin, margin + fuentes_h, content,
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
                content, typ, fuentes_lineas=fuentes_lines,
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
                        "leyenda", right_x, right_w, y0, y1, content,
                        typ, fuentes_lineas=fuentes_lines,
                    )
                    if row is not None:
                        rows.append(row)
                elif rid == "notas":
                    row = _panel_row(
                        "notas", right_x, right_w, y0, y1, content, typ,
                        fuentes_lineas=fuentes_lines,
                    )
                    if row is not None:
                        rows.append(row)
                elif rid == "bottom" and has_situ:
                    row_s = _panel_row(
                        "situacion", right_x, right_w, y0, y1, content,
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
        zones["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "banda",
        }
        stack_top = title_y1
    map_bottom = stack_top + collar
    if top - map_bottom < 20.0:
        map_bottom = max(margin, top - 20.0)
    zones["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
    }

    if rows:
        zones["cajetin"] = {
            "x": left, "w": width,
            "top": caj_top, "bottom": margin,
            "gap": g_fixed, "filas": rows,
            "sombra": False, "responsiva": True, "tolerante": True,
            "plantilla": template, "estilo_panel": "tecnico",
        }
    return {
        "formato": fmt, "orientacion": orientation,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zones,
    }


# ---------------------------------------------------------------------------
# Portrait family: editorial poster (title on top, cajetin at the bottom)
# ---------------------------------------------------------------------------


def _build_vertical_poster(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    margin = g(8.5)
    left = margin + binding_margin
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zones: dict = {}
    if _has_no_blocks(c):
        zones["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    gap = g(3.0)
    collar = g(4.8)
    has_title = _has_title_block(c)
    pad_title = g(4.5)
    tit = (
        _measure_hero_title(
            content, max(10.0, width - 2 * pad_title), typ, grande=True,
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
            content.get("fuentes") or "", width, typ, max_lines=2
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
        legend_nat = _legend_natural_height(content, left_w, typ, g(62.0))
        legend_nat = max(g(12.0), legend_nat)
        left_items.append({
            "id": "leyenda", "nat": legend_nat, "min": g(13.0),
            "flex": True, "max": min(g(72.0), legend_nat * 1.12 + g(2.5)),
        })
    if "datos" in left_ids:
        nat_datos = min(
            _data_height(int(content.get("n_datos", 3)), typ), g(54.0)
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
        zones["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "editorial", "render": tit,
        }
    map_top = title_y0 - (gap if has_title else 0.0)

    # Bottom stack.
    rows: list[dict] = []
    y_cursor = margin
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, content,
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
                content, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(l_rows)
        if has_right:
            r_rows, _, _ = _place_stack(
                right_items, right_x, right_w, band_top, band_bottom, gap,
                content, typ, fuentes_lineas=fuentes_lines,
            )
            rows.extend(r_rows)
        caj_top = band_top
        map_bottom = band_top + collar
    else:
        map_bottom = y_cursor + (gap if fuentes_h > 0 else 0.0) + collar
    if map_top - map_bottom < 20.0:
        map_bottom = max(margin, map_top - 20.0)
    zones["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zones["cajetin"] = {
            "x": left, "w": width, "top": caj_top, "bottom": margin,
            "gap": gap, "filas": rows, "sombra": True,
            "responsiva": True, "tolerante": True,
            "plantilla": template, "estilo_panel": "editorial",
        }
    return {
        "formato": fmt, "orientacion": orientation,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zones,
    }


# ---------------------------------------------------------------------------
# Portrait family: commercial / infographic sheet (title banner on top,
# map, bottom cartouche with notes strip and logo contact row)
# ---------------------------------------------------------------------------


def _build_vertical_commercial(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    margin = g(8.0)
    left = margin + binding_margin
    right = page_w - margin
    width = max(40.0, right - left)
    top = page_h - margin
    bottom = margin
    content_h = top - bottom

    zones: dict = {}
    if _has_no_blocks(c):
        zones["mapa_principal"] = {
            "x": left, "y": bottom, "w": width, "h": content_h,
        }
        return {
            "formato": fmt, "orientacion": orientation,
            "pagina_mm": (page_w, page_h), "margen": margin,
            "zonas": zones,
        }

    gap = g(2.8)
    collar = g(4.8)
    has_title = _has_title_block(c)
    pad_title = g(4.5)
    deco_w = g(18.0)
    tit = (
        _measure_hero_title(
            content, max(10.0, width - 2 * pad_title - deco_w), typ,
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
            content.get("fuentes") or "", width, typ, max_lines=2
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
        legend_nat = _legend_natural_height(content, left_w, typ, g(58.0))
        legend_nat = max(g(12.0), legend_nat)
        left_items.append({
            "id": "leyenda", "nat": legend_nat, "min": g(13.0),
            "flex": True, "max": min(g(68.0), legend_nat * 1.12 + g(2.5)),
        })
    if "datos" in left_ids:
        nat_datos = min(
            _data_height(int(content.get("n_datos", 3)), typ), g(50.0)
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
        zones["banda_titulo"] = {
            "x": left, "y": title_y0, "w": width, "h": title_h,
            "estilo": "commercial", "render": tit,
        }
    map_top = title_y0 - (gap if has_title else 0.0)

    rows: list[dict] = []
    y_cursor = margin
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, margin, margin + fuentes_h, content,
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
                content, typ, fuentes_lineas=fuentes_lines,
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
                content, typ, fuentes_lineas=fuentes_lines,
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
                            "logo", right_x, right_w, y0, y1, content,
                            typ, fuentes_lineas=fuentes_lines,
                        )
                        if l_row is not None:
                            rows.append(l_row)
                else:
                    row = _panel_row(
                        rid, right_x, right_w, y0, y1, content, typ,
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
    zones["mapa_principal"] = {
        "x": left, "y": map_bottom, "w": width, "h": map_top - map_bottom,
    }
    if rows:
        zones["cajetin"] = {
            "x": left, "w": width, "top": caj_top, "bottom": margin,
            "gap": gap, "filas": rows, "sombra": True,
            "responsiva": True, "tolerante": True,
            "plantilla": template, "estilo_panel": "comercial",
        }
    return {
        "formato": fmt, "orientacion": orientation,
        "pagina_mm": (page_w, page_h), "margen": margin,
        "zonas": zones,
    }


# ---------------------------------------------------------------------------
# ISO 5457 / ISO 7200 sheet family (iso_normalized)
# ---------------------------------------------------------------------------

ISO_MARGIN_LEFT_MM = 20.0
ISO_MARGIN_OTHER_MM = 10.0


def _iso_bounds(
    page_w: float, page_h: float, binding_margin: float
) -> dict[str, float]:
    left = ISO_MARGIN_LEFT_MM
    right = page_w - ISO_MARGIN_OTHER_MM
    bottom = ISO_MARGIN_OTHER_MM
    top = page_h - ISO_MARGIN_OTHER_MM
    content_left = left + binding_margin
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
    orientation: str,
    page_w: float,
    page_h: float,
    bounds: dict[str, float],
    tb: dict[str, float],
    familia: str,
) -> dict:
    return {
        "familia": familia,
        "formato": fmt,
        "orientacion": orientation,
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
        "cuadricula": False,
        "marcas_centrado": False,
        "pagina_mm": (page_w, page_h),
    }


def _iso_title_block_height(fmt: str) -> float:
    return 44.0 if fmt == "A4" else 50.0


def _iso_place_items(
    items: list[dict],
    x: float,
    w: float,
    top: float,
    bottom: float,
    gap: float,
    content: dict,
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
            ident, x, w, y0, y0 + h, content, typ,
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
            ident, x, w, y0, y1, content, typ,
            fuentes_lineas=fuentes_lineas,
        )
        if row is not None:
            rows.append(row)
        y = y0 - gap_final
    return rows


def _iso_needed_height(items: list[dict], which: str, gap: float) -> float:
    if not items:
        return 0.0
    return sum(float(it[which]) for it in items) + gap * (len(items) - 1)


def _iso_content_columns(
    c: dict,
    content: dict,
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
            _data_height(int(content.get("n_datos", 3)), typ),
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


def _iso_legend_natural_height(
    content: dict, width: float, typ: float, cap: float
) -> float:
    rows = content.get("filas_leyenda") or []
    n = int(content.get("n_leyenda") or len(rows))
    if n <= 0:
        return 0.0
    plan = plan_legend(
        n,
        panel_width=max(4.0, width),
        panel_height=max(8.0, cap),
        typ=typ,
        label_width=_legend_label_width(rows, typ),
        range_width=_legend_range_width(rows, typ),
        tolerant=True,
    )
    return float(plan.used_height)


def _build_iso_normalized_horizontal(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    b = _iso_bounds(page_w, page_h, binding_margin)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(2.8)
    collar = g(4.0)
    tb_h_min = _iso_title_block_height(fmt)
    tb_w = min(180.0, max(90.0, width * 0.50))
    tb_x = right - tb_w
    panel_w = max(30.0, tb_x - gap - left)

    datos_items, contenido_items, apoyo_items = _iso_content_columns(
        c, content, typ, g,
        include_logo=True,
        include_situacion=True,
        include_norte=True,
    )

    # Columns: data/logo | legend/notes | north-scale/situation.
    col_specs: list[tuple[str, list[dict], float, float]] = []
    if datos_items:
        col_specs.append(("datos", datos_items, 0.34, g(38.0)))
    if contenido_items:
        wcol_guess = panel_w * 0.37
        for it in contenido_items:
            if it["id"] == "leyenda":
                lnat = max(
                    g(12.0),
                    _iso_legend_natural_height(content, wcol_guess, typ, g(62.0)),
                )
                it["nat"] = lnat
                it["max"] = min(g(70.0), lnat * 1.3 + g(4.0))
        col_specs.append(("contenido", contenido_items, 0.37, g(36.0)))
    if apoyo_items:
        col_specs.append(("apoyo", apoyo_items, 0.29, g(28.0)))

    weights = {"datos": 0.34, "contenido": 0.37, "apoyo": 0.29}
    mins = {"datos": g(38.0), "contenido": g(36.0), "apoyo": g(28.0)}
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
                    _iso_legend_natural_height(
                        content, widths[name], typ, g(62.0)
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
            content.get("fuentes") or "", panel_w, typ, max_lines=2
        )
        fuentes_h = max(g(6.0), fuentes_h)
    fuentes_block = (fuentes_h + gap) if fuentes_h > 0 else 0.0

    band_nat = max(
        (_iso_needed_height(items, "nat", gap) for _, items, _, _ in col_specs),
        default=0.0,
    ) + fuentes_block
    band_min = max(
        (_iso_needed_height(items, "min", gap) for _, items, _, _ in col_specs),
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
            content, typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    cols_bottom = bottom + fuentes_block
    cols_top = bottom + band_h
    for name, items, _, _ in col_specs:
        rows.extend(
            _iso_place_items(
                items, col_x[name], widths[name], cols_top, cols_bottom,
                gap, content, typ, fuentes_lineas=fuentes_lines,
            )
        )

    map_bottom = bottom + band_h + collar
    if top - map_bottom < 20.0:
        map_bottom = max(bottom, top - 20.0)
    zones: dict = {
        "mapa_principal": {
            "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
        },
    }
    if rows:
        zones["cajetin"] = {
            "x": left, "w": panel_w, "top": cols_top,
            "bottom": bottom, "gap": gap, "filas": rows,
            "sombra": False, "responsiva": False, "tolerante": True,
            "plantilla": template, "estilo_panel": "iso",
        }
    tb = {"x": tb_x, "y": bottom, "w": tb_w, "h": band_h}
    return {
        "formato": fmt,
        "plantilla": template,
        "orientacion": orientation,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zones,
        "iso": _iso_meta(
            fmt, orientation, page_w, page_h, b, tb, "normalized"
        ),
    }


def _build_iso_normalized_vertical(
    template: str,
    fmt: str,
    orientation: str,
    page_w: float,
    page_h: float,
    s: float,
    typ: float,
    content: dict,
    blocks: Blocks,
    binding_margin: float,
) -> dict:
    g = lambda v: v * s  # noqa: E731
    c = _filter_content(content, blocks)
    b = _iso_bounds(page_w, page_h, binding_margin)
    left, right, bottom, top = b["left"], b["right"], b["bottom"], b["top"]
    width, height = b["width"], b["height"]
    gap = g(3.0)
    collar = g(4.0)
    tb_h = _iso_title_block_height(fmt)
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
        gap, content, typ,
    )

    # Upper band: left column (data/legend/notes), right column (locator).
    upper_bottom = bottom + tb_h + gap
    avail_w = max(20.0, width - gap)
    left_items: list[dict] = []
    if c["datos"]:
        nat_datos = min(
            _data_height(int(content.get("n_datos", 3)), typ), g(46.0)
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
                _iso_legend_natural_height(content, left_w, typ, g(64.0)),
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
            content.get("fuentes") or "", width, typ, max_lines=2
        )
        fuentes_h = min(max(g(6.0), fuentes_h), g(9.0))
    fuentes_block = (fuentes_h + gap) if fuentes_h > 0 else 0.0

    upper_nat = max(
        _iso_needed_height(left_items, "nat", gap),
        _iso_needed_height(right_items, "nat", gap),
    )
    upper_min = max(
        _iso_needed_height(left_items, "min", gap),
        _iso_needed_height(right_items, "min", gap),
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
                upper_bottom, gap, content, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    if right_items:
        rows.extend(
            _iso_place_items(
                right_items, right_x, right_w, upper_bottom + upper_h,
                upper_bottom, gap, content, typ,
                fuentes_lineas=fuentes_lines,
            )
        )
    fuentes_y = upper_bottom + upper_h
    if fuentes_h > 0:
        row = _panel_row(
            "fuentes", left, width, fuentes_y, fuentes_y + fuentes_h,
            content, typ, fuentes_lineas=fuentes_lines,
        )
        if row is not None:
            rows.append(row)
    map_bottom = fuentes_y + fuentes_block + collar
    if top - map_bottom < 20.0:
        map_bottom = max(bottom, top - 20.0)
    zones: dict = {
        "mapa_principal": {
            "x": left, "y": map_bottom, "w": width, "h": top - map_bottom,
        },
    }
    if rows:
        zones["cajetin"] = {
            "x": left, "w": width, "top": fuentes_y + fuentes_h,
            "bottom": bottom, "gap": gap, "filas": rows,
            "sombra": False, "responsiva": False, "tolerante": True,
            "plantilla": template, "estilo_panel": "iso",
        }
    tb = {"x": tb_x, "y": bottom, "w": tb_w, "h": tb_h}
    return {
        "formato": fmt,
        "plantilla": template,
        "orientacion": orientation,
        "pagina_mm": (page_w, page_h),
        "margen": ISO_MARGIN_OTHER_MM,
        "zonas": zones,
        "iso": _iso_meta(
            fmt, orientation, page_w, page_h, b, tb, "normalized"
        ),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_layout(
    template: str,
    format: str | None = None,
    orientation: str | None = None,
    blocks: object = None,
    content: dict | None = None,
    panel_position: str | None = "right",
    binding_margin: float = 0.0,
    iso_norm: bool = False,
) -> dict:
    """Build the deterministic layout dictionary for a family template."""
    template = normalize_template(template)
    if iso_norm:
        equivalente = {
            "normalized": "iso_normalized",
            "iso_normalized": "iso_normalized",
            "vertical_normalized": "vertical_iso_normalized",
            "vertical_iso_normalized": "vertical_iso_normalized",
        }.get(template)
        if equivalente is None:
            raise LayoutError(
                "iso_norm solo se aplica a normalized o iso-norm."
            )
        template = equivalente
    fmt = (format or DEFAULT_FORMAT).upper()
    orient_pedida = normalize_orientation(orientation)
    if template in VERTICAL_TEMPLATES:
        if orient_pedida == "apaisado":
            raise LayoutError(
                f"La plantilla '{template}' es vertical (cajetin inferior); "
                "no admite orientacion horizontal. Usa 'normalized', "
                "'poster' o 'iso-norm' para hojas apaisadas."
            )
        orientation = "vertical"
    else:
        if orient_pedida == "vertical":
            template = {
                "normalized": "vertical_normalized",
                "poster": "vertical_poster",
                "default": "vertical_poster",
                "iso_normalized": "vertical_iso_normalized",
            }[template]
            orientation = "vertical"
        else:
            orientation = "apaisado"
    try:
        page_w, page_h = page_size(fmt, orientation)
        scale = format_factor(fmt, orientation)
    except ValueError as exc:
        raise LayoutError(str(exc)) from exc
    typ = _typ_factor(page_w, page_h)
    try:
        blocks_obj = Blocks.from_value(blocks)
    except (TypeError, ValueError) as exc:
        raise LayoutError(str(exc)) from exc
    metadata = _merge_content(content)
    try:
        binding_margin = float(binding_margin or 0.0)
    except (TypeError, ValueError) as exc:
        raise LayoutError("margen_encuadernacion debe ser numerico") from exc
    if binding_margin < 0:
        raise LayoutError("margen_encuadernacion no puede ser negativo")
    if template not in ISO_TEMPLATES:
        margen_base = scale * (
            9.0 if template in ("poster", "vertical_poster")
            else 8.5 if template == "vertical_commercial"
            else 7.0
        )
        if page_w - 2 * margen_base - binding_margin < 40.0:
            raise LayoutError(
                "margen_encuadernacion demasiado grande para el ancho de "
                "pagina"
            )
    if template == "normalized":
        return _build_normalized(
            fmt, orientation, page_w, page_h, scale, typ, metadata, blocks_obj,
            binding_margin,
        )
    if template in ("poster", "default"):
        return _build_sidebar_template(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, panel_position or "right", binding_margin,
        )
    if template == "vertical_normalized":
        return _build_vertical_normalized(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, binding_margin,
        )
    if template == "vertical_poster":
        return _build_vertical_poster(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, binding_margin,
        )
    if template == "vertical_commercial":
        return _build_vertical_commercial(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, binding_margin,
        )
    if template == "iso_normalized":
        return _build_iso_normalized_horizontal(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, binding_margin,
        )
    if template == "vertical_iso_normalized":
        return _build_iso_normalized_vertical(
            template, fmt, orientation, page_w, page_h, scale, typ, metadata,
            blocks_obj, binding_margin,
        )
    raise LayoutError(f"Plantilla desconocida: {template!r}")
