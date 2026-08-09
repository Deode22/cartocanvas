"""Capas base (XYZ/WMS) y carga de capas de datos (rasters y geometrias).

Incluye la descarga de WMS con cache local y reintentos, la reproyeccion de
imagenes RGBA, la carga de rasters por banda al CRS objetivo y la lectura de
geometrias (GeoDataFrame / GeoJSON / shapefile / WKT / shapely).
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import requests
from PIL import Image
from pyproj import CRS
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rasterio.transform import array_bounds

from .defaults import DEFAULT_CAPAS_PRINCIPALES, DEFAULT_CAPAS_SITUACION
from .exceptions import GeometryError, LayerError, RasterError, SinDatosValidosError
from .styles import Geometria, RasterPaleta, RasterRampa

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Capas base
# ---------------------------------------------------------------------------


@dataclass
class CapaBase:
    """Capa base: teselas XYZ (contextily) o servicio WMS."""

    tipo: str  # "xyz" | "wms"
    url: str
    capa: str | None = None
    nombre: str | None = None
    zoom_ajuste: int = 0
    opacidad: float = 1.0
    atribucion: str | None = None
    max_zoom: int = 19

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
