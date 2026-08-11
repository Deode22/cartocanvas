"""Capas base (XYZ/WMS/teselas vectoriales MVT) y carga de datos.

Incluye la descarga de WMS con cache local y reintentos, la reproyeccion de
imagenes RGBA, la carga de rasters por banda al CRS objetivo y la lectura de
geometrias (GeoDataFrame / GeoJSON / shapefile / WKT / shapely).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

import mercantile
import numpy as np
import requests
from mapbox_vector_tile import decode
from PIL import Image, ImageColor, ImageDraw, ImageFont
from pyproj import CRS
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rasterio.transform import array_bounds
from shapely.geometry import shape

from .defaults import DEFAULT_CAPAS_PRINCIPALES, DEFAULT_CAPAS_SITUACION
from .exceptions import GeometryError, LayerError, RasterError, SinDatosValidosError
from .styles import Geometria, RasterPaleta, RasterRampa

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Capas base
# ---------------------------------------------------------------------------


@dataclass
class CapaBase:
    """Capa base: teselas XYZ (contextily), WMS o teselas vectoriales (MVT)."""

    tipo: str  # "xyz" | "wms" | "xyzvectortiles"
    url: str
    capa: str | None = None
    nombre: str | None = None
    zoom_ajuste: int = 0
    opacidad: float = 1.0
    atribucion: str | None = None
    max_zoom: int = 19
    estilo_url: str | None = None

    @classmethod
    def from_dict(cls, datos: dict) -> "CapaBase":
        return cls(
            tipo=datos["tipo"],
            url=datos["url"],
            capa=datos.get("capa"),
            nombre=datos.get("nombre"),
            zoom_ajuste=datos.get("zoom_ajuste", 0),
            opacidad=datos.get("opacidad", 1.0),
            atribucion=datos.get("atribucion"),
            max_zoom=datos.get("max_zoom", 19),
            estilo_url=datos.get("estilo_url"),
        )

    @property
    def texto_atribucion(self) -> str:
        return self.atribucion or self.nombre or self.url.split("/")[2]

    @classmethod
    def por_defecto_principales(cls) -> list["CapaBase"]:
        return [cls.from_dict(d) for d in DEFAULT_CAPAS_PRINCIPALES]

    @classmethod
    def por_defecto_situacion(cls) -> list["CapaBase"]:
        return [cls.from_dict(d) for d in DEFAULT_CAPAS_SITUACION]


# ---------------------------------------------------------------------------
# WMS con cache
# ---------------------------------------------------------------------------


def _session() -> requests.Session:
    s = requests.Session()
    retry = requests.adapters.Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    s.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))
    s.mount("http://", requests.adapters.HTTPAdapter(max_retries=retry))
    return s


def _cache_key(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def _cache_get(cache_dir: str, key: str) -> bytes | None:
    ruta = os.path.join(cache_dir, f"{key}.png")
    if os.path.exists(ruta):
        with open(ruta, "rb") as fh:
            return fh.read()
    return None


def _cache_put(cache_dir: str, key: str, data: bytes) -> None:
    os.makedirs(cache_dir, exist_ok=True)
    with open(os.path.join(cache_dir, f"{key}.png"), "wb") as fh:
        fh.write(data)


def fetch_wms(
    capa: CapaBase,
    bbox: tuple[float, float, float, float],
    crs,
    width: int,
    height: int,
    cache_dir: str | None = None,
    session: requests.Session | None = None,
) -> np.ndarray:
    """Descarga una imagen WMS (RGBA uint8) con cache local por URL.

    Para EPSG:4326 se invierten los ejes de la bbox (WMS 1.3.0). Los ejes
    devueltos corresponden a ``(left, bottom, right, top)`` en ``crs``.
    """
    if hasattr(crs, "to_epsg"):
        try:
            epsg = crs.to_epsg()
        except Exception:  # noqa: BLE001
            epsg = None
        crs_req = f"EPSG:{epsg}" if epsg else str(crs)
    else:
        crs_req = str(crs)
    params: dict[str, Any] = {
        "service": "WMS",
        "version": "1.3.0",
        "request": "GetMap",
        "layers": capa.capa,
        "styles": "default",
        "format": "image/png",
        "transparent": "true",
        "width": width,
        "height": height,
        "crs": crs_req,
    }
    if crs_req.upper() == "EPSG:4326":
        params["bbox"] = f"{bbox[1]},{bbox[0]},{bbox[3]},{bbox[2]}"
    else:
        params["bbox"] = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"

    url = capa.url + "?" + "&".join(f"{k}={v}" for k, v in params.items())
    datos: bytes | None = None
    if cache_dir:
        clave = _cache_key(url)
        datos = _cache_get(cache_dir, clave)
    if datos is None:
        ses = session or _session()
        resp = ses.get(capa.url, params=params, timeout=30)
        resp.raise_for_status()
        datos = resp.content
        if cache_dir:
            _cache_put(cache_dir, clave, datos)
    try:
        with Image.open(io.BytesIO(datos)) as img:
            return np.asarray(img.convert("RGBA"))
    except Exception as exc:  # noqa: BLE001
        raise LayerError(
            "El servidor WMS no devolvio una imagen valida: "
            f"{datos[:120]!r}"
        ) from exc

def reproyectar_rgba(
    rgba: np.ndarray,
    src_crs,
    src_bbox: tuple[float, float, float, float],
    dst_crs,
    dst_bbox: tuple[float, float, float, float],
) -> np.ndarray:
    """Reproyecta una imagen RGBA entre CRS (bilinear, por banda)."""
    import rasterio

    src_transform = rasterio.transform.from_bounds(
        *src_bbox, rgba.shape[1], rgba.shape[0]
    )
    dst_transform = rasterio.transform.from_bounds(
        *dst_bbox, rgba.shape[1], rgba.shape[0]
    )
    salida = np.empty_like(rgba)
    for banda in range(4):
        reproject(
            source=rgba[:, :, banda],
            destination=salida[:, :, banda],
            src_transform=src_transform,
            src_crs=src_crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            resampling=Resampling.bilinear,
        )
    return salida


# ---------------------------------------------------------------------------
# Teselas vectoriales (MVT) con estilo Mapbox GL v8
# ---------------------------------------------------------------------------

_TAM_TILE = 256
_ESCALA_RENDER = 2
_MAX_TILES = 64
_ESTILO_CACHE: dict[str, dict] = {}
_CACHE_VERSION = "mvt2"  # invalida PNGs antiguos (con etiquetas incrustadas)


def _cargar_estilo(capa: CapaBase,
                   session: requests.Session | None) -> dict:
    """Descarga (con cache en memoria) el estilo Mapbox GL de la capa."""
    url = capa.estilo_url
    if not url:
        raise LayerError("La capa 'xyzvectortiles' necesita 'estilo_url'")
    estilo = _ESTILO_CACHE.get(url)
    if estilo is None:
        ses = session or _session()
        resp = ses.get(url, timeout=30)
        resp.raise_for_status()
        estilo = json.loads(resp.content)
        _ESTILO_CACHE[url] = estilo
    return estilo


def _evaluar_zoom(valor, zoom: float):
    """Resuelve un valor de paint/layout en un zoom dado.

    Acepta valores simples, ``{"stops": [[z, v], ...]}`` (interpolacion lineal
    o exponencial con ``base``) y colores en hexadecimal.
    """
    if not isinstance(valor, dict) or "stops" not in valor:
        return valor
    stops = valor["stops"]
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
            base = valor.get("base", 1.0)
            if base != 1.0:
                t = (base ** (zoom - za) - 1) / (base ** (zb - za) - 1)
            return _interpolar(va, vb, t)
    return stops[-1][1]


def _interpolar(va, vb, t: float):
    """Interpola entre numeros o colores hex (en el espacio RGB)."""
    if (isinstance(va, str) and isinstance(vb, str)
            and va.startswith("#") and vb.startswith("#")):
        a = ImageColor.getrgb(va)
        b = ImageColor.getrgb(vb)
        return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
    try:
        return va + (vb - va) * t
    except TypeError:
        return vb if t >= 0.5 else va


def _color_rgb(color, zoom: float) -> tuple[int, int, int]:
    c = _evaluar_zoom(color, zoom)
    if c is None:
        return (0, 0, 0)
    if isinstance(c, (tuple, list)):
        return tuple(int(v) for v in c[:3])
    s = str(c).strip()
    if s.startswith("rgba") or s.startswith("rgb"):
        nums = re.findall(r"[\d.]+", s)
        return tuple(int(float(nums[i])) for i in range(3))
    return tuple(int(v) for v in ImageColor.getrgb(s)[:3])


def _color_alpha(color, zoom: float) -> int:
    """Alfa 0..255 de un color Mapbox (admite 'rgba(r,g,b,a)')."""
    c = _evaluar_zoom(color, zoom)
    if isinstance(c, (tuple, list)):
        return round(255 * float(c[3])) if len(c) > 3 else 255
    s = str(c).strip()
    if s.startswith("rgba"):
        nums = re.findall(r"[\d.]+", s)
        if len(nums) >= 4:
            return round(255 * float(nums[3]))
    return 255


_FUENTE_CACHE: dict[tuple[str, int], Any] = {}


def _ruta_fuente(nombre: str) -> str:
    """Ruta de un TTF local equivalente al nombre de fuente Mapbox GL."""
    negrita = any(k in nombre for k in ("Bold", "Demi", "Black"))
    italica = "Italic" in nombre
    if os.name == "nt":
        archivo = {
            (False, False): "arial.ttf",
            (True, False): "arialbd.ttf",
            (False, True): "ariali.ttf",
            (True, True): "arialbi.ttf",
        }[(negrita, italica)]
        ruta = os.path.join("C:/Windows/Fonts", archivo)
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


def _fuente(nombre: str, tam: int) -> Any:
    clave = (nombre, tam)
    fu = _FUENTE_CACHE.get(clave)
    if fu is None:
        fu = ImageFont.truetype(_ruta_fuente(nombre), tam)
        _FUENTE_CACHE[clave] = fu
    return fu


def _texto_etiqueta(espec, props) -> str:
    """Resuelve ``layout.text-field`` (cadena o expresion) a texto plano."""
    if isinstance(espec, str):
        return re.sub(r"\{([^{}]+)\}", lambda m: str(props.get(m.group(1), "")),
                      espec)
    if isinstance(espec, list) and espec:
        op = espec[0]
        if op == "get":
            return str(props.get(espec[1], ""))
        if op == "to-string":
            return str(_texto_etiqueta(espec[1], props))
        if op == "coalesce":
            for x in espec[1:]:
                v = _texto_etiqueta(x, props)
                if v:
                    return v
            return ""
        if op == "concat":
            return "".join(str(_texto_etiqueta(x, props))
                           for x in espec[1:])
        if op == "format":
            return "".join(
                str(_texto_etiqueta(item[0], props))
                for item in espec[1:]
                if isinstance(item, list) and item
            )
    return str(espec or "")


def _punto_etiqueta(geom, extent: float, tam: int) -> tuple[int, int] | None:
    """Punto (px) donde anclar la etiqueta de una geometria."""
    factor = tam / extent

    def px(p):
        return (round(p[0] * factor), round(tam - p[1] * factor))

    t = geom.geom_type
    if t == "Point":
        return px(geom.coords[0])
    if t == "MultiPoint":
        return px(list(geom.geoms)[0].coords[0])
    if t == "LineString":
        cs = list(geom.coords)
        if len(cs) < 2:
            return None
        return px(cs[len(cs) // 2])
    if t == "MultiLineString":
        cs = list(list(geom.geoms)[0].coords)
        if len(cs) < 2:
            return None
        return px(cs[len(cs) // 2])
    if t in ("Polygon", "MultiPolygon"):
        g = list(geom.geoms)[0] if t == "MultiPolygon" else geom
        rp = getattr(g, "representative_point", lambda: g.centroid)()
        return px(rp.coords[0])
    return None


def _colisiona(a: tuple, b: tuple) -> bool:
    """True si dos bbox (x0, y0, x1, y1) se solapan."""
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _normalizar(v):
    if isinstance(v, bool) or isinstance(v, (int, float)):
        return v
    return str(v)


def _evaluar_filtro(filtro, props) -> bool:
    """Evalua una expresion de filtro Mapbox GL sobre las propiedades."""
    if filtro is None:
        return True
    if not isinstance(filtro, list):
        return bool(filtro)
    op = filtro[0]
    if op == "all":
        return all(_evaluar_filtro(f, props) for f in filtro[1:])
    if op == "any":
        return any(_evaluar_filtro(f, props) for f in filtro[1:])
    if op == "none":
        return not any(_evaluar_filtro(f, props) for f in filtro[1:])
    if op == "!":
        return not _evaluar_filtro(filtro[1], props)
    if op == "has":
        return filtro[1] in props
    if op == "!has":
        return filtro[1] not in props
    if len(filtro) < 3:
        return False
    if op in ("in", "!in"):
        v = _normalizar(props.get(filtro[1]))
        dentro = v in {_normalizar(x) for x in filtro[2:]}
        return dentro if op == "in" else not dentro
    v = _normalizar(props.get(filtro[1]))
    objetivo = _normalizar(filtro[2])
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


def _a_pixeles(geom, extent: float, tam: int) -> list[tuple[int, int]]:
    """Convierte una geometria (coordenadas de tesela, y hacia arriba) a px."""
    factor = tam / extent
    return [(round(x * factor), round(tam - y * factor)) for x, y in geom.coords]


def _geometrias(geom):
    if geom.geom_type in ("Polygon", "LineString"):
        yield geom
    elif geom.geom_type.startswith("Multi") or geom.geom_type == "GeometryCollection":
        for g in geom.geoms:
            yield from _geometrias(g)


def _componer(fondo: Image.Image, encima: Image.Image) -> Image.Image:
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


def _capa_color(color, mask: Image.Image) -> Image.Image:
    """Capa RGBA de color solido donde la mascara es 255."""
    capa = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    capa.paste(color, (0, 0), mask)
    return capa


def _dibujar_linea(img: Image.Image, geom, color, width: float,
                   extent: float, tam: int) -> None:
    dr = ImageDraw.Draw(img, "RGBA")
    ancho = max(1, round(width))
    for linea in (g for g in _geometrias(geom) if g.geom_type == "LineString"):
        pts = _a_pixeles(linea, extent, tam)
        if len(pts) < 2:
            continue
        dr.line(pts, fill=color, width=ancho, joint="curve")


def _renderizar_tile(pbf: bytes, estilo: dict, zoom: int) -> np.ndarray:
    """Rasteriza una tesela MVT a RGBA (256 px) con el estilo dado.

    Solo pinta fondos (fill/line); las etiquetas se dibujan despues sobre el
    mosaico completo con colision global (ver ``_renderizar_etiquetas``).
    """
    try:
        decod = decode(pbf)
    except Exception as exc:  # noqa: BLE001
        raise LayerError(f"No se pudo decodificar la tesela MVT: {exc}") from exc
    tam = _TAM_TILE * _ESCALA_RENDER
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    for sl in estilo.get("layers", []):
        tipo = sl.get("type")
        if tipo not in ("fill", "line", "symbol"):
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
        if tipo == "fill":
            color_spec = paint.get("fill-color")
            if not color_spec:
                continue
            color = _color_rgb(color_spec, zoom)
            opacidad = _evaluar_zoom(paint.get("fill-opacity", 1.0), zoom)
            alpha = round(255 * float(opacidad))
            color_a = (color[0], color[1], color[2], alpha)
            mask = Image.new("L", (tam, tam), 0)
            dr = ImageDraw.Draw(mask)
            for feat in capa_tile["features"]:
                props = feat.get("properties", {})
                if filtro and not _evaluar_filtro(filtro, props):
                    continue
                geom = shape(feat["geometry"])
                for poly in (g for g in _geometrias(geom)
                             if g.geom_type == "Polygon"):
                    exterior = _a_pixeles(poly.exterior, extent, tam)
                    if len(exterior) < 3:
                        continue
                    dr.polygon(exterior, fill=255)
                    for anillo in poly.interiors:
                        hueco = _a_pixeles(anillo, extent, tam)
                        if len(hueco) >= 3:
                            dr.polygon(hueco, fill=0)
            if mask.getbbox():
                img = _componer(img, _capa_color(color_a, mask))
            outline = paint.get("fill-outline-color")
            if outline:
                borde = _color_rgb(outline, zoom)
                capa_lineas = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
                for feat in capa_tile["features"]:
                    props = feat.get("properties", {})
                    if filtro and not _evaluar_filtro(filtro, props):
                        continue
                    _dibujar_linea(
                        capa_lineas, shape(feat["geometry"]),
                        (borde[0], borde[1], borde[2], alpha),
                        1.0, extent, tam,
                    )
                if capa_lineas.getbbox():
                    img = _componer(img, capa_lineas)
        elif tipo == "line":
            color_spec = paint.get("line-color")
            if not color_spec:
                continue
            color = _color_rgb(color_spec, zoom)
            opacidad = _evaluar_zoom(paint.get("line-opacity", 1.0), zoom)
            alpha = round(255 * float(opacidad))
            color_a = (color[0], color[1], color[2], alpha)
            ancho = _evaluar_zoom(paint.get("line-width", 1.0), zoom)
            capa_lineas = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
            for feat in capa_tile["features"]:
                props = feat.get("properties", {})
                if filtro and not _evaluar_filtro(filtro, props):
                    continue
                _dibujar_linea(
                    capa_lineas, shape(feat["geometry"]), color_a,
                    float(ancho), extent, tam,
                )
            if capa_lineas.getbbox():
                img = _componer(img, capa_lineas)
    if _ESCALA_RENDER > 1:
        img = img.resize((_TAM_TILE, _TAM_TILE), Image.LANCZOS)
    return np.asarray(img)


def _renderizar_etiquetas(
    estilo: dict,
    decods: dict[tuple[int, int, int], dict],
    zoom: int,
    tx_min: int,
    ty_min: int,
    ancho_px: int,
    alto_px: int,
) -> np.ndarray:
    """Dibuja las etiquetas de texto sobre el mosaico completo.

    Usa una sola tabla de colision compartida por todas las capas symbol y
    todas las teselas (como hace Mapbox GL), de modo que las etiquetas no se
    recortan en los bordes de tesela ni se solapan entre capas.

    La prioridad de colision es la de Mapbox GL: si dos etiquetas colisionan,
    gana la de la capa que aparece DESPUES en el estilo (se dibuja encima).
    Dentro de una misma capa, la primera etiqueta colocada tiene prioridad.
    """
    escala = _ESCALA_RENDER
    tam_px = _TAM_TILE * escala
    ancho2 = ancho_px * escala
    alto2 = alto_px * escala
    pendientes: list[dict] = []  # etiquetas ya colocadas: caja + indice de capa
    vistas: set[tuple] = set()  # (capa, texto) ya etiquetado en el mosaico
    for i_sl, sl in enumerate(estilo.get("layers", [])):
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
        tamanho = float(_evaluar_zoom(layout.get("text-size", 16), zoom))
        if tamanho <= 0:
            continue
        paint = sl.get("paint", {})
        color = _color_rgb(paint.get("text-color", "#000000"), zoom)
        opacidad = _evaluar_zoom(paint.get("text-opacity", 1.0), zoom)
        alpha = round(255 * float(opacidad))
        color_a = (color[0], color[1], color[2], alpha)
        halo_spec = paint.get("text-halo-color")
        halo_ancho = float(_evaluar_zoom(
            paint.get("text-halo-width", 0), zoom))
        halo = None
        if halo_spec and halo_ancho > 0:
            hc = _color_rgb(halo_spec, zoom)
            halo = (hc[0], hc[1], hc[2], _color_alpha(halo_spec, zoom))
        fuentes = layout.get("text-font") or ["Arial Unicode MS Regular"]
        fuente = _fuente(fuentes[0], max(4, round(tamanho * escala)))
        ancla = layout.get("text-anchor", "center")
        offset = layout.get("text-offset") or [0, 0]
        transform = layout.get("text-transform")
        escala_txt = tamanho * escala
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
                if filtro and not _evaluar_filtro(filtro, props):
                    continue
                texto = _texto_etiqueta(espec_texto, props)
                if not texto or not texto.strip():
                    continue
                if transform == "uppercase":
                    texto = texto.upper()
                clave_vista = (origen, texto)
                if clave_vista in vistas:
                    continue
                geom = shape(feat["geometry"])
                local = _punto_etiqueta(geom, extent, tam_px)
                if local is None:
                    continue
                x = x0_tile + local[0]
                y = y0_tile + local[1]
                bbox_txt = fuente.getbbox(texto)
                ancho = bbox_txt[2] - bbox_txt[0]
                alto = bbox_txt[3] - bbox_txt[1]
                ox, oy = offset[0] * escala_txt, offset[1] * escala_txt
                x += ox
                y += oy
                if ancla == "bottom-left":
                    x0 = x - bbox_txt[0]
                    y0 = y - bbox_txt[3]
                else:  # center
                    x0 = x - bbox_txt[0] - ancho / 2
                    y0 = y - bbox_txt[1] - alto / 2
                caja = (x0, y0, x0 + ancho, y0 + alto)
                choca_misma = any(
                    p["indice"] == i_sl and _colisiona(caja, p["caja"])
                    for p in pendientes
                )
                if choca_misma:
                    continue
                # Las capas posteriores del estilo ganan: quitan a las previas.
                pendientes = [
                    p for p in pendientes
                    if not (p["indice"] < i_sl and _colisiona(caja, p["caja"]))
                ]
                pendientes.append({
                    "caja": caja,
                    "indice": i_sl,
                    "texto": texto,
                    "x": x0,
                    "y": y0,
                    "fuente": fuente,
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
                stroke_width=max(1, round(p["halo_ancho"] * escala)),
                stroke_fill=p["halo"],
            )
        else:
            dr.text((p["x"], p["y"]), p["texto"], font=p["fuente"],
                    fill=p["fill"])
    if not capa_texto.getbbox():
        return np.zeros((alto2, ancho2, 4), dtype="uint8")
    if escala > 1:
        capa_texto = capa_texto.resize((ancho_px, alto_px), Image.LANCZOS)
    return np.asarray(capa_texto)


def _zoom_mvt(capa: CapaBase, bbox_merc, ancho_px: int, alto_px: int) -> int:
    """Zoom de teselas para cubrir un bbox en Web Mercator.

    Busca un zoom con resolucion suficiente para ``ancho_px x alto_px`` y que
    no descargue mas de ``_MAX_TILES`` teselas, limitado a ``max_zoom``.
    """
    w, s, e, n = bbox_merc
    ancho_m, alto_m = e - w, n - s
    if ancho_m <= 0 or alto_m <= 0:
        return capa.max_zoom
    mundo = 40075016.68557849
    z_res = math.log2(
        mundo * min(ancho_px, alto_px) / (256 * min(ancho_m, alto_m))
    )
    z_x = math.log2(mundo * (math.isqrt(_MAX_TILES)) / ancho_m)
    z_y = math.log2(mundo * (math.isqrt(_MAX_TILES)) / alto_m)
    z = math.floor(min(z_res, z_x, z_y)) + capa.zoom_ajuste
    return max(0, min(z, capa.max_zoom))


def _url_tile(capa: CapaBase, x: int, y: int, z: int) -> str:
    try:
        return capa.url.format(z=z, x=x, y=y)
    except (KeyError, IndexError):
        return capa.url.replace("{z}", str(z)).replace("{x}", str(x)) \
                        .replace("{y}", str(y))


def _tile_mvt(capa: CapaBase, estilo: dict, x: int, y: int, z: int,
              cache_dir: str | None,
              session: requests.Session | None) -> tuple[np.ndarray, bytes]:
    """Descarga una tesela MVT y devuelve (fondo RGBA 256 px, pbf crudo).

    El fondo renderizado (sin etiquetas) y el PBF crudo se cachean por
    separado; el PBF se conserva para el pase global de etiquetas.
    """
    url = _url_tile(capa, x, y, z)
    clave_png = _cache_key(f"{_CACHE_VERSION}:png:{url}")
    clave_pbf = _cache_key(f"{_CACHE_VERSION}:pbf:{url}")
    pbf: bytes | None = None
    if cache_dir:
        datos = _cache_get(cache_dir, clave_pbf)
        if datos is not None:
            pbf = datos
    if pbf is None:
        ses = session or _session()
        resp = ses.get(url, timeout=30)
        resp.raise_for_status()
        pbf = resp.content
        if cache_dir:
            _cache_put(cache_dir, clave_pbf, pbf)

    if cache_dir:
        datos = _cache_get(cache_dir, clave_png)
        if datos is not None:
            try:
                with Image.open(io.BytesIO(datos)) as img:
                    fondo = np.asarray(img.convert("RGBA"))
                    if fondo.shape == (_TAM_TILE, _TAM_TILE, 4):
                        return fondo, pbf
            except Exception:  # noqa: BLE001
                pass

    fondo = _renderizar_tile(pbf, estilo, z)
    if cache_dir:
        buf = io.BytesIO()
        Image.fromarray(fondo).save(buf, "PNG")
        _cache_put(cache_dir, clave_png, buf.getvalue())
    return fondo, pbf


def fetch_xyzvectortiles(
    capa: CapaBase,
    bbox_merc: tuple[float, float, float, float],
    zoom: int,
    cache_dir: str | None = None,
    session: requests.Session | None = None,
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """Descarga y compone teselas vectoriales MVT con el estilo de la capa.

    Devuelve ``(imagen RGBA, extent)`` en EPSG:3857, siendo el extent
    ``(left, bottom, right, top)`` de todo el mosaico de teselas.
    """
    estilo = _cargar_estilo(capa, session)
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
    ancho_px = (tx_max - tx_min + 1) * _TAM_TILE
    alto_px = (ty_max - ty_min + 1) * _TAM_TILE

    resultados: dict[tuple[int, int, int], np.ndarray] = {}
    pbfs: dict[tuple[int, int, int], bytes] = {}
    concurrentes = min(_MAX_TILES, len(tiles))
    with ThreadPoolExecutor(max_workers=concurrentes) as pool:
        futuros = {
            pool.submit(_tile_mvt, capa, estilo, t.x, t.y, t.z,
                        cache_dir, session): t
            for t in tiles
        }
        for fut in as_completed(futuros):
            t = futuros[fut]
            fondo, pbf = fut.result()
            resultados[t] = fondo
            pbfs[t] = pbf

    mosaico = np.zeros((alto_px, ancho_px, 4), dtype="uint8")
    for t, rgba in resultados.items():
        x0 = (t.x - tx_min) * _TAM_TILE
        y0 = (t.y - ty_min) * _TAM_TILE
        mosaico[y0:y0 + _TAM_TILE, x0:x0 + _TAM_TILE] = rgba

    decods: dict[tuple[int, int, int], Any] = {}
    for t, pbf in pbfs.items():
        try:
            decods[t] = decode(pbf)
        except Exception:  # noqa: BLE001
            decods[t] = None
    etiquetas = _renderizar_etiquetas(
        estilo, decods, zoom, tx_min, ty_min, ancho_px, alto_px,
    )
    if etiquetas.any():
        mosaico = np.asarray(
            _componer(Image.fromarray(mosaico), Image.fromarray(etiquetas))
        )

    b0 = mercantile.xy_bounds(mercantile.Tile(tx_min, ty_min, zoom))
    b1 = mercantile.xy_bounds(mercantile.Tile(tx_max, ty_max, zoom))
    extent = (b0.left, b1.bottom, b1.right, b0.top)
    return mosaico, extent


# ---------------------------------------------------------------------------
# Rasters
# ---------------------------------------------------------------------------


@dataclass
class RasterDatos:
    data: np.ndarray
    bounds: tuple[float, float, float, float]
    entrada: RasterRampa | RasterPaleta

    @property
    def area_km2(self) -> float:
        return float(np.isfinite(self.data).sum() * 100 / 1e6)


def cargar_raster(entrada: RasterRampa | RasterPaleta, crs_objetivo) -> RasterDatos:
    """Lee una banda del raster y la reproyecta al CRS objetivo."""
    import rasterio

    try:
        with rasterio.open(entrada.archivo) as src:
            if src.crs is None:
                raise RasterError(f"El raster {entrada.archivo} no tiene CRS")
            crs_src = CRS.from_user_input(src.crs)
            if crs_src != crs_objetivo:
                transform, w, h = calculate_default_transform(
                    src.crs, crs_objetivo, src.width, src.height, *src.bounds
                )
                data = np.full((h, w), np.nan, dtype="float32")
                reproject(
                    rasterio.band(src, entrada.banda),
                    data,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=crs_objetivo,
                    resampling=Resampling.nearest,
                    src_nodata=src.nodata,
                    dst_nodata=np.nan,
                )
                bounds = array_bounds(h, w, transform)
            else:
                data = src.read(entrada.banda).astype("float32")
                if src.nodata is not None:
                    data = np.where(data == src.nodata, np.nan, data)
                bounds = (src.bounds.left, src.bounds.bottom,
                          src.bounds.right, src.bounds.top)
    except FileNotFoundError as exc:  # noqa: F841
        raise RasterError(f"Raster no encontrado: {entrada.archivo}") from exc

    if not np.isfinite(data).any():
        raise SinDatosValidosError(
            f"El raster {entrada.archivo} (banda {entrada.banda}) no tiene "
            "datos validos tras reproyectar"
        )
    return RasterDatos(data=data, bounds=tuple(float(v) for v in bounds),
                       entrada=entrada)


# ---------------------------------------------------------------------------
# Geometrias
# ---------------------------------------------------------------------------


@dataclass
class GeometriaDatos:
    gdf: Any  # GeoDataFrame en el CRS objetivo
    bounds: tuple[float, float, float, float]
    entrada: Geometria


def _nueva_gdf(geom):
    try:
        import geopandas as gpd
    except ImportError as exc:  # pragma: no cover
        raise GeometryError(
            "Se necesita geopandas para trabajar con geometrias"
        ) from exc
    return gpd.GeoDataFrame(geometry=[geom], crs=None)


def _a_gdf(fuente: object):
    """Convierte la fuente a GeoDataFrame sin exigir geopandas si no se usa.

    Acepta GeoDataFrame, ruta (GeoJSON/shapefile/etc), WKT o shapely.
    Las importaciones son perezosas para no colisionar con los engines
    (fiona/pyogrio) que cada usuario tenga instalados.
    """
    try:
        from shapely import wkt
        from shapely.geometry import shape
        from shapely.geometry.base import BaseGeometry
    except ImportError:  # pragma: no cover
        wkt = shape = None
        BaseGeometry = None

    if hasattr(fuente, "geometry") and hasattr(fuente, "crs"):
        return fuente.copy()
    if isinstance(fuente, str):
        if os.path.exists(fuente):
            try:
                import geopandas as gpd
            except ImportError as exc:  # pragma: no cover
                raise GeometryError(
                    f"Se necesita geopandas para leer {fuente}"
                ) from exc
            return gpd.read_file(fuente)
        if wkt is not None and (
            "\n" in fuente
            or fuente.lstrip().startswith(
                ("POINT", "LINESTRING", "POLYGON", "MULTI",
                 "GEOMETRYCOLLECTION")
            )
        ):
            return _nueva_gdf(wkt.loads(fuente))
        raise GeometryError(f"No existe el archivo de geometria: {fuente}")
    if BaseGeometry is not None and isinstance(fuente, BaseGeometry):
        return _nueva_gdf(fuente)
    try:
        return _nueva_gdf(shape(fuente))  # dict GeoJSON / feature
    except Exception as exc:  # noqa: BLE001
        raise GeometryError(
            "Fuente de geometria no soportada (usa GeoDataFrame, GeoJSON, "
            "shapefile, WKT o shapely)"
        ) from exc


def cargar_geometria(entrada: Geometria, crs_objetivo) -> GeometriaDatos:
    gdf = _a_gdf(entrada.fuente)
    if gdf.crs is None:
        if entrada.crs:
            gdf = gdf.set_crs(entrada.crs)
        else:
            raise GeometryError(
                "La geometria necesita CRS (pasa un GeoDataFrame con CRS, un "
                "archivo con CRS o el parametro crs= de Geometria)"
            )
    if CRS.from_user_input(gdf.crs) != crs_objetivo:
        gdf = gdf.to_crs(crs_objetivo)
    b = gdf.total_bounds
    return GeometriaDatos(
        gdf=gdf, bounds=tuple(float(v) for v in b), entrada=entrada
    )
