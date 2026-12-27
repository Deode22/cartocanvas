"""Capas base (XYZ/WMS) y carga de datos.

Incluye la descarga de WMS con cache local y reintentos, la reproyeccion de
imagenes RGBA (con alpha premultiplicado), la carga de rasters por banda al CRS
objetivo y la lectura de geometrias (GeoDataFrame / GeoJSON / shapefile / WKT /
shapely).  El renderizado de teselas vectoriales MVT vive en ``mvt.py``.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import numpy as np
import rasterio
import requests
from PIL import Image
from rasterio.enums import Resampling
from rasterio.transform import array_bounds
from rasterio.warp import calculate_default_transform, reproject

from .defaults import DEFAULT_LOCATOR_LAYERS, DEFAULT_MAIN_LAYERS
from .exceptions import (
    GeometryError,
    LayerError,
    NoValidDataError,
    RasterError,
)
from .styles import Geometry, RasterPalette, RasterRamp

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Capas base
# ---------------------------------------------------------------------------


@dataclass
class BaseLayer:
    """Capa base: teselas XYZ (contextily), WMS o teselas vectoriales (MVT)."""

    type: str  # "xyz" | "wms" | "xyzvectortiles"
    url: str
    layer: str | None = None
    name: str | None = None
    zoom_adjust: int = 0
    opacity: float = 1.0
    attribution: str | None = None
    max_zoom: int = 19
    style_url: str | None = None

    @classmethod
    def from_dict(cls, metadata: dict) -> BaseLayer:
        return cls(
            type=metadata.get("type", metadata.get("tipo", "xyz")),
            url=metadata["url"],
            layer=metadata.get("layer", metadata.get("capa")),
            name=metadata.get("name", metadata.get("nombre")),
            zoom_adjust=metadata.get(
                "zoom_adjust", metadata.get("zoom_ajuste", 0)
            ),
            opacity=metadata.get("opacity", metadata.get("opacidad", 1.0)),
            attribution=metadata.get(
                "attribution", metadata.get("atribucion")
            ),
            max_zoom=metadata.get("max_zoom", 19),
            style_url=metadata.get(
                "style_url", metadata.get("estilo_url")
            ),
        )

    @property
    def attribution_text(self) -> str:
        if self.attribution:
            return self.attribution
        if self.name:
            return self.name
        try:
            return self.url.split("/")[2]
        except IndexError:
            return self.url

    @classmethod
    def default_main_layers(cls) -> list[BaseLayer]:
        return [cls.from_dict(d) for d in DEFAULT_MAIN_LAYERS]

    @classmethod
    def default_locator_layers(cls) -> list[BaseLayer]:
        return [cls.from_dict(d) for d in DEFAULT_LOCATOR_LAYERS]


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


def _cache_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _cache_get(cache_dir: str, key: str) -> bytes | None:
    ruta = os.path.join(cache_dir, f"{key}.png")
    if os.path.exists(ruta):
        with open(ruta, "rb") as fh:
            return fh.read()
    return None


def _cache_put(cache_dir: str, key: str, data: bytes) -> None:
    os.makedirs(cache_dir, exist_ok=True)
    tmp = os.path.join(cache_dir, f"{key}.png.tmp")
    final = os.path.join(cache_dir, f"{key}.png")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, final)


def fetch_wms(
    layer: BaseLayer,
    bbox: tuple[float, float, float, float],
    crs,
    width: int,
    height: int,
    cache_dir: str | None = None,
    session: requests.Session | None = None,
) -> np.ndarray:
    """Descarga una imagen WMS (RGBA uint8) con cache local por URL.

    Para los CRS geograficos (EPSG:4326/4258/4269, ...) se invierten los ejes
    de la bbox (WMS 1.3.0).  Los ejes devueltos son ``(left, bottom, right,
    top)`` en ``crs``.  Cualquier fallo de red o respuesta invalida se envuelve
    en ``LayerError``.
    """
    if hasattr(crs, "to_epsg"):
        try:
            epsg = crs.to_epsg()
        except Exception:
            epsg = None
        crs_req = f"EPSG:{epsg}" if epsg else str(crs)
    else:
        epsg = None
        crs_req = str(crs)

    params: dict[str, Any] = {
        "service": "WMS",
        "version": "1.3.0",
        "request": "GetMap",
        "layers": layer.layer,
        "styles": "default",
        "format": "image/png",
        "transparent": "true",
        "width": width,
        "height": height,
        "crs": crs_req,
    }

    # Orden de ejes (WMS 1.3.0): los CRS geograficos usan lat,lon.
    swap = False
    try:
        from pyproj import CRS

        cobj = CRS.from_epsg(epsg) if epsg else CRS.from_user_input(crs_req)
        if cobj.is_geographic and cobj.axis_info and \
                "lat" in cobj.axis_info[0].name.lower():
            swap = True
    except Exception:
        swap = crs_req.upper() == "EPSG:4326"

    if swap:
        params["bbox"] = f"{bbox[1]},{bbox[0]},{bbox[3]},{bbox[2]}"
    else:
        params["bbox"] = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"

    url_base = layer.url
    metadata: bytes | None = None
    if cache_dir:
        key = _cache_key(url_base + "?" + urlencode(params))
        metadata = _cache_get(cache_dir, key)
    if metadata is None:
        ses = session or _session()
        try:
            resp = ses.get(url_base, params=params, timeout=30)
            resp.raise_for_status()
            metadata = resp.content
        except requests.RequestException as exc:
            raise LayerError(f"Fallo al descargar el WMS: {exc}") from exc
        if cache_dir:
            _cache_put(cache_dir, key, metadata)
    try:
        with Image.open(io.BytesIO(metadata)) as img:  # type: ignore[arg-type]
            return np.asarray(img.convert("RGBA"))
    except Exception as exc:
        raise LayerError(
            "El servidor WMS no devolvio una imagen valida: "
            f"{metadata[:120]!r}"
        ) from exc


def reproject_rgba(
    rgba: np.ndarray,
    src_crs,
    src_bbox: tuple[float, float, float, float],
    dst_crs,
    dst_bbox: tuple[float, float, float, float],
) -> np.ndarray:
    """Reproyecta una imagen RGBA entre CRS (bilinear, con alpha premultiplicado).

    El resultado se inicializa a transparente y los pixeles fuera de la fuente
    quedan a (0, 0, 0, 0) en vez de con ruido de memoria.  La premultiplicacion
    evita los halos claros en los bordes de la imagen.
    """
    src_transform = rasterio.transform.from_bounds(
        *src_bbox, rgba.shape[1], rgba.shape[0]
    )
    dst_transform = rasterio.transform.from_bounds(
        *dst_bbox, rgba.shape[1], rgba.shape[0]
    )
    output = np.zeros_like(rgba)
    # Premultiplicar el color por el alfa antes de la interpolacion.
    a = rgba[..., 3:4].astype("float32") / 255.0
    rgb_premul = (rgba[..., :3].astype("float32") * a).astype("float32")
    for band in range(3):
        reproject(
            source=rgb_premul[..., band],
            destination=output[..., band],
            src_transform=src_transform,
            src_crs=src_crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            resampling=Resampling.bilinear,
            init_dest_nodata=0,
        )
    reproject(
        source=rgba[..., 3],
        destination=output[..., 3],
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=dst_transform,
        dst_crs=dst_crs,
        resampling=Resampling.bilinear,
        init_dest_nodata=0,
    )
    # Des-premultiplicar.
    a2 = output[..., 3:4].astype("float32") / 255.0
    rgb_final = np.zeros_like(output[..., :3], dtype="float32")
    validos = a2[..., 0] > 0
    rgb_final[validos] = output[..., :3][validos] / a2[validos]
    output[..., :3] = np.clip(rgb_final, 0, 255).astype("uint8")
    return output


# ---------------------------------------------------------------------------
# Rasters
# ---------------------------------------------------------------------------


@dataclass
class RasterData:
    data: np.ndarray
    bounds: tuple[float, ...]
    entry: RasterRamp | RasterPalette
    pixel_area_m2: float = 0.0

    @property
    def area_km2(self) -> float:
        """Superficie cubierta por pixeles validos, segun la resolucion real."""
        if self.pixel_area_m2 <= 0:
            return 0.0
        return float(np.isfinite(self.data).sum() * self.pixel_area_m2 / 1e6)


def load_raster(entry: RasterRamp | RasterPalette, target_crs) -> RasterData:
    """Lee una banda del raster y la reproyecta al CRS objetivo."""
    try:
        with rasterio.open(entry.path) as src:
            if src.crs is None:
                raise RasterError(f"El raster {entry.path} no tiene CRS")
            crs_src = rasterio.crs.CRS.from_user_input(src.crs)
            if crs_src != target_crs:
                transform, w, h = calculate_default_transform(
                    src.crs, target_crs, src.width, src.height, *src.bounds
                )
                data = np.full((h, w), np.nan, dtype="float32")
                reproject(
                    rasterio.band(src, entry.band),
                    data,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=target_crs,
                    resampling=Resampling.nearest,
                    src_nodata=src.nodata,
                    dst_nodata=np.nan,
                )
                bounds = array_bounds(h, w, transform)
            else:
                data = src.read(entry.band).astype("float32")
                if src.nodata is not None:
                    data = np.where(data == src.nodata, np.nan, data)
                bounds = (src.bounds.left, src.bounds.bottom,
                          src.bounds.right, src.bounds.top)
            pixel_area_m2 = (
                (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
                / (data.shape[1] * data.shape[0])
            )
    except OSError as exc:  # RasterioIOError hereda de OSError.
        raise RasterError(f"Raster no encontrado: {entry.path}") from exc

    if not np.isfinite(data).any():
        raise NoValidDataError(
            f"El raster {entry.path} (banda {entry.band}) no tiene "
            "datos validos tras reproyectar"
        )
    return RasterData(
        data=data, bounds=tuple(float(v) for v in bounds),
        entry=entry, pixel_area_m2=float(pixel_area_m2),
    )


# ---------------------------------------------------------------------------
# Geometrias
# ---------------------------------------------------------------------------


@dataclass
class GeometryData:
    gdf: Any  # GeoDataFrame en el CRS objetivo
    bounds: tuple[float, ...]
    entry: Geometry


def _new_gdf(geom):
    try:
        import geopandas as gpd
    except ImportError as exc:  # pragma: no cover
        raise GeometryError(
            "Se necesita geopandas para trabajar con geometrias"
        ) from exc
    return gpd.GeoDataFrame(geometry=[geom], crs=None)


def _to_gdf(source: Any):
    """Convierte la fuente a GeoDataFrame (imports perezosos de geopandas)."""
    try:
        from shapely import wkt
        from shapely.geometry import shape as _shape
        from shapely.geometry.base import BaseGeometry
    except ImportError:  # pragma: no cover
        wkt = _shape = None
        BaseGeometry = None

    if hasattr(source, "geometry") and hasattr(source, "crs"):
        return source.copy()
    if isinstance(source, str):
        if os.path.exists(source):
            try:
                import geopandas as gpd
            except ImportError as exc:  # pragma: no cover
                raise GeometryError(
                    f"Se necesita geopandas para leer {source}"
                ) from exc
            return gpd.read_file(source)
        if wkt is not None and (
            "\n" in source
            or source.lstrip().startswith(
                ("POINT", "LINESTRING", "POLYGON", "MULTI", "GEOMETRYCOLLECTION")
            )
        ):
            return _new_gdf(wkt.loads(source))
        raise GeometryError(f"No existe el archivo de geometria: {source}")
    if BaseGeometry is not None and isinstance(source, BaseGeometry):
        return _new_gdf(source)
    try:
        return _new_gdf(_shape(source))  # dict GeoJSON / feature
    except Exception as exc:
        raise GeometryError(
            "Fuente de geometria no soportada (usa GeoDataFrame, GeoJSON, "
            "shapefile, WKT o shapely)"
        ) from exc


def load_geometry(entry: Geometry, target_crs) -> GeometryData:
    gdf = _to_gdf(entry.source)
    if (
        len(gdf) == 0
        or gdf.geometry.isna().all()
        or gdf.geometry.is_empty.all()
    ):
        raise GeometryError(
            "La geometria esta vacia (sin geometrias validas que dibujar)"
        )
    if gdf.crs is None:
        if entry.crs:
            gdf = gdf.set_crs(entry.crs, allow_override=True)
        else:
            raise GeometryError(
                "La geometria necesita CRS (pasa un GeoDataFrame con CRS, un "
                "archivo con CRS o el parametro crs= de Geometria)"
            )
    if rasterio.crs.CRS.from_user_input(gdf.crs) != target_crs:
        gdf = gdf.to_crs(target_crs)
    b = gdf.total_bounds
    return GeometryData(
        gdf=gdf, bounds=tuple(float(v) for v in b), entry=entry
    )


# Funciones de renderizado MVT (extraidas a mvt.py).  Se re-exportan aqui para
# mantener la compatibilidad de la API publica de cartocanvas.layers.
from .mvt import (  # noqa: F401, E402
    _FONT_CACHE,
    _MAX_TILES,
    _RENDER_SCALE,
    _STYLE_CACHE,
    _TILE_SIZE,
    _color_alpha,
    _color_rgb,
    _compose,
    _evaluate_expression,
    _evaluate_filter,
    _evaluate_zoom,
    _interpolate,
    _label_text,
    _render_labels,
    _render_tile,
    _url_tile,
    _zoom_mvt,
    fetch_xyz_vector_tiles,
)
