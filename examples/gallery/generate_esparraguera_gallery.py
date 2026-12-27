"""Generate the Esparraguera MUP Nº 132 analysis gallery.

The suite combines the location of the public forest (MUP Nº 132, Esparraguera,
Castellón, 199,88 ha) with simple remote-sensing and terrain studies:

* location over the PNOA Máxima Actualidad orthophoto;
* cloud-free August 2026 Sentinel-2 L2A NDVI and NDMI;
* hydrological maps derived from the 2 m MDT: D8 flow accumulation, terrain
  ruggedness index (TRI) and preferential accumulation zones;
* 2017 vegetation height from the MDSnV.

Every study is rendered in Spanish with the Estudio identity in four A4
variants: normalized horizontal/vertical and poster horizontal/vertical. The
situation map uses the ArcGIS Esri Community Map basemap at 1:8,000,000.

Outputs are written to ``output_esparraguera/<study>/`` as PDF + PNG.

Run from the repository root::

    uv run python examples/gallery/generate_esparraguera_gallery.py
"""

from __future__ import annotations

import datetime
import heapq
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

import cartocanvas as cc

EXAMPLES = Path(__file__).resolve().parent.parent
ROOT = EXAMPLES.parent
DATA = EXAMPLES / "data"
CACHE = EXAMPLES / ".cache" / "esparraguera"
OUT = ROOT / "output_esparraguera"
DPI = 150

MUP_FILE = DATA / "esparraguera.geojson"
MDT_FILE = DATA / "MDT_esparraguera.tif"
MDS_FILE = DATA / "MDSnV_esparraguera.tif"
LOGO = DATA / "logo_estudio.png"

CRS_TARGET = "EPSG:25831"
AOI_BUFFER_M = 1500.0
ANALYSIS_RES_M = 10.0

SENTINEL_SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"
SENTINEL_DATETIME = "2026-08-01T00:00:00Z/2026-08-31T23:59:59Z"
CLOUD_SCL_CLASSES = (0, 1, 3, 8, 9, 10, 11)
MESES_ES = (
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

NDVI_FILE = CACHE / "ndvi_agosto_2026.tif"
NDMI_FILE = CACHE / "ndmi_agosto_2026.tif"
SENTINEL_META = CACHE / "sentinel_meta.json"
MDT_10M_FILE = CACHE / "mdt_10m.tif"
TRI_FILE = CACHE / "tri.tif"
ACC_FILE = CACHE / "acumulacion_celdas.tif"
ACC_LOG_FILE = CACHE / "acumulacion_log10.tif"
VEG_FILE = CACHE / "altura_vegetacion_2017.tif"

VARIANTS = (
    ("normalizado_horizontal", "normalized", "horizontal"),
    ("normalizado_vertical", "vertical_normalized", "vertical"),
    ("poster_horizontal", "poster", "horizontal"),
    ("poster_vertical", "vertical_poster", "vertical"),
)


@dataclass(frozen=True)
class Estudio:
    clave: str
    titulo: str
    subtitulo: str
    leyenda: cc.Leyenda
    datos: tuple[cc.Dato, ...]
    notas: str
    fuente: str
    codigo: str


def _estilo_estudio() -> cc.Estilo:
    """Warm sunset-orange identity for Estudio."""
    return cc.Estilo(
        color_corporativo="#C8672F",
        color_texto="#2E2A26",
        color_muted="#76675D",
        color_linea="#E7D6C6",
        color_grilla="#CDBBB0",
        color_fondo="#FBF6F0",
        color_marcador="#C8672F",
        color_papel="#FFFDF9",
        color_panel="#FFFBF6",
        color_panel_suave="#FBF1E7",
        color_acento="#E6A15A",
        estilo_titulo=cc.EstiloTitulo(
            color_fondo="#C8672F",
            opacidad_fondo=0.12,
            color_texto="#8C3F18",
            color_subtitulo="#6F5D52",
            color_meta="#6F5D52",
            color_acento="#E6A15A",
        ),
    )


# ---------------------------------------------------------------------------
# Target grid and raster cache
# ---------------------------------------------------------------------------


def _target_grid(mup: gpd.GeoDataFrame):
    x0, y0, x1, y1 = mup.total_bounds
    left = float(x0 - AOI_BUFFER_M)
    bottom = float(y0 - AOI_BUFFER_M)
    right = float(x1 + AOI_BUFFER_M)
    top = float(y1 + AOI_BUFFER_M)
    width = math.ceil((right - left) / ANALYSIS_RES_M)
    height = math.ceil((top - bottom) / ANALYSIS_RES_M)
    transform = from_origin(left, top, ANALYSIS_RES_M, ANALYSIS_RES_M)
    bounds = (left, bottom, right, top)
    return transform, width, height, bounds


def _guardar_raster(
    ruta: Path,
    datos: np.ndarray,
    transform,
    *,
    nodata: float = -9999.0,
) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(datos, dtype="float32")
    arr = np.where(np.isfinite(arr), arr, nodata).astype("float32")
    perfil = {
        "driver": "GTiff",
        "height": arr.shape[0],
        "width": arr.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": CRS_TARGET,
        "transform": transform,
        "nodata": nodata,
        "compress": "deflate",
    }
    with rasterio.open(ruta, "w", **perfil) as dst:
        dst.write(arr, 1)


def _ruta_cache_valida(*rutas: Path) -> bool:
    return all(r.exists() and r.stat().st_size > 0 for r in rutas)


# ---------------------------------------------------------------------------
# Sentinel-2 August 2026 NDVI / NDMI
# ---------------------------------------------------------------------------


def _read_sentinel_band(
    feature: dict,
    asset: str,
    transform,
    width: int,
    height: int,
    resampling: Resampling,
) -> np.ndarray:
    href = feature["assets"][asset]["href"]
    with rasterio.open("/vsicurl/" + href) as src, WarpedVRT(
        src,
        crs=CRS_TARGET,
        transform=transform,
        width=width,
        height=height,
        resampling=resampling,
    ) as vrt:
        return vrt.read(1)


def _preparar_sentinel(
    transform, width: int, height: int, bounds
) -> dict:
    if _ruta_cache_valida(NDVI_FILE, NDMI_FILE, SENTINEL_META):
        return json.loads(SENTINEL_META.read_text(encoding="utf-8"))

    bbox = transform_bounds(
        CRS_TARGET, "EPSG:4326", *bounds, densify_pts=21
    )
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": list(bbox),
        "datetime": SENTINEL_DATETIME,
        "limit": 100,
    }
    resp = requests.post(SENTINEL_SEARCH_URL, json=body, timeout=60)
    resp.raise_for_status()
    features = resp.json().get("features") or []
    if not features:
        raise RuntimeError(
            "No hay escenas Sentinel-2 L2A para agosto de 2026 en el ámbito."
        )
    features.sort(
        key=lambda f: float(f["properties"].get("eo:cloud_cover") or 100.0)
    )

    selected = None
    selected_scl = None
    selected_cloud_frac = 1.0
    for feature in features[:10]:
        scl = _read_sentinel_band(
            feature, "scl", transform, width, height, Resampling.nearest
        ).astype(int)
        usable = (~np.isin(scl, CLOUD_SCL_CLASSES)) & (scl > 0)
        cloud_frac = 1.0 - float(usable.mean())
        if cloud_frac < selected_cloud_frac:
            selected = feature
            selected_scl = scl
            selected_cloud_frac = cloud_frac
        if cloud_frac <= 0.02:
            selected = feature
            selected_scl = scl
            selected_cloud_frac = cloud_frac
            break
    if selected is None or selected_scl is None:
        raise RuntimeError("No se encontró una escena Sentinel-2 utilizable.")

    red = _read_sentinel_band(
        selected, "red", transform, width, height, Resampling.bilinear
    ).astype("float32")
    nir = _read_sentinel_band(
        selected, "nir", transform, width, height, Resampling.bilinear
    ).astype("float32")
    swir = _read_sentinel_band(
        selected, "swir16", transform, width, height, Resampling.bilinear
    ).astype("float32")

    valid = (
        (~np.isin(selected_scl, CLOUD_SCL_CLASSES))
        & (selected_scl > 0)
        & (red > 0)
        & (nir > 0)
        & (swir > 0)
    )
    denom_ndvi = nir + red
    denom_ndmi = nir + swir
    ndvi = np.where(
        valid & (denom_ndvi > 0), (nir - red) / denom_ndvi, np.nan
    )
    ndmi = np.where(
        valid & (denom_ndmi > 0), (nir - swir) / denom_ndmi, np.nan
    )
    _guardar_raster(NDVI_FILE, ndvi, transform)
    _guardar_raster(NDMI_FILE, ndmi, transform)

    props = selected["properties"]
    dt = datetime.date.fromisoformat(str(props["datetime"])[:10])
    meta = {
        "scene_id": selected["id"],
        "date_iso": dt.isoformat(),
        "date_es": f"{dt.day} de {MESES_ES[dt.month]} de {dt.year}",
        "date_short": f"{dt.day:02d}/{dt.month:02d}/{dt.year}",
        "cloud_scene_pct": float(props.get("eo:cloud_cover") or 0.0),
        "cloud_aoi_pct": round(selected_cloud_frac * 100.0, 2),
    }
    SENTINEL_META.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return meta


# ---------------------------------------------------------------------------
# MDT / MDSnV terrain derivatives
# ---------------------------------------------------------------------------


def _leer_raster_a_rejilla(
    ruta: Path,
    transform,
    width: int,
    height: int,
    resampling: Resampling,
) -> np.ndarray:
    with rasterio.open(ruta) as src, WarpedVRT(
        src,
        crs=CRS_TARGET,
        transform=transform,
        width=width,
        height=height,
        resampling=resampling,
    ) as vrt:
        return vrt.read(1).astype("float32")


def _tri(dem: np.ndarray) -> np.ndarray:
    h, w = dem.shape
    padded = np.pad(dem, 1, mode="edge")
    total = np.zeros_like(dem, dtype="float64")
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            vecino = padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            total += (vecino - dem) ** 2
    return np.sqrt(total).astype("float32")


def _acumulacion_d8(dem: np.ndarray) -> np.ndarray:
    """D8 flow accumulation using a priority-flood depression fill."""
    h, w = dem.shape
    dem = dem.astype("float64")
    filled = dem.copy()
    visited = np.zeros((h, w), dtype=bool)
    parent = np.full((h, w), -1, dtype=np.int32)
    pop_order = np.full((h, w), -1, dtype=np.int32)
    heap: list[tuple[float, int]] = []

    def seed(r: int, c: int) -> None:
        visited[r, c] = True
        heapq.heappush(heap, (float(filled[r, c]), r * w + c))

    for r in range(h):
        seed(r, 0)
        seed(r, w - 1)
    for c in range(1, w - 1):
        seed(0, c)
        seed(h - 1, c)

    vecinos = (
        (-1, -1), (-1, 0), (-1, 1), (0, -1),
        (0, 1), (1, -1), (1, 0), (1, 1),
    )
    orden = 0
    while heap:
        z, idx = heapq.heappop(heap)
        r, c = divmod(idx, w)
        pop_order[r, c] = orden
        orden += 1
        for dr, dc in vecinos:
            rr, cc = r + dr, c + dc
            if rr < 0 or rr >= h or cc < 0 or cc >= w or visited[rr, cc]:
                continue
            visited[rr, cc] = True
            if dem[rr, cc] <= z:
                filled[rr, cc] = z
                parent[rr, cc] = idx
            else:
                filled[rr, cc] = dem[rr, cc]
            heapq.heappush(heap, (float(filled[rr, cc]), rr * w + cc))

    ys, xs = np.mgrid[0:h, 0:w]
    best_drop = np.zeros((h, w), dtype="float32")
    target = np.full((h, w), -1, dtype=np.int32)
    for dr, dc in vecinos:
        rr = ys + dr
        cc = xs + dc
        inside = (rr >= 0) & (rr < h) & (cc >= 0) & (cc < w)
        rr_c = np.clip(rr, 0, h - 1)
        cc_c = np.clip(cc, 0, w - 1)
        drop = (filled - filled[rr_c, cc_c]) / math.hypot(dr, dc)
        better = inside & (drop > best_drop)
        best_drop = np.where(better, drop, best_drop)
        target = np.where(better, rr_c * w + cc_c, target)
    sin_descenso = best_drop <= 0
    target = np.where(
        sin_descenso,
        np.where(parent >= 0, parent, -1),
        target,
    )

    orden_celdas = np.lexsort(
        (-pop_order.ravel(), -filled.ravel())
    )
    acc = np.ones(h * w, dtype="float64")
    tgt = target.ravel()
    for idx in orden_celdas:
        t = tgt[idx]
        if t >= 0:
            acc[t] += acc[idx]
    return acc.reshape(h, w).astype("float32")


def _preparar_terreno(
    transform,
    width: int,
    height: int,
) -> None:
    if _ruta_cache_valida(
        MDT_10M_FILE, TRI_FILE, ACC_FILE, ACC_LOG_FILE, VEG_FILE
    ):
        return

    dem = _leer_raster_a_rejilla(
        MDT_FILE, transform, width, height, Resampling.average
    ).astype("float64")
    if not np.isfinite(dem).all():
        dem = np.where(np.isfinite(dem), dem, np.nanmin(dem))
    _guardar_raster(MDT_10M_FILE, dem, transform)

    tri = _tri(dem)
    _guardar_raster(TRI_FILE, tri, transform)

    acc = _acumulacion_d8(dem)
    _guardar_raster(ACC_FILE, acc, transform)
    _guardar_raster(ACC_LOG_FILE, np.log10(np.maximum(acc, 1.0)), transform)

    veg = _leer_raster_a_rejilla(
        MDS_FILE, transform, width, height, Resampling.average
    )
    veg = np.where((veg >= 0) & (veg <= 60) & np.isfinite(veg), veg, np.nan)
    _guardar_raster(VEG_FILE, veg, transform)


# ---------------------------------------------------------------------------
# Map content (Spanish)
# ---------------------------------------------------------------------------


def _limite_mup(mup: gpd.GeoDataFrame) -> cc.Geometria:
    return cc.Geometria(
        mup,
        relleno="none",
        borde="#6E2A0E",
        borde_grosor=1.2,
        opacidad=1.0,
        etiqueta="Límite MUP Nº 132",
    )


def _estudios(
    mup: gpd.GeoDataFrame,
    meta: dict,
) -> list[Estudio]:
    fecha_es = meta["date_es"]
    fecha_corta = meta["date_short"]
    escena = meta["scene_id"]
    nubosidad = f"{meta['cloud_scene_pct']:.2f}".replace(".", ",")
    limite = _limite_mup(mup)
    datos_sentinel = (
        cc.Dato("Superficie", "199,88 ha"),
        cc.Dato("Fecha", fecha_corta),
        cc.Dato("Sensor", "Sentinel-2 L2A"),
        cc.Dato("Resolución", "10 m"),
    )
    datos_hidro = (
        cc.Dato("Superficie", "199,88 ha"),
        cc.Dato("Fuente", "MDT 2 m"),
        cc.Dato("Resolución", "10 m"),
        cc.Dato("Ámbito", "MUP Nº 132"),
    )
    return [
        Estudio(
            clave="localizacion",
            titulo="Localización del MUP Nº 132",
            subtitulo=(
                "Monte de Utilidad Pública Esparraguera · "
                "Castellón · 199,88 ha"
            ),
            leyenda=cc.Leyenda(
                titulo="LOCALIZACIÓN",
                entradas=[
                    cc.Geometria(
                        mup,
                        relleno="#C8672F",
                        borde="#6E2A0E",
                        borde_grosor=1.4,
                        opacidad=0.35,
                        etiqueta="MUP Nº 132 · Esparraguera",
                    ),
                    cc.TextoLeyenda("Superficie: 199,88 ha"),
                ],
            ),
            datos=(
                cc.Dato("Superficie", "199,88 ha"),
                cc.Dato("Provincia", "Castellón"),
                cc.Dato("Código MUP", "UPES5220063"),
            ),
            notas=(
                "Monte de Utilidad Pública Nº 132 del Catálogo de Montes "
                "de Utilidad Pública de Castellón. Límite oficial del monte "
                "(199,88 ha)."
            ),
            fuente=(
                "Catálogo de Montes de Utilidad Pública de Castellón · "
                "Límite del monte"
            ),
            codigo="EST-MUP132-LOC",
        ),
        Estudio(
            clave="ndvi_agosto_2026",
            titulo="NDVI del verano de 2026",
            subtitulo=f"Sentinel-2 L2A · {fecha_es} · sin nubes",
            leyenda=cc.Leyenda(
                titulo="NDVI",
                entradas=[
                    cc.RasterRampa(
                        str(NDVI_FILE),
                        colormap="RdYlGn",
                        vmin=-0.1,
                        vmax=0.9,
                        opacidad=0.78,
                        etiqueta="NDVI (B08-B04)/(B08+B04)",
                    ),
                    limite,
                ],
            ),
            datos=datos_sentinel,
            notas=(
                "NDVI (B08-B04)/(B08+B04) de Sentinel-2 L2A. Escena sin "
                f"nubes del {fecha_es} (nubosidad {nubosidad} %)."
            ),
            fuente=(
                f"Copernicus Sentinel-2 L2A · Escena {escena} · "
                "Procesado propio"
            ),
            codigo="EST-MUP132-NDVI",
        ),
        Estudio(
            clave="ndmi_agosto_2026",
            titulo="NDMI y déficit hídrico (verano de 2026)",
            subtitulo=f"Sentinel-2 L2A · {fecha_es} · sin nubes",
            leyenda=cc.Leyenda(
                titulo="NDMI · DÉFICIT HÍDRICO",
                entradas=[
                    cc.RasterPaleta(
                        str(NDMI_FILE),
                        clases=[
                            cc.Clase(
                                -1.0, -0.2, rango="< -0,20",
                                etiqueta="Déficit alto", color="#B2182B",
                            ),
                            cc.Clase(
                                -0.2, -0.1, rango="-0,20 a -0,10",
                                etiqueta="Déficit moderado", color="#EF6548",
                            ),
                            cc.Clase(
                                -0.1, 0.1, rango="-0,10 a 0,10",
                                etiqueta="Déficit leve", color="#FDD49E",
                            ),
                            cc.Clase(
                                0.1, 2.0, rango="> 0,10",
                                etiqueta="Sin déficit", color="#78C679",
                            ),
                        ],
                        opacidad=0.80,
                    ),
                    limite,
                ],
            ),
            datos=datos_sentinel,
            notas=(
                "NDMI (B08-B11)/(B08+B11). Las clases rojas y naranjas "
                "señalan mayor déficit hídrico en la vegetación en agosto "
                "de 2026."
            ),
            fuente=(
                f"Copernicus Sentinel-2 L2A · Escena {escena} · "
                "Procesado propio"
            ),
            codigo="EST-MUP132-NDMI",
        ),
        Estudio(
            clave="acumulacion_flujo",
            titulo="Acumulación de flujo",
            subtitulo=(
                "Análisis hidrológico D8 · MDT 10 m · "
                "MUP Nº 132 Esparraguera"
            ),
            leyenda=cc.Leyenda(
                titulo="ACUMULACIÓN DE FLUJO",
                entradas=[
                    cc.RasterRampa(
                        str(ACC_LOG_FILE),
                        colormap="PuBu",
                        vmin=0.0,
                        vmax=5.0,
                        opacidad=0.80,
                        etiqueta="log₁₀ acumulación (nº celdas)",
                    ),
                    limite,
                ],
            ),
            datos=datos_hidro,
            notas=(
                "Acumulación D8 sobre el MDT a 10 m. Valores en log₁₀ del "
                "número de celdas que drenan hacia cada punto."
            ),
            fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Análisis propio",
            codigo="EST-MUP132-HID-01",
        ),
        Estudio(
            clave="tri",
            titulo="Índice de rugosidad del terreno (TRI)",
            subtitulo=(
                "Análisis hidrológico · MDT 10 m · "
                "MUP Nº 132 Esparraguera"
            ),
            leyenda=cc.Leyenda(
                titulo="RUGOSIDAD (TRI)",
                entradas=[
                    cc.RasterRampa(
                        str(TRI_FILE),
                        colormap="YlOrBr",
                        vmin=0.0,
                        vmax=30.0,
                        opacidad=0.78,
                        etiqueta="TRI (Riley et al.)",
                    ),
                    limite,
                ],
            ),
            datos=datos_hidro,
            notas=(
                "TRI de Riley et al. con las ocho celdas vecinas del MDT a "
                "10 m; valores altos indican mayor rugosidad del relieve."
            ),
            fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Análisis propio",
            codigo="EST-MUP132-HID-02",
        ),
        Estudio(
            clave="zonas_acumulacion",
            titulo="Zonas de acumulación preferente",
            subtitulo=(
                "Corredores de escorrentía · MDT 10 m · "
                "MUP Nº 132 Esparraguera"
            ),
            leyenda=cc.Leyenda(
                titulo="ZONAS DE ACUMULACIÓN",
                entradas=[
                    cc.RasterPaleta(
                        str(ACC_FILE),
                        clases=[
                            cc.Clase(
                                1, 100, rango="< 1 ha",
                                etiqueta="Acumulación baja", color="#DEEBF7",
                            ),
                            cc.Clase(
                                100, 1000, rango="1 - 10 ha",
                                etiqueta="Acumulación media", color="#9ECAE1",
                            ),
                            cc.Clase(
                                1000, 5000, rango="10 - 50 ha",
                                etiqueta="Acumulación alta", color="#4292C6",
                            ),
                            cc.Clase(
                                5000, math.inf, rango="> 50 ha",
                                etiqueta="Corredor preferente",
                                color="#08306B",
                            ),
                        ],
                        opacidad=0.80,
                    ),
                    limite,
                ],
            ),
            datos=datos_hidro,
            notas=(
                "Clasificación D8 por superficie de aportación: baja "
                "(< 1 ha), media (1-10 ha), alta (10-50 ha) y corredor "
                "preferente (> 50 ha)."
            ),
            fuente="MDT_esparraguera.tif (2 m, EPSG:25831) · Análisis propio",
            codigo="EST-MUP132-HID-03",
        ),
        Estudio(
            clave="altura_vegetacion_2017",
            titulo="Altura de la vegetación (2017)",
            subtitulo="MDSnV 2017 · MUP Nº 132 Esparraguera",
            leyenda=cc.Leyenda(
                titulo="ALTURA DE LA VEGETACIÓN",
                entradas=[
                    cc.RasterRampa(
                        str(VEG_FILE),
                        colormap="YlGn",
                        vmin=0.0,
                        vmax=10.0,
                        opacidad=0.78,
                        etiqueta="Altura (m)",
                    ),
                    limite,
                ],
            ),
            datos=(
                cc.Dato("Superficie", "199,88 ha"),
                cc.Dato("Año", "2017"),
                cc.Dato("Fuente", "MDSnV"),
                cc.Dato("Resolución", "10 m"),
            ),
            notas=(
                "MDSnV 2017: altura de la vegetación en metros sobre el "
                "terreno (resolución original 2,5 m; análisis a 10 m)."
            ),
            fuente="MDSnV_esparraguera.tif (2017, EPSG:25831)",
            codigo="EST-MUP132-VEG-2017",
        ),
    ]


def _plano(
    estudio: Estudio,
    template: str,
    orientacion: str,
    salida_pdf: Path,
    salida_png: Path,
) -> cc.CartoMap:
    return cc.CartoMap(
        salida=str(salida_pdf),
        salida_png=str(salida_png),
        titulo=estudio.titulo,
        subtitulo=estudio.subtitulo,
        empresa="Estudio",
        autor="Estudio · Cartografía Aplicada",
        estilo=_estilo_estudio(),
        leyenda=estudio.leyenda,
        datos=list(estudio.datos),
        notas=estudio.notas,
        fuente_datos=estudio.fuente,
        codigo_plano=estudio.codigo,
        version="1.0",
        logo=str(LOGO),
        layout=template,
        formato="A4",
        orientacion=orientacion,
        capas_principales=None,
        capas_situacion=None,
        cache_dir=str(EXAMPLES / ".cache"),
        crs=CRS_TARGET,
        escala_situacion=8_000_000,
        lang="ES",
        dpi=DPI,
    )


def _indice(out: Path, estudios: list[Estudio], meta: dict) -> None:
    lineas = [
        "# Suite Esparraguera · MUP Nº 132",
        "",
        "Mapas A4 en español con identidad Estudio en variantes normalizada "
        "y póster (horizontal y vertical).",
        "",
        "## Estudios",
        "",
    ]
    for estudio in estudios:
        lineas.append(f"- **{estudio.clave}**: {estudio.titulo}")
    lineas += [
        "",
        "## Datos",
        "",
        "- Límite MUP Nº 132: `examples/data/esparraguera.geojson` (199,88 ha).",
        f"- Sentinel-2 L2A: escena `{meta['scene_id']}` del "
        f"{meta['date_short']} (sin nubes en el ámbito).",
        "- MDT: `examples/data/MDT_esparraguera.tif` (2 m, EPSG:25831).",
        "- MDSnV 2017: `examples/data/MDSnV_esparraguera.tif` (2,5 m, "
        "EPSG:25831).",
        "- Mapa principal: PNOA Máxima Actualidad (IGN WMS).",
        "- Mapa de situación: Esri Community Map (ArcGIS, MVT).",
        "",
        "## Variantes por estudio",
        "",
        "- `normalizado_horizontal` (PDF + PNG)",
        "- `normalizado_vertical` (PDF + PNG)",
        "- `poster_horizontal` (PDF + PNG)",
        "- `poster_vertical` (PDF + PNG)",
        "",
    ]
    (out / "LEEME.md").write_text("\n".join(lineas), encoding="utf-8")


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    mup = gpd.read_file(MUP_FILE).to_crs(CRS_TARGET)
    transform, width, height, bounds = _target_grid(mup)
    sentinel_meta = _preparar_sentinel(transform, width, height, bounds)
    _preparar_terreno(transform, width, height)
    estudios = _estudios(mup, sentinel_meta)

    solo = sys.argv[1].strip().lower() if len(sys.argv) > 1 else None
    claves = {e.clave for e in estudios}
    if solo and solo not in claves:
        print(f"Estudio desconocido: {solo}. Usa: {', '.join(sorted(claves))}")
        sys.exit(2)

    total = 0
    for estudio in estudios:
        if solo and estudio.clave != solo:
            continue
        carpeta = OUT / estudio.clave
        carpeta.mkdir(parents=True, exist_ok=True)
        for old in list(carpeta.glob("*.pdf")) + list(carpeta.glob("*.png")):
            old.unlink()
        for variante, template, orientacion in VARIANTS:
            nombre = f"{estudio.clave}_{variante}"
            pdf = carpeta / f"{nombre}.pdf"
            png = carpeta / f"{nombre}.png"
            plano = _plano(estudio, template, orientacion, pdf, png)
            plano.generar()
            total += 1
            print(f"[{total:02d}/28] {pdf.relative_to(ROOT)} + .png")

    _indice(OUT, estudios, sentinel_meta)
    print(f"\nSuite generada en: {OUT} ({total} mapas)")


if __name__ == "__main__":
    main()
