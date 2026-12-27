"""Renderizado de teselas vectoriales MVT (Mapbox GL v8) y expresiones.

Se extrajo de ``layers.py`` para acotar ese modulo.  Incluye la maquinaria de
expresiones Mapbox GL (``interpolate``, ``match``, ``get``, ``coalesce``,
``concat``, ``format``, ``to-string``, ``literal``), parseo de colores
``hsl``/``hsla`` y un bucle de colisiones global para las etiquetas.
"""

from __future__ import annotations

import colorsys
import io
import logging
import math
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import mercantile
import numpy as np
import requests
from mapbox_vector_tile import decode
from PIL import Image, ImageColor, ImageDraw, ImageFont
from shapely.geometry import shape

from .exceptions import LayerError
from .layers import BaseLayer, _cache_get, _cache_key, _cache_put, _session

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

_TILE_SIZE = 256
_RENDER_SCALE = 2
_MAX_TILES = 64
_CACHE_VERSION = "mvt3"  # invalida PNGs antiguos (con etiquetas incrustadas)

# Caches en memoria acotadas y protegidas por un cerrojo (sin fugas de memoria).
_MAX_STYLE_CACHE = 32
_MAX_FONT_CACHE = 64
_CACHE_LOCK = threading.Lock()
_STYLE_CACHE: dict[str, dict] = {}
_FONT_CACHE: dict[tuple[str, int], Any] = {}


def _style_cache_get(url: str) -> dict | None:
    with _CACHE_LOCK:
        return _STYLE_CACHE.get(url)


def _style_cache_set(url: str, style: dict) -> None:
    with _CACHE_LOCK:
        if len(_STYLE_CACHE) >= _MAX_STYLE_CACHE:
            _STYLE_CACHE.clear()
        _STYLE_CACHE[url] = style


def _font_cache_get(key: tuple[str, int]) -> Any | None:
    with _CACHE_LOCK:
        return _FONT_CACHE.get(key)


def _font_cache_set(key: tuple[str, int], source: Any) -> None:
    with _CACHE_LOCK:
        if len(_FONT_CACHE) >= _MAX_FONT_CACHE:
            _FONT_CACHE.clear()
        _FONT_CACHE[key] = source


# ---------------------------------------------------------------------------
# Expresiones Mapbox GL
# ---------------------------------------------------------------------------


def _evaluate_expression(expr: Any, zoom: float, props: dict) -> Any:
    """Resuelve una expresion Mapbox GL a un valor simple (sin colores/estilo)."""
    if expr is None or isinstance(expr, (int, float, str, bool)):
        return expr
    if isinstance(expr, dict):
        # Forma antigua {"stops": [...]}.
        return _evaluate_zoom(expr, zoom, props)
    if not isinstance(expr, list):
        return expr
    op = expr[0]
    if op == "get":
        return props.get(expr[1])
    if op == "literal":
        return expr[1] if len(expr) > 1 else None
    if op == "to-string":
        v = _evaluate_expression(expr[1], zoom, props)
        return "" if v is None else str(v)
    if op == "coalesce":
        for x in expr[1:]:
            v = _evaluate_expression(x, zoom, props)
            if v not in (None, ""):
                return v
        return ""
    if op == "concat":
        return "".join(
            str(_evaluate_expression(x, zoom, props) or "") for x in expr[1:]
        )
    if op == "format":
        return "".join(
            str(_evaluate_expression(item, zoom, props) or "")
            for item in expr[1:]
            if isinstance(item, list)
        )
    if op in ("lng", "lat"):
        return None
    if op == "match":
        entry = _evaluate_expression(expr[1], zoom, props)
        i = 2
        while i + 1 < len(expr):
            options = expr[i]
            if not isinstance(options, list):
                options = [options]
            opc_set = {str(o) for o in options}
            if entry is not None and (
                entry in options or str(entry) in opc_set
            ):
                return _evaluate_expression(expr[i + 1], zoom, props)
            i += 2
        # El ultimo elemento es el valor por defecto si sobra un argumento
        # (numero impar de items tras la entrada).
        if (len(expr) - 2) % 2 == 1:
            return _evaluate_expression(expr[-1], zoom, props)
        return None
    if op == "interpolate":
        entry = _evaluate_expression(expr[2], zoom, props)
        if not isinstance(entry, (int, float)):
            entry = zoom
        args = expr[3:]
        pares: list[tuple[float, Any]] = []
        j = 0
        while j + 1 < len(args):
            pares.append((args[j], args[j + 1]))
            j += 2
        return _interpolate_exp(pares, entry)
    if op == "step":
        entry = _evaluate_expression(expr[1], zoom, props)
        if not isinstance(entry, (int, float)):
            entry = zoom
        result = _evaluate_expression(expr[2], zoom, props)
        i = 3
        while i + 1 < len(expr):
            if entry >= expr[i]:
                result = _evaluate_expression(expr[i + 1], zoom, props)
            i += 2
        return result
    return expr


def _evaluate_zoom(value: Any, zoom: float, props: dict | None = None) -> Any:
    """Resuelve un valor de paint/layout (forma clasica ``{"stops": ...}`` o expresion)."""
    if isinstance(value, dict) and "stops" in value:
        return _evaluate_stops(value, zoom)
    return _evaluate_expression(value, zoom, props or {})


def _evaluate_stops(value: dict, zoom: float) -> Any:
    stops = value["stops"]
    if not stops:
        return None
    if zoom <= stops[0][0]:
        return stops[0][1]
    if zoom >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        za, va = stops[i]
        zb, vb = stops[i + 1]
        if za <= zoom <= zb:
            t = (zoom - za) / (zb - za) if zb != za else 0.0
            base = value.get("base", 1.0)
            if base != 1.0:
                t = (base ** (zoom - za) - 1) / (base ** (zb - za) - 1)
            return _interpolate(va, vb, t)
    return stops[-1][1]


def _interpolate(va: Any, vb: Any, t: float) -> Any:
    """Interpola entre numeros o colores (hex / (r,g,b))."""
    if (
        isinstance(va, str)
        and isinstance(vb, str)
        and va.startswith("#")
        and vb.startswith("#")
    ):
        a = ImageColor.getrgb(va)
        b = ImageColor.getrgb(vb)
        return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
    try:
        return va + (vb - va) * t
    except TypeError:
        return vb if t >= 0.5 else va


def _interpolate_exp(pares: list[tuple[float, Any]], x: float) -> Any:
    if not pares:
        return None
    if x <= pares[0][0]:
        return pares[0][1]
    if x >= pares[-1][0]:
        return pares[-1][1]
    for i in range(len(pares) - 1):
        xa, va = pares[i]
        xb, vb = pares[i + 1]
        if xa <= x <= xb:
            t = (x - xa) / (xb - xa) if xb != xa else 0.0
            return _interpolate(va, vb, t)
    return pares[-1][1]


def _hsl_to_rgb(s: str) -> tuple[int, int, int]:
    nums = re.findall(r"[\d.]+", s)
    h = float(nums[0]) / 360.0
    sat = float(nums[1]) / 100.0 if len(nums) > 1 else 0.0
    lum = float(nums[2]) / 100.0 if len(nums) > 2 else 0.0
    r, g, b = colorsys.hls_to_rgb(h, lum, sat)
    return (round(r * 255), round(g * 255), round(b * 255))


def _resolve_color_rgb(c: Any) -> tuple[int, ...]:
    if c is None:
        return (0, 0, 0)
    if isinstance(c, (tuple, list)):
        return tuple(int(v) for v in c[:3])
    s = str(c).strip()
    if s.startswith(("rgba", "rgb")):
        nums = re.findall(r"[\d.]+", s)
        return tuple(int(float(nums[i])) for i in range(3))
    if s.startswith("hsl"):
        return _hsl_to_rgb(s)
    return tuple(int(v) for v in ImageColor.getrgb(s)[:3])


def _resolve_color_alpha(c: Any) -> int:
    if isinstance(c, (tuple, list)) and len(c) > 3:
        return round(255 * float(c[3]))
    s = str(c).strip() if c is not None else ""
    if s.startswith(("rgba", "hsla")):
        nums = re.findall(r"[\d.]+", s)
        if len(nums) >= 4:
            return round(255 * float(nums[3]))
    return 255


def _color_rgb(color: Any, zoom: float) -> tuple[int, ...]:
    return _resolve_color_rgb(_evaluate_zoom(color, zoom))


def _color_alpha(color: Any, zoom: float) -> int:
    return _resolve_color_alpha(_evaluate_zoom(color, zoom))


# ---------------------------------------------------------------------------
# Fuentes
# ---------------------------------------------------------------------------


def _font_path(name: str) -> str:
    negrita = any(k in name for k in ("Bold", "Demi", "Black"))
    italica = "Italic" in name
    if os.name == "nt":
        path = {
            (False, False): "arial.ttf",
            (True, False): "arialbd.ttf",
            (False, True): "ariali.ttf",
            (True, True): "arialbi.ttf",
        }[(negrita, italica)]
        ruta = os.path.join("C:/Windows/Fonts", path)
        if os.path.exists(ruta):
            return ruta
    from matplotlib import font_manager as fm

    return fm.findfont(
        fm.FontProperties(
            family="DejaVu Sans",
            weight="bold" if negrita else "normal",
            style="italic" if italica else "normal",
        )
    )


def _font(name: str, tam: int) -> Any:
    key = (name, tam)
    fu = _font_cache_get(key)
    if fu is None:
        fu = ImageFont.truetype(_font_path(name), tam)
        _font_cache_set(key, fu)
    return fu


# ---------------------------------------------------------------------------
# Etiquetas
# ---------------------------------------------------------------------------


def _label_text(espec: Any, props: dict) -> str:
    """Resuelve ``layout.text-field`` (cadena o expresion) a texto plano."""
    if isinstance(espec, str):
        return re.sub(r"\{([^{}]+)\}", lambda m: str(props.get(m.group(1), "")),
                      espec)
    if isinstance(espec, list) and espec:
        return str(_evaluate_expression(espec, 0.0, props) or "")
    return str(espec or "")


def _label_point(geom, extent: float, tam: int) -> tuple[int, int] | None:
    factor = tam / extent

    def px(p):
        return (round(p[0] * factor), round(tam - p[1] * factor))

    t = geom.geom_type
    if t == "Point":
        return px(geom.coords[0])
    if t == "MultiPoint":
        return px(next(iter(geom.geoms)).coords[0])
    if t == "LineString":
        cs = list(geom.coords)
        if len(cs) < 2:
            return None
        return px(cs[len(cs) // 2])
    if t == "MultiLineString":
        cs = list(next(iter(geom.geoms)).coords)
        if len(cs) < 2:
            return None
        return px(cs[len(cs) // 2])
    if t in ("Polygon", "MultiPolygon"):
        g = next(iter(geom.geoms)) if t == "MultiPolygon" else geom
        rp = getattr(g, "representative_point", lambda: g.centroid)()
        return px(rp.coords[0])
    return None


def _collides(a: tuple, b: tuple) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _normalize(v: Any) -> Any:
    if isinstance(v, (bool, int, float)):
        return v
    return str(v)


def _evaluate_filter(filtro: Any, props: dict) -> bool:
    if filtro is None:
        return True
    if not isinstance(filtro, list):
        return bool(filtro)
    op = filtro[0]
    if op == "all":
        return all(_evaluate_filter(f, props) for f in filtro[1:])
    if op == "any":
        return any(_evaluate_filter(f, props) for f in filtro[1:])
    if op == "none":
        return not any(_evaluate_filter(f, props) for f in filtro[1:])
    if op == "!":
        return not _evaluate_filter(filtro[1], props)
    if op == "has":
        return filtro[1] in props
    if op == "!has":
        return filtro[1] not in props
    if len(filtro) < 3:
        return False
    if op in ("in", "!in"):
        v = _normalize(props.get(filtro[1]))
        dentro = v in {_normalize(x) for x in filtro[2:]}
        return dentro if op == "in" else not dentro
    v = _normalize(props.get(filtro[1]))
    objetivo = _normalize(filtro[2])
    if op == "==":
        return v == objetivo
    if op == "!=":
        return v != objetivo
    try:
        a, b = float(v), float(objetivo)
    except (TypeError, ValueError):
        return False
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    return False


# ---------------------------------------------------------------------------
# Geometria -> pixeles
# ---------------------------------------------------------------------------


def _to_pixels(geom, extent: float, tam: int) -> list[tuple[int, int]]:
    factor = tam / extent
    return [(round(x * factor), round(tam - y * factor)) for x, y in geom.coords]


def _geometries(geom):
    if geom.geom_type in ("Polygon", "LineString"):
        yield geom
    elif geom.geom_type.startswith("Multi") or geom.geom_type == "GeometryCollection":
        for g in geom.geoms:
            yield from _geometries(g)


def _compose(fondo: Image.Image, encima: Image.Image) -> Image.Image:
    """Compone ``encima`` sobre ``fondo`` con alpha blending (source-over)."""
    a = np.asarray(fondo).astype("float32")
    b = np.asarray(encima).astype("float32")
    a_a = a[..., 3:4] / 255.0
    b_a = b[..., 3:4] / 255.0
    out_a = b_a + a_a * (1 - b_a)
    denom = np.maximum(out_a, 1e-6)
    out = np.empty_like(a)
    out[..., :3] = (b[..., :3] * b_a + a[..., :3] * a_a * (1 - b_a)) / denom
    out[..., 3] = out_a[..., 0] * 255
    return Image.fromarray(out.astype("uint8"))


def _color_layer(color, mask: Image.Image) -> Image.Image:
    layer = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    layer.paste(color, (0, 0), mask)
    return layer


def _draw_line(img: Image.Image, geom, color, width: float,
                   extent: float, tam: int) -> None:
    dr = ImageDraw.Draw(img, "RGBA")
    ancho = max(1, round(width))
    for line in (g for g in _geometries(geom) if g.geom_type == "LineString"):
        pts = _to_pixels(line, extent, tam)
        if len(pts) < 2:
            continue
        dr.line(pts, fill=color, width=ancho, joint="curve")


def _render_tile(pbf: bytes, style: dict, zoom: int) -> np.ndarray:
    """Rasteriza una tesela MVT a RGBA (256 px) con el estilo dado."""
    try:
        decod = decode(pbf)
    except Exception as exc:
        raise LayerError(f"No se pudo decodificar la tesela MVT: {exc}") from exc
    tam = _TILE_SIZE * _RENDER_SCALE
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    for sl in style.get("layers", []):
        type = sl.get("type")
        if type not in ("fill", "line", "symbol"):
            continue
        if zoom < sl.get("minzoom", 0) or zoom >= sl.get("maxzoom", 24):
            continue
        if sl.get("layout", {}).get("visibility") == "none":
            continue
        capa_tile = decod.get(sl.get("source-layer"))
        if not capa_tile or not capa_tile.get("features"):
            continue
        extent = capa_tile.get("extent", 4096)
        filtro = sl.get("filter")
        paint = sl.get("paint", {})
        if type == "fill":
            color_spec = paint.get("fill-color")
            if not color_spec:
                continue
            color = _color_rgb(color_spec, zoom)
            opacity = _evaluate_zoom(paint.get("fill-opacity", 1.0), zoom)
            alpha = round(255 * float(opacity))
            color_a = (color[0], color[1], color[2], alpha)
            mask = Image.new("L", (tam, tam), 0)
            dr = ImageDraw.Draw(mask)
            for feat in capa_tile["features"]:
                props = feat.get("properties", {})
                if filtro and not _evaluate_filter(filtro, props):
                    continue
                geom = shape(feat["geometry"])
                for poly in (g for g in _geometries(geom)
                             if g.geom_type == "Polygon"):
                    exterior = _to_pixels(poly.exterior, extent, tam)
                    if len(exterior) < 3:
                        continue
                    dr.polygon(exterior, fill=255)
                    for anillo in poly.interiors:
                        hueco = _to_pixels(anillo, extent, tam)
                        if len(hueco) >= 3:
                            dr.polygon(hueco, fill=0)
            if mask.getbbox():
                img = _compose(img, _color_layer(color_a, mask))
            outline = paint.get("fill-outline-color")
            if outline:
                stroke = _color_rgb(outline, zoom)
                capa_lineas = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
                for feat in capa_tile["features"]:
                    props = feat.get("properties", {})
                    if filtro and not _evaluate_filter(filtro, props):
                        continue
                    _draw_line(
                        capa_lineas, shape(feat["geometry"]),
                        (stroke[0], stroke[1], stroke[2], alpha),
                        1.0, extent, tam,
                    )
                if capa_lineas.getbbox():
                    img = _compose(img, capa_lineas)
        elif type == "line":
            color_spec = paint.get("line-color")
            if not color_spec:
                continue
            color = _color_rgb(color_spec, zoom)
            opacity = _evaluate_zoom(paint.get("line-opacity", 1.0), zoom)
            alpha = round(255 * float(opacity))
            color_a = (color[0], color[1], color[2], alpha)
            ancho = _evaluate_zoom(paint.get("line-width", 1.0), zoom)
            capa_lineas = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
            for feat in capa_tile["features"]:
                props = feat.get("properties", {})
                if filtro and not _evaluate_filter(filtro, props):
                    continue
                _draw_line(
                    capa_lineas, shape(feat["geometry"]), color_a,
                    float(ancho), extent, tam,
                )
            if capa_lineas.getbbox():
                img = _compose(img, capa_lineas)
    if _RENDER_SCALE > 1:
        img = img.resize((_TILE_SIZE, _TILE_SIZE), Image.Resampling.LANCZOS)
    return np.asarray(img)


def _render_labels(
    style: dict,
    decods: dict[tuple[int, int, int], dict],
    zoom: int,
    tx_min: int,
    ty_min: int,
    ancho_px: int,
    alto_px: int,
) -> np.ndarray:
    """Dibuja las etiquetas de texto sobre el mosaico completo (colision global)."""
    scale = _RENDER_SCALE
    tam_px = _TILE_SIZE * scale
    ancho2 = ancho_px * scale
    alto2 = alto_px * scale
    pendientes: list[dict] = []
    vistas: set[tuple] = set()
    for i_sl, sl in enumerate(style.get("layers", [])):
        if sl.get("type") != "symbol":
            continue
        if zoom < sl.get("minzoom", 0) or zoom >= sl.get("maxzoom", 24):
            continue
        if sl.get("layout", {}).get("visibility") == "none":
            continue
        layout = sl.get("layout", {})
        espec_texto = layout.get("text-field")
        if not espec_texto:
            continue
        tamanho = float(_evaluate_zoom(layout.get("text-size", 16), zoom))
        if tamanho <= 0:
            continue
        paint = sl.get("paint", {})
        color = _color_rgb(paint.get("text-color", "#000000"), zoom)
        opacity = _evaluate_zoom(paint.get("text-opacity", 1.0), zoom)
        alpha = round(255 * float(opacity))
        color_a = (color[0], color[1], color[2], alpha)
        halo_spec = paint.get("text-halo-color")
        halo_ancho = float(_evaluate_zoom(paint.get("text-halo-width", 0), zoom))
        halo = None
        if halo_spec and halo_ancho > 0:
            hc = _color_rgb(halo_spec, zoom)
            halo = (hc[0], hc[1], hc[2], _color_alpha(halo_spec, zoom))
        sources = layout.get("text-font") or ["Arial Unicode MS Regular"]
        source = _font(sources[0], max(4, round(tamanho * scale)))
        ancla = layout.get("text-anchor", "center")
        offset = layout.get("text-offset") or [0, 0]
        transform = layout.get("text-transform")
        escala_txt = tamanho * scale
        filtro = sl.get("filter")
        origen = sl.get("source-layer")
        for tile, decod in decods.items():
            if decod is None:
                continue
            capa_tile = decod.get(origen)
            if not capa_tile or not capa_tile.get("features"):
                continue
            extent = capa_tile.get("extent", 4096)
            x0_tile = (tile[0] - tx_min) * tam_px
            y0_tile = (tile[1] - ty_min) * tam_px
            for feat in capa_tile["features"]:
                props = feat.get("properties", {})
                if filtro and not _evaluate_filter(filtro, props):
                    continue
                text = _label_text(espec_texto, props)
                if not text or not text.strip():
                    continue
                if transform == "uppercase":
                    text = text.upper()
                clave_vista = (origen, text)
                if clave_vista in vistas:
                    continue
                geom = shape(feat["geometry"])
                local = _label_point(geom, extent, tam_px)
                if local is None:
                    continue
                x = x0_tile + local[0]
                y = y0_tile + local[1]
                bbox_txt = source.getbbox(text)
                ancho = bbox_txt[2] - bbox_txt[0]
                alto = bbox_txt[3] - bbox_txt[1]
                ox, oy = offset[0] * escala_txt, offset[1] * escala_txt
                x += ox
                y += oy
                if ancla == "bottom-left":
                    x0 = x - bbox_txt[0]
                    y0 = y - bbox_txt[3]
                elif ancla == "center":
                    x0 = x - bbox_txt[0] - ancho / 2
                    y0 = y - bbox_txt[1] - alto / 2
                else:  # top-left por defecto
                    x0 = x - bbox_txt[0]
                    y0 = y - bbox_txt[1]
                box = (x0, y0, x0 + ancho, y0 + alto)
                choca_misma = any(
                    p["indice"] == i_sl and _collides(box, p["caja"])
                    for p in pendientes
                )
                if choca_misma:
                    continue
                pendientes = [
                    p for p in pendientes
                    if not (p["indice"] < i_sl and _collides(box, p["caja"]))
                ]
                pendientes.append({
                    "caja": box,
                    "indice": i_sl,
                    "texto": text,
                    "x": x0,
                    "y": y0,
                    "fuente": source,
                    "fill": color_a,
                    "halo": halo,
                    "halo_ancho": halo_ancho,
                })
                vistas.add(clave_vista)

    capa_texto = Image.new("RGBA", (ancho2, alto2), (0, 0, 0, 0))
    dr = ImageDraw.Draw(capa_texto)
    for p in pendientes:
        if p["halo"]:
            dr.text(
                (p["x"], p["y"]), p["texto"], font=p["fuente"],
                fill=p["fill"],
                stroke_width=max(1, round(p["halo_ancho"] * scale)),
                stroke_fill=p["halo"],
            )
        else:
            dr.text((p["x"], p["y"]), p["texto"], font=p["fuente"],
                    fill=p["fill"])
    if not capa_texto.getbbox():
        return np.zeros((alto2, ancho_px, 4), dtype="uint8")
    if scale > 1:
        capa_texto = capa_texto.resize((ancho_px, alto_px), Image.Resampling.LANCZOS)
    return np.asarray(capa_texto)


def _zoom_mvt(layer: BaseLayer, bbox_merc, ancho_px: int, alto_px: int) -> int:
    w, s, e, n = bbox_merc
    ancho_m, alto_m = e - w, n - s
    if ancho_m <= 0 or alto_m <= 0:
        return layer.max_zoom
    mundo = 40075016.68557849
    z_res = math.log2(mundo * min(ancho_px, alto_px) / (256 * min(ancho_m, alto_m)))
    z_x = math.log2(mundo * math.isqrt(_MAX_TILES) / ancho_m)
    z_y = math.log2(mundo * math.isqrt(_MAX_TILES) / alto_m)
    z = math.floor(min(z_res, z_x, z_y)) + layer.zoom_adjust
    return max(0, min(z, layer.max_zoom))


def _expand_subdomain(url: str, indice: int = 0) -> str:
    """Sustituye ``{s}`` por a/b/c (segun indice) para subdominios de teselas."""
    if "{s}" not in url:
        return url
    letras = "abc"
    return url.replace("{s}", letras[indice % len(letras)])


def _url_tile(layer: BaseLayer, x: int, y: int, z: int) -> str:
    url = _expand_subdomain(layer.url, (x + y + z) % 3)
    try:
        return url.format(z=z, x=x, y=y)
    except (KeyError, IndexError, ValueError):
        return url.replace("{z}", str(z)).replace("{x}", str(x)) \
                .replace("{y}", str(y))


def _load_style(layer: BaseLayer, session: requests.Session | None) -> dict:
    url = layer.style_url
    if not url:
        raise LayerError("La capa 'xyzvectortiles' necesita 'estilo_url'")
    style = _style_cache_get(url)
    if style is None:
        ses = session or _session()
        try:
            resp = ses.get(url, timeout=30)
            resp.raise_for_status()
            style = resp.json()
        except requests.RequestException as exc:
            raise LayerError(f"No se pudo descargar el estilo MVT: {exc}") from exc
        _style_cache_set(url, style)
    return style


def _tile_mvt(layer: BaseLayer, style: dict, x: int, y: int, z: int,
              cache_dir: str | None,
              session: requests.Session | None) -> tuple[np.ndarray, bytes]:
    """Descarga una tesela MVT y devuelve (fondo RGBA 256 px, pbf crudo)."""
    url = _url_tile(layer, x, y, z)
    clave_png = _cache_key(f"{_CACHE_VERSION}:png:{url}")
    clave_pbf = _cache_key(f"{_CACHE_VERSION}:pbf:{url}")
    pbf: bytes | None = None
    if cache_dir:
        metadata = _cache_get(cache_dir, clave_pbf)
        if metadata is not None:
            pbf = metadata
    if pbf is None:
        ses = session or _session()
        try:
            resp = ses.get(url, timeout=30)
            resp.raise_for_status()
            pbf = resp.content
        except requests.RequestException as exc:
            raise LayerError(f"No se pudo descargar la tesela MVT: {exc}") from exc
        if cache_dir:
            _cache_put(cache_dir, clave_pbf, pbf)

    if cache_dir:
        metadata = _cache_get(cache_dir, clave_png)
        if metadata is not None:
            try:
                with Image.open(io.BytesIO(metadata)) as img:
                    fondo = np.asarray(img.convert("RGBA"))
                    if fondo.shape == (_TILE_SIZE, _TILE_SIZE, 4):
                        return fondo, pbf
            except Exception:
                pass

    fondo = _render_tile(pbf, style, z)
    if cache_dir:
        buf = io.BytesIO()
        Image.fromarray(fondo).save(buf, "PNG")
        _cache_put(cache_dir, clave_png, buf.getvalue())
    return fondo, pbf


def fetch_xyz_vector_tiles(
    layer: BaseLayer,
    bbox_merc: tuple[float, float, float, float],
    zoom: int,
    cache_dir: str | None = None,
    session: requests.Session | None = None,
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """Descarga y compone teselas vectoriales MVT con el estilo de la capa.

    Una tesela fallida se ignora (se deja transparente) en vez de tumbar todo
    el mapa de situacion.
    """
    style = _load_style(layer, session)
    w, s, e, n = bbox_merc
    lo_west, la_south = mercantile.lnglat(w, s)
    lo_east, la_north = mercantile.lnglat(e, n)
    tiles = list(mercantile.tiles(lo_west, la_south, lo_east, la_north, zoom))
    if not tiles:
        raise LayerError("Sin teselas MVT para el bbox solicitado")
    if len(tiles) > _MAX_TILES:
        raise LayerError(
            f"Demasiadas teselas MVT ({len(tiles)} > {_MAX_TILES})"
        )

    tx_min = min(t.x for t in tiles)
    tx_max = max(t.x for t in tiles)
    ty_min = min(t.y for t in tiles)
    ty_max = max(t.y for t in tiles)
    ancho_px = (tx_max - tx_min + 1) * _TILE_SIZE
    alto_px = (ty_max - ty_min + 1) * _TILE_SIZE

    results: dict[Any, np.ndarray] = {}
    pbfs: dict[Any, bytes] = {}
    concurrentes = min(_MAX_TILES, len(tiles))
    with ThreadPoolExecutor(max_workers=concurrentes) as pool:
        futuros = {
            pool.submit(_tile_mvt, layer, style, t.x, t.y, t.z,
                        cache_dir, session): t
            for t in tiles
        }
        for fut in as_completed(futuros):
            t = futuros[fut]
            try:
                fondo, pbf = fut.result()
            except Exception as exc:
                logger.warning("Tesela MVT %s fallida: %s", t, exc)
                continue
            results[t] = fondo
            pbfs[t] = pbf

    mosaico = np.zeros((alto_px, ancho_px, 4), dtype="uint8")
    for t, rgba in results.items():
        x0 = (t.x - tx_min) * _TILE_SIZE
        y0 = (t.y - ty_min) * _TILE_SIZE
        mosaico[y0:y0 + _TILE_SIZE, x0:x0 + _TILE_SIZE] = rgba

    decods: dict[tuple[int, int, int], Any] = {}
    for t, pbf in pbfs.items():
        try:
            decods[t] = decode(pbf)
        except Exception:
            decods[t] = None
    labels = _render_labels(
        style, decods, zoom, tx_min, ty_min, ancho_px, alto_px,
    )
    if labels.any():
        mosaico = np.asarray(
            _compose(Image.fromarray(mosaico), Image.fromarray(labels))
        )

    b0 = mercantile.xy_bounds(mercantile.Tile(tx_min, ty_min, zoom))
    b1 = mercantile.xy_bounds(mercantile.Tile(tx_max, ty_max, zoom))
    extent = (b0.left, b1.bottom, b1.right, b0.top)
    return mosaico, extent
