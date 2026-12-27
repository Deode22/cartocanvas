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
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

import matplotlib

matplotlib.use("Agg")

import contextily as cx
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, Normalize, to_rgba
from matplotlib.patches import FancyBboxPatch, Rectangle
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
from .exceptions import (
    CartoCanvasError,
    GeometryError,
    LayoutError,
    RasterError,
)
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
    _geometria_barra_escala,
    ajustar_texto,
    ancho_texto_mm,
    barra_escala,
    flecha_norte,
    nueva_caja,
    rect_fig,
    texto_fig,
)
from .metrics import envolver_texto
from .styles import (
    Bloques,
    Estilo,
    EstiloTitulo,
    Geometria,
    Leyenda,
    RasterPaleta,
    RasterRampa,
    descripcion_visible,
    filas_leyenda,
)
from .templates import normalizar_orientacion, normalizar_panel_pos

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
    orientacion: str | None = None
    panel_pos: str = "right"
    bloques: object = None
    dpi: int = DPI
    dpi_png: int | None = None
    salida_png: str | None = None
    lang: str = "EN"
    cache_dir: str | None = None
    area_km2: float | None = None
    sesion: Any = None
    # Bloques opcionales / metadatos del cajetin tecnico
    notas: str | None = None
    logo: str | None = None
    fuente_datos: str | None = None
    autor: str | None = None
    aprobador: str | None = None
    tipo_documento: str | None = None
    codigo_plano: str | None = None
    version: str | None = None
    fecha: str | None = None
    margen_encuadernacion: float = 0.0
    # Upgrade normalized/poster layouts to the ISO 5457/7200 sheet variants.
    iso_norm: bool = False
    # Optional override of the title card look; defaults to estilo.estilo_titulo
    estilo_titulo: EstiloTitulo | None = None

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

            try:
                with rasterio.open(entrada.archivo) as src:
                    if src.crs is None:
                        raise RasterError(
                            f"El raster {entrada.archivo} no tiene CRS"
                        )
                    return (
                        src.crs,
                        (src.bounds.left, src.bounds.bottom,
                         src.bounds.right, src.bounds.top),
                    )
            except OSError as exc:
                raise RasterError(
                    f"Raster no encontrado: {entrada.archivo}"
                ) from exc
        if isinstance(entrada, Geometria):
            from .layers import _a_gdf

            gdf = _a_gdf(entrada.fuente)
            if (
                len(gdf) == 0
                or gdf.geometry.isna().all()
                or gdf.geometry.is_empty.all()
            ):
                raise GeometryError(
                    "La geometria esta vacia (sin geometrias validas que "
                    "dibujar)"
                )
            if gdf.crs is None and entrada.crs:
                gdf = gdf.set_crs(entrada.crs, allow_override=True)
            if gdf.crs is None:
                raise GeometryError(
                    "La geometria necesita CRS (pasa un GeoDataFrame con "
                    "CRS, un archivo con CRS o el parametro crs= de Geometria)"
                )
            return gdf.crs, tuple(gdf.total_bounds)
        return None

    # -- pipeline ------------------------------------------------------------

    def generar(self) -> str:
        """Genera el plano y devuelve la ruta del PDF (o del PNG pedido)."""
        self.lang = normalizar_idioma(self.lang)
        bloques = Bloques.desde(self.bloques)
        self.bloques = bloques
        self.orientacion = normalizar_orientacion(self.orientacion)
        self.panel_pos = normalizar_panel_pos(self.panel_pos)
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

        # Area (del primer raster, salvo override) before sizing the content.
        area = self.area_km2
        if area is None and rasters:
            area = rasters[0].area_km2
        self.area_calculada = area
        self._autofill_superficie(area)

        # Measured content drives the responsive layout engine.
        filas = filas_leyenda(leyenda)
        capas_principales = self._capas(self.capas_principales, "principal")
        capas_situacion = self._capas(self.capas_situacion, "situacion")
        contenido = {
            "titulo": self.titulo or "",
            "subtitulo": self.subtitulo or "",
            "empresa": self.empresa or "",
            "fecha": self._fecha_texto(),
            "n_leyenda": len(filas),
            "filas_leyenda": filas,
            "n_datos": self._contar_filas_datos(bloques),
            "notas": self.notas,
            "logo": bool(self.logo or self.empresa),
            "fuentes": self._texto_fuentes(
                capas_principales, capas_situacion
            ),
            "fuente_titulos": self.estilo.fuente_titulos,
            "fuente_cuerpo": self.estilo.fuente_cuerpo,
        }
        layout = Layout.cargar(
            self.layout,
            self.formato,
            orientacion=self.orientacion,
            bloques=bloques,
            contenido=contenido,
            panel_pos=self.panel_pos,
            margen_encuadernacion=self.margen_encuadernacion,
            iso_norm=self.iso_norm,
        )
        self._layout = layout
        x0m, y0m, x1m, y1m = layout.zona_mm("mapa_principal")
        w_mm, h_mm = x1m - x0m, y1m - y0m

        escala, ext = _escala_y_extent(bounds_todo, w_mm, h_mm)
        self.escala = escala
        self.ext = ext

        fig = self._componer(
            layout, rasters, geometrias, crs_obj, ext, escala, area, leyenda
        )
        ruta_pdf, ruta_png = self._rutas_salida()
        meta = {
            "Title": self.titulo or "CartoCanvas",
            "Author": self.empresa or self.autor or "CartoCanvas",
            "Subject": self.subtitulo or "",
            "Creator": "CartoCanvas",
        }
        try:
            exportar(
                fig,
                ruta_pdf,
                dpi=self.dpi,
                dpi_preview=self.dpi_png,
                salida_png=ruta_png,
                facecolor=self.estilo.color_papel,
                metadata=meta,
            )
        finally:
            plt.close(fig)
        if str(self.salida).lower().endswith(".png"):
            return ruta_png
        return ruta_pdf

    def _rutas_salida(self) -> tuple[str, str]:
        salida = str(self.salida)
        if salida.lower().endswith(".png"):
            ruta_png = self.salida_png or salida
            ruta_pdf = os.path.splitext(salida)[0] + ".pdf"
            return ruta_pdf, ruta_png
        ruta_pdf = salida
        ruta_png = self.salida_png or (
            os.path.splitext(salida)[0] + "_preview.png"
        )
        return ruta_pdf, ruta_png

    def _bloques(self) -> Bloques:
        return Bloques.desde(self.bloques)

    def _fecha_texto(self) -> str:
        if self.fecha is not None:
            return str(self.fecha)
        etiqueta = traducir("Fecha:", self.lang)
        hoy = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%d/%m/%Y"
        )
        return f"{etiqueta} {hoy}"

    def _fecha_iso(self) -> str:
        """Issue date in ISO 8601 (YYYY-MM-DD) for ISO 7200 title blocks."""
        if self.fecha is None:
            return datetime.datetime.now(
                datetime.timezone.utc
            ).strftime("%Y-%m-%d")
        texto = str(self.fecha).strip()
        m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", texto)
        if m:
            dia, mes, anio = m.groups()
            return f"{anio}-{int(mes):02d}-{int(dia):02d}"
        return texto

    def _contar_filas_datos(self, bloques: Bloques) -> int:
        del bloques  # scale lives with the scale bar, not in the data table
        n = 2  # projection + center
        n += len(self.datos)
        if self.codigo_plano:
            n += 1
        if self.version:
            n += 1
        if self.autor:
            n += 1
        return n

    def _estilo_titulo_efectivo(self) -> EstiloTitulo:
        """Resolve the title card style (CartoMap override or Estilo token)."""
        if self.estilo_titulo is None:
            return self.estilo.estilo_titulo
        if not isinstance(self.estilo_titulo, EstiloTitulo):
            raise LayoutError("estilo_titulo debe ser un EstiloTitulo")
        return self.estilo_titulo

    def _texto_fuentes(self, capas_principales, capas_situacion) -> str:
        partes: list[str] = []
        if self.fuente_datos:
            etiqueta = traducir("Fuente de datos:", self.lang) or "Fuente:"
            partes.append(f"{etiqueta} {self.fuente_datos}")
        atribuciones: list[str] = []
        for capa in list(capas_principales) + list(capas_situacion):
            texto = capa.texto_atribucion
            if texto and texto not in atribuciones:
                atribuciones.append(texto)
        if atribuciones:
            partes.append(" · ".join(atribuciones))
        return " · ".join(partes)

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
        self._n_datos = self._contar_filas_datos(self._bloques())
        self._n_leyenda = len(filas)
        if "cajetin" in layout.zonas:
            alturas = self._alturas_cajetin(layout)
            filas_cajetin = layout.resolver_cajetin(alturas)
        else:
            filas_cajetin = {}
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

        if "banda_titulo" in layout.zonas:
            self._dibujar_banda_titulo(
                fig, layout, estilo, self._estilo_titulo_efectivo()
            )

        if "panel_lateral" in layout.zonas:
            self._dibujar_panel_lateral(fig, layout, estilo)

        self._dibujar_placa_mapa(fig, layout, estilo)
        ax_mapa = layout.fig_axes(fig, *layout.zona_mm("mapa_principal"))
        ax_mapa.set_zorder(1.6)
        self._dibujar_mapa_principal(
            fig, ax_mapa, capas_principales, rasters, geometrias,
            crs_obj, ext, estilo, layout, imagenes_wms,
        )

        self._dibujar_cajetin(
            fig, layout, filas_cajetin, crs_obj, ext, escala, area,
            filas, leyenda, capas_situacion, estilo, e2, imagenes_wms,
        )
        if layout.iso:
            self._dibujar_iso(fig, layout, crs_obj, ext, escala, estilo)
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
            elif fila["id"] == "notas" and self.notas:
                alturas[fila["id"]] = self._altura_auto(
                    layout, fila, max(1, str(self.notas).count("\n") + 1)
                )
            elif fila["id"] in ("logo", "norte_escala"):
                alturas[fila["id"]] = layout.mm(12.0)
        return alturas

    # ------------------------------------------------------------------

    def _dibujar_placa_mapa(self, fig, layout, estilo) -> None:
        """Optional soft drop shadow and backing plate behind the main map."""
        mx0, my0, mx1, my1 = layout.zona_mm("mapa_principal")
        offset = layout.mm(1.0)
        if getattr(estilo, "sombra_placa", True) and not layout.iso:
            fig.patches.append(
                Rectangle(
                    ((mx0 + offset) / layout.page_w,
                     (my0 - offset) / layout.page_h),
                    (mx1 - mx0) / layout.page_w,
                    (my1 - my0) / layout.page_h,
                    transform=fig.transFigure,
                    facecolor=estilo.color_texto,
                    edgecolor="none",
                    alpha=0.11,
                    zorder=0.45,
                )
            )
        fig.patches.append(
            Rectangle(
                (mx0 / layout.page_w, my0 / layout.page_h),
                (mx1 - mx0) / layout.page_w,
                (my1 - my0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=estilo.color_fondo,
                edgecolor="none",
                zorder=0.55,
            )
        )

    @staticmethod
    def _colores_titulo(estilo, titulo_estilo: EstiloTitulo) -> dict[str, str]:
        """Resolve title colours against the general ``Estilo`` tokens."""
        return {
            "fondo": titulo_estilo.color_fondo or estilo.color_corporativo,
            "acento": titulo_estilo.color_acento or estilo.color_acento,
            "texto": titulo_estilo.color_texto or estilo.color_corporativo,
            "subtitulo": (
                titulo_estilo.color_subtitulo or estilo.color_muted
            ),
            "meta": titulo_estilo.color_meta or estilo.color_muted,
        }

    def _dibujar_fondo_titulo(
        self, fig, layout, x0, y0, x1, y1, estilo,
        titulo_estilo: EstiloTitulo, *, zorder: float = 1.0,
    ) -> dict[str, str]:
        """Draw the shared poster-style title card: translucent tinted
        background and a slim accent side bar."""
        colores = self._colores_titulo(estilo, titulo_estilo)
        rect_fig(
            fig, x0, y0, x1, y1, fc=colores["fondo"], ec="none", zorder=zorder
        )
        fig.patches[-1].set_alpha(float(titulo_estilo.opacidad_fondo))
        if titulo_estilo.mostrar_acento and (x1 - x0) > 0 and (y1 - y0) > 0:
            ancho_acento = min(layout.mm(1.8), (x1 - x0) * 0.06)
            rect_fig(
                fig, x0, y0, x0 + ancho_acento, y1, fc=colores["acento"],
                ec="none", zorder=zorder + 0.1,
            )
        return colores

    def _dibujar_banda_titulo(
        self, fig, layout, estilo,
        titulo_estilo: EstiloTitulo | None = None,
    ) -> None:
        zona = layout.zonas.get("banda_titulo")
        if not zona:
            logger.warning(
                "El layout no define 'banda_titulo'; se omite la banda de "
                "titulo."
            )
            return
        if titulo_estilo is None:
            titulo_estilo = self._estilo_titulo_efectivo()
        if zona.get("estilo") == "panel":
            self._dibujar_titulo_tarjeta(
                fig, layout, zona, estilo, titulo_estilo,
                pad_x=layout.mm(PANEL_PADDING_MM),
            )
            return
        if zona.get("estilo") in ("editorial", "commercial"):
            self._dibujar_titulo_tarjeta(
                fig, layout, zona, estilo, titulo_estilo,
                pad_x=layout.mm(4.2),
            )
            return
        bl = self._bloques()
        titulo = self.titulo if bl.titulo else None
        subtitulo = self.subtitulo if bl.subtitulo else None
        empresa = self.empresa if bl.empresa else None
        if not (titulo or subtitulo or empresa):
            return
        x0, y0 = zona["x"], zona["y"]
        x1, y1 = x0 + zona["w"], y0 + zona["h"]
        ancho = x1 - x0
        colores = self._dibujar_fondo_titulo(
            fig, layout, x0, y0, x1, y1, estilo, titulo_estilo, zorder=1.0
        )
        pad_x = layout.mm(PANEL_PADDING_MM)
        x_text = x0 + pad_x
        pad_top = layout.mm(1.8)
        pad_bottom = layout.mm(1.4)
        tiene_logo_en_cajetin = any(
            f.get("id") == "logo"
            for f in (layout.zonas.get("cajetin") or {}).get("filas", [])
        )
        if (
            bl.logo and (self.logo or self.empresa)
            and not tiene_logo_en_cajetin
            and (y1 - y0) >= layout.mm(8.0)
        ):
            logo_arr = self._logo_array() if self.logo else None
            if logo_arr is not None:
                alto_px, ancho_px = logo_arr.shape[:2]
                box_h = min(layout.mm(8.0), (y1 - y0) * 0.62)
                max_w = min(layout.mm(22.0), ancho * 0.22)
                escala = min(max_w / ancho_px, box_h / alto_px)
                img_w = max(1.0, ancho_px * escala)
                img_h = max(1.0, alto_px * escala)
                my0 = y0 + ((y1 - y0) - img_h) / 2
                ax_logo = fig.add_axes(
                    [
                        x_text / layout.page_w,
                        my0 / layout.page_h,
                        img_w / layout.page_w,
                        img_h / layout.page_h,
                    ],
                    zorder=1.3,
                )
                ax_logo.imshow(
                    logo_arr, aspect="auto", interpolation="lanczos",
                    zorder=3,
                )
                ax_logo.axis("off")
                ax_logo.patch.set_alpha(0.0)
                x_text += img_w + layout.mm(2.2)
            else:
                mono = min(layout.mm(7.0), (y1 - y0) * 0.56)
                my0 = y0 + ((y1 - y0) - mono) / 2
                rr = min(layout.mm(1.1), mono * 0.2)
                fig.patches.append(
                    FancyBboxPatch(
                        ((x_text + rr) / layout.page_w,
                         (my0 + rr) / layout.page_h),
                        (mono - 2 * rr) / layout.page_w,
                        (mono - 2 * rr) / layout.page_h,
                        boxstyle=f"round,pad={rr / layout.page_w}",
                        transform=fig.transFigure,
                        facecolor=to_rgba(colores["texto"], 0.16),
                        edgecolor="none", zorder=1.15,
                    )
                )
                initials = "".join(
                    p[0] for p in (self.empresa or "CC").replace(".", " ").split()
                    if p and p[0].isalnum()
                )[:2].upper() or "CC"
                fig.text(
                    (x_text + mono / 2) / layout.page_w,
                    (my0 + mono / 2) / layout.page_h,
                    initials, ha="center", va="center",
                    fontsize=layout.pt(6.2), fontweight="bold",
                    color=colores["texto"],
                    family=estilo.fuente_titulos, zorder=1.3,
                )
                x_text += mono + layout.mm(1.8)
        ancho_izq = max(1.0, ancho * 0.60 - pad_x)
        ancho_der = max(1.0, ancho * 0.30)
        # Vertical divider between the title block and the metadata block.
        div_x = x1 - pad_x - ancho_der - layout.mm(2.4)
        if div_x > x_text + ancho_izq:
            fig.lines.append(
                plt.Line2D(
                    [div_x / layout.page_w] * 2,
                    [(y0 + layout.mm(2.2)) / layout.page_h,
                     (y1 - layout.mm(2.2)) / layout.page_h],
                    transform=fig.transFigure,
                    color=to_rgba(colores["texto"], 0.22),
                    lw=layout.pt(0.5), zorder=1.2,
                )
            )

        if titulo and subtitulo:
            ajustado = ajustar_texto(
                titulo, ancho_izq, layout.pt(TYPE_TITLE_PT),
                estilo.fuente_titulos, weight="bold",
                min_size=layout.pt(8.0),
            )
            texto_fig(fig, x_text, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colores["texto"],
                      ha="left", va="top", family=estilo.fuente_titulos)
            sub = ajustar_texto(
                subtitulo, ancho_izq, layout.pt(TYPE_SUBTITLE_PT),
                estilo.fuente_cuerpo, min_size=layout.pt(5.0),
            )
            texto_fig(fig, x_text, y0 + pad_bottom, str(sub),
                      size=sub.size, color=colores["subtitulo"],
                      ha="left", va="bottom", family=estilo.fuente_cuerpo)
        elif titulo:
            ajustado = ajustar_texto(
                titulo, ancho_izq, layout.pt(TYPE_TITLE_PT),
                estilo.fuente_titulos, weight="bold",
                min_size=layout.pt(8.0),
            )
            texto_fig(fig, x_text, (y0 + y1) / 2, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colores["texto"],
                      ha="left", va="center", family=estilo.fuente_titulos)
        elif subtitulo:
            ajustado = ajustar_texto(
                subtitulo, ancho_izq, layout.pt(TYPE_TITLE_PT),
                estilo.fuente_cuerpo, min_size=layout.pt(7.0),
            )
            texto_fig(fig, x_text, (y0 + y1) / 2, str(ajustado),
                      size=ajustado.size, color=colores["texto"],
                      ha="left", va="center", family=estilo.fuente_cuerpo)
        if empresa:
            ajustado = ajustar_texto(
                empresa, ancho_der, layout.pt(7.5), estilo.fuente_cuerpo,
                weight="bold", min_size=layout.pt(5.0),
            )
            texto_fig(fig, x1 - pad_x, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colores["texto"],
                      ha="right", va="top", family=estilo.fuente_cuerpo)
        fecha = self._fecha_texto()
        if fecha:
            ajustado = ajustar_texto(
                fecha, ancho_der, layout.pt(6.0), estilo.fuente_cuerpo,
                min_size=layout.pt(4.5),
            )
            texto_fig(fig, x1 - pad_x, y0 + pad_bottom, str(ajustado),
                      size=ajustado.size, color=colores["meta"],
                      ha="right", va="bottom", family=estilo.fuente_cuerpo)

    def _dibujar_titulo_tarjeta(
        self, fig, layout, zona, estilo, titulo_estilo: EstiloTitulo, *,
        pad_x: float,
    ) -> None:
        """Draw a wrapped, poster-style title card with configurable colours."""
        x0, y0 = zona["x"], zona["y"]
        x1, y1 = x0 + zona["w"], y0 + zona["h"]
        colores = self._dibujar_fondo_titulo(
            fig, layout, x0, y0, x1, y1, estilo, titulo_estilo, zorder=1.2
        )
        render = zona.get("render") or {}
        for linea in render.get("lineas", []):
            rol = linea.get("rol", "titulo")
            texto = str(linea["texto"])
            if rol == "titulo":
                color = colores["texto"]
                familia = estilo.fuente_titulos
                weight = "bold"
            elif rol == "kicker":
                texto = traducir(texto, self.lang) or texto
                color = colores["acento"]
                familia = estilo.fuente_cuerpo
                weight = "bold"
            else:
                color = colores["subtitulo"]
                familia = estilo.fuente_cuerpo
                weight = linea.get("weight", "normal")
            y = y1 - linea["y_top"] - linea["h"] / 2
            fig.text(
                (x0 + pad_x) / layout.page_w, y / layout.page_h,
                texto, fontsize=linea["size"],
                fontweight=weight, color=color, ha="left", va="center",
                family=familia, zorder=4,
            )
        meta = render.get("meta")
        if meta:
            y = y1 - meta["y_top"] - meta["h"] / 2
            ancho_in = x1 - x0 - 2 * pad_x
            empresa = meta.get("empresa") or ""
            fecha = meta.get("fecha") or ""
            if empresa:
                ajustada = ajustar_texto(
                    empresa, ancho_in * 0.55, meta["size"],
                    estilo.fuente_cuerpo, weight="bold",
                    min_size=meta["size"] * 0.85,
                )
                fig.text(
                    (x0 + pad_x) / layout.page_w, y / layout.page_h,
                    str(ajustada), fontsize=ajustada.size,
                    fontweight="bold", color=colores["texto"],
                    ha="left", va="center", family=estilo.fuente_cuerpo,
                    zorder=4,
                )
            if fecha:
                ajustada = ajustar_texto(
                    fecha, ancho_in * 0.42, meta["size"],
                    estilo.fuente_cuerpo, min_size=meta["size"] * 0.85,
                )
                fig.text(
                    (x1 - pad_x) / layout.page_w, y / layout.page_h,
                    str(ajustada), fontsize=ajustada.size,
                    color=colores["meta"], ha="right",
                    va="center", family=estilo.fuente_cuerpo, zorder=4,
                )

    def _dibujar_panel_lateral(self, fig, layout, estilo) -> None:
        """Single elevated card behind every sidebar section."""
        zona = layout.zonas.get("panel_lateral")
        if not zona:
            return
        x0, y0 = zona["x"], zona["y"]
        x1, y1 = x0 + zona["w"], y0 + zona["h"]
        offset = layout.mm(1.1)
        fig.patches.append(
            Rectangle(
                ((x0 + offset) / layout.page_w,
                 (y0 - offset) / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=estilo.color_texto,
                edgecolor="none",
                alpha=0.07,
                zorder=0.7,
            )
        )
        fig.patches.append(
            Rectangle(
                (x0 / layout.page_w, y0 / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=estilo.color_panel,
                edgecolor=estilo.color_linea if zona.get("borde", True) else "none",
                linewidth=layout.pt(0.5),
                zorder=0.9,
            )
        )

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

        mx0, my0, mx1, my1 = layout.zona_mm("mapa_principal")
        reticula_principal(
            ax, ext, factor=layout.factor_tipografico,
            ancho_mm=mx1 - mx0, alto_mm=my1 - my0,
        )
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
        if not filas or "panel_lateral" in layout.zonas:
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

    # -- ISO 5457 / ISO 7200 sheet furniture --------------------------------

    @staticmethod
    def _iso_line(fig, layout, x0, y0, x1, y1, *, width_mm: float,
                  color: str, zorder: float = 32) -> None:
        fig.lines.append(
            plt.Line2D(
                [x0 / layout.page_w, x1 / layout.page_w],
                [y0 / layout.page_h, y1 / layout.page_h],
                transform=fig.transFigure,
                color=color,
                lw=width_mm * 72.0 / 25.4,
                solid_capstyle="butt",
                clip_on=False,
                zorder=zorder,
            )
        )

    def _dibujar_iso(self, fig, layout, crs_obj, ext, escala, estilo) -> None:
        """Draw ISO 5457 frame, centring marks, reference grid and ISO 7200
        title block for the ``iso_*`` layout family."""
        del ext
        iso = layout.iso or {}
        tb = iso.get("bloque_titulo")
        if tb:
            self._dibujar_bloque_iso(
                fig, layout, tb, crs_obj, escala, estilo
            )
        marco = iso.get("marco")
        if not marco:
            return
        x0 = float(marco["x"])
        y0 = float(marco["y"])
        x1 = x0 + float(marco["w"])
        y1 = y0 + float(marco["h"])
        color = estilo.color_texto
        frame_lw = 0.7  # ISO 5457 continuous frame line width (mm)
        rect_fig(
            fig, x0, y0, x1, y1, fc="none", ec=color,
            lw=frame_lw * 72.0 / 25.4, zorder=40,
        )
        fig.patches[-1].set_clip_on(False)

        # Centring marks at the symmetry axes of the trimmed sheet: 10 mm
        # beyond the drawing frame, same 0.7 mm line width as the frame.
        mid_x = layout.page_w / 2.0
        mid_y = layout.page_h / 2.0
        self._iso_line(
            fig, layout, mid_x, y1, mid_x, min(layout.page_h, y1 + 10.0),
            width_mm=frame_lw, color=color, zorder=41,
        )
        self._iso_line(
            fig, layout, mid_x, y0, mid_x, max(0.0, y0 - 10.0),
            width_mm=frame_lw, color=color, zorder=41,
        )
        self._iso_line(
            fig, layout, x0, mid_y, max(0.0, x0 - 10.0), mid_y,
            width_mm=frame_lw, color=color, zorder=41,
        )
        self._iso_line(
            fig, layout, x1, mid_y, min(layout.page_w, x1 + 10.0), mid_y,
            width_mm=frame_lw, color=color, zorder=41,
        )

        self._dibujar_cuadricula_iso(
            fig, layout, x0, y0, x1, y1, estilo
        )

    def _dibujar_cuadricula_iso(
        self, fig, layout, x0, y0, x1, y1, estilo
    ) -> None:
        """ISO 5457 reference grid (fields around 50 mm, 3.5 mm labels)."""
        iso = layout.iso or {}
        width = x1 - x0
        height = y1 - y0
        if width <= 0 or height <= 0:
            return
        cols = max(1, math.ceil(width / 50.0))
        rows = max(1, math.ceil(height / 50.0))
        fw = width / cols
        fh = height / rows
        letras = "ABCDEFGHJKLMNPQRSTUVWXYZ"
        color = estilo.color_texto
        # A4 sheets carry grid references on top and right only; larger
        # formats number both horizontal sides and letter both vertical sides.
        solo_a4 = str(iso.get("formato", layout.formato)).upper() == "A4"
        lados_h = ("top",) if solo_a4 else ("top", "bottom")
        lados_v = ("right",) if solo_a4 else ("left", "right")
        fs = 3.5 / 0.72 * 72.0 / 25.4  # 3.5 mm character height
        ticks = 4.0
        tick_lw = 0.35
        z = 42
        for i in range(cols):
            cx = x0 + (i + 0.5) * fw
            texto = str(i + 1)
            if "top" in lados_h:
                fig.text(
                    cx / layout.page_w, (layout.page_h - 5.0) / layout.page_h,
                    texto, ha="center", va="center", fontsize=fs,
                    color=color, family=estilo.fuente_cuerpo, zorder=z,
                )
            if "bottom" in lados_h:
                fig.text(
                    cx / layout.page_w, 5.0 / layout.page_h, texto,
                    ha="center", va="center", fontsize=fs, color=color,
                    family=estilo.fuente_cuerpo, zorder=z,
                )
        for i in range(1, cols):
            tx = x0 + i * fw
            if "top" in lados_h:
                self._iso_line(
                    fig, layout, tx, y1, tx, y1 + ticks,
                    width_mm=tick_lw, color=color, zorder=z,
                )
            if "bottom" in lados_h:
                self._iso_line(
                    fig, layout, tx, y0, tx, y0 - ticks,
                    width_mm=tick_lw, color=color, zorder=z,
                )
        for j in range(rows):
            cy = y1 - (j + 0.5) * fh
            texto = letras[j % len(letras)]
            if "right" in lados_v:
                fig.text(
                    (layout.page_w - 5.0) / layout.page_w,
                    cy / layout.page_h, texto, ha="center", va="center",
                    fontsize=fs, color=color,
                    family=estilo.fuente_cuerpo, zorder=z,
                )
            if "left" in lados_v:
                fig.text(
                    10.0 / layout.page_w, cy / layout.page_h, texto,
                    ha="center", va="center", fontsize=fs, color=color,
                    family=estilo.fuente_cuerpo, zorder=z,
                )
        for j in range(1, rows):
            ty = y0 + j * fh
            if "right" in lados_v:
                self._iso_line(
                    fig, layout, x1, ty, x1 + ticks, ty,
                    width_mm=tick_lw, color=color, zorder=z,
                )
            if "left" in lados_v:
                self._iso_line(
                    fig, layout, x0, ty, x0 - ticks, ty,
                    width_mm=tick_lw, color=color, zorder=z,
                )

    def _dibujar_bloque_iso(
        self, fig, layout, tb, crs_obj, escala, estilo
    ) -> None:
        """Draw an ISO 7200 title block attached to the bottom-right corner."""
        x0, y0 = float(tb["x"]), float(tb["y"])
        w, h = float(tb["w"]), float(tb["h"])
        if w <= 1.0 or h <= 1.0:
            return
        ax = layout.fig_axes(fig, x0, y0, x0 + w, y0 + h)
        ax.set_zorder(36)
        ax.axis("off")
        ax.set_xlim(0.0, w)
        ax.set_ylim(0.0, h)
        ax.patch.set_visible(False)
        color = estilo.color_texto
        muted = estilo.color_muted
        lw_thick = 0.7 * 72.0 / 25.4
        lw_thin = 0.25 * 72.0 / 25.4
        ax.add_patch(
            Rectangle(
                (0.0, 0.0), w, h, fc=estilo.color_panel, ec="none",
                clip_on=False, zorder=-5,
            )
        )

        def _line(xa, ya, xb, yb, lw=lw_thin):
            ax.plot(
                [xa, xb], [ya, yb], color=color, lw=lw,
                solid_capstyle="butt", clip_on=False, zorder=3,
            )

        def _vline(x, ya, yb):
            _line(x, ya, x, yb)

        def _cell(xa, xb, ya, yb, rotulo, valor, *, title=False,
                  bold=False, size=None, family=None):
            if xb - xa < 0.5 or yb - ya < 0.5:
                return
            pad = min(layout.mm(0.9), (xb - xa) * 0.12)
            fam = family or estilo.fuente_cuerpo
            ax.text(
                xa + pad, yb - pad,
                str(traducir(rotulo, self.lang) or rotulo),
                ha="left", va="top", fontsize=layout.pt(3.8),
                color=muted, family=estilo.fuente_cuerpo,
                clip_on=True, zorder=4,
            )
            texto = str(valor if valor not in (None, "") else "—")
            ancho = max(1.0, xb - xa - 2.0 * pad)
            if title:
                lineas = envolver_texto(
                    texto, ancho, layout.pt(8.0), fam, weight="bold",
                    max_lines=2, min_size=layout.pt(5.0),
                )
                if not lineas:
                    return
                total_h = sum(
                    ln.size * 0.3528 * 1.14 for ln in lineas
                )
                y_top = yb - pad - layout.pt(3.8) * 0.3528 * 1.25 - 0.4
                y_cur = max(ya + pad + total_h, y_top)
                for ln in lineas:
                    alto = ln.size * 0.3528 * 1.14
                    ax.text(
                        xa + pad, y_cur - alto / 2.0, str(ln),
                        ha="left", va="center", fontsize=ln.size,
                        fontweight="bold", color=color, family=fam,
                        clip_on=True, zorder=4,
                    )
                    y_cur -= alto
                return
            val_size = size or layout.pt(5.8)
            ajustado = ajustar_texto(
                texto, ancho, val_size, fam,
                weight="bold" if bold else "normal",
                min_size=layout.pt(3.4),
            )
            y_val = ya + max(layout.mm(1.0), (yb - ya) * 0.30)
            ax.text(
                xa + pad, y_val, str(ajustado), ha="left", va="center",
                fontsize=ajustado.size,
                fontweight="bold" if bold else "normal",
                color=color, family=fam, clip_on=True, zorder=4,
            )

        propietario = self.empresa or self.autor or "CartoCanvas"
        creador = self.autor or self.empresa or "CartoCanvas"
        aprobador = (
            self.aprobador or self.autor or self.empresa or "CartoCanvas"
        )
        tipo = self.tipo_documento or traducir(
            "PLANO CARTOGRÁFICO", self.lang
        ) or "CARTOGRAPHIC PLAN"
        proyeccion = (
            crs_mod.proyeccion_nombre(crs_obj) if crs_obj is not None else "—"
        )
        escala_txt = f"1:{formatear_entero(escala, self.lang)}"
        if layout.orientacion == "apaisado":
            orient_txt = "Landscape" if self.lang == "EN" else "Apaisado"
        else:
            orient_txt = "Portrait" if self.lang == "EN" else "Vertical"
        papel = f"{layout.formato} · {orient_txt}"

        # Row heights: title, ownership, identifying, administrative.
        h1 = h * 0.30
        h2 = h * 0.24
        h3 = h * 0.23
        y_a = h
        y_b = y_a - h1
        y_c = y_b - h2
        y_d = y_c - h3

        # Row 1: title + supplementary title.
        xa = w * 0.62
        _cell(
            0.0, xa, y_b, y_a, "TÍTULO", self.titulo or "—",
            title=True, family=estilo.fuente_titulos,
        )
        _cell(xa, w, y_b, y_a, "TÍTULO SUPLEMENTARIO", self.subtitulo)
        _vline(xa, y_b, y_a)

        # Row 2: legal owner, creator, approval person.
        x1 = w * 0.44
        x2 = w * 0.72
        _cell(0.0, x1, y_c, y_b, "PROPIETARIO LEGAL", propietario)
        _cell(x1, x2, y_c, y_b, "CREADO POR", creador)
        _cell(x2, w, y_c, y_b, "APROBADO POR", aprobador)
        _vline(x1, y_c, y_b)
        _vline(x2, y_c, y_b)

        # Row 3: identification, revision, date, sheet, language.
        x1 = w * 0.30
        x2 = w * 0.46
        x3 = w * 0.70
        x4 = w * 0.88
        _cell(
            0.0, x1, y_d, y_c, "NÚMERO DE IDENTIFICACIÓN",
            self.codigo_plano or "—", size=layout.pt(5.4),
        )
        _cell(x1, x2, y_d, y_c, "ÍNDICE DE REVISIÓN", self.version or "—")
        _cell(x2, x3, y_d, y_c, "FECHA DE EDICIÓN", self._fecha_iso())
        _cell(x3, x4, y_d, y_c, "HOJA", "1 / 1")
        _cell(x4, w, y_d, y_c, "IDIOMA", self.lang.lower())
        for xv in (x1, x2, x3, x4):
            _vline(xv, y_d, y_c)

        # Row 4: document type, projection/CRS, scale, sheet size.
        x1 = w * 0.28
        x2 = w * 0.62
        x3 = w * 0.80
        _cell(0.0, x1, 0.0, y_d, "TIPO DE DOCUMENTO", tipo)
        _cell(
            x1, x2, 0.0, y_d, "PROYECCIÓN", proyeccion,
            size=layout.pt(5.0),
        )
        _cell(x2, x3, 0.0, y_d, "ESCALA", escala_txt, bold=True)
        _cell(x3, w, 0.0, y_d, "TAMAÑO / ORIENTACIÓN", papel)
        for xv in (x1, x2, x3):
            _vline(xv, 0.0, y_d)

        # Horizontal separators.
        _line(0.0, y_b, w, y_b)
        _line(0.0, y_c, w, y_c)
        _line(0.0, y_d, w, y_d)
        # Title block outline (same heavy line weight as the sheet frame).
        ax.add_patch(
            Rectangle(
                (0.0, 0.0), w, h, fill=False, ec=color,
                lw=lw_thick, clip_on=False, zorder=5,
            )
        )

    def _dibujar_cajetin(self, fig, layout, filas_cajetin, crs_obj, ext,
                         escala, area, filas, leyenda, capas_situacion,
                         estilo, e2, imagenes_wms) -> None:
        if not filas_cajetin:
            return
        bl = self._bloques()
        if "cajetin" in layout.zonas and layout.cajetin().get("sombra"):
            self._elevar_cajetin(fig, layout, filas_cajetin, estilo)

        # 1) Norte + escala grafica (ambos activables por separado).
        if (
            "norte_escala" in filas_cajetin
            and (bl.norte or bl.escala)
        ):
            self._dibujar_norte_escala(
                fig, layout, filas_cajetin["norte_escala"], escala, estilo,
                bl,
            )

        # 2) Datos / cajetin tecnico
        if "datos" in filas_cajetin and bl.datos:
            self._dibujar_datos(fig, layout, filas_cajetin["datos"], escala,
                                crs_obj, ext, area, estilo)

        # 3) Leyenda dinamica
        if "leyenda" in filas_cajetin and bl.leyenda:
            self._dibujar_leyenda(fig, layout, filas_cajetin["leyenda"],
                                  leyenda, filas, estilo)

        # 4) Situacion (solo basemap, marco de estudio y marcador)
        if "situacion" in filas_cajetin and bl.situacion:
            self._dibujar_situacion(fig, layout, filas_cajetin["situacion"],
                                    crs_obj, ext, capas_situacion, estilo,
                                    e2, imagenes_wms)

        # 5) Fuentes
        if "fuentes" in filas_cajetin and bl.fuentes:
            self._dibujar_fuentes(fig, layout, filas_cajetin["fuentes"],
                                  capas_situacion, estilo)

        # 6) Bloques editoriales opcionales
        if "logo" in filas_cajetin and bl.logo:
            self._dibujar_logo(fig, layout, filas_cajetin["logo"], estilo)
        if "notas" in filas_cajetin and bl.notas:
            self._dibujar_notas(fig, layout, filas_cajetin["notas"], estilo)

    def _dibujar_norte_escala(self, fig, layout, zona, escala, estilo,
                              bl: Bloques) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        factor = layout.factor_tipografico
        pad = layout.mm(PANEL_PADDING_MM)
        alto = zona["h"]
        ancho = zona["w"]
        apilado = (
            bl.norte and bl.escala and ancho < layout.mm(46.0)
            and alto >= layout.mm(15.0)
        )
        normalizado_horizontal = (
            layout.plantilla == "normalized"
            and layout.orientacion == "apaisado"
        )
        if bl.norte:
            if apilado:
                # Narrow column: arrow centered above a full-width scale bar.
                s_flecha = min(
                    1.0,
                    max(
                        0.5,
                        (alto - layout.mm(2.0))
                        / ((7.2 + 1.4 + 8.9) * factor),
                    ),
                )
                bloque = (7.2 + 1.4) * factor + 8.9 * factor * s_flecha
                margen_extra = max(0.0, (alto - bloque) / 2.0)
                y_flecha = margen_extra + 8.6 * factor
                y_barra = margen_extra + 2.9 * factor
            else:
                # Scale the arrow slightly down on compact panels so it
                # never pokes outside the card.
                s_flecha = min(
                    1.0, max(0.55, (alto - layout.mm(0.8)) / (9.2 * factor))
                )
                y_flecha = max(
                    0.3 * factor, (alto - 8.2 * factor * s_flecha) / 2
                )
                bloque = 7.1 * factor
                y_barra = max(
                    2.9 * factor, (alto - bloque) / 2 + 2.9 * factor
                )
            ancho_flecha = 6.0 * factor * s_flecha
            if bl.escala and not apilado:
                if normalizado_horizontal:
                    gap = 5.0 * factor
                    ancho_barra = max(
                        10.0, ancho - 2 * pad - ancho_flecha - gap
                    )
                    _, seg_mm, _ = _geometria_barra_escala(
                        escala, ancho_barra, factor, self.lang
                    )
                    ancho_real = 4.0 * seg_mm
                    grupo = ancho_flecha + gap + ancho_real
                    izquierda = max(pad, (ancho - grupo) / 2.0)
                    x_flecha = izquierda + ancho_flecha / 2.0
                    x_barra = izquierda + ancho_flecha + gap
                else:
                    x_flecha = pad + 3.0 * factor
                    x_barra = pad + 11.0 * factor
                    ancho_barra = max(10.0, ancho - x_barra - pad)
            else:
                x_flecha = max(pad + 3.0 * factor, ancho * 0.5)
                ancho_barra = max(10.0, ancho - 2 * pad)
                if normalizado_horizontal and bl.escala and apilado:
                    _, seg_mm, _ = _geometria_barra_escala(
                        escala, ancho_barra, factor, self.lang
                    )
                    ancho_real = 4.0 * seg_mm
                    x_barra = max(pad, (ancho - ancho_real) / 2.0)
                else:
                    x_barra = pad
            flecha_norte(
                ax, x_flecha, y_flecha, s=1.0, factor=factor * s_flecha,
                color=estilo.color_corporativo,
                acento=estilo.color_acento,
            )
        else:
            x_barra = pad
            ancho_barra = max(10.0, ancho - 2 * pad)
            y_barra = max(
                2.9 * factor, (alto - 7.1 * factor) / 2 + 2.9 * factor
            )
            if normalizado_horizontal and bl.escala:
                _, seg_mm, _ = _geometria_barra_escala(
                    escala, ancho_barra, factor, self.lang
                )
                ancho_real = 4.0 * seg_mm
                x_barra = max(pad, (ancho - ancho_real) / 2.0)
        if bl.escala:
            etiqueta_escala = (
                f"{traducir('Escala', self.lang)} "
                f"1:{formatear_entero(escala, self.lang)}"
            )
            barra_escala(
                ax, x_barra, y_barra, escala, izquierda=True,
                ancho_max_mm=ancho_barra, factor=factor, lang=self.lang,
                color=estilo.color_corporativo,
                texto_color=estilo.color_muted,
                etiqueta_escala=etiqueta_escala,
            )

    def _filas_datos(self, escala, crs_obj, ext):
        del escala  # the representative fraction sits with the scale bar
        lat, lon = crs_mod.latlon_centro(ext, crs_obj)
        lat_s = f"{lat:.4f}° {traducir('N' if lat >= 0 else 'S', self.lang)}"
        lon_s = f"{abs(lon):.4f}° {traducir('E' if lon >= 0 else 'O', self.lang)}"
        filas: list[tuple[str, str]] = []
        filas.append((
            traducir("Proyección", self.lang),
            crs_mod.proyeccion_nombre(crs_obj),
        ))
        filas.append((
            traducir("Centro", self.lang), f"{lat_s}   {lon_s}",
        ))
        filas += [(d.etiqueta, d.valor) for d in self.datos]
        if self.codigo_plano:
            filas.append((traducir("Código", self.lang), self.codigo_plano))
        if self.version:
            filas.append((traducir("Versión", self.lang), self.version))
        if self.autor:
            filas.append((traducir("Autor", self.lang), self.autor))
        return filas

    def _dibujar_datos(self, fig, layout, zona, escala, crs_obj, ext, area,
                       estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        filas = self._filas_datos(escala, crs_obj, ext)
        if not filas:
            return

        pad = layout.mm(PANEL_PADDING_MM)
        h = zona["h"]
        n = len(filas)
        if h <= 0:
            return
        tam = layout.pt(TYPE_BODY_PT)
        cab = layout.cabecera_mm if zona.get("titulo") else 0.0
        extra_cfg = zona.get("extra") or {}
        paso_base = float(extra_cfg.get("largo_fila", layout.mm(4.1)))
        min_pitch = layout.mm(2.7)
        # First/last row centres inside the body area below the panel header.
        y_primera = h - cab - layout.mm(2.35)
        y_minima = layout.mm(2.35)
        disponible = max(0.0, y_primera - y_minima)
        capacidad = max(1, int(disponible / min_pitch + 1e-9) + 1)
        if capacidad >= n:
            if n > 1:
                paso = min(disponible / (n - 1), paso_base * 1.45)
                paso = max(min_pitch, paso)
            else:
                paso = paso_base
            visibles = n
            extra = 0
        else:
            visibles = max(1, capacidad - 1)
            extra = n - visibles
            paso = min_pitch
        if y_primera < y_minima - 1e-6:
            return

        total_lineas = visibles + (1 if extra > 0 else 0)
        for i in range(visibles):
            k, v = filas[i]
            yy = y_primera - i * paso
            if yy < y_minima - 1e-6:
                break
            if i % 2 == 1:
                ax.add_patch(
                    Rectangle(
                        (pad * 0.35, yy - paso * 0.5),
                        max(0.5, zona["w"] - pad * 0.7), paso,
                        fc=to_rgba(estilo.color_corporativo, 0.035),
                        ec="none", zorder=-1, clip_on=True,
                    )
                )
            etiqueta = ajustar_texto(
                k, max(4.0, zona["w"] * 0.42), tam, estilo.fuente_cuerpo,
                weight="bold", min_size=layout.pt(4.0),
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
                min_size=layout.pt(4.0),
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
            if i < total_lineas - 1:
                ax.plot(
                    [pad * 0.5, zona["w"] - pad * 0.5],
                    [yy - paso / 2] * 2,
                    color=estilo.color_linea, lw=layout.pt(HAIRLINE_PT),
                    clip_on=True,
                )
        if extra > 0:
            yy = y_primera - visibles * paso
            if yy >= y_minima - 1e-6:
                ax.text(
                    pad, yy, f"… +{extra}", fontsize=tam,
                    va="center", color=estilo.color_muted,
                    family=estilo.fuente_cuerpo, style="italic",
                    clip_on=True,
                )

    def _planificar_leyenda(self, layout, zona, n: int):
        """Return ``(n_cols, rows_per_col, paso, col_w)`` for a legend panel.

        Columns are selected column-major. Up to three columns are allowed;
        beyond that the row pitch is compressed until it would become
        unreadable, at which point a ``LayoutError`` names the layout.
        """
        pad = layout.mm(PANEL_PADDING_MM)
        _, paso = self._metricas_fila(layout, zona)
        cab = layout.cabecera_mm if zona.get("titulo") else 0.0
        inicio = cab + layout.mm(1.6)
        fondo = layout.mm(1.8)
        disponible = zona["h"] - inicio - fondo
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
            paso = disponible / (rows_per_col - 1) if rows_per_col > 1 else paso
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

        plan = (zona.get("extra") or {}).get("plan")
        n_cols_legacy = 1
        if plan:
            pad = float(plan["pad_x"])
            inicio = float(plan["inicio"])
            rows_per_col = int(plan["rows_per_col"])
            paso = float(plan["paso"])
            col_w = float(plan["col_w"])
            gap = float(plan["gap"])
            sw = float(plan["swatch_w"])
            sh = float(plan["swatch_h"])
            visibles = min(len(filas), int(plan["visibles"]))
            extra = int(plan["extra"])
            # Let the rows breathe when the panel has spare height.
            bottom = max(layout.mm(3.2), paso * 0.55)
            disponible = zona["h"] - inicio - bottom
            if rows_per_col > 1 and disponible > (rows_per_col - 1) * paso:
                paso = min(
                    paso * 1.3, disponible / (rows_per_col - 1)
                )
        else:
            pad = layout.mm(PANEL_PADDING_MM)
            cab = layout.cabecera_mm if zona.get("titulo") else 0.0
            inicio = cab + layout.mm(1.6)
            fondo = layout.mm(1.8)
            n_cols_legacy, rows_per_col, paso, col_w = (
                self._planificar_leyenda(layout, zona, len(filas))
            )
            gap = layout.mm(2.0)
            sw = layout.mm(4.5)
            sh = layout.mm(3.0)
            visibles = len(filas)
            extra = 0

        tam = layout.pt(TYPE_BODY_PT)
        gap_item = layout.mm(1.8)
        total = visibles + (1 if extra > 0 else 0)
        n_cols_plan = int(plan["n_cols"]) if plan else n_cols_legacy
        y_limite = pad if plan else fondo
        if n_cols_plan > 1:
            y_top_div = zona["h"] - inicio + layout.mm(1.0)
            y_bot_div = max(layout.mm(2.0), zona["h"] - inicio
                            - rows_per_col * paso)
            for col_i in range(1, n_cols_plan):
                x_div = pad + col_i * (col_w + gap) - gap / 2
                ax.plot(
                    [x_div, x_div], [y_bot_div, y_top_div],
                    color=to_rgba(estilo.color_linea, 0.8),
                    lw=layout.pt(HAIRLINE_PT), clip_on=True, zorder=1,
                )
        for i in range(total):
            col = i // rows_per_col
            fila_col = i % rows_per_col
            x_col = pad + col * (col_w + gap)
            yy = zona["h"] - inicio - fila_col * paso
            if yy < y_limite - 1e-6:
                if plan:
                    break
                raise LayoutError(
                    f"La leyenda desborda su panel en el layout "
                    f"'{self.layout}'."
                )
            if i >= visibles:
                etiqueta = ajustar_texto(
                    f"… +{extra}", col_w, tam, estilo.fuente_cuerpo,
                    min_size=layout.pt(4.2),
                )
                ax.text(
                    x_col, yy, str(etiqueta), fontsize=etiqueta.size,
                    va="center", style="italic", color=estilo.color_muted,
                    family=estilo.fuente_cuerpo, clip_on=True,
                )
                continue
            fila = filas[i]
            if fila["tipo"] == "clase":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=fila["color"],
                                       ec=to_rgba(estilo.color_texto, 0.35),
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True, zorder=2))
                rango = fila.get("rango") or ""
                desc = descripcion_visible(rango, fila.get("etiqueta"))
                self._texto_fila_leyenda(
                    ax, layout, estilo, x_col, yy, col_w, sw, rango, desc,
                    tam, gap_item,
                )
            elif fila["tipo"] == "gradiente":
                self._barra_gradiente(
                    ax, x_col, yy - sh / 2, sw * 1.7, sh,
                    fila["colormap"], lw=layout.pt(HAIRLINE_PT),
                    edge_color=to_rgba(estilo.color_texto, 0.35),
                )
                rango = fila.get("rango") or ""
                desc = descripcion_visible(rango, fila.get("etiqueta"))
                self._texto_fila_leyenda(
                    ax, layout, estilo, x_col, yy, col_w, sw * 1.7, rango,
                    desc, tam, gap_item,
                )
            elif fila["tipo"] == "color":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=fila["relleno"], ec=fila["borde"],
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True, zorder=2))
                etiqueta = ajustar_texto(
                    fila.get("etiqueta", ""), col_w - sw - gap_item, tam,
                    estilo.fuente_cuerpo, min_size=layout.pt(4.2),
                )
                ax.text(x_col + sw + gap_item, yy, str(etiqueta),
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
        self, ax, layout, estilo, x_col, yy, col_w, sw, rango, desc, tam,
        gap=None,
    ) -> None:
        """Draw range on the left and an optional distinct description right."""
        gap = layout.mm(1.8) if gap is None else gap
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
            color=estilo.color_texto, clip_on=True, zorder=2,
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
                         colormap: str, *, lw: float = 0.4,
                         edge_color: object = "#333333") -> None:
        cmap = plt.get_cmap(colormap)
        n = 24
        for i in range(n):
            ax.add_patch(
                Rectangle((x + i * w / n, y), w / n + 0.01, h,
                          fc=cmap(i / (n - 1)), ec="none", zorder=2)
            )
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec=edge_color,
                               lw=lw, zorder=3))

    def _dibujar_situacion(self, fig, layout, zona, crs_obj, ext,
                           capas_situacion, estilo,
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

        # Study-area rectangle: thin, high-contrast, no fill. At 1:8M a small
        # study area can be sub-pixel, so enforce a 1.8 mm minimum legibility
        # size around its true centre without pretending it is the exact size.
        factor = layout.factor_tipografico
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
            sp.set_linewidth(0.85 * factor)
            sp.set_color(estilo.color_corporativo)

    def _dibujar_fuentes(self, fig, layout, zona, capas_situacion,
                         estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        capas_principales = self._capas(self.capas_principales, "principal")
        texto = self._texto_fuentes(capas_principales, capas_situacion)
        if not texto:
            return
        pad = layout.mm(PANEL_PADDING_MM)
        ancho = max(5.0, zona["w"] - 2 * pad)
        tam = layout.pt(TYPE_CAPTION_PT)
        disponible = max(0.5, zona["h"] - 2 * layout.mm(1.2))
        max_lineas = (zona.get("extra") or {}).get("max_lineas")
        if max_lineas is None:
            line_h_ref = tam * 0.3528 * 1.28
            max_lineas = max(1, int(disponible / max(0.5, line_h_ref)))
        lineas = envolver_texto(
            texto, ancho, tam, estilo.fuente_cuerpo,
            max_lines=max(1, int(max_lineas)), min_size=layout.pt(3.6),
        )
        if not lineas:
            return
        line_h = lineas[0].size * 0.3528 * 1.28
        # Never trust a line count measured for a taller natural row: the
        # responsive allocator may have shrunk this strip to a shorter slot.
        # Re-wrap with the number of lines that really fits its final height.
        cabida = max(1, int((disponible + 1e-6) / max(0.5, line_h)))
        if len(lineas) > cabida:
            lineas = envolver_texto(
                texto, ancho, tam, estilo.fuente_cuerpo,
                max_lines=cabida, min_size=layout.pt(3.6),
            )
            if not lineas:
                return
            line_h = lineas[0].size * 0.3528 * 1.28
        total_h = len(lineas) * line_h
        y_top = (zona["h"] + total_h) / 2
        for i, linea in enumerate(lineas):
            y = y_top - line_h * (i + 0.5)
            ax.text(
                pad, y, str(linea), ha="left", va="center",
                fontsize=linea.size, color=estilo.color_muted,
                family=estilo.fuente_cuerpo, clip_on=True,
            )

    def _dibujar_notas(self, fig, layout, zona, estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        texto = (self.notas or "").strip()
        if not texto:
            return
        pad = layout.mm(PANEL_PADDING_MM)
        inicio, paso = self._metricas_fila(layout, zona)
        ancho = max(5.0, zona["w"] - 2 * pad)
        tam = layout.pt(TYPE_BODY_PT)
        bottom = layout.mm(3.0)
        capacidad = max(1, int((zona["h"] - inicio - bottom) / paso) + 1)
        lineas = envolver_texto(
            texto, ancho, tam, estilo.fuente_cuerpo,
            max_lines=min(10, capacidad), min_size=layout.pt(4.2),
        )
        for i, linea in enumerate(lineas):
            yy = zona["h"] - inicio - i * paso
            if yy < pad - 1e-6:
                break
            ax.text(
                pad, yy, str(linea), fontsize=linea.size, va="center",
                color=estilo.color_texto, family=estilo.fuente_cuerpo,
                clip_on=True,
            )

    def _logo_array(self) -> np.ndarray | None:
        """Load an RGBA logo and trim its transparent padding."""
        if not self.logo:
            return None
        ruta = str(self.logo)
        if not os.path.exists(ruta):
            logger.warning("Logo no encontrado: %s", ruta)
            return None
        try:
            from PIL import Image

            with Image.open(ruta) as im:
                arr = np.asarray(im.convert("RGBA"))
            visible = arr[:, :, 3] > 8
            if visible.any():
                ys, xs = np.where(visible)
                arr = arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            if arr.shape[0] <= 0 or arr.shape[1] <= 0:
                return None
            return arr
        except Exception as exc:
            logger.warning("Logo no disponible (%s)", exc)
            return None

    def _dibujar_logo(self, fig, layout, zona, estilo) -> None:
        ax = nueva_caja(fig, layout, zona, estilo=estilo)
        bl = self._bloques()
        pad = layout.mm(PANEL_PADDING_MM)
        h = zona["h"]
        w = zona["w"]
        box_h = max(4.0, h - 2 * pad)
        box_h = min(box_h, layout.mm(9.0))
        x0 = pad
        dibujado_img = False
        if self.logo:
            arr = self._logo_array()
            if arr is not None:
                alto_px, ancho_px = arr.shape[:2]
                if alto_px > 0 and ancho_px > 0:
                    max_w = min(w * 0.35, layout.mm(22.0))
                    escala = min(max_w / ancho_px, box_h / alto_px)
                    img_w = max(1.0, ancho_px * escala)
                    img_h = max(1.0, alto_px * escala)
                    iy0 = (h - img_h) / 2
                    ax.imshow(
                        arr, extent=(x0, x0 + img_w, iy0, iy0 + img_h),
                        aspect="auto", zorder=3, interpolation="lanczos",
                    )
                    x0 += img_w + layout.mm(2.4)
                    dibujado_img = True
        if not dibujado_img:
            initials = "".join(
                p[0] for p in (self.empresa or "CC").replace(".", " ").split()
                if p and p[0].isalnum()
            )[:2].upper() or "CC"
            size = min(box_h, layout.mm(8.0), w * 0.24)
            yb = (h - size) / 2
            rr = min(layout.mm(1.2), size * 0.18)
            ax.add_patch(
                FancyBboxPatch(
                    (x0 + rr, yb + rr), size - 2 * rr, size - 2 * rr,
                    boxstyle=f"round,pad={rr}",
                    fc=estilo.color_corporativo,
                    ec="none", zorder=3,
                )
            )
            ax.add_patch(
                Rectangle(
                    (x0 + rr, yb), size - 2 * rr, layout.mm(0.7),
                    fc=estilo.color_acento, ec="none", zorder=4,
                )
            )
            ax.text(
                x0 + size / 2, yb + size / 2, initials,
                ha="center", va="center", fontsize=layout.pt(7.5),
                fontweight="bold", color="#FFFFFF",
                family=estilo.fuente_titulos, zorder=4, clip_on=True,
            )
            x0 += size + layout.mm(2.4)
        empresa = self.empresa if bl.empresa else None
        fecha = self._fecha_texto()
        ancho_disp = max(2.0, w - x0 - pad)
        if empresa and fecha:
            ancho_necesario = (
                ancho_texto_mm(empresa, layout.pt(7.0), estilo.fuente_cuerpo,
                               weight="bold")
                + ancho_texto_mm(fecha, layout.pt(5.6), estilo.fuente_cuerpo)
                + layout.mm(1.8)
            )
            if ancho_necesario > ancho_disp * 0.90 and h >= layout.mm(9.5):
                # Narrow card: stack company and date instead of colliding.
                ajustada = ajustar_texto(
                    empresa, ancho_disp, layout.pt(6.6), estilo.fuente_cuerpo,
                    weight="bold", min_size=layout.pt(4.4),
                )
                ax.text(
                    x0, h / 2 + layout.mm(1.2), str(ajustada),
                    fontsize=ajustada.size, fontweight="bold", va="center",
                    color=estilo.color_texto,
                    family=estilo.fuente_cuerpo, clip_on=True,
                )
                ajustada_f = ajustar_texto(
                    fecha, ancho_disp, layout.pt(5.2), estilo.fuente_cuerpo,
                    min_size=layout.pt(3.8),
                )
                ax.text(
                    x0, h / 2 - layout.mm(1.4), str(ajustada_f),
                    fontsize=ajustada_f.size, va="center",
                    color=estilo.color_muted, family=estilo.fuente_cuerpo,
                    clip_on=True,
                )
            else:
                ancho_emp = ancho_disp * 0.56
                ajustada = ajustar_texto(
                    empresa, ancho_emp, layout.pt(7.0), estilo.fuente_cuerpo,
                    weight="bold", min_size=layout.pt(4.6),
                )
                ax.text(
                    x0, h / 2, str(ajustada), fontsize=ajustada.size,
                    fontweight="bold", va="center", color=estilo.color_texto,
                    family=estilo.fuente_cuerpo, clip_on=True,
                )
                ajustada_f = ajustar_texto(
                    fecha, max(2.0, ancho_disp - ancho_emp - layout.mm(2.4)),
                    layout.pt(5.6), estilo.fuente_cuerpo,
                    min_size=layout.pt(4.0),
                )
                ax.text(
                    w - pad, h / 2, str(ajustada_f),
                    fontsize=ajustada_f.size, va="center", ha="right",
                    color=estilo.color_muted, family=estilo.fuente_cuerpo,
                    clip_on=True,
                )
        elif empresa:
            ajustada = ajustar_texto(
                empresa, ancho_disp, layout.pt(7.0), estilo.fuente_cuerpo,
                weight="bold", min_size=layout.pt(4.6),
            )
            ax.text(
                x0, h / 2, str(ajustada), fontsize=ajustada.size,
                fontweight="bold", va="center", color=estilo.color_texto,
                family=estilo.fuente_cuerpo, clip_on=True,
            )
        elif fecha:
            ajustada = ajustar_texto(
                fecha, ancho_disp, layout.pt(5.8), estilo.fuente_cuerpo,
                min_size=layout.pt(4.0),
            )
            ax.text(
                w - pad, h / 2, str(ajustada), fontsize=ajustada.size,
                va="center", ha="right", color=estilo.color_muted,
                family=estilo.fuente_cuerpo, clip_on=True,
            )
