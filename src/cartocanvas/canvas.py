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
from .defaults import (
    DPI,
    ESCALA_SITUACION_DEFECTO,
    ESCALAS,
    HAIRLINE_PT,
    PANEL_PADDING_MM,
    ROW_MM,
    TYPE_BODY_PT,
    TYPE_CAPTION_PT,
    TYPE_SUBTITLE_PT,
    TYPE_TITLE_PT,
)
from .exceptions import CartoCanvasError, LayoutError
from .export import exportar
from .grid import reticula_principal, reticula_situacion
from .i18n import formatear, formatear_entero, normalizar_idioma, traducir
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
from .layout import (
    Layout,
    ajustar_texto,
    ancho_texto_mm,
    barra_escala,
    flecha_norte,
    nueva_caja,
    rect_fig,
    texto_fig,
)
from .styles import (
    Estilo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
    descripcion_visible,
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
    for e in ESCALAS:
        if e >= esc:
            esc = e
            break
    else:
        raise CartoCanvasError(
            f"El area solicitada requiere una escala mayor de 1:{max(ESCALAS)}; "
            "reduce el extent de los datos o usa un formato mas grande (A3)."
        )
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


@dataclass(frozen=True)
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
    layout: str = "default"
    formato: str = "A4"
    dpi: int = DPI
    lang: str = "EN"
    cache_dir: str | None = None
    area_km2: float | None = None
    sesion: Any = None

    # resultados (se rellenan tras generar)
    escala: int = 0
    crs_objetivo: Any = None
    ext: tuple[float, ...] = ()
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

        layout = Layout.cargar(self.layout, self.formato)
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
            return exportar(
                fig, self.salida, dpi=self.dpi,
                facecolor=self.estilo.color_papel,
            )[0]
        finally:
            plt.close(fig)

    def _autofill_superficie(self, area: float | None) -> None:
        nombres = {"superficie", "area", "surface"}
        nuevos = []
        for d in self.datos:
            if d.etiqueta.strip().lower() in nombres and not d.valor:
                nuevos.append(
                    Dato(d.etiqueta, f"{area:.2f} km²" if area is not None else "")
                )
            else:
                nuevos.append(d)
        self.datos = nuevos

    def _ext_situacion(
        self, zona, ext, layout: Layout | None = None
    ) -> tuple[float, float, float, float]:
        """Extent del mapa de situacion (zona y escala fija).

        The extent uses the same inner rectangle as ``_dibujar_situacion``
        (panel padding + header) so the locator aspect never letterboxes.
        """
        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        pad = layout.mm(PANEL_PADDING_MM * 0.5) if layout else 1.0
        cab = layout.cabecera_mm if layout else 6.0
        w_in = max(1.0, zona["w"] - 2 * pad)
        h_in = max(1.0, zona["h"] - cab - 1.5 * pad)
        W = w_in / 1000 * self.escala_situacion
        H = h_in / 1000 * self.escala_situacion
        return (cx0 - W / 2, cy0 - H / 2, cx0 + W / 2, cy0 + H / 2)

    def _precargar_wms(self, capas_principales, capas_situacion, crs_obj,
                       ext, e2) -> dict:
        """Descarga en paralelo las imagenes WMS de ambos mapas."""
        tareas = [
            (capa, ext) for capa in capas_principales if capa.tipo == "wms"
        ]
        if e2 is not None:
            tareas += [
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
                tam = _wms_tam(bbox)
                if tam is None:
                    continue
                wpx, hpx = tam
                fut = pool.submit(
                    fetch_wms, capa, bbox, crs_obj, wpx, hpx,
                    self.cache_dir, self.sesion,
                )
                pendientes[fut] = (capa, bbox)
            for fut in as_completed(pendientes):
                capa, bbox = pendientes[fut]
                try:
                    imagenes[(id(capa), bbox)] = fut.result()
                except Exception as exc:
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
        fig.patch.set_facecolor(estilo.color_papel)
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
        e2 = (
            self._ext_situacion(filas_cajetin["situacion"], ext, layout)
            if "situacion" in filas_cajetin
            else None
        )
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

    @staticmethod
    def _metricas_fila(layout: Layout, fila: dict) -> tuple[float, float]:
        """Return ``(inicio, paso)`` in mm for a data/legend row.

        ``inicio`` is the distance from the panel top to the first baseline;
        ``paso`` is the row pitch. Layout JSON values already use mm, while
        style-generated layouts are scaled by ``factor_formato`` upstream.
        """
        extra = fila.get("extra", {})
        inicio = float(
            extra.get("inicio", layout.cabecera_mm + layout.mm(PANEL_PADDING_MM))
        )
        paso = float(extra.get("largo_fila", layout.mm(ROW_MM)))
        if paso <= 0:
            raise LayoutError(
                f"La fila '{fila.get('id', '?')}' tiene un 'largo_fila' "
                f"invalido: {paso!r}"
            )
        return inicio, paso

    def _altura_auto(self, layout: Layout, fila: dict, n: int) -> float:
        """Height in mm for an auto row with ``n`` visual rows."""
        inicio, paso = self._metricas_fila(layout, fila)
        altura = inicio + max(0, n - 1) * paso + max(
            layout.mm(3.5), paso * 0.55
        )
        max_alto = fila.get("extra", {}).get("max_alto")
        if max_alto is not None:
            altura = min(altura, float(max_alto))
        return altura

    def _alturas_cajetin(self, layout: Layout) -> dict:
        """Altura en mm de las filas 'auto' del cajetin.

        'datos' incluye las 3 filas automaticas (Escala, Proyeccion, Centro)
        mas las personalizadas; 'leyenda' cuenta el total de filas visuales.
        Los valores de ``extra`` (``inicio``/``largo_fila``/``max_alto``)
        deben coincidir con los que usan ``_dibujar_datos`` y
        ``_dibujar_leyenda``.
        """
        alturas: dict[str, float] = {}
        for fila in layout.cajetin()["filas"]:
            if fila.get("h") != "auto":
                continue
            if fila["id"] == "datos":
                alturas[fila["id"]] = self._altura_auto(
                    layout, fila, self._n_datos
                )
            elif fila["id"] == "leyenda":
                alturas[fila["id"]] = self._altura_auto(
                    layout, fila, self._n_leyenda
                )
        return alturas

    # ------------------------------------------------------------------

    def _dibujar_banda_titulo(self, fig, layout, estilo) -> None:
        zona = layout.zonas.get("banda_titulo")
        if not zona:
            logger.warning(
                "El layout no define 'banda_titulo'; se omite la banda de "
                "titulo."
            )
            return
        titulo = self.titulo
        subtitulo = self.subtitulo
        empresa = self.empresa
        if not (titulo or subtitulo or empresa):
            return
        x0, y0 = zona["x"], zona["y"]
        x1, y1 = x0 + zona["w"], y0 + zona["h"]
        ancho = x1 - x0
        rect_fig(fig, x0, y0, x1, y1, fc=estilo.color_corporativo,
                 ec=estilo.color_corporativo, zorder=1)
        pad_x = layout.mm(PANEL_PADDING_MM)
        # A 14 pt title + 8 pt subtitle needs ~7.8 mm of ink. In a 12 mm band
        # the vertical pads must be tighter than the horizontal ones so the
        # two blocks never collide.
        pad_top = layout.mm(1.8)
        pad_bottom = layout.mm(1.2)
        # Reserve 60 % for title/subtitle and 30 % for company/date, leaving
        # a guaranteed gutter so the two blocks can never collide.
        ancho_izq = max(1.0, ancho * 0.60 - pad_x)
        ancho_der = max(1.0, ancho * 0.30)

        if titulo:
            ajustado = ajustar_texto(
                titulo, ancho_izq, layout.pt(TYPE_TITLE_PT),
                estilo.fuente_titulos, weight="bold",
                min_size=layout.pt(8.0),
            )
            texto_fig(fig, x0 + pad_x, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold", color="#FFFFFF",
                      ha="left", va="top", family=estilo.fuente_titulos)
        if subtitulo:
            ajustado = ajustar_texto(
                subtitulo, ancho_izq, layout.pt(TYPE_SUBTITLE_PT),
                estilo.fuente_cuerpo, min_size=layout.pt(5.0),
            )
            texto_fig(fig, x0 + pad_x, y0 + pad_bottom, str(ajustado),
                      size=ajustado.size, color="#d7e0f0", ha="left",
                      va="bottom", family=estilo.fuente_cuerpo)
        if empresa:
            ajustado = ajustar_texto(
                empresa, ancho_der, layout.pt(7.5), estilo.fuente_cuerpo,
                weight="bold", min_size=layout.pt(5.0),
            )
            texto_fig(fig, x1 - pad_x, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold", color="#FFFFFF",
                      ha="right", va="top", family=estilo.fuente_cuerpo)
        fecha = datetime.datetime.now(datetime.timezone.utc).strftime(
            f"{traducir('Fecha:', self.lang)} %d/%m/%Y"
        )
        ajustado = ajustar_texto(
            fecha, ancho_der, layout.pt(6.0), estilo.fuente_cuerpo,
            min_size=layout.pt(4.5),
        )
        texto_fig(fig, x1 - pad_x, y0 + pad_bottom, str(ajustado),
                  size=ajustado.size, color="#d7e0f0", ha="right",
                  va="bottom", family=estilo.fuente_cuerpo)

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
                except Exception as exc:
                    logger.warning("Basemap XYZ no disponible (%s)", exc)
            elif capa.tipo == "xyzvectortiles":
                try:
                    x0m, y0m, x1m, y1m = layout.zona_mm("mapa_principal")
                    self._basemap_mvt(
                        ax, capa, crs_obj, ext, zorder=1,
                        w_mm=x1m - x0m, h_mm=y1m - y0m,
                    )
                except Exception as exc:
                    logger.warning("Basemap vectorial no disponible (%s)", exc)
            elif capa.tipo == "wms":
                try:
                    self._dibujar_wms(
                        ax, capa, ext, crs_obj, zorder=2, imagenes=imagenes_wms
                    )
                except Exception as exc:
                    logger.warning("WMS no disponible (%s)", exc)

        for rd in rasters:
            self._dibujar_raster(ax, rd)

        for gd in geometrias:
            self._dibujar_geometria(ax, gd)

        reticula_principal(ax, ext, factor=layout.factor_tipografico)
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

    def _elevar_cajetin(self, fig, layout, filas, estilo) -> None:
        """Draw one shadow and one background behind a floating cartouche.

        Per-row shadows make a floating panel look like a stack of cards. For
        poster layouts we instead elevate the cartouche as a single object and
        fill the gaps between rows with the panel colour.
        """
        if not filas:
            return
        x0 = min(f["x0"] for f in filas.values())
        y0 = min(f["y0"] for f in filas.values())
        x1 = max(f["x1"] for f in filas.values())
        y1 = max(f["y1"] for f in filas.values())
        offset = layout.mm(1.2)
        fig.patches.append(
            Rectangle(
                ((x0 + offset) / layout.page_w,
                 (y0 - offset) / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=estilo.color_texto,
                edgecolor="none",
                alpha=0.08,
                zorder=0.8,
            )
        )
        fig.patches.append(
            Rectangle(
                (x0 / layout.page_w, y0 / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=estilo.color_panel,
                edgecolor="none",
                zorder=0.9,
            )
        )

    def _dibujar_cajetin(self, fig, layout, filas_cajetin, crs_obj, ext,
                         escala, area, filas, leyenda, capas_situacion,
                         rasters, geometrias, estilo, e2, imagenes_wms) -> None:
        if layout.cajetin().get("sombra"):
            self._elevar_cajetin(fig, layout, filas_cajetin, estilo)

        # 1) Norte + escala: a real panel so fondo/borde/header are honoured.
        if "norte_escala" in filas_cajetin:
            zona = filas_cajetin["norte_escala"]
            ax = nueva_caja(fig, layout, zona, estilo=estilo)
            factor = layout.factor_tipografico
            pad = layout.mm(PANEL_PADDING_MM)
            alto = zona["h"]
            # The arrow occupies ~7 mm + N label; keep it inside the panel.
            y_flecha = max(0.4 * factor, (alto - 7.0 * factor) / 2)
            flecha_norte(ax, pad + 3.0 * factor, y_flecha, s=1.0,
                         factor=factor)
            x_barra = pad + 11.0 * factor
            ancho_barra = max(10.0, zona["w"] - x_barra - pad)
            y_barra = max(3.0 * factor, alto * 0.52 - 0.8 * factor)
            barra_escala(
                ax, x_barra, y_barra, escala, izquierda=True,
                ancho_max_mm=ancho_barra, factor=factor, lang=self.lang,
            )

        # 2) Datos
        if "datos" in filas_cajetin:
            self._dibujar_datos(fig, layout, filas_cajetin["datos"], escala,
                                crs_obj, ext, area, estilo)

        # 3) Leyenda
        if "leyenda" in filas_cajetin:
            self._dibujar_leyenda(fig, layout, filas_cajetin["leyenda"],
                                  leyenda, filas, estilo)

        # 4) Situacion (mismas capas de datos que el eje principal)
        if "situacion" in filas_cajetin:
            self._dibujar_situacion(fig, layout, filas_cajetin["situacion"],
                                    crs_obj, ext, capas_situacion, rasters,
                                    geometrias, estilo, e2, imagenes_wms)

        # 5) Fuentes
        if "fuentes" in filas_cajetin:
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
             f"1:{formatear_entero(escala, self.lang)}"),
            (traducir("Proyección", self.lang),
             crs_mod.proyeccion_nombre(crs_obj)),
            (traducir("Centro", self.lang), f"{lat_s}   {lon_s}"),
        ] + [(d.etiqueta, d.valor) for d in self.datos]

        pad = layout.mm(PANEL_PADDING_MM)
        inicio, paso = self._metricas_fila(layout, zona)
        h = zona["h"]
        n = len(filas)
        # Shrink the row pitch to protect the panel from overflow. If even the
        # minimum comfortable pitch does not fit, fail loudly instead of
        # drawing text over the border.
        disponible = h - inicio - pad
        if n > 1:
            paso_max = disponible / (n - 1)
            # Shrink an over-long list, but let a short panel breathe by up to
            # 40 % instead of leaving a hole under the last row.
            paso = min(paso_max, paso * 1.4)
        if paso < layout.mm(3.0):
            raise LayoutError(
                f"La fila 'datos' no admite {n} filas en {h:.1f} mm; "
                "aumenta la altura o reduce los datos del plano."
            )

        tam = layout.pt(TYPE_BODY_PT)
        y_primera = h - inicio
        for i, (k, v) in enumerate(filas):
            yy = y_primera - i * paso
            if yy < pad - 1e-6:
                raise LayoutError(
                    f"La fila 'datos' desborda su panel en el layout "
                    f"'{self.layout}'."
                )
            etiqueta = ajustar_texto(
                k, max(5.0, zona["w"] * 0.42), tam, estilo.fuente_cuerpo,
                weight="bold", min_size=layout.pt(4.2),
            )
            ancho_etiqueta = ancho_texto_mm(
                str(etiqueta), etiqueta.size, estilo.fuente_cuerpo,
                weight="bold",
            )
            hueco = layout.mm(2.0)
            ancho_valor = max(
                4.0, zona["w"] - 2 * pad - ancho_etiqueta - hueco
            )
            valor = ajustar_texto(
                v, ancho_valor, tam, estilo.fuente_cuerpo,
                min_size=layout.pt(4.2),
            )
            ax.text(
                pad, yy, str(etiqueta), fontsize=etiqueta.size,
                fontweight="bold", va="center", color=estilo.color_muted,
                family=estilo.fuente_cuerpo, clip_on=True,
            )
            ax.text(
                zona["w"] - pad, yy, str(valor), fontsize=valor.size,
                va="center", ha="right", color=estilo.color_texto,
                family=estilo.fuente_cuerpo, clip_on=True,
            )
            if i < n - 1:
                ax.plot(
                    [pad * 0.5, zona["w"] - pad * 0.5],
                    [yy - paso / 2] * 2,
                    color=estilo.color_linea, lw=layout.pt(HAIRLINE_PT),
                    clip_on=True,
                )

    def _planificar_leyenda(self, layout, zona, n: int):
        """Return ``(n_cols, rows_per_col, paso, col_w)`` for a legend panel.

        Columns are selected column-major. Up to three columns are allowed;
        beyond that the row pitch is compressed until it would become
        unreadable, at which point a ``LayoutError`` names the layout.
        """
        pad = layout.mm(PANEL_PADDING_MM)
        inicio, paso = self._metricas_fila(layout, zona)
        disponible = zona["h"] - inicio - pad
        if n <= 0:
            return 1, 1, paso, zona["w"] - 2 * pad
        if disponible <= 0:
            raise LayoutError(
                f"La leyenda no tiene altura util ({zona['h']:.1f} mm) en el "
                f"layout '{self.layout}'."
            )
        # The first baseline sits at the top of the content box, so a column
        # fits ``floor(disponible / paso) + 1`` rows, not ``floor(...)``.
        rows_per_col = max(1, math.floor(disponible / paso) + 1)
        n_cols = max(1, math.ceil(n / rows_per_col))
        if n_cols > 3:
            n_cols = 3
            rows_per_col = math.ceil(n / n_cols)
            paso = disponible / rows_per_col
            if paso < layout.mm(3.2):
                raise LayoutError(
                    f"La leyenda con {n} filas no cabe en el layout "
                    f"'{self.layout}' (maximo 3 columnas). Usa una leyenda "
                    "mas compacta o un layout con mas altura."
                )
        gap = layout.mm(2.0)
        col_w = (zona["w"] - 2 * pad - (n_cols - 1) * gap) / n_cols
        if col_w < layout.mm(14.0) and n_cols > 1:
            raise LayoutError(
                f"La leyenda con {n} filas necesita columnas demasiado "
                f"estrechas en el layout '{self.layout}'."
            )
        return n_cols, rows_per_col, paso, col_w

    def _dibujar_leyenda(self, fig, layout, zona, leyenda, filas, estilo) -> None:
        zona_tit = dict(zona)
        titulo_leyenda = (leyenda.titulo or "").strip()
        if not titulo_leyenda or titulo_leyenda.upper() == "LEYENDA":
            titulo_leyenda = zona.get("titulo") or "LEYENDA"
        zona_tit["titulo"] = traducir(titulo_leyenda, self.lang) or titulo_leyenda
        ax = nueva_caja(fig, layout, zona_tit, estilo=estilo)
        if not filas:
            return

        pad = layout.mm(PANEL_PADDING_MM)
        inicio, _ = self._metricas_fila(layout, zona)
        _, rows_per_col, paso, col_w = self._planificar_leyenda(
            layout, zona, len(filas)
        )
        gap = layout.mm(2.0)
        sw = layout.mm(4.5)
        sh = layout.mm(3.0)
        tam = layout.pt(TYPE_BODY_PT)
        for i, fila in enumerate(filas):
            col = i // rows_per_col
            fila_col = i % rows_per_col
            x_col = pad + col * (col_w + gap)
            yy = zona["h"] - inicio - fila_col * paso
            if yy < pad - 1e-6:
                raise LayoutError(
                    f"La leyenda desborda su panel en el layout "
                    f"'{self.layout}'."
                )
            if fila["tipo"] == "clase":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=fila["color"], ec="k",
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True))
                rango = fila.get("rango") or ""
                desc = descripcion_visible(rango, fila.get("etiqueta"))
                self._texto_fila_leyenda(
                    ax, layout, estilo, x_col, yy, col_w, sw, rango, desc, tam,
                )
            elif fila["tipo"] == "gradiente":
                self._barra_gradiente(
                    ax, x_col, yy - sh / 2, sw * 1.7, sh,
                    fila["colormap"], lw=layout.pt(HAIRLINE_PT),
                )
                rango = fila.get("rango") or ""
                desc = descripcion_visible(rango, fila.get("etiqueta"))
                self._texto_fila_leyenda(
                    ax, layout, estilo, x_col, yy, col_w, sw * 1.7, rango,
                    desc, tam,
                )
            elif fila["tipo"] == "color":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=fila["relleno"], ec=fila["borde"],
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True))
                etiqueta = ajustar_texto(
                    fila.get("etiqueta", ""), col_w - sw - gap, tam,
                    estilo.fuente_cuerpo, min_size=layout.pt(4.2),
                )
                ax.text(x_col + sw + gap, yy, str(etiqueta),
                        fontsize=etiqueta.size, va="center",
                        family=estilo.fuente_cuerpo, clip_on=True)
            elif fila["tipo"] == "texto":
                etiqueta = ajustar_texto(
                    fila.get("etiqueta", ""), col_w, tam,
                    estilo.fuente_cuerpo, min_size=layout.pt(4.2),
                )
                ax.text(x_col, yy, str(etiqueta), fontsize=etiqueta.size,
                        va="center", color=fila["color"] or estilo.color_texto,
                        family=estilo.fuente_cuerpo, clip_on=True)

    def _texto_fila_leyenda(
        self, ax, layout, estilo, x_col, yy, col_w, sw, rango, desc, tam
    ) -> None:
        """Draw range on the left and an optional distinct description right."""
        gap = layout.mm(1.8)
        ancho_desc = 0.0
        if desc:
            desc_medido = ancho_texto_mm(desc, tam, estilo.fuente_cuerpo)
            ancho_desc = min(desc_medido, max(0.0, col_w * 0.45))
        reserva_desc = ancho_desc + gap if desc and ancho_desc > 1.0 else 0.0
        ancho_rango = max(3.0, col_w - sw - gap - reserva_desc)
        rango_aj = ajustar_texto(
            rango, ancho_rango, tam, estilo.fuente_cuerpo, weight="bold",
            min_size=layout.pt(4.2),
        )
        ax.text(
            x_col + sw + gap, yy, str(rango_aj), fontsize=rango_aj.size,
            va="center", fontweight="bold", family=estilo.fuente_cuerpo,
            clip_on=True,
        )
        if desc and ancho_desc > 1.0:
            desc_aj = ajustar_texto(
                desc, ancho_desc, tam, estilo.fuente_cuerpo,
                min_size=layout.pt(4.2),
            )
            ax.text(
                x_col + col_w, yy, str(desc_aj), fontsize=desc_aj.size,
                va="center", ha="right", style="italic",
                color=estilo.color_muted, family=estilo.fuente_cuerpo,
                clip_on=True,
            )

    @staticmethod
    def _barra_gradiente(ax, x: float, y: float, w: float, h: float,
                         colormap: str, *, lw: float = 0.4) -> None:
        cmap = plt.get_cmap(colormap)
        n = 24
        for i in range(n):
            ax.add_patch(
                Rectangle((x + i * w / n, y), w / n + 0.01, h,
                          fc=cmap(i / (n - 1)), ec="none")
            )
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec="k", lw=lw))

    def _dibujar_situacion(self, fig, layout, zona, crs_obj, ext,
                           capas_situacion, rasters, geometrias, estilo,
                           e2=None, imagenes_wms=None) -> None:
        zona_tit = dict(zona)
        if zona_tit.get("titulo"):
            escala_str = formatear_entero(self.escala_situacion, self.lang)
            zona_tit["titulo"] = formatear(
                zona_tit["titulo"], self.lang, escala=escala_str
            )
        nueva_caja(fig, layout, zona_tit, estilo=estilo)

        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        if e2 is None:
            e2 = self._ext_situacion(zona, ext, layout)

        pad = layout.mm(PANEL_PADDING_MM * 0.5)
        cab = layout.cabecera_mm
        ix0, iy0 = zona["x0"] + pad, zona["y0"] + pad
        ix1 = zona["x1"] - pad
        iy1 = zona["y1"] - cab - pad * 0.5
        if ix1 <= ix0 or iy1 <= iy0:
            logger.warning("El mapa de situacion no tiene area util.")
            return
        ax = layout.fig_axes(fig, ix0, iy0, ix1, iy1)
        ax.set_zorder(3)
        ax.set_xlim(e2[0], e2[2])
        ax.set_ylim(e2[1], e2[3])
        ax.set_aspect("equal")
        ax.set_facecolor(estilo.color_fondo)

        # Basemaps are optional (and disabled in hermetic tests). Data
        # rasters are intentionally NOT drawn here: at 1:8M they are
        # invisible and expensive to reproject.
        for capa in capas_situacion:
            if capa.tipo == "xyz":
                try:
                    self._basemap_xyz(ax, capa, crs_obj, e2, zorder=1)
                except Exception as exc:
                    logger.warning("Relief del localizador no disponible (%s)",
                                   exc)
            elif capa.tipo == "xyzvectortiles":
                try:
                    self._basemap_mvt(
                        ax, capa, crs_obj, e2, zorder=1,
                        w_mm=ix1 - ix0, h_mm=iy1 - iy0,
                    )
                except Exception as exc:
                    logger.warning(
                        "Basemap vectorial del localizador no disponible (%s)",
                        exc,
                    )
            elif capa.tipo == "wms":
                try:
                    self._dibujar_wms(
                        ax, capa, e2, crs_obj, zorder=2,
                        imagenes=imagenes_wms,
                    )
                except Exception as exc:
                    logger.warning("WMS del localizador no disponible (%s)",
                                   exc)

        # Data geometries: outline / low-alpha fill only.
        factor = layout.factor_tipografico
        for gd in geometrias:
            e = gd.entrada
            try:
                gd.gdf.plot(
                    ax=ax,
                    facecolor=to_rgba(e.relleno, 0.12),
                    edgecolor=e.borde,
                    linewidth=max(0.35, e.borde_grosor * 0.6 * factor),
                    alpha=0.9,
                    zorder=5,
                )
            except Exception as exc:
                logger.warning("Geometria del localizador no disponible (%s)",
                               exc)

        # Study-area rectangle: thin, high-contrast, no fill. At 1:8M a small
        # study area can be sub-pixel, so enforce a 1.8 mm minimum legibility
        # size around its true centre without pretending it is the exact size.
        ancho_px_mm = max(1e-6, ix1 - ix0)
        alto_px_mm = max(1e-6, iy1 - iy0)
        rect_w = max(x1 - x0, 1.8 * factor * (e2[2] - e2[0]) / ancho_px_mm)
        rect_h = max(y1 - y0, 1.8 * factor * (e2[3] - e2[1]) / alto_px_mm)
        ax.add_patch(
            Rectangle(
                (cx0 - rect_w / 2, cy0 - rect_h / 2), rect_w, rect_h,
                fill=False, ec=estilo.color_marcador,
                lw=1.1 * factor, zorder=9, clip_on=True,
            )
        )

        reticula_situacion(ax, e2, factor=factor)
        if self.marcador_centro:
            ax.plot(
                cx0, cy0, "s", ms=5.5 * factor,
                mfc=to_rgba(estilo.color_marcador, 0.35),
                mec=to_rgba(estilo.color_marcador, 0.9),
                mew=0.5 * factor, zorder=10,
            )
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_linewidth(0.8 * factor)
            sp.set_color(estilo.color_grilla)

    def _dibujar_fuentes(self, fig, layout, zona, capas_situacion,
                         estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        atribuciones: list[str] = []
        capas = (
            self._capas(self.capas_principales, "principal")
            + capas_situacion
        )
        for capa in capas:
            texto = capa.texto_atribucion
            if texto and texto not in atribuciones:
                atribuciones.append(texto)
        texto = " · ".join(atribuciones) if atribuciones else \
            "Sin capas base"
        pad = layout.mm(PANEL_PADDING_MM)
        ajustado = ajustar_texto(
            texto, max(5.0, zona["w"] - 2 * pad), layout.pt(TYPE_CAPTION_PT),
            estilo.fuente_cuerpo, min_size=layout.pt(3.6),
        )
        ax.text(
            zona["w"] / 2, zona["h"] / 2, str(ajustado),
            ha="center", va="center", fontsize=ajustado.size,
            color=estilo.color_muted, family=estilo.fuente_cuerpo,
            clip_on=True,
        )
