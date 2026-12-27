"""Resolucion y utilidades de CRS.

``crs="auto"`` calcula el huso UTM WGS84 a partir del centro de los datos de
entrada. Tambien genera el nombre legible de la proyeccion para la fila
automatica de "Datos del plano".
"""

from __future__ import annotations

import re
from contextlib import suppress

from pyproj import CRS, Transformer

from .exceptions import CRSError


def _center_latlon(
    bounds_original_crs, crs
) -> tuple[float, float]:
    """Return the (lon, lat) center of a bbox in ``crs``."""
    tf = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    x0, y0, x1, y1 = bounds_original_crs
    lon, lat = tf.transform((x0 + x1) / 2, (y0 + y1) / 2)
    return float(lon), float(lat)


def auto_utm_crs(bounds_original_crs, crs_original) -> CRS:
    """CRS UTM WGS84 del huso que contiene el centro de la bbox."""
    lon_center, lat_center = _center_latlon(bounds_original_crs, crs_original)
    zone = int((lon_center + 180) / 6) + 1
    hemisferio = "north" if lat_center >= 0 else "south"
    return CRS.from_dict(
        {"proj": "utm", "zone": zone, "datum": "WGS84", hemisferio: True}
    )


def resolve_crs(crs, bounds_original_crs, crs_original) -> CRS:
    """Devuelve el CRS objetivo, resolviendo ``"auto"`` a UTM."""
    if crs in (None, "", "auto"):
        return auto_utm_crs(bounds_original_crs, crs_original)
    try:
        return CRS.from_user_input(crs)
    except Exception as exc:  # pyproj lanza CRSError/ValueError para EPSG invalidos.
        raise CRSError(f"CRS no valido: {crs!r}") from exc


def projection_name(crs: CRS) -> str:
    """Nombre legible de la proyeccion, p.ej. 'ETRS89 / UTM 30N (EPSG:25830)'."""
    name = crs.name
    epsg = crs.to_epsg()
    # A CRS built from a proj dict (the auto-UTM path) can report "unknown"
    # even though it has a valid EPSG code. Resolve the official name from
    # that code before falling back to the raw string.
    if epsg and name.strip().lower() in {"", "unknown", "unnamed"}:
        with suppress(Exception):
            name = CRS.from_epsg(epsg).name
    # "ETRS89 / UTM zone 30N" -> "ETRS89 / UTM 30N"
    name = re.sub(r"\s+zone\s+", " ", name)
    sufijo = f" (EPSG:{epsg})" if epsg else ""
    return f"{name}{sufijo}"


def center_latlon(target_bounds, target_crs) -> tuple[float, float]:
    """Return the (lat, lon) center of the map bbox in the target CRS."""
    tf = Transformer.from_crs(target_crs, "EPSG:4326", always_xy=True)
    x0, y0, x1, y1 = target_bounds
    lon, lat = tf.transform((x0 + x1) / 2, (y0 + y1) / 2)
    return float(lat), float(lon)
