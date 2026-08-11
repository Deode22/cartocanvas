"""CartoMap: configuracion y orquestacion de un plano cartografico.

``CartoMap`` agrupa todo lo configurable (titulos, estilo, CRS, capas base,
leyenda, datos del plano, escala de situacion, layout y salida) y su metodo
``generar()`` ejecuta el pipeline completo:

1. resolver el CRS objetivo (``"auto"`` -> UTM desde los datos),
2. cargar y reproyectar rasters (por banda) y geometrias,
3. calcular escala 1:N y bbox del mapa principal,
4. componer la lamina con el layout JSON elegido,
5. exportar PDF + PNG.
"""

from __future__ import annotations

import datetime
import logging
import math
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

import matplotlib

matplotlib.use("Agg")

import contextily as cx
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, Normalize, to_rgba
from matplotlib.patches import Rectangle
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds
from xyzservices import TileProvider

from . import crs as crs_mod
from .defaults import DPI, ESCALAS, ESCALA_SITUACION_DEFECTO
from .exceptions import CartoCanvasError
from .i18n import formatear, normalizar_idioma, traducir
from .export import exportar
from .grid import reticula_principal, reticula_situacion
from .layout import (
    Layout,
    barra_escala,
    flecha_norte,
    nueva_caja,
    rect_fig,
    texto_fig,
)
from .layers import (
    CapaBase,
    GeometriaDatos,
    RasterDatos,
    _session,
    _zoom_mvt,
    cargar_geometria,
    cargar_raster,
    fetch_wms,
    fetch_xyzvectortiles,
    reproyectar_rgba,
)
from .styles import (
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
    TextoLeyenda,
    filas_leyenda,
)

logger = logging.getLogger(__name__)

# Descarga paralela de teselas XYZ (contextily) y WMS.
_N_CONEXIONES_XYZ = 6
_N_WORKERS_WMS = 4
_TILES_CACHE_DIR: str | None = None


def _configurar_cache_tiles(cache_dir: str | None) -> None:
    """Cache persistente de teselas XYZ (contextily la borra por defecto)."""
    global _TILES_CACHE_DIR
    raiz = cache_dir or os.path.join(
        os.path.expanduser("~"), ".cache", "cartocanvas"
    )
    dir_tiles = os.path.join(raiz, "tiles")
    if dir_tiles == _TILES_CACHE_DIR:
        return
    os.makedirs(dir_tiles, exist_ok=True)
    cx.set_cache_dir(dir_tiles)
    _TILES_CACHE_DIR = dir_tiles


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _ext_mpl(x0: float, y0: float, x1: float, y1: float):
    """Convierte (left, bottom, right, top) a (left, right, bottom, top)."""
    return (x0, x1, y0, y1)


def _union(bounds: tuple | None, b: tuple) -> tuple:
    if bounds is None:
        return b
    return (
        min(bounds[0], b[0]),
        min(bounds[1], b[1]),
        max(bounds[2], b[2]),
        max(bounds[3], b[3]),
    )


def _escala_y_extent(
    bounds, w_mm: float, h_mm: float, holgura: float = 1.10
) -> tuple[int, tuple[float, float, float, float]]:
    """Escala redonda 1:N y bbox centrado con margen ``holgura``."""
    x0, y0, x1, y1 = bounds
    cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
    esc = max(
        (x1 - x0) * holgura / (w_mm / 1000),
        (y1 - y0) * holgura / (h_mm / 1000),
    )
    esc = next(e for e in ESCALAS if e >= esc)
    W, H = esc * w_mm / 1000, esc * h_mm / 1000
    return esc, (cxm - W / 2, cym - H / 2, cxm + W / 2, cym + H / 2)


def _wms_tam(bbox) -> tuple[int, int] | None:
    """Pixeles de una peticion WMS (~1.2 px/m, max 2500 px por lado)."""
    x0, y0, x1, y1 = bbox
    ancho_m, alto_m = x1 - x0, y1 - y0
    if alto_m <= 0 or ancho_m <= 0:
        return None
    return (
        max(1, min(2500, int(ancho_m * 1.2))),
        max(1, min(2500, int(alto_m * 1.2))),
    )


# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------


@dataclass
class Dato:
    """Fila personalizada de 'Datos del plano'."""

    etiqueta: str
    valor: str = ""


@dataclass
class CartoMap:
    """Configuracion completa de un plano cartografico."""

    salida: str = "plano.pdf"
    titulo: str | None = None
    subtitulo: str | None = None
    empresa: str | None = None
    estilo: Estilo = field(default_factory=Estilo)
    crs: object = "auto"
    capas_principales: list | None = None
    capas_situacion: list | None = None
    escala_situacion: int = ESCALA_SITUACION_DEFECTO
    leyenda: Leyenda | None = None
    datos: list[Dato] = field(default_factory=list)
    layout: str = "a4_landscape"
    dpi: int = DPI
    lang: str = "EN"
    cache_dir: str | None = None
    area_km2: float | None = None
    sesion: Any = None

    # resultados (se rellenan tras generar)
    escala: int = 0
    crs_objetivo: Any = None
    ext: tuple[float, float, float, float] = ()
    area_calculada: float | None = None
    marcador_centro: bool = True
    _n_datos: int = 0
    _n_leyenda: int = 0

    # -- capas base ----------------------------------------------------------

    def _capas(self, lista: list | None, tipo: str) -> list[CapaBase]:
        if lista is None:
            if tipo == "principal":
                return CapaBase.por_defecto_principales()
            return CapaBase.por_defecto_situacion()
        return [c if isinstance(c, CapaBase) else CapaBase.from_dict(c)
                for c in lista]

    # -- resolucion de CRS ---------------------------------------------------

    def _resolver_crs(self, entradas: list) -> None:
        for entrada in entradas:
            ref = self._scan(entrada)
            if ref is not None:
                crs_origen, bounds_origen = ref
                objetivo = crs_mod.resolve_crs(
                    self.crs, bounds_origen, crs_origen
                )
                self.crs_objetivo = objetivo
                return
        raise CartoCanvasError("No se pudo resolver el CRS objetivo")

    @staticmethod
    def _scan(entrada) -> tuple | None:
        if isinstance(entrada, (RasterRampa, RasterPaleta)):
            import rasterio

            with rasterio.open(entrada.archivo) as src:
                if src.crs is None:
                    raise CartoCanvasError(
                        f"El raster {entrada.archivo} no tiene CRS"
                    )
                return (
                    src.crs,
                    (src.bounds.left, src.bounds.bottom,
                     src.bounds.right, src.bounds.top),
                )
        if isinstance(entrada, Geometria):
            from .layers import _a_gdf

            gdf = _a_gdf(entrada.fuente)
            if gdf.crs is None:
                raise CartoCanvasError(
                    "La geometria necesita CRS (to_crs() o ruta con CRS)"
                )
            return gdf.crs, tuple(gdf.total_bounds)
        return None

    # -- pipeline ------------------------------------------------------------

    def generar(self) -> str:
        """Genera el plano y devuelve la ruta del PDF."""
        self.lang = normalizar_idioma(self.lang)
        leyenda = self.leyenda or Leyenda()
        entradas = [
            e for e in leyenda.entradas
            if isinstance(e, (RasterRampa, RasterPaleta, Geometria))
        ]
        if not entradas:
            raise CartoCanvasError(
                "La leyenda no contiene capas de datos (raster o geometria)"
            )

        self._resolver_crs(entradas)
        crs_obj = self.crs_objetivo

        # Cargar capas de datos al CRS objetivo
        rasters: list[RasterDatos] = []
        geometrias: list[GeometriaDatos] = []
        for e in entradas:
            if isinstance(e, (RasterRampa, RasterPaleta)):
                rasters.append(cargar_raster(e, crs_obj))
            else:
                geometrias.append(cargar_geometria(e, crs_obj))

        bounds_todo = None
        for rd in rasters:
            bounds_todo = _union(bounds_todo, rd.bounds)
        for gd in geometrias:
            bounds_todo = _union(bounds_todo, gd.bounds)

        layout = Layout.cargar(self.layout)
        x0m, y0m, x1m, y1m = layout.zona_mm("mapa_principal")
        w_mm, h_mm = x1m - x0m, y1m - y0m

        escala, ext = _escala_y_extent(bounds_todo, w_mm, h_mm)
        self.escala = escala
        self.ext = ext

        # Area (del primer raster, salvo override)
        area = self.area_km2
        if area is None and rasters:
            area = rasters[0].area_km2
        self.area_calculada = area
        self._autofill_superficie(area)

        fig = self._componer(
            layout, rasters, geometrias, crs_obj, ext, escala, area, leyenda
        )
        try:
            return exportar(fig, self.salida, dpi=self.dpi)[0]
        finally:
            plt.close(fig)

    def _autofill_superficie(self, area: float | None) -> None:
        nombres = {"superficie", "area", "surface"}
        for d in self.datos:
            if d.etiqueta.strip().lower() in nombres and not d.valor:
                if area is not None:
                    d.valor = f"{area:.2f} km²"

    def _ext_situacion(self, zona, ext) -> tuple[float, float, float, float]:
        """Extent del mapa de situacion (zona y escala fija)."""
        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        w_in, h_in = zona["w"] - 2, zona["h"] - 7
        W = w_in / 1000 * self.escala_situacion
        H = h_in / 1000 * self.escala_situacion
        return (cx0 - W / 2, cy0 - H / 2, cx0 + W / 2, cy0 + H / 2)

    def _precargar_wms(self, capas_principales, capas_situacion, crs_obj,
                       ext, e2) -> dict:
        """Descarga en paralelo las imagenes WMS de ambos mapas."""
        tareas = [
            (capa, ext) for capa in capas_principales if capa.tipo == "wms"
        ] + [
            (capa, e2) for capa in capas_situacion if capa.tipo == "wms"
        ]
        tareas = [(c, b) for c, b in tareas if _wms_tam(b)]
        if not tareas:
            return {}
        if self.sesion is None:
            self.sesion = _session()
        imagenes: dict[tuple, Any] = {}
        workers = min(_N_WORKERS_WMS, len(tareas))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pendientes = {}
            for capa, bbox in tareas:
                wpx, hpx = _wms_tam(bbox)
                fut = pool.submit(
                    fetch_wms, capa, bbox, crs_obj, wpx, hpx,
                    self.cache_dir, self.sesion,
                )
                pendientes[fut] = (capa, bbox)
            for fut in as_completed(pendientes):
                capa, bbox = pendientes[fut]
                try:
                    imagenes[(id(capa), bbox)] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("WMS no disponible (%s)", exc)
        return imagenes

    # -- composicion ---------------------------------------------------------

    def _componer(self, layout, rasters, geometrias, crs_obj, ext, escala,
                  area, leyenda) -> plt.Figure:
        estilo = self.estilo
        fig = plt.figure(
            figsize=(layout.page_w / 25.4, layout.page_h / 25.4),
            dpi=self.dpi,
        )
        fig.patch.set_facecolor("#FFFFFF")
        fig.cc_layout = layout  # type: ignore[attr-defined]
        plt.rcParams["font.family"] = estilo.fuente_cuerpo

        capas_principales = self._capas(self.capas_principales, "principal")
        capas_situacion = self._capas(self.capas_situacion, "situacion")

        filas = filas_leyenda(leyenda)
        self._n_datos = 3 + len(self.datos)
        self._n_leyenda = len(filas)
        alturas = self._alturas_cajetin(layout)
        filas_cajetin = layout.resolver_cajetin(alturas)
        for fila in filas_cajetin.values():
            if fila.get("titulo"):
                fila["titulo"] = traducir(fila["titulo"], self.lang)
        e2 = self._ext_situacion(filas_cajetin["situacion"], ext)
        imagenes_wms = self._precargar_wms(
            capas_principales, capas_situacion, crs_obj, ext, e2
        )

        self._dibujar_banda_titulo(fig, layout, estilo)

        ax_mapa = layout.fig_axes(fig, *layout.zona_mm("mapa_principal"))
        self._dibujar_mapa_principal(
            fig, ax_mapa, capas_principales, rasters, geometrias,
            crs_obj, ext, estilo, layout, imagenes_wms,
        )

        self._dibujar_cajetin(
            fig, layout, filas_cajetin, crs_obj, ext, escala, area,
            filas, leyenda, capas_situacion, rasters, geometrias, estilo,
            e2, imagenes_wms,
        )
        return fig

    def _alturas_cajetin(self, layout: Layout) -> dict:
        """Altura en mm de las filas 'auto' del cajetin.

        'datos' incluye las 3 filas automaticas (Escala, Proyeccion, Centro)
        mas las personalizadas; 'leyenda' cuenta el total de filas visuales.
        """
        alturas: dict[str, float] = {}
        for fila in layout.cajetin()["filas"]:
            if fila.get("h") != "auto":
                continue
            extra = fila.get("extra", {})
            n = 0
            if fila["id"] == "datos":
                n = self._n_datos
            elif fila["id"] == "leyenda":
                n = self._n_leyenda
            alturas[fila["id"]] = extra.get("cabecera", 10) + n * extra.get(
                "largo_fila", 5.4
            )
        return alturas

    # ------------------------------------------------------------------

    def _dibujar_banda_titulo(self, fig, layout, estilo) -> None:
        titulo = self.titulo
        subtitulo = self.subtitulo
        empresa = self.empresa
        if not (titulo or subtitulo or empresa):
            return
        x0, y0, x1, y1 = layout.zona_mm("banda_titulo")
        rect_fig(fig, x0, y0, x1, y1, fc=estilo.color_corporativo,
                 ec=estilo.color_corporativo, zorder=1)
        yc = (y0 + y1) / 2
        if titulo:
            texto_fig(fig, x0 + 3, y0 + (y1 - y0) * 0.62, titulo,
                      size=13, weight="bold", color="#FFFFFF", ha="left",
                      family=estilo.fuente_titulos)
        if subtitulo:
            texto_fig(fig, x0 + 3, y0 + (y1 - y0) * 0.32, subtitulo,
                      size=7, color="#cdd7ea", ha="left",
                      family=estilo.fuente_cuerpo)
        if empresa:
            texto_fig(fig, x1 - 3, yc + 2, empresa, size=6.5, color="#FFFFFF",
                      ha="right", family=estilo.fuente_cuerpo)
        fecha = datetime.datetime.now().strftime(
            f"{traducir('Fecha:', self.lang)} %d/%m/%Y"
        )
        texto_fig(fig, x1 - 3, yc - 2, fecha, size=6.5, color="#cdd7ea",
                  ha="right", family=estilo.fuente_cuerpo)

    def _basemap_xyz(self, ax, capa: CapaBase, crs_obj, ext,
                     *, zorder: int) -> None:
        """Teselas XYZ con cache persistente y descarga paralela."""
        _configurar_cache_tiles(self.cache_dir)
        src = TileProvider(
            name=capa.nombre or "base",
            url=capa.url,
            attribution=capa.atribucion or "",
            tile_size=256, min_zoom=0, max_zoom=capa.max_zoom,
        )
        x0, y0, x1, y1 = ext
        wl, wb, wr, wt = transform_bounds(crs_obj, "EPSG:3857", x0, y0, x1, y1)
        img, extent_wm = cx.bounds2img(
            wl, wb, wr, wt, source=src, zoom_adjust=capa.zoom_ajuste,
            n_connections=_N_CONEXIONES_XYZ, use_cache=True,
            wait=0, max_retries=2,
        )
        img, extent = cx.warp_tiles(
            img, extent_wm, t_crs=crs_obj, resampling=Resampling.bilinear
        )
        if img.shape[2] == 1:
            img = img[:, :, 0]
        ax.imshow(
            img, extent=(extent[0], extent[1], extent[2], extent[3]),
            interpolation="bilinear", aspect=ax.get_aspect(), zorder=zorder,
        )
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)

    def _basemap_mvt(self, ax, capa: CapaBase, crs_obj, ext,
                     *, zorder: int, w_mm: float, h_mm: float) -> None:
        """Teselas vectoriales MVT con estilo, reproyectadas al CRS objetivo."""
        x0, y0, x1, y1 = ext
        wl, wb, wr, wt = transform_bounds(crs_obj, "EPSG:3857", x0, y0, x1, y1)
        ancho_px = max(1, int(w_mm / 25.4 * self.dpi))
        alto_px = max(1, int(h_mm / 25.4 * self.dpi))
        zoom = _zoom_mvt(capa, (wl, wb, wr, wt), ancho_px, alto_px)
        img, ext_m = fetch_xyzvectortiles(
            capa, (wl, wb, wr, wt), zoom, self.cache_dir, self.sesion
        )
        ex0, ey0, ex1, ey1 = transform_bounds(
            "EPSG:3857", crs_obj, ext_m[0], ext_m[1], ext_m[2], ext_m[3]
        )
        img = reproyectar_rgba(img, "EPSG:3857", ext_m, crs_obj,
                               (ex0, ey0, ex1, ey1))
        ax.imshow(
            img, extent=_ext_mpl(ex0, ey0, ex1, ey1), origin="upper",
            interpolation="bilinear", alpha=capa.opacidad, zorder=zorder,
        )
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)

    def _dibujar_mapa_principal(self, fig, ax, capas, rasters, geometrias,
                                crs_obj, ext, estilo, layout,
                                imagenes_wms=None) -> None:
        ax.set_xlim(ext[0], ext[2])
        ax.set_ylim(ext[1], ext[3])
        ax.set_aspect("equal")
        ax.set_facecolor(estilo.color_fondo)

        for capa in capas:
            if capa.tipo == "xyz":
                try:
                    self._basemap_xyz(ax, capa, crs_obj, ext, zorder=1)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Basemap XYZ no disponible (%s)", exc)
            elif capa.tipo == "xyzvectortiles":
                try:
                    x0m, y0m, x1m, y1m = layout.zona_mm("mapa_principal")
                    self._basemap_mvt(
                        ax, capa, crs_obj, ext, zorder=1,
                        w_mm=x1m - x0m, h_mm=y1m - y0m,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Basemap vectorial no disponible (%s)", exc)
            elif capa.tipo == "wms":
                try:
                    self._dibujar_wms(
                        ax, capa, ext, crs_obj, zorder=2, imagenes=imagenes_wms
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("WMS no disponible (%s)", exc)

        for rd in rasters:
            self._dibujar_raster(ax, rd)

        for gd in geometrias:
            self._dibujar_geometria(ax, gd)

        reticula_principal(ax, ext)
        ax.set_xticks([])
        ax.set_yticks([])

    def _dibujar_wms(self, ax, capa, bbox, crs_obj, *, zorder: int,
                     imagenes=None) -> None:
        img = None
        if imagenes is not None:
            img = imagenes.get((id(capa), bbox))
        if img is None:
            tam = _wms_tam(bbox)
            if tam is None:
                return
            wpx, hpx = tam
            img = fetch_wms(
                capa, bbox, crs_obj, wpx, hpx, self.cache_dir, self.sesion
            )
        ax.imshow(
            img, extent=_ext_mpl(*bbox), origin="upper", zorder=zorder,
            interpolation="bilinear", alpha=capa.opacidad,
        )

    def _dibujar_raster(self, ax, rd: RasterDatos, *, zorder: int = 3) -> None:
        entrada = rd.entrada
        data = np.ma.masked_invalid(rd.data)
        ext = _ext_mpl(*rd.bounds)
        if isinstance(entrada, RasterRampa):
            vmin = entrada.vmin if entrada.vmin is not None else float(
                np.nanmin(rd.data))
            vmax = entrada.vmax if entrada.vmax is not None else float(
                np.nanmax(rd.data))
            ax.imshow(data, extent=ext, origin="upper", cmap=entrada.colormap,
                      norm=Normalize(vmin=vmin, vmax=vmax),
                      alpha=entrada.opacidad, interpolation="nearest",
                      zorder=zorder)
        elif isinstance(entrada, RasterPaleta):
            ultimo = entrada.clases[-1].maximo
            if not math.isfinite(ultimo):
                ultimo = float(np.nanmax(rd.data)) + 1
            bins = [c.minimo for c in entrada.clases] + [ultimo]
            cmap = ListedColormap([c.color for c in entrada.clases])
            norm = BoundaryNorm(bins, cmap.N)
            ax.imshow(data, extent=ext, origin="upper", cmap=cmap, norm=norm,
                      alpha=entrada.opacidad, interpolation="nearest",
                      zorder=zorder)

    def _dibujar_geometria(self, ax, gd: GeometriaDatos, *,
                           zorder: int = 4) -> None:
        e = gd.entrada
        gd.gdf.plot(
            ax=ax, color=e.relleno, edgecolor=e.borde,
            linewidth=e.borde_grosor, alpha=e.opacidad, zorder=zorder,
        )

    # -- cajetin -------------------------------------------------------------

    def _dibujar_cajetin(self, fig, layout, filas_cajetin, crs_obj, ext,
                         escala, area, filas, leyenda, capas_situacion,
                         rasters, geometrias, estilo, e2, imagenes_wms) -> None:
        # 1) Norte + escala (sin borde, centrados verticalmente)
        zona = filas_cajetin["norte_escala"]
        ax = layout.fig_axes(fig, zona["x0"], zona["y0"], zona["x1"], zona["y1"])
        ax.axis("off")
        ax.set_xlim(0, zona["w"])
        ax.set_ylim(0, zona["h"])
        flecha_norte(ax, 4, zona["h"] / 2 - 2.2, s=0.8)
        barra_escala(ax, zona["w"] / 2, zona["h"] / 2 - 0.6, escala)

        # 2) Datos
        self._dibujar_datos(fig, layout, filas_cajetin["datos"], escala,
                            crs_obj, ext, area, estilo)

        # 3) Leyenda
        self._dibujar_leyenda(fig, layout, filas_cajetin["leyenda"],
                              leyenda, filas, estilo)

        # 4) Situacion (mismas capas de datos que el eje principal)
        self._dibujar_situacion(fig, layout, filas_cajetin["situacion"],
                                crs_obj, ext, capas_situacion, rasters,
                                geometrias, estilo, e2, imagenes_wms)

        # 5) Fuentes
        self._dibujar_fuentes(fig, layout, filas_cajetin["fuentes"],
                              capas_situacion, estilo)

    def _dibujar_datos(self, fig, layout, zona, escala, crs_obj, ext, area,
                       estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        lat, lon = crs_mod.latlon_centro(ext, crs_obj)
        lat_s = f"{lat:.4f}° {traducir('N' if lat >= 0 else 'S', self.lang)}"
        lon_s = f"{abs(lon):.4f}° {traducir('E' if lon >= 0 else 'O', self.lang)}"
        filas = [
            (traducir("Escala", self.lang),
             f"1:{escala:,}".replace(",", ".")),
            (traducir("Proyección", self.lang),
             crs_mod.proyeccion_nombre(crs_obj)),
            (traducir("Centro", self.lang), f"{lat_s}   {lon_s}"),
        ] + [(d.etiqueta, d.valor) for d in self.datos]
        h = zona["h"]
        for i, (k, v) in enumerate(filas):
            yy = h - 9 - i * 4.8
            ax.text(3, yy, k, fontsize=6, fontweight="bold", va="center",
                    family=estilo.fuente_cuerpo)
            ax.text(zona["w"] - 3, yy, v, fontsize=6, va="center",
                    ha="right", family=estilo.fuente_cuerpo)
            if i < len(filas) - 1:
                ax.plot([2, zona["w"] - 2], [yy - 2.4] * 2,
                        color=estilo.color_linea, lw=0.4)

    def _dibujar_leyenda(self, fig, layout, zona, leyenda, filas, estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        h = zona["h"]
        for i, fila in enumerate(filas):
            yy = h - 9.5 - i * 5.4
            if fila["tipo"] == "clase":
                ax.add_patch(Rectangle((3, yy - 1.6), 5, 3.4, fc=fila["color"],
                                       ec="k", lw=0.4))
                ax.text(10.5, yy, fila["rango"], fontsize=6, va="center",
                        weight="bold", family=estilo.fuente_cuerpo)
                ax.text(zona["w"] - 3, yy, fila["etiqueta"], fontsize=6,
                        va="center", ha="right", style="italic",
                        color=estilo.color_muted, family=estilo.fuente_cuerpo)
            elif fila["tipo"] == "gradiente":
                self._barra_gradiente(ax, 3, yy - 1.6, 8, 3.4,
                                      fila["colormap"])
                if fila["rango"]:
                    ax.text(12.5, yy, fila["rango"], fontsize=6, va="center",
                            weight="bold", family=estilo.fuente_cuerpo)
                    tx = 12.5 + len(fila["rango"]) * 2.0
                else:
                    tx = 10.5
                ax.text(zona["w"] - 3, yy, fila["etiqueta"], fontsize=6,
                        va="center", ha="right", style="italic",
                        color=estilo.color_muted, family=estilo.fuente_cuerpo)
            elif fila["tipo"] == "color":
                ax.add_patch(Rectangle((3, yy - 1.6), 5, 3.4,
                                       fc=fila["relleno"], ec=fila["borde"],
                                       lw=0.5))
                ax.text(10.5, yy, fila["etiqueta"], fontsize=6, va="center",
                        family=estilo.fuente_cuerpo)
            elif fila["tipo"] == "texto":
                ax.text(3, yy, fila["etiqueta"], fontsize=6, va="center",
                        color=fila["color"] or estilo.color_texto,
                        family=estilo.fuente_cuerpo)

    @staticmethod
    def _barra_gradiente(ax, x: float, y: float, w: float, h: float,
                         colormap: str) -> None:
        cmap = plt.get_cmap(colormap)
        n = 24
        for i in range(n):
            ax.add_patch(
                Rectangle((x + i * w / n, y), w / n + 0.01, h,
                          fc=cmap(i / (n - 1)), ec="none")
            )
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec="k", lw=0.4))

    def _dibujar_situacion(self, fig, layout, zona, crs_obj, ext,
                           capas_situacion, rasters, geometrias, estilo,
                           e2=None, imagenes_wms=None) -> None:
        zona_tit = dict(zona)
        if zona_tit.get("titulo"):
            zona_tit["titulo"] = formatear(
                zona_tit["titulo"], self.lang, escala=self.escala_situacion
            )
        nueva_caja(fig, layout, zona_tit, estilo=estilo)

        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        if e2 is None:
            e2 = self._ext_situacion(zona, ext)

        ax = layout.fig_axes(fig, zona["x0"] + 1, zona["y0"] + 1,
                             zona["x1"] - 1, zona["y1"] - 6)
        ax.set_xlim(e2[0], e2[2])
        ax.set_ylim(e2[1], e2[3])
        ax.set_aspect("equal")
        ax.set_facecolor(estilo.color_fondo)

        for capa in capas_situacion:
            if capa.tipo == "xyz":
                try:
                    self._basemap_xyz(ax, capa, crs_obj, e2, zorder=1)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Relief del localizador no disponible (%s)",
                                   exc)
            elif capa.tipo == "xyzvectortiles":
                try:
                    self._basemap_mvt(
                        ax, capa, crs_obj, e2, zorder=1,
                        w_mm=zona["w"] - 2, h_mm=zona["h"] - 7,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Basemap vectorial del localizador no disponible (%s)",
                        exc,
                    )
            elif capa.tipo == "wms":
                try:
                    self._dibujar_wms(
                        ax, capa, e2, crs_obj, zorder=3,
                        imagenes=imagenes_wms,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("WMS del localizador no disponible (%s)",
                                   exc)

        # Mismas capas de datos que el eje principal
        for rd in rasters:
            self._dibujar_raster(ax, rd, zorder=4)
        for gd in geometrias:
            self._dibujar_geometria(ax, gd, zorder=5)

        reticula_situacion(ax, e2)
        if self.marcador_centro:
            ax.plot(cx0, cy0, "s", ms=5.5,
                    mfc=to_rgba(estilo.color_marcador, 0.4),
                    mec="none", zorder=8)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_linewidth(0.5)
            sp.set_color(estilo.color_grilla)

    def _dibujar_fuentes(self, fig, layout, zona, capas_situacion,
                         estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        atribuciones: list[str] = []
        for capa in self._capas(self.capas_principales, "principal") + capas_situacion:
            texto = capa.texto_atribucion
            if texto and texto not in atribuciones:
                atribuciones.append(texto)
        texto = " · ".join(atribuciones) if atribuciones else \
            "Sin capas base"
        ax.text(zona["w"] / 2, 3, texto, ha="center", va="center",
                fontsize=4.6, color=estilo.color_muted,
                family=estilo.fuente_cuerpo)
