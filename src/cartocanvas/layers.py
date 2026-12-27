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

from .defaults import DEFAULT_CAPAS_PRINCIPALES, DEFAULT_CAPAS_SITUACION
from .exceptions import (
    GeometryError,
    LayerError,
    RasterError,
    SinDatosValidosError,
)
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
    def from_dict(cls, datos: dict) -> CapaBase:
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
        if self.atribucion:
            return self.atribucion
        if self.nombre:
            return self.nombre
        try:
            return self.url.split("/")[2]
        except IndexError:
            return self.url

    @classmethod
    def por_defecto_principales(cls) -> list[CapaBase]:
        return [cls.from_dict(d) for d in DEFAULT_CAPAS_PRINCIPALES]

    @classmethod
    def por_defecto_situacion(cls) -> list[CapaBase]:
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
    tmp = os.path.join(cache_dir, f"{key}.png.tmp")
    final = os.path.join(cache_dir, f"{key}.png")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, final)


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
        "layers": capa.capa,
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

    url_base = capa.url
    datos: bytes | None = None
    if cache_dir:
        clave = _cache_key(url_base + "?" + urlencode(params))
        datos = _cache_get(cache_dir, clave)
    if datos is None:
        ses = session or _session()
        try:
            resp = ses.get(url_base, params=params, timeout=30)
            resp.raise_for_status()
            datos = resp.content
        except requests.RequestException as exc:
            raise LayerError(f"Fallo al descargar el WMS: {exc}") from exc
        if cache_dir:
            _cache_put(cache_dir, clave, datos)
    try:
        with Image.open(io.BytesIO(datos)) as img:  # type: ignore[arg-type]
            return np.asarray(img.convert("RGBA"))
    except Exception as exc:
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
    salida = np.zeros_like(rgba)
    # Premultiplicar el color por el alfa antes de la interpolacion.
    a = rgba[..., 3:4].astype("float32") / 255.0
    rgb_premul = (rgba[..., :3].astype("float32") * a).astype("float32")
    for banda in range(3):
        reproject(
            source=rgb_premul[..., banda],
            destination=salida[..., banda],
            src_transform=src_transform,
            src_crs=src_crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            resampling=Resampling.bilinear,
            init_dest_nodata=0,
        )
    reproject(
        source=rgba[..., 3],
        destination=salida[..., 3],
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=dst_transform,
        dst_crs=dst_crs,
        resampling=Resampling.bilinear,
        init_dest_nodata=0,
    )
    # Des-premultiplicar.
    a2 = salida[..., 3:4].astype("float32") / 255.0
    rgb_final = np.zeros_like(salida[..., :3], dtype="float32")
    validos = a2[..., 0] > 0
    rgb_final[validos] = salida[..., :3][validos] / a2[validos]
    salida[..., :3] = np.clip(rgb_final, 0, 255).astype("uint8")
    return salida


# ---------------------------------------------------------------------------
# Rasters
# ---------------------------------------------------------------------------


@dataclass
class RasterDatos:
    data: np.ndarray
    bounds: tuple[float, ...]
    entrada: RasterRampa | RasterPaleta
    pix_m2: float = 0.0

    @property
    def area_km2(self) -> float:
        """Superficie cubierta por pixeles validos, segun la resolucion real."""
        if self.pix_m2 <= 0:
            return 0.0
        return float(np.isfinite(self.data).sum() * self.pix_m2 / 1e6)


def cargar_raster(entrada: RasterRampa | RasterPaleta, crs_objetivo) -> RasterDatos:
    """Lee una banda del raster y la reproyecta al CRS objetivo."""
    try:
        with rasterio.open(entrada.archivo) as src:
            if src.crs is None:
                raise RasterError(f"El raster {entrada.archivo} no tiene CRS")
            crs_src = rasterio.crs.CRS.from_user_input(src.crs)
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
            pix_m2 = (
                (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
                / (data.shape[1] * data.shape[0])
            )
    except OSError as exc:  # RasterioIOError hereda de OSError.
        raise RasterError(f"Raster no encontrado: {entrada.archivo}") from exc

    if not np.isfinite(data).any():
        raise SinDatosValidosError(
            f"El raster {entrada.archivo} (banda {entrada.banda}) no tiene "
            "datos validos tras reproyectar"
        )
    return RasterDatos(
        data=data, bounds=tuple(float(v) for v in bounds),
        entrada=entrada, pix_m2=float(pix_m2),
    )


# ---------------------------------------------------------------------------
# Geometrias
# ---------------------------------------------------------------------------


@dataclass
class GeometriaDatos:
    gdf: Any  # GeoDataFrame en el CRS objetivo
    bounds: tuple[float, ...]
    entrada: Geometria


def _nueva_gdf(geom):
    try:
        import geopandas as gpd
    except ImportError as exc:  # pragma: no cover
        raise GeometryError(
            "Se necesita geopandas para trabajar con geometrias"
        ) from exc
    return gpd.GeoDataFrame(geometry=[geom], crs=None)


def _a_gdf(fuente: Any):
    """Convierte la fuente a GeoDataFrame (imports perezosos de geopandas)."""
    try:
        from shapely import wkt
        from shapely.geometry import shape as _shape
        from shapely.geometry.base import BaseGeometry
    except ImportError:  # pragma: no cover
        wkt = _shape = None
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
                ("POINT", "LINESTRING", "POLYGON", "MULTI", "GEOMETRYCOLLECTION")
            )
        ):
            return _nueva_gdf(wkt.loads(fuente))
        raise GeometryError(f"No existe el archivo de geometria: {fuente}")
    if BaseGeometry is not None and isinstance(fuente, BaseGeometry):
        return _nueva_gdf(fuente)
    try:
        return _nueva_gdf(_shape(fuente))  # dict GeoJSON / feature
    except Exception as exc:
        raise GeometryError(
            "Fuente de geometria no soportada (usa GeoDataFrame, GeoJSON, "
            "shapefile, WKT o shapely)"
        ) from exc


def cargar_geometria(entrada: Geometria, crs_objetivo) -> GeometriaDatos:
    gdf = _a_gdf(entrada.fuente)
    if (
        len(gdf) == 0
        or gdf.geometry.isna().all()
        or gdf.geometry.is_empty.all()
    ):
        raise GeometryError(
            "La geometria esta vacia (sin geometrias validas que dibujar)"
        )
    if gdf.crs is None:
        if entrada.crs:
            gdf = gdf.set_crs(entrada.crs, allow_override=True)
        else:
            raise GeometryError(
                "La geometria necesita CRS (pasa un GeoDataFrame con CRS, un "
                "archivo con CRS o el parametro crs= de Geometria)"
            )
    if rasterio.crs.CRS.from_user_input(gdf.crs) != crs_objetivo:
        gdf = gdf.to_crs(crs_objetivo)
    b = gdf.total_bounds
    return GeometriaDatos(
        gdf=gdf, bounds=tuple(float(v) for v in b), entrada=entrada
    )


# Funciones de renderizado MVT (extraidas a mvt.py).  Se re-exportan aqui para
# mantener la compatibilidad de la API publica de cartocanvas.layers.
from .mvt import (  # noqa: F401, E402
    _ESCALA_RENDER,
    _ESTILO_CACHE,
    _FUENTE_CACHE,
    _MAX_TILES,
    _TAM_TILE,
    _color_alpha,
    _color_rgb,
    _componer,
    _evaluar_expresion,
    _evaluar_filtro,
    _evaluar_zoom,
    _interpolar,
    _renderizar_etiquetas,
    _renderizar_tile,
    _texto_etiqueta,
    _url_tile,
    _zoom_mvt,
    fetch_xyzvectortiles,
)
