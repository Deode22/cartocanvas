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
    DEFAULT_LOCATOR_SCALE,
    DPI,
    HAIRLINE_PT,
    PANEL_PADDING_MM,
    ROW_MM,
    SCALES,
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
from .export import export_map
from .grid import draw_locator_grid, draw_main_grid
from .i18n import format_integer, format_text, normalize_language, translate
from .layers import (
    BaseLayer,
    GeometryData,
    RasterData,
    _session,
    _zoom_mvt,
    fetch_wms,
    fetch_xyz_vector_tiles,
    load_geometry,
    load_raster,
    reproject_rgba,
)
from .layout import (
    Layout,
    _scale_bar_geometry,
    figure_rect,
    figure_text,
    fit_text,
    new_box,
    north_arrow,
    scale_bar,
    text_width_mm,
)
from .metrics import wrap_text
from .styles import (
    Blocks,
    Geometry,
    Legend,
    RasterPalette,
    RasterRamp,
    Style,
    TitleStyle,
    legend_rows,
    visible_description,
)
from .templates import normalize_orientation, normalize_panel_position

logger = logging.getLogger(__name__)

# Descarga paralela de teselas XYZ (contextily) y WMS.
_N_CONEXIONES_XYZ = 6
_N_WORKERS_WMS = 4
_TILES_CACHE_DIR: str | None = None


def _configure_tile_cache(cache_dir: str | None) -> None:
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


def _extent_mpl(x0: float, y0: float, x1: float, y1: float):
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


def _scale_and_extent(
    bounds, w_mm: float, h_mm: float, holgura: float = 1.10
) -> tuple[int, tuple[float, float, float, float]]:
    """Escala redonda 1:N y bbox centrado con margen ``holgura``."""
    x0, y0, x1, y1 = bounds
    cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
    esc = max(
        (x1 - x0) * holgura / (w_mm / 1000),
        (y1 - y0) * holgura / (h_mm / 1000),
    )
    for e in SCALES:
        if e >= esc:
            esc = e
            break
    else:
        raise CartoCanvasError(
            f"El area solicitada requiere una escala mayor de 1:{max(SCALES)}; "
            "reduce el extent de los datos o usa un formato mas grande (A3)."
        )
    W, H = esc * w_mm / 1000, esc * h_mm / 1000
    return esc, (cxm - W / 2, cym - H / 2, cxm + W / 2, cym + H / 2)


def _wms_size(bbox) -> tuple[int, int] | None:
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
class DataRow:
    """Fila personalizada de 'Datos del plano'."""

    label: str
    value: str = ""


@dataclass
class CartoMap:
    """Configuracion completa de un plano cartografico."""

    output: str = "plano.pdf"
    title: str | None = None
    subtitle: str | None = None
    company: str | None = None
    style: Style = field(default_factory=Style)
    crs: object = "auto"
    main_layers: list | None = None
    locator_layers: list | None = None
    locator_scale: int = DEFAULT_LOCATOR_SCALE
    legend: Legend | None = None
    metadata: list[DataRow] = field(default_factory=list)
    layout: str = "default"
    format: str = "A4"
    orientation: str | None = None
    panel_position: str = "right"
    blocks: object = None
    dpi: int = DPI
    dpi_png: int | None = None
    output_png: str | None = None
    lang: str = "EN"
    cache_dir: str | None = None
    area_km2: float | None = None
    session: Any = None
    # Bloques opcionales / metadatos del cajetin tecnico
    notes: str | None = None
    logo: str | None = None
    data_source: str | None = None
    author: str | None = None
    approver: str | None = None
    document_type: str | None = None
    drawing_code: str | None = None
    version: str | None = None
    date: str | None = None
    binding_margin: float = 0.0
    # Upgrade normalized/poster layouts to the ISO 5457/7200 sheet variants.
    iso_norm: bool = False
    # Optional override of the title card look; defaults to estilo.estilo_titulo
    title_style: TitleStyle | None = None

    # resultados (se rellenan tras generar)
    scale: int = 0
    target_crs: Any = None
    ext: tuple[float, ...] = ()
    computed_area: float | None = None
    center_marker: bool = True
    _n_datos: int = 0
    _n_leyenda: int = 0

    # -- capas base ----------------------------------------------------------

    def _resolve_layers(self, items: list | None, type: str) -> list[BaseLayer]:
        if items is None:
            if type == "principal":
                return BaseLayer.default_main_layers()
            return BaseLayer.default_locator_layers()
        return [c if isinstance(c, BaseLayer) else BaseLayer.from_dict(c)
                for c in items]

    # -- resolucion de CRS ---------------------------------------------------

    def _resolve_crs(self, entries: list) -> None:
        for entry in entries:
            ref = self._scan(entry)
            if ref is not None:
                crs_origen, bounds_origen = ref
                objetivo = crs_mod.resolve_crs(
                    self.crs, bounds_origen, crs_origen
                )
                self.target_crs = objetivo
                return
        raise CartoCanvasError("No se pudo resolver el CRS objetivo")

    @staticmethod
    def _scan(entry) -> tuple | None:
        if isinstance(entry, (RasterRamp, RasterPalette)):
            import rasterio

            try:
                with rasterio.open(entry.path) as src:
                    if src.crs is None:
                        raise RasterError(
                            f"El raster {entry.path} no tiene CRS"
                        )
                    return (
                        src.crs,
                        (src.bounds.left, src.bounds.bottom,
                         src.bounds.right, src.bounds.top),
                    )
            except OSError as exc:
                raise RasterError(
                    f"Raster no encontrado: {entry.path}"
                ) from exc
        if isinstance(entry, Geometry):
            from .layers import _to_gdf

            gdf = _to_gdf(entry.source)
            if (
                len(gdf) == 0
                or gdf.geometry.isna().all()
                or gdf.geometry.is_empty.all()
            ):
                raise GeometryError(
                    "La geometria esta vacia (sin geometrias validas que "
                    "dibujar)"
                )
            if gdf.crs is None and entry.crs:
                gdf = gdf.set_crs(entry.crs, allow_override=True)
            if gdf.crs is None:
                raise GeometryError(
                    "La geometria necesita CRS (pasa un GeoDataFrame con "
                    "CRS, un archivo con CRS o el parametro crs= de Geometria)"
                )
            return gdf.crs, tuple(gdf.total_bounds)
        return None

    # -- pipeline ------------------------------------------------------------

    def generate(self) -> str:
        """Genera el plano y devuelve la ruta del PDF (o del PNG pedido)."""
        self.lang = normalize_language(self.lang)
        blocks = Blocks.from_value(self.blocks)
        self.blocks = blocks
        self.orientation = normalize_orientation(self.orientation)
        self.panel_position = normalize_panel_position(self.panel_position)
        legend = self.legend or Legend()
        entries = [
            e for e in legend.entries
            if isinstance(e, (RasterRamp, RasterPalette, Geometry))
        ]
        if not entries:
            raise CartoCanvasError(
                "La leyenda no contiene capas de datos (raster o geometria)"
            )

        self._resolve_crs(entries)
        crs_obj = self.target_crs

        # Cargar capas de datos al CRS objetivo
        rasters: list[RasterData] = []
        geometrias: list[GeometryData] = []
        for e in entries:
            if isinstance(e, (RasterRamp, RasterPalette)):
                rasters.append(load_raster(e, crs_obj))
            else:
                geometrias.append(load_geometry(e, crs_obj))

        bounds_todo = None
        for rd in rasters:
            bounds_todo = _union(bounds_todo, rd.bounds)
        for gd in geometrias:
            bounds_todo = _union(bounds_todo, gd.bounds)

        # Area (del primer raster, salvo override) before sizing the content.
        area = self.area_km2
        if area is None and rasters:
            area = rasters[0].area_km2
        self.computed_area = area
        self._autofill_area(area)

        # Measured content drives the responsive layout engine.
        rows = legend_rows(legend)
        main_layers = self._resolve_layers(self.main_layers, "principal")
        locator_layers = self._resolve_layers(self.locator_layers, "situacion")
        content = {
            "titulo": self.title or "",
            "subtitulo": self.subtitle or "",
            "empresa": self.company or "",
            "fecha": self._date_text(),
            "n_leyenda": len(rows),
            "filas_leyenda": rows,
            "n_datos": self._count_data_rows(blocks),
            "notas": self.notes,
            "logo": bool(self.logo or self.company),
            "fuentes": self._sources_text(
                main_layers, locator_layers
            ),
            "fuente_titulos": self.style.title_font,
            "fuente_cuerpo": self.style.body_font,
        }
        layout = Layout.load(
            self.layout,
            self.format,
            orientation=self.orientation,
            blocks=blocks,
            content=content,
            panel_position=self.panel_position,
            binding_margin=self.binding_margin,
            iso_norm=self.iso_norm,
        )
        self._get_layout = layout
        x0m, y0m, x1m, y1m = layout.zone_mm("mapa_principal")
        w_mm, h_mm = x1m - x0m, y1m - y0m

        scale, ext = _scale_and_extent(bounds_todo, w_mm, h_mm)
        self.scale = scale
        self.ext = ext

        fig = self._compose(
            layout, rasters, geometrias, crs_obj, ext, scale, area, legend
        )
        ruta_pdf, ruta_png = self._output_paths()
        meta = {
            "Title": self.title or "CartoCanvas",
            "Author": self.company or self.author or "CartoCanvas",
            "Subject": self.subtitle or "",
            "Creator": "CartoCanvas",
        }
        try:
            export_map(
                fig,
                ruta_pdf,
                dpi=self.dpi,
                preview_dpi=self.dpi_png,
                output_png=ruta_png,
                facecolor=self._style_for_layout(layout).paper_color,
                metadata=meta,
            )
        finally:
            plt.close(fig)
        if str(self.output).lower().endswith(".png"):
            return ruta_png
        return ruta_pdf

    def _output_paths(self) -> tuple[str, str]:
        output = str(self.output)
        if output.lower().endswith(".png"):
            ruta_png = self.output_png or output
            ruta_pdf = os.path.splitext(output)[0] + ".pdf"
            return ruta_pdf, ruta_png
        ruta_pdf = output
        ruta_png = self.output_png or (
            os.path.splitext(output)[0] + "_preview.png"
        )
        return ruta_pdf, ruta_png

    def _blocks_config(self) -> Blocks:
        return Blocks.from_value(self.blocks)

    def _date_text(self) -> str:
        if self.date is not None:
            return str(self.date)
        label = translate("Fecha:", self.lang)
        hoy = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%d/%m/%Y"
        )
        return f"{label} {hoy}"

    def _iso_date(self) -> str:
        """Issue date in ISO 8601 (YYYY-MM-DD) for ISO 7200 title blocks."""
        if self.date is None:
            return datetime.datetime.now(
                datetime.timezone.utc
            ).strftime("%Y-%m-%d")
        text = str(self.date).strip()
        m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", text)
        if m:
            dia, mes, anio = m.groups()
            return f"{anio}-{int(mes):02d}-{int(dia):02d}"
        return text

    def _count_data_rows(self, blocks: Blocks) -> int:
        del blocks  # scale lives with the scale bar, not in the data table
        n = 2  # projection + center
        n += len(self.metadata)
        if self.drawing_code:
            n += 1
        if self.version:
            n += 1
        if self.author:
            n += 1
        return n

    def _effective_title_style(self) -> TitleStyle:
        """Resolve the title card style (CartoMap override or Estilo token)."""
        if self.title_style is None:
            return self.style.title_style
        if not isinstance(self.title_style, TitleStyle):
            raise LayoutError("estilo_titulo debe ser un EstiloTitulo")
        return self.title_style

    @staticmethod
    def _iso_monochrome_style(style: Style) -> Style:
        """Neutral monochrome chrome for ISO sheets, preserving data colours."""
        et = style.title_style
        title = TitleStyle(
            background_color="#111111",
            background_opacity=et.background_opacity,
            text_color="#111111",
            subtitle_color="#555555",
            meta_color="#555555",
            accent_color="#111111",
            show_accent=et.show_accent,
        )
        return Style(
            corporate_color="#111111",
            text_color="#1A1A1A",
            muted_color="#555555",
            line_color="#CFCFCF",
            grid_color="#9A9A9A",
            background_color="#FAFAFA",
            marker_color="#1A1A1A",
            title_font=style.title_font,
            body_font=style.body_font,
            paper_color="#FFFFFF",
            panel_color="#FFFFFF",
            soft_panel_color="#F2F2F2",
            accent_color="#111111",
            title_style=title,
            plate_shadow=False,
        )

    def _style_for_layout(self, layout: Layout) -> Style:
        if layout.iso:
            return self._iso_monochrome_style(self.style)
        return self.style

    def _sources_text(self, main_layers, locator_layers) -> str:
        partes: list[str] = []
        if self.data_source:
            label = translate("Fuente de datos:", self.lang) or "Fuente:"
            partes.append(f"{label} {self.data_source}")
        atribuciones: list[str] = []
        for layer in list(main_layers) + list(locator_layers):
            text = layer.attribution_text
            if text and text not in atribuciones:
                atribuciones.append(text)
        if atribuciones:
            partes.append(" · ".join(atribuciones))
        return " · ".join(partes)

    def _autofill_area(self, area: float | None) -> None:
        names = {"superficie", "area", "surface"}
        nuevos = []
        for d in self.metadata:
            if d.label.strip().lower() in names and not d.value:
                nuevos.append(
                    DataRow(d.label, f"{area:.2f} km²" if area is not None else "")
                )
            else:
                nuevos.append(d)
        self.metadata = nuevos

    def _locator_extent(
        self, zone, ext, layout: Layout | None = None
    ) -> tuple[float, float, float, float]:
        """Extent del mapa de situacion (zona y escala fija).

        The extent uses the same inner rectangle as ``_dibujar_situacion``
        (panel padding + header) so the locator aspect never letterboxes.
        """
        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        pad = layout.mm(PANEL_PADDING_MM * 0.5) if layout else 1.0
        cab = layout.header_mm if layout else 6.0
        w_in = max(1.0, zone["w"] - 2 * pad)
        h_in = max(1.0, zone["h"] - cab - 1.5 * pad)
        W = w_in / 1000 * self.locator_scale
        H = h_in / 1000 * self.locator_scale
        return (cx0 - W / 2, cy0 - H / 2, cx0 + W / 2, cy0 + H / 2)

    def _prefetch_wms(self, main_layers, locator_layers, crs_obj,
                       ext, e2) -> dict:
        """Descarga en paralelo las imagenes WMS de ambos mapas."""
        tareas = [
            (layer, ext) for layer in main_layers if layer.type == "wms"
        ]
        if e2 is not None:
            tareas += [
                (layer, e2) for layer in locator_layers if layer.type == "wms"
            ]
        tareas = [(c, b) for c, b in tareas if _wms_size(b)]
        if not tareas:
            return {}
        if self.session is None:
            self.session = _session()
        images: dict[tuple, Any] = {}
        workers = min(_N_WORKERS_WMS, len(tareas))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pendientes = {}
            for layer, bbox in tareas:
                tam = _wms_size(bbox)
                if tam is None:
                    continue
                wpx, hpx = tam
                fut = pool.submit(
                    fetch_wms, layer, bbox, crs_obj, wpx, hpx,
                    self.cache_dir, self.session,
                )
                pendientes[fut] = (layer, bbox)
            for fut in as_completed(pendientes):
                layer, bbox = pendientes[fut]
                try:
                    images[(id(layer), bbox)] = fut.result()
                except Exception as exc:
                    logger.warning("WMS no disponible (%s)", exc)
        return images

    # -- composicion ---------------------------------------------------------

    def _compose(self, layout, rasters, geometrias, crs_obj, ext, scale,
                  area, legend) -> plt.Figure:
        style = self._style_for_layout(layout)
        fig = plt.figure(
            figsize=(layout.page_w / 25.4, layout.page_h / 25.4),
            dpi=self.dpi,
        )
        fig.patch.set_facecolor(style.paper_color)
        fig.cc_layout = layout  # type: ignore[attr-defined]
        plt.rcParams["font.family"] = style.body_font

        main_layers = self._resolve_layers(self.main_layers, "principal")
        locator_layers = self._resolve_layers(self.locator_layers, "situacion")

        rows = legend_rows(legend)
        self._n_datos = self._count_data_rows(self._blocks_config())
        self._n_leyenda = len(rows)
        if "cajetin" in layout.zones:
            alturas = self._title_block_heights(layout)
            filas_cajetin = layout.resolve_title_block(alturas)
        else:
            filas_cajetin = {}
        for row in filas_cajetin.values():
            if row.get("titulo"):
                row["titulo"] = translate(row["titulo"], self.lang)
        e2 = (
            self._locator_extent(filas_cajetin["situacion"], ext, layout)
            if "situacion" in filas_cajetin
            else None
        )
        imagenes_wms = self._prefetch_wms(
            main_layers, locator_layers, crs_obj, ext, e2
        )

        if "banda_titulo" in layout.zones:
            titulo_estilo = (
                style.title_style if layout.iso
                else self._effective_title_style()
            )
            self._draw_title_band(
                fig, layout, style, titulo_estilo
            )

        if "panel_lateral" in layout.zones:
            self._draw_side_panel(fig, layout, style)

        self._draw_map_plate(fig, layout, style)
        ax_mapa = layout.fig_axes(fig, *layout.zone_mm("mapa_principal"))
        ax_mapa.set_zorder(1.6)
        self._draw_main_map(
            fig, ax_mapa, main_layers, rasters, geometrias,
            crs_obj, ext, style, layout, imagenes_wms,
        )

        self._draw_title_block(
            fig, layout, filas_cajetin, crs_obj, ext, scale, area,
            rows, legend, locator_layers, style, e2, imagenes_wms,
        )
        if layout.iso:
            self._draw_iso(fig, layout, crs_obj, ext, scale, style)
        return fig

    @staticmethod
    def _row_metrics(layout: Layout, row: dict) -> tuple[float, float]:
        """Return ``(inicio, paso)`` in mm for a data/legend row.

        ``inicio`` is the distance from the panel top to the first baseline;
        ``paso`` is the row pitch. Layout JSON values already use mm, while
        style-generated layouts are scaled by ``factor_formato`` upstream.
        """
        extra = row.get("extra", {})
        start = float(
            extra.get("inicio", layout.header_mm + layout.mm(PANEL_PADDING_MM))
        )
        pitch = float(extra.get("largo_fila", layout.mm(ROW_MM)))
        if pitch <= 0:
            raise LayoutError(
                f"La fila '{row.get('id', '?')}' tiene un 'largo_fila' "
                f"invalido: {pitch!r}"
            )
        return start, pitch

    def _auto_height(self, layout: Layout, row: dict, n: int) -> float:
        """Height in mm for an auto row with ``n`` visual rows."""
        start, pitch = self._row_metrics(layout, row)
        altura = start + max(0, n - 1) * pitch + max(
            layout.mm(3.5), pitch * 0.55
        )
        max_alto = row.get("extra", {}).get("max_alto")
        if max_alto is not None:
            altura = min(altura, float(max_alto))
        return altura

    def _title_block_heights(self, layout: Layout) -> dict:
        """Altura en mm de las filas 'auto' del cajetin.

        'datos' incluye las 3 filas automaticas (Escala, Proyeccion, Centro)
        mas las personalizadas; 'leyenda' cuenta el total de filas visuales.
        Los valores de ``extra`` (``inicio``/``largo_fila``/``max_alto``)
        deben coincidir con los que usan ``_dibujar_datos`` y
        ``_dibujar_leyenda``.
        """
        alturas: dict[str, float] = {}
        for row in layout.title_block()["filas"]:
            if row.get("h") != "auto":
                continue
            if row["id"] == "datos":
                alturas[row["id"]] = self._auto_height(
                    layout, row, self._n_datos
                )
            elif row["id"] == "leyenda":
                alturas[row["id"]] = self._auto_height(
                    layout, row, self._n_leyenda
                )
            elif row["id"] == "notas" and self.notes:
                alturas[row["id"]] = self._auto_height(
                    layout, row, max(1, str(self.notes).count("\n") + 1)
                )
            elif row["id"] in ("logo", "norte_escala"):
                alturas[row["id"]] = layout.mm(12.0)
        return alturas

    # ------------------------------------------------------------------

    def _draw_map_plate(self, fig, layout, style) -> None:
        """Optional soft drop shadow and backing plate behind the main map."""
        mx0, my0, mx1, my1 = layout.zone_mm("mapa_principal")
        offset = layout.mm(1.0)
        if getattr(style, "sombra_placa", True) and not layout.iso:
            fig.patches.append(
                Rectangle(
                    ((mx0 + offset) / layout.page_w,
                     (my0 - offset) / layout.page_h),
                    (mx1 - mx0) / layout.page_w,
                    (my1 - my0) / layout.page_h,
                    transform=fig.transFigure,
                    facecolor=style.text_color,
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
                facecolor=style.background_color,
                edgecolor="none",
                zorder=0.55,
            )
        )

    @staticmethod
    def _title_colors(style, titulo_estilo: TitleStyle) -> dict[str, str]:
        """Resolve title colours against the general ``Estilo`` tokens."""
        return {
            "fondo": titulo_estilo.background_color or style.corporate_color,
            "acento": titulo_estilo.accent_color or style.accent_color,
            "texto": titulo_estilo.text_color or style.corporate_color,
            "subtitulo": (
                titulo_estilo.subtitle_color or style.muted_color
            ),
            "meta": titulo_estilo.meta_color or style.muted_color,
        }

    def _draw_title_background(
        self, fig, layout, x0, y0, x1, y1, style,
        titulo_estilo: TitleStyle, *, zorder: float = 1.0,
    ) -> dict[str, str]:
        """Draw the shared poster-style title card: translucent tinted
        background and a slim accent side bar."""
        colors = self._title_colors(style, titulo_estilo)
        figure_rect(
            fig, x0, y0, x1, y1, fc=colors["fondo"], ec="none", zorder=zorder
        )
        fig.patches[-1].set_alpha(float(titulo_estilo.background_opacity))
        if titulo_estilo.show_accent and (x1 - x0) > 0 and (y1 - y0) > 0:
            ancho_acento = min(layout.mm(1.8), (x1 - x0) * 0.06)
            figure_rect(
                fig, x0, y0, x0 + ancho_acento, y1, fc=colors["acento"],
                ec="none", zorder=zorder + 0.1,
            )
        return colors

    def _draw_title_band(
        self, fig, layout, style,
        titulo_estilo: TitleStyle | None = None,
    ) -> None:
        zone = layout.zones.get("banda_titulo")
        if not zone:
            logger.warning(
                "El layout no define 'banda_titulo'; se omite la banda de "
                "titulo."
            )
            return
        if titulo_estilo is None:
            titulo_estilo = self._effective_title_style()
        if zone.get("estilo") == "panel":
            self._draw_title_card(
                fig, layout, zone, style, titulo_estilo,
                pad_x=layout.mm(PANEL_PADDING_MM),
            )
            return
        if zone.get("estilo") in ("editorial", "commercial"):
            self._draw_title_card(
                fig, layout, zone, style, titulo_estilo,
                pad_x=layout.mm(4.2),
            )
            return
        bl = self._blocks_config()
        title = self.title if bl.title else None
        subtitle = self.subtitle if bl.subtitle else None
        company = self.company if bl.company else None
        if not (title or subtitle or company):
            return
        x0, y0 = zone["x"], zone["y"]
        x1, y1 = x0 + zone["w"], y0 + zone["h"]
        ancho = x1 - x0
        colors = self._draw_title_background(
            fig, layout, x0, y0, x1, y1, style, titulo_estilo, zorder=1.0
        )
        pad_x = layout.mm(PANEL_PADDING_MM)
        x_text = x0 + pad_x
        pad_top = layout.mm(1.8)
        pad_bottom = layout.mm(1.4)
        tiene_logo_en_cajetin = any(
            f.get("id") == "logo"
            for f in (layout.zones.get("cajetin") or {}).get("filas", [])
        )
        if (
            bl.logo and (self.logo or self.company)
            and not tiene_logo_en_cajetin
            and (y1 - y0) >= layout.mm(8.0)
        ):
            logo_arr = self._logo_array() if self.logo else None
            if logo_arr is not None:
                alto_px, ancho_px = logo_arr.shape[:2]
                box_h = min(layout.mm(8.0), (y1 - y0) * 0.62)
                max_w = min(layout.mm(22.0), ancho * 0.22)
                scale = min(max_w / ancho_px, box_h / alto_px)
                img_w = max(1.0, ancho_px * scale)
                img_h = max(1.0, alto_px * scale)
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
                        facecolor=to_rgba(colors["texto"], 0.16),
                        edgecolor="none", zorder=1.15,
                    )
                )
                initials = "".join(
                    p[0] for p in (self.company or "CC").replace(".", " ").split()
                    if p and p[0].isalnum()
                )[:2].upper() or "CC"
                fig.text(
                    (x_text + mono / 2) / layout.page_w,
                    (my0 + mono / 2) / layout.page_h,
                    initials, ha="center", va="center",
                    fontsize=layout.pt(6.2), fontweight="bold",
                    color=colors["texto"],
                    family=style.title_font, zorder=1.3,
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
                    color=to_rgba(colors["texto"], 0.22),
                    lw=layout.pt(0.5), zorder=1.2,
                )
            )

        if title and subtitle:
            ajustado = fit_text(
                title, ancho_izq, layout.pt(TYPE_TITLE_PT),
                style.title_font, weight="bold",
                min_size=layout.pt(8.0),
            )
            figure_text(fig, x_text, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colors["texto"],
                      ha="left", va="top", family=style.title_font)
            sub = fit_text(
                subtitle, ancho_izq, layout.pt(TYPE_SUBTITLE_PT),
                style.body_font, min_size=layout.pt(5.0),
            )
            figure_text(fig, x_text, y0 + pad_bottom, str(sub),
                      size=sub.size, color=colors["subtitulo"],
                      ha="left", va="bottom", family=style.body_font)
        elif title:
            ajustado = fit_text(
                title, ancho_izq, layout.pt(TYPE_TITLE_PT),
                style.title_font, weight="bold",
                min_size=layout.pt(8.0),
            )
            figure_text(fig, x_text, (y0 + y1) / 2, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colors["texto"],
                      ha="left", va="center", family=style.title_font)
        elif subtitle:
            ajustado = fit_text(
                subtitle, ancho_izq, layout.pt(TYPE_TITLE_PT),
                style.body_font, min_size=layout.pt(7.0),
            )
            figure_text(fig, x_text, (y0 + y1) / 2, str(ajustado),
                      size=ajustado.size, color=colors["texto"],
                      ha="left", va="center", family=style.body_font)
        if company:
            ajustado = fit_text(
                company, ancho_der, layout.pt(7.5), style.body_font,
                weight="bold", min_size=layout.pt(5.0),
            )
            figure_text(fig, x1 - pad_x, y1 - pad_top, str(ajustado),
                      size=ajustado.size, weight="bold",
                      color=colors["texto"],
                      ha="right", va="top", family=style.body_font)
        date = self._date_text()
        if date:
            ajustado = fit_text(
                date, ancho_der, layout.pt(6.0), style.body_font,
                min_size=layout.pt(4.5),
            )
            figure_text(fig, x1 - pad_x, y0 + pad_bottom, str(ajustado),
                      size=ajustado.size, color=colors["meta"],
                      ha="right", va="bottom", family=style.body_font)

    def _draw_title_card(
        self, fig, layout, zone, style, titulo_estilo: TitleStyle, *,
        pad_x: float,
    ) -> None:
        """Draw a wrapped, poster-style title card with configurable colours."""
        x0, y0 = zone["x"], zone["y"]
        x1, y1 = x0 + zone["w"], y0 + zone["h"]
        colors = self._draw_title_background(
            fig, layout, x0, y0, x1, y1, style, titulo_estilo, zorder=1.2
        )
        render = zone.get("render") or {}
        for line in render.get("lineas", []):
            rol = line.get("rol", "titulo")
            text = str(line["texto"])
            if rol == "titulo":
                color = colors["texto"]
                familia = style.title_font
                weight = "bold"
            elif rol == "kicker":
                text = translate(text, self.lang) or text
                color = colors["acento"]
                familia = style.body_font
                weight = "bold"
            else:
                color = colors["subtitulo"]
                familia = style.body_font
                weight = line.get("weight", "normal")
            y = y1 - line["y_top"] - line["h"] / 2
            fig.text(
                (x0 + pad_x) / layout.page_w, y / layout.page_h,
                text, fontsize=line["size"],
                fontweight=weight, color=color, ha="left", va="center",
                family=familia, zorder=4,
            )
        meta = render.get("meta")
        if meta:
            y = y1 - meta["y_top"] - meta["h"] / 2
            ancho_in = x1 - x0 - 2 * pad_x
            company = meta.get("empresa") or ""
            date = meta.get("fecha") or ""
            if company:
                ajustada = fit_text(
                    company, ancho_in * 0.55, meta["size"],
                    style.body_font, weight="bold",
                    min_size=meta["size"] * 0.85,
                )
                fig.text(
                    (x0 + pad_x) / layout.page_w, y / layout.page_h,
                    str(ajustada), fontsize=ajustada.size,
                    fontweight="bold", color=colors["texto"],
                    ha="left", va="center", family=style.body_font,
                    zorder=4,
                )
            if date:
                ajustada = fit_text(
                    date, ancho_in * 0.42, meta["size"],
                    style.body_font, min_size=meta["size"] * 0.85,
                )
                fig.text(
                    (x1 - pad_x) / layout.page_w, y / layout.page_h,
                    str(ajustada), fontsize=ajustada.size,
                    color=colors["meta"], ha="right",
                    va="center", family=style.body_font, zorder=4,
                )

    def _draw_side_panel(self, fig, layout, style) -> None:
        """Single elevated card behind every sidebar section."""
        zone = layout.zones.get("panel_lateral")
        if not zone:
            return
        x0, y0 = zone["x"], zone["y"]
        x1, y1 = x0 + zone["w"], y0 + zone["h"]
        offset = layout.mm(1.1)
        fig.patches.append(
            Rectangle(
                ((x0 + offset) / layout.page_w,
                 (y0 - offset) / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=style.text_color,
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
                facecolor=style.panel_color,
                edgecolor=style.line_color if zone.get("borde", True) else "none",
                linewidth=layout.pt(0.5),
                zorder=0.9,
            )
        )

    def _basemap_xyz(self, ax, layer: BaseLayer, crs_obj, ext,
                     *, zorder: int) -> None:
        """Teselas XYZ con cache persistente y descarga paralela."""
        _configure_tile_cache(self.cache_dir)
        src = TileProvider(
            name=layer.name or "base",
            url=layer.url,
            attribution=layer.attribution or "",
            tile_size=256, min_zoom=0, max_zoom=layer.max_zoom,
        )
        x0, y0, x1, y1 = ext
        wl, wb, wr, wt = transform_bounds(crs_obj, "EPSG:3857", x0, y0, x1, y1)
        img, extent_wm = cx.bounds2img(
            wl, wb, wr, wt, source=src, zoom_adjust=layer.zoom_adjust,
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

    def _basemap_mvt(self, ax, layer: BaseLayer, crs_obj, ext,
                     *, zorder: int, w_mm: float, h_mm: float) -> None:
        """Teselas vectoriales MVT con estilo, reproyectadas al CRS objetivo."""
        x0, y0, x1, y1 = ext
        wl, wb, wr, wt = transform_bounds(crs_obj, "EPSG:3857", x0, y0, x1, y1)
        ancho_px = max(1, int(w_mm / 25.4 * self.dpi))
        alto_px = max(1, int(h_mm / 25.4 * self.dpi))
        zoom = _zoom_mvt(layer, (wl, wb, wr, wt), ancho_px, alto_px)
        img, ext_m = fetch_xyz_vector_tiles(
            layer, (wl, wb, wr, wt), zoom, self.cache_dir, self.session
        )
        ex0, ey0, ex1, ey1 = transform_bounds(
            "EPSG:3857", crs_obj, ext_m[0], ext_m[1], ext_m[2], ext_m[3]
        )
        img = reproject_rgba(img, "EPSG:3857", ext_m, crs_obj,
                               (ex0, ey0, ex1, ey1))
        ax.imshow(
            img, extent=_extent_mpl(ex0, ey0, ex1, ey1), origin="upper",
            interpolation="bilinear", alpha=layer.opacity, zorder=zorder,
        )
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)

    def _draw_main_map(self, fig, ax, layers, rasters, geometrias,
                                crs_obj, ext, style, layout,
                                imagenes_wms=None) -> None:
        ax.set_xlim(ext[0], ext[2])
        ax.set_ylim(ext[1], ext[3])
        ax.set_aspect("equal")
        ax.set_facecolor(style.background_color)

        for layer in layers:
            if layer.type == "xyz":
                try:
                    self._basemap_xyz(ax, layer, crs_obj, ext, zorder=1)
                except Exception as exc:
                    logger.warning("Basemap XYZ no disponible (%s)", exc)
            elif layer.type == "xyzvectortiles":
                try:
                    x0m, y0m, x1m, y1m = layout.zone_mm("mapa_principal")
                    self._basemap_mvt(
                        ax, layer, crs_obj, ext, zorder=1,
                        w_mm=x1m - x0m, h_mm=y1m - y0m,
                    )
                except Exception as exc:
                    logger.warning("Basemap vectorial no disponible (%s)", exc)
            elif layer.type == "wms":
                try:
                    self._draw_wms(
                        ax, layer, ext, crs_obj, zorder=2, images=imagenes_wms
                    )
                except Exception as exc:
                    logger.warning("WMS no disponible (%s)", exc)

        for rd in rasters:
            self._draw_raster(ax, rd)

        for gd in geometrias:
            self._draw_geometry(ax, gd)

        mx0, my0, mx1, my1 = layout.zone_mm("mapa_principal")
        draw_main_grid(
            ax, ext, factor=layout.typography_factor,
            width_mm=mx1 - mx0, height_mm=my1 - my0,
        )
        ax.set_xticks([])
        ax.set_yticks([])

    def _draw_wms(self, ax, layer, bbox, crs_obj, *, zorder: int,
                     images=None) -> None:
        img = None
        if images is not None:
            img = images.get((id(layer), bbox))
        if img is None:
            tam = _wms_size(bbox)
            if tam is None:
                return
            wpx, hpx = tam
            img = fetch_wms(
                layer, bbox, crs_obj, wpx, hpx, self.cache_dir, self.session
            )
        ax.imshow(
            img, extent=_extent_mpl(*bbox), origin="upper", zorder=zorder,
            interpolation="bilinear", alpha=layer.opacity,
        )

    def _draw_raster(self, ax, rd: RasterData, *, zorder: int = 3) -> None:
        entry = rd.entry
        data = np.ma.masked_invalid(rd.data)
        ext = _extent_mpl(*rd.bounds)
        if isinstance(entry, RasterRamp):
            vmin = entry.vmin if entry.vmin is not None else float(
                np.nanmin(rd.data))
            vmax = entry.vmax if entry.vmax is not None else float(
                np.nanmax(rd.data))
            ax.imshow(data, extent=ext, origin="upper", cmap=entry.colormap,
                      norm=Normalize(vmin=vmin, vmax=vmax),
                      alpha=entry.opacity, interpolation="nearest",
                      zorder=zorder)
        elif isinstance(entry, RasterPalette):
            ultimo = entry.classes[-1].maximum
            if not math.isfinite(ultimo):
                ultimo = float(np.nanmax(rd.data)) + 1
            bins = [c.minimum for c in entry.classes] + [ultimo]
            cmap = ListedColormap([c.color for c in entry.classes])
            norm = BoundaryNorm(bins, cmap.N)
            ax.imshow(data, extent=ext, origin="upper", cmap=cmap, norm=norm,
                      alpha=entry.opacity, interpolation="nearest",
                      zorder=zorder)

    def _draw_geometry(self, ax, gd: GeometryData, *,
                           zorder: int = 4) -> None:
        e = gd.entry
        gd.gdf.plot(
            ax=ax, color=e.fill, edgecolor=e.stroke,
            linewidth=e.stroke_width, alpha=e.opacity, zorder=zorder,
        )

    # -- cajetin -------------------------------------------------------------

    def _elevate_title_block(self, fig, layout, rows, style) -> None:
        """Draw one shadow and one background behind a floating cartouche.

        Per-row shadows make a floating panel look like a stack of cards. For
        poster layouts we instead elevate the cartouche as a single object and
        fill the gaps between rows with the panel colour.
        """
        if not rows or "panel_lateral" in layout.zones:
            return
        x0 = min(f["x0"] for f in rows.values())
        y0 = min(f["y0"] for f in rows.values())
        x1 = max(f["x1"] for f in rows.values())
        y1 = max(f["y1"] for f in rows.values())
        offset = layout.mm(1.2)
        fig.patches.append(
            Rectangle(
                ((x0 + offset) / layout.page_w,
                 (y0 - offset) / layout.page_h),
                (x1 - x0) / layout.page_w,
                (y1 - y0) / layout.page_h,
                transform=fig.transFigure,
                facecolor=style.text_color,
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
                facecolor=style.panel_color,
                edgecolor="none",
                zorder=0.9,
            )
        )

    # -- ISO 5457 / ISO 7200 sheet furniture --------------------------------

    def _draw_iso(self, fig, layout, crs_obj, ext, scale, style) -> None:
        """Draw the clean ISO frame and ISO 7200 title block."""
        del ext
        iso = layout.iso or {}
        tb = iso.get("bloque_titulo")
        if tb:
            self._draw_iso_title_block(
                fig, layout, tb, crs_obj, scale, style
            )
        marco = iso.get("marco")
        if not marco:
            return
        x0 = float(marco["x"])
        y0 = float(marco["y"])
        x1 = x0 + float(marco["w"])
        y1 = y0 + float(marco["h"])
        figure_rect(
            fig, x0, y0, x1, y1, fc="none", ec=style.text_color,
            lw=0.7 * 72.0 / 25.4, zorder=40,
        )
        fig.patches[-1].set_clip_on(False)

    def _draw_iso_title_block(
        self, fig, layout, tb, crs_obj, scale, style
    ) -> None:
        """Draw an ISO 7200 title block attached to the bottom-right corner.

        Cell text is laid out with measured padding, label/value hierarchy and
        height-aware wrapping so every field stays legible and inside its box.
        """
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
        color = style.text_color
        muted = style.muted_color
        lw_thick = 0.7 * 72.0 / 25.4
        lw_thin = 0.25 * 72.0 / 25.4
        pad_x = layout.mm(1.25)
        pad_y = layout.mm(1.0)
        label_fs = layout.pt(4.8)
        label_min = layout.pt(3.6)
        value_fs = layout.pt(7.8)
        value_min = layout.pt(5.2)
        title_fs = layout.pt(11.0)
        title_min = layout.pt(7.5)
        line_factor = 0.3528 * 1.20
        ax.add_patch(
            Rectangle(
                (0.0, 0.0), w, h, fc=style.panel_color, ec="none",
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

        def _cell(xa, xb, ya, yb, rotulo, value, *, title=False,
                  bold=False, family=None, size=None, min_size=None):
            if xb - xa < 0.5 or yb - ya < 0.5:
                return
            fam = family or style.body_font
            inner_w = max(1.0, xb - xa - 2.0 * pad_x)
            rotulo_txt = str(
                translate(rotulo, self.lang) or rotulo
            ).upper()
            rot = fit_text(
                rotulo_txt, inner_w, label_fs, style.body_font,
                weight="bold", min_size=label_min,
            )
            ax.text(
                xa + pad_x, yb - pad_y, str(rot), ha="left", va="top",
                fontsize=rot.size, fontweight="bold", color=muted,
                family=style.body_font, clip_on=True, zorder=4,
            )
            label_h = rot.size * line_factor
            val_top = yb - pad_y - label_h - layout.mm(0.5)
            val_bottom = ya + pad_y
            avail_h = max(0.4, val_top - val_bottom)
            text = str(value if value not in (None, "") else "-")
            base_size = size or (title_fs if title else value_fs)
            floor_size = min_size or (
                title_min if title else value_min
            )
            weight = "bold" if (title or bold) else "normal"
            max_lines = max(
                1, int(avail_h / max(0.4, base_size * line_factor))
            )
            lines = wrap_text(
                text, inner_w, base_size, fam, weight=weight,
                max_lines=max_lines, min_size=floor_size,
            )
            if not lines:
                return
            line_h = lines[0].size * line_factor
            total_h = len(lines) * line_h
            if total_h > avail_h + 1e-6:
                max_fit = max(1, int(avail_h / max(0.4, line_h)))
                lines = wrap_text(
                    text, inner_w, base_size, fam, weight=weight,
                    max_lines=max_fit, min_size=floor_size,
                )
                if not lines:
                    return
                line_h = lines[0].size * line_factor
                total_h = len(lines) * line_h
            y_cursor = val_bottom + (avail_h + total_h) / 2.0
            for ln in lines:
                ax.text(
                    xa + pad_x, y_cursor - line_h / 2.0, str(ln),
                    ha="left", va="center", fontsize=ln.size,
                    fontweight=weight, color=color, family=fam,
                    clip_on=True, zorder=4,
                )
                y_cursor -= line_h

        propietario = self.company or self.author or "CartoCanvas"
        creador = self.author or self.company or "CartoCanvas"
        approver = (
            self.approver or self.author or self.company or "CartoCanvas"
        )
        type = self.document_type or translate(
            "PLANO CARTOGRÁFICO", self.lang
        ) or "CARTOGRAPHIC PLAN"
        projection = self._compact_projection(crs_obj)
        escala_txt = f"1:{format_integer(scale, self.lang)}"
        if layout.orientation == "apaisado":
            orient_txt = "Landscape" if self.lang == "EN" else "Apaisado"
        else:
            orient_txt = "Portrait" if self.lang == "EN" else "Vertical"
        papel = f"{layout.format} · {orient_txt}"

        # Row heights: title, ownership, identifying, administrative.
        h1 = h * 0.29
        h2 = h * 0.22
        h3 = h * 0.23
        y_a = h
        y_b = y_a - h1
        y_c = y_b - h2
        y_d = y_c - h3

        # Row 1: title + supplementary title.
        xa = w * 0.62
        _cell(
            0.0, xa, y_b, y_a, "TÍTULO", self.title or "-",
            title=True, family=style.title_font,
        )
        _cell(
            xa, w, y_b, y_a, "TÍTULO SUPLEMENTARIO", self.subtitle,
            size=layout.pt(7.6),
        )
        _vline(xa, y_b, y_a)

        # Row 2: legal owner, creator, approval person.
        x1 = w * 0.42
        x2 = w * 0.71
        _cell(0.0, x1, y_c, y_b, "PROPIETARIO LEGAL", propietario)
        _cell(x1, x2, y_c, y_b, "CREADO POR", creador)
        _cell(x2, w, y_c, y_b, "APROBADO POR", approver)
        _vline(x1, y_c, y_b)
        _vline(x2, y_c, y_b)

        # Row 3: identification, revision, date, sheet, language.
        x1 = w * 0.34
        x2 = w * 0.49
        x3 = w * 0.72
        x4 = w * 0.87
        _cell(
            0.0, x1, y_d, y_c, "NÚMERO DE IDENTIFICACIÓN",
            self.drawing_code or "-",
        )
        _cell(x1, x2, y_d, y_c, "ÍNDICE DE REVISIÓN", self.version or "-")
        _cell(x2, x3, y_d, y_c, "FECHA DE EDICIÓN", self._iso_date())
        _cell(x3, x4, y_d, y_c, "HOJA", "1 / 1")
        _cell(x4, w, y_d, y_c, "IDIOMA", self.lang.lower())
        for xv in (x1, x2, x3, x4):
            _vline(xv, y_d, y_c)

        # Row 4: document type, projection/CRS, scale, sheet size.
        x1 = w * 0.27
        x2 = w * 0.64
        x3 = w * 0.81
        _cell(0.0, x1, 0.0, y_d, "TIPO DE DOCUMENTO", type)
        _cell(x1, x2, 0.0, y_d, "PROYECCIÓN", projection)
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

    def _draw_title_block(self, fig, layout, filas_cajetin, crs_obj, ext,
                         scale, area, rows, legend, locator_layers,
                         style, e2, imagenes_wms) -> None:
        if not filas_cajetin:
            return
        bl = self._blocks_config()
        if "cajetin" in layout.zones and layout.title_block().get("sombra"):
            self._elevate_title_block(fig, layout, filas_cajetin, style)

        # 1) Norte + escala grafica (ambos activables por separado).
        if (
            "norte_escala" in filas_cajetin
            and (bl.north or bl.scale)
        ):
            self._draw_north_and_scale(
                fig, layout, filas_cajetin["norte_escala"], scale, style,
                bl,
            )

        # 2) Datos / cajetin tecnico
        if "datos" in filas_cajetin and bl.metadata:
            self._draw_data(fig, layout, filas_cajetin["datos"], scale,
                                crs_obj, ext, area, style)

        # 3) Leyenda dinamica
        if "leyenda" in filas_cajetin and bl.legend:
            self._draw_legend(fig, layout, filas_cajetin["leyenda"],
                                  legend, rows, style)

        # 4) Situacion (solo basemap, marco de estudio y marcador)
        if "situacion" in filas_cajetin and bl.locator:
            self._draw_locator(fig, layout, filas_cajetin["situacion"],
                                    crs_obj, ext, locator_layers, style,
                                    e2, imagenes_wms)

        # 5) Fuentes
        if "fuentes" in filas_cajetin and bl.sources:
            self._draw_sources(fig, layout, filas_cajetin["fuentes"],
                                  locator_layers, style)

        # 6) Bloques editoriales opcionales
        if "logo" in filas_cajetin and bl.logo:
            self._draw_logo(fig, layout, filas_cajetin["logo"], style)
        if "notas" in filas_cajetin and bl.notes:
            self._draw_notes(fig, layout, filas_cajetin["notas"], style)

    def _draw_north_and_scale(self, fig, layout, zone, scale, style,
                              bl: Blocks) -> None:
        ax = new_box(fig, layout, zone, style=style)
        factor = layout.typography_factor
        pad = layout.mm(PANEL_PADDING_MM)
        alto = zone["h"]
        ancho = zone["w"]
        apilado = (
            bl.north and bl.scale and ancho < layout.mm(46.0)
            and alto >= layout.mm(15.0)
        )
        normalizado_horizontal = (
            layout.template == "normalized"
            and layout.orientation == "apaisado"
        )
        if bl.north:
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
            if bl.scale and not apilado:
                if normalizado_horizontal:
                    gap = 5.0 * factor
                    ancho_barra = max(
                        10.0, ancho - 2 * pad - ancho_flecha - gap
                    )
                    _, seg_mm, _ = _scale_bar_geometry(
                        scale, ancho_barra, factor, self.lang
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
                if normalizado_horizontal and bl.scale and apilado:
                    _, seg_mm, _ = _scale_bar_geometry(
                        scale, ancho_barra, factor, self.lang
                    )
                    ancho_real = 4.0 * seg_mm
                    x_barra = max(pad, (ancho - ancho_real) / 2.0)
                else:
                    x_barra = pad
            north_arrow(
                ax, x_flecha, y_flecha, s=1.0, factor=factor * s_flecha,
                color=style.corporate_color,
                acento=style.accent_color,
            )
        else:
            x_barra = pad
            ancho_barra = max(10.0, ancho - 2 * pad)
            y_barra = max(
                2.9 * factor, (alto - 7.1 * factor) / 2 + 2.9 * factor
            )
            if normalizado_horizontal and bl.scale:
                _, seg_mm, _ = _scale_bar_geometry(
                    scale, ancho_barra, factor, self.lang
                )
                ancho_real = 4.0 * seg_mm
                x_barra = max(pad, (ancho - ancho_real) / 2.0)
        if bl.scale:
            etiqueta_escala = (
                f"{translate('Escala', self.lang)} "
                f"1:{format_integer(scale, self.lang)}"
            )
            scale_bar(
                ax, x_barra, y_barra, scale, left_aligned=True,
                max_width_mm=ancho_barra, factor=factor, lang=self.lang,
                color=style.corporate_color,
                text_color=style.muted_color,
                scale_label=etiqueta_escala,
            )

    @staticmethod
    def _compact_projection(crs_obj) -> str:
        """Compact CRS label for ISO title-block and metadata cells."""
        if crs_obj is None:
            return "-"
        try:
            epsg = crs_obj.to_epsg()
        except Exception:
            epsg = None
        if epsg:
            return f"EPSG:{epsg}"
        return crs_mod.projection_name(crs_obj)

    def _data_rows(
        self, scale, crs_obj, ext, *, proyeccion_corta: bool = False
    ):
        del scale  # the representative fraction sits with the scale bar
        lat, lon = crs_mod.center_latlon(ext, crs_obj)
        lat_s = f"{lat:.4f}° {translate('N' if lat >= 0 else 'S', self.lang)}"
        lon_s = f"{abs(lon):.4f}° {translate('E' if lon >= 0 else 'O', self.lang)}"
        rows: list[tuple[str, str]] = []
        rows.append((
            translate("Proyección", self.lang) or "Proyección",
            self._compact_projection(crs_obj)
            if proyeccion_corta
            else crs_mod.projection_name(crs_obj),
        ))
        rows.append((
            translate("Centro", self.lang) or "Centro",
            f"{lat_s}   {lon_s}",
        ))
        rows += [(d.label, d.value) for d in self.metadata]
        if self.drawing_code:
            rows.append((
                translate("Código", self.lang) or "Código",
                self.drawing_code,
            ))
        if self.version:
            rows.append((
                translate("Versión", self.lang) or "Versión",
                self.version,
            ))
        if self.author:
            rows.append((
                translate("Autor", self.lang) or "Autor",
                self.author,
            ))
        return rows

    def _draw_data(self, fig, layout, zone, scale, crs_obj, ext, area,
                       style) -> None:
        ax = new_box(fig, layout, zone, style=style)
        rows = self._data_rows(
            scale, crs_obj, ext, proyeccion_corta=bool(layout.iso)
        )
        if not rows:
            return

        pad = layout.mm(PANEL_PADDING_MM)
        h = zone["h"]
        n = len(rows)
        if h <= 0:
            return
        tam = layout.pt(TYPE_BODY_PT)
        cab = layout.header_mm if zone.get("titulo") else 0.0
        extra_cfg = zone.get("extra") or {}
        base_pitch = float(extra_cfg.get("largo_fila", layout.mm(4.1)))
        min_pitch = layout.mm(2.6)
        # First/last row centres inside the body area below the panel header.
        y_primera = h - cab - layout.mm(2.35)
        y_minima = layout.mm(2.35)
        disponible = max(0.0, y_primera - y_minima)
        capacidad = max(1, int(disponible / min_pitch + 1e-9) + 1)
        if capacidad >= n:
            if n > 1:
                pitch = min(disponible / (n - 1), base_pitch * 1.45)
                pitch = max(min_pitch, pitch)
            else:
                pitch = base_pitch
            visible = n
            extra = 0
        else:
            visible = max(1, capacidad - 1)
            extra = n - visible
            pitch = min_pitch
        if y_primera < y_minima - 1e-6:
            return

        total_lineas = visible + (1 if extra > 0 else 0)
        for i in range(visible):
            k, v = rows[i]
            yy = y_primera - i * pitch
            if yy < y_minima - 1e-6:
                break
            if i % 2 == 1:
                ax.add_patch(
                    Rectangle(
                        (pad * 0.35, yy - pitch * 0.5),
                        max(0.5, zone["w"] - pad * 0.7), pitch,
                        fc=to_rgba(style.corporate_color, 0.035),
                        ec="none", zorder=-1, clip_on=True,
                    )
                )
            label = fit_text(
                k, max(4.0, zone["w"] * 0.42), tam, style.body_font,
                weight="bold", min_size=layout.pt(4.0),
            )
            label_width = text_width_mm(
                str(label), label.size, style.body_font,
                weight="bold",
            )
            hueco = layout.mm(2.0)
            ancho_valor = max(
                4.0, zone["w"] - 2 * pad - label_width - hueco
            )
            value = fit_text(
                v, ancho_valor, tam, style.body_font,
                min_size=layout.pt(4.0),
            )
            ax.text(
                pad, yy, str(label), fontsize=label.size,
                fontweight="bold", va="center", color=style.muted_color,
                family=style.body_font, clip_on=True,
            )
            ax.text(
                zone["w"] - pad, yy, str(value), fontsize=value.size,
                va="center", ha="right", color=style.text_color,
                family=style.body_font, clip_on=True,
            )
            if i < total_lineas - 1:
                ax.plot(
                    [pad * 0.5, zone["w"] - pad * 0.5],
                    [yy - pitch / 2] * 2,
                    color=style.line_color, lw=layout.pt(HAIRLINE_PT),
                    clip_on=True,
                )
        if extra > 0:
            yy = y_primera - visible * pitch
            if yy >= y_minima - 1e-6:
                ax.text(
                    pad, yy, f"… +{extra}", fontsize=tam,
                    va="center", color=style.muted_color,
                    family=style.body_font, style="italic",
                    clip_on=True,
                )

    def _plan_legend_panel(self, layout, zone, n: int):
        """Return ``(n_cols, rows_per_col, paso, col_w)`` for a legend panel.

        Columns are selected column-major. Up to three columns are allowed;
        beyond that the row pitch is compressed until it would become
        unreadable, at which point a ``LayoutError`` names the layout.
        """
        pad = layout.mm(PANEL_PADDING_MM)
        _, pitch = self._row_metrics(layout, zone)
        cab = layout.header_mm if zone.get("titulo") else 0.0
        start = cab + layout.mm(1.6)
        fondo = layout.mm(1.8)
        disponible = zone["h"] - start - fondo
        if n <= 0:
            return 1, 1, pitch, zone["w"] - 2 * pad
        if disponible <= 0:
            raise LayoutError(
                f"La leyenda no tiene altura util ({zone['h']:.1f} mm) en el "
                f"layout '{self.layout}'."
            )
        # The first baseline sits at the top of the content box, so a column
        # fits ``floor(disponible / paso) + 1`` rows, not ``floor(...)``.
        rows_per_column = max(1, math.floor(disponible / pitch) + 1)
        columns = max(1, math.ceil(n / rows_per_column))
        if columns > 3:
            columns = 3
            rows_per_column = math.ceil(n / columns)
            pitch = disponible / (rows_per_column - 1) if rows_per_column > 1 else pitch
            if pitch < layout.mm(3.2):
                raise LayoutError(
                    f"La leyenda con {n} filas no cabe en el layout "
                    f"'{self.layout}' (maximo 3 columnas). Usa una leyenda "
                    "mas compacta o un layout con mas altura."
                )
        gap = layout.mm(2.0)
        column_width = (zone["w"] - 2 * pad - (columns - 1) * gap) / columns
        if column_width < layout.mm(14.0) and columns > 1:
            raise LayoutError(
                f"La leyenda con {n} filas necesita columnas demasiado "
                f"estrechas en el layout '{self.layout}'."
            )
        return columns, rows_per_column, pitch, column_width

    def _draw_legend(self, fig, layout, zone, legend, rows, style) -> None:
        zona_tit = dict(zone)
        titulo_leyenda = (legend.title or "").strip()
        if not titulo_leyenda or titulo_leyenda.upper() in ("LEYENDA", "LEGEND"):
            titulo_leyenda = zone.get("titulo") or "LEGEND"
        zona_tit["titulo"] = translate(titulo_leyenda, self.lang) or titulo_leyenda
        ax = new_box(fig, layout, zona_tit, style=style)
        if not rows:
            return

        plan = (zone.get("extra") or {}).get("plan")
        n_cols_legacy = 1
        if plan:
            pad = float(plan["pad_x"])
            start = float(plan["inicio"])
            rows_per_column = int(plan["rows_per_col"])
            pitch = float(plan["paso"])
            column_width = float(plan["col_w"])
            gap = float(plan["gap"])
            sw = float(plan["swatch_w"])
            sh = float(plan["swatch_h"])
            visible = min(len(rows), int(plan["visibles"]))
            extra = int(plan["extra"])
            # Let the rows breathe when the panel has spare height.
            bottom = max(layout.mm(3.2), pitch * 0.55)
            disponible = zone["h"] - start - bottom
            if rows_per_column > 1 and disponible > (rows_per_column - 1) * pitch:
                pitch = min(
                    pitch * 1.3, disponible / (rows_per_column - 1)
                )
        else:
            pad = layout.mm(PANEL_PADDING_MM)
            cab = layout.header_mm if zone.get("titulo") else 0.0
            start = cab + layout.mm(1.6)
            fondo = layout.mm(1.8)
            n_cols_legacy, rows_per_column, pitch, column_width = (
                self._plan_legend_panel(layout, zone, len(rows))
            )
            gap = layout.mm(2.0)
            sw = layout.mm(4.5)
            sh = layout.mm(3.0)
            visible = len(rows)
            extra = 0

        tam = layout.pt(TYPE_BODY_PT)
        gap_item = layout.mm(1.8)
        total = visible + (1 if extra > 0 else 0)
        n_cols_plan = int(plan["n_cols"]) if plan else n_cols_legacy
        y_limite = pad if plan else fondo
        if n_cols_plan > 1:
            y_top_div = zone["h"] - start + layout.mm(1.0)
            y_bot_div = max(layout.mm(2.0), zone["h"] - start
                            - rows_per_column * pitch)
            for col_i in range(1, n_cols_plan):
                x_div = pad + col_i * (column_width + gap) - gap / 2
                ax.plot(
                    [x_div, x_div], [y_bot_div, y_top_div],
                    color=to_rgba(style.line_color, 0.8),
                    lw=layout.pt(HAIRLINE_PT), clip_on=True, zorder=1,
                )
        for i in range(total):
            col = i // rows_per_column
            fila_col = i % rows_per_column
            x_col = pad + col * (column_width + gap)
            yy = zone["h"] - start - fila_col * pitch
            if yy < y_limite - 1e-6:
                if plan:
                    break
                raise LayoutError(
                    f"La leyenda desborda su panel en el layout "
                    f"'{self.layout}'."
                )
            if i >= visible:
                label = fit_text(
                    f"… +{extra}", column_width, tam, style.body_font,
                    min_size=layout.pt(4.2),
                )
                ax.text(
                    x_col, yy, str(label), fontsize=label.size,
                    va="center", style="italic", color=style.muted_color,
                    family=style.body_font, clip_on=True,
                )
                continue
            row = rows[i]
            if row["tipo"] == "clase":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=row["color"],
                                       ec=to_rgba(style.text_color, 0.35),
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True, zorder=2))
                range_label = row.get("rango") or ""
                desc = visible_description(range_label, row.get("etiqueta"))
                self._legend_row_text(
                    ax, layout, style, x_col, yy, column_width, sw, range_label, desc,
                    tam, gap_item,
                )
            elif row["tipo"] == "gradiente":
                self._gradient_bar(
                    ax, x_col, yy - sh / 2, sw * 1.7, sh,
                    row["colormap"], lw=layout.pt(HAIRLINE_PT),
                    edge_color=to_rgba(style.text_color, 0.35),
                )
                range_label = row.get("rango") or ""
                desc = visible_description(range_label, row.get("etiqueta"))
                self._legend_row_text(
                    ax, layout, style, x_col, yy, column_width, sw * 1.7, range_label,
                    desc, tam, gap_item,
                )
            elif row["tipo"] == "color":
                ax.add_patch(Rectangle((x_col, yy - sh / 2), sw, sh,
                                       fc=row["relleno"], ec=row["borde"],
                                       lw=layout.pt(HAIRLINE_PT),
                                       clip_on=True, zorder=2))
                label = fit_text(
                    row.get("etiqueta", ""), column_width - sw - gap_item, tam,
                    style.body_font, min_size=layout.pt(4.2),
                )
                ax.text(x_col + sw + gap_item, yy, str(label),
                        fontsize=label.size, va="center",
                        family=style.body_font, clip_on=True)
            elif row["tipo"] == "texto":
                label = fit_text(
                    row.get("etiqueta", ""), column_width, tam,
                    style.body_font, min_size=layout.pt(4.2),
                )
                ax.text(x_col, yy, str(label), fontsize=label.size,
                        va="center", color=row["color"] or style.text_color,
                        family=style.body_font, clip_on=True)

    def _legend_row_text(
        self, ax, layout, style, x_col, yy, column_width, sw, range_label, desc, tam,
        gap=None,
    ) -> None:
        """Draw range on the left and an optional distinct description right."""
        gap = layout.mm(1.8) if gap is None else gap
        ancho_desc = 0.0
        if desc:
            desc_medido = text_width_mm(desc, tam, style.body_font)
            ancho_desc = min(desc_medido, max(0.0, column_width * 0.45))
        reserva_desc = ancho_desc + gap if desc and ancho_desc > 1.0 else 0.0
        range_width = max(3.0, column_width - sw - gap - reserva_desc)
        rango_aj = fit_text(
            range_label, range_width, tam, style.body_font, weight="bold",
            min_size=layout.pt(4.2),
        )
        ax.text(
            x_col + sw + gap, yy, str(rango_aj), fontsize=rango_aj.size,
            va="center", fontweight="bold", family=style.body_font,
            color=style.text_color, clip_on=True, zorder=2,
        )
        if desc and ancho_desc > 1.0:
            desc_aj = fit_text(
                desc, ancho_desc, tam, style.body_font,
                min_size=layout.pt(4.2),
            )
            ax.text(
                x_col + column_width, yy, str(desc_aj), fontsize=desc_aj.size,
                va="center", ha="right", style="italic",
                color=style.muted_color, family=style.body_font,
                clip_on=True,
            )

    @staticmethod
    def _gradient_bar(ax, x: float, y: float, w: float, h: float,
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

    def _draw_locator(self, fig, layout, zone, crs_obj, ext,
                           locator_layers, style,
                           e2=None, imagenes_wms=None) -> None:
        zona_tit = dict(zone)
        if zona_tit.get("titulo"):
            escala_str = format_integer(self.locator_scale, self.lang)
            zona_tit["titulo"] = format_text(
                zona_tit["titulo"], self.lang, scale=escala_str
            )
        new_box(fig, layout, zona_tit, style=style)

        x0, y0, x1, y1 = ext
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        if e2 is None:
            e2 = self._locator_extent(zone, ext, layout)

        pad = layout.mm(PANEL_PADDING_MM * 0.5)
        cab = layout.header_mm
        ix0, iy0 = zone["x0"] + pad, zone["y0"] + pad
        ix1 = zone["x1"] - pad
        iy1 = zone["y1"] - cab - pad * 0.5
        if ix1 <= ix0 or iy1 <= iy0:
            logger.warning("El mapa de situacion no tiene area util.")
            return
        ax = layout.fig_axes(fig, ix0, iy0, ix1, iy1)
        ax.set_zorder(3)
        ax.set_xlim(e2[0], e2[2])
        ax.set_ylim(e2[1], e2[3])
        ax.set_aspect("equal")
        ax.set_facecolor(style.background_color)

        # Basemaps are optional (and disabled in hermetic tests). Data
        # rasters are intentionally NOT drawn here: at 1:8M they are
        # invisible and expensive to reproject.
        for layer in locator_layers:
            if layer.type == "xyz":
                try:
                    self._basemap_xyz(ax, layer, crs_obj, e2, zorder=1)
                except Exception as exc:
                    logger.warning("Relief del localizador no disponible (%s)",
                                   exc)
            elif layer.type == "xyzvectortiles":
                try:
                    self._basemap_mvt(
                        ax, layer, crs_obj, e2, zorder=1,
                        w_mm=ix1 - ix0, h_mm=iy1 - iy0,
                    )
                except Exception as exc:
                    logger.warning(
                        "Basemap vectorial del localizador no disponible (%s)",
                        exc,
                    )
            elif layer.type == "wms":
                try:
                    self._draw_wms(
                        ax, layer, e2, crs_obj, zorder=2,
                        images=imagenes_wms,
                    )
                except Exception as exc:
                    logger.warning("WMS del localizador no disponible (%s)",
                                   exc)

        # Study-area rectangle: thin, high-contrast, no fill. At 1:8M a small
        # study area can be sub-pixel, so enforce a 1.8 mm minimum legibility
        # size around its true centre without pretending it is the exact size.
        factor = layout.typography_factor
        ancho_px_mm = max(1e-6, ix1 - ix0)
        alto_px_mm = max(1e-6, iy1 - iy0)
        rect_w = max(x1 - x0, 1.8 * factor * (e2[2] - e2[0]) / ancho_px_mm)
        rect_h = max(y1 - y0, 1.8 * factor * (e2[3] - e2[1]) / alto_px_mm)
        ax.add_patch(
            Rectangle(
                (cx0 - rect_w / 2, cy0 - rect_h / 2), rect_w, rect_h,
                fill=False, ec=style.marker_color,
                lw=1.1 * factor, zorder=9, clip_on=True,
            )
        )

        draw_locator_grid(ax, e2, factor=factor)
        if self.center_marker:
            ax.plot(
                cx0, cy0, "s", ms=5.5 * factor,
                mfc=to_rgba(style.marker_color, 0.35),
                mec=to_rgba(style.marker_color, 0.9),
                mew=0.5 * factor, zorder=10,
            )
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_linewidth(0.85 * factor)
            sp.set_color(style.corporate_color)

    def _draw_sources(self, fig, layout, zone, locator_layers,
                         style) -> None:
        ax = new_box(fig, layout, zone, style=style)
        main_layers = self._resolve_layers(self.main_layers, "principal")
        text = self._sources_text(main_layers, locator_layers)
        if not text:
            return
        pad = layout.mm(PANEL_PADDING_MM)
        ancho = max(5.0, zone["w"] - 2 * pad)
        tam = layout.pt(TYPE_CAPTION_PT)
        disponible = max(0.5, zone["h"] - 2 * layout.mm(1.2))
        max_lineas = (zone.get("extra") or {}).get("max_lineas")
        if max_lineas is None:
            line_h_ref = tam * 0.3528 * 1.28
            max_lineas = max(1, int(disponible / max(0.5, line_h_ref)))
        lines = wrap_text(
            text, ancho, tam, style.body_font,
            max_lines=max(1, int(max_lineas)), min_size=layout.pt(3.6),
        )
        if not lines:
            return
        line_h = lines[0].size * 0.3528 * 1.28
        # Never trust a line count measured for a taller natural row: the
        # responsive allocator may have shrunk this strip to a shorter slot.
        # Re-wrap with the number of lines that really fits its final height.
        cabida = max(1, int((disponible + 1e-6) / max(0.5, line_h)))
        if len(lines) > cabida:
            lines = wrap_text(
                text, ancho, tam, style.body_font,
                max_lines=cabida, min_size=layout.pt(3.6),
            )
            if not lines:
                return
            line_h = lines[0].size * 0.3528 * 1.28
        total_h = len(lines) * line_h
        y_top = (zone["h"] + total_h) / 2
        for i, line in enumerate(lines):
            y = y_top - line_h * (i + 0.5)
            ax.text(
                pad, y, str(line), ha="left", va="center",
                fontsize=line.size, color=style.muted_color,
                family=style.body_font, clip_on=True,
            )

    def _draw_notes(self, fig, layout, zone, style) -> None:
        ax = new_box(fig, layout, zone, style=style)
        text = (self.notes or "").strip()
        if not text:
            return
        pad = layout.mm(PANEL_PADDING_MM)
        ancho = max(5.0, zone["w"] - 2 * pad)
        tam = layout.pt(TYPE_BODY_PT)
        cab = layout.header_mm if zone.get("titulo") else 0.0
        top_pad = layout.mm(0.8)
        bottom_pad = layout.mm(0.7)
        y_top = zone["h"] - cab - top_pad
        area_h = max(0.5, y_top - bottom_pad)
        line_factor = 0.3528 * 1.08
        line_h_ref = max(0.5, tam * line_factor)
        capacidad = max(1, int(area_h / line_h_ref + 1e-9))
        lines = wrap_text(
            text, ancho, tam, style.body_font,
            max_lines=min(10, capacidad), min_size=layout.pt(4.2),
        )
        if not lines:
            return
        line_h = lines[0].size * line_factor
        total_h = len(lines) * line_h
        # Keep the text block inside the note body below the panel header.
        y_first = y_top - max(0.0, (area_h - total_h) / 2.0) - line_h / 2.0
        for i, line in enumerate(lines):
            yy = y_first - i * line_h
            if yy < bottom_pad - line_h / 2.0:
                break
            ax.text(
                pad, yy, str(line), fontsize=line.size, va="center",
                color=style.text_color, family=style.body_font,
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

    def _draw_logo(self, fig, layout, zone, style) -> None:
        ax = new_box(fig, layout, zone, style=style)
        bl = self._blocks_config()
        pad = layout.mm(PANEL_PADDING_MM)
        h = zone["h"]
        w = zone["w"]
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
                    scale = min(max_w / ancho_px, box_h / alto_px)
                    img_w = max(1.0, ancho_px * scale)
                    img_h = max(1.0, alto_px * scale)
                    iy0 = (h - img_h) / 2
                    ax.imshow(
                        arr, extent=(x0, x0 + img_w, iy0, iy0 + img_h),
                        aspect="auto", zorder=3, interpolation="lanczos",
                    )
                    x0 += img_w + layout.mm(2.4)
                    dibujado_img = True
        if not dibujado_img:
            initials = "".join(
                p[0] for p in (self.company or "CC").replace(".", " ").split()
                if p and p[0].isalnum()
            )[:2].upper() or "CC"
            size = min(box_h, layout.mm(8.0), w * 0.24)
            yb = (h - size) / 2
            rr = min(layout.mm(1.2), size * 0.18)
            ax.add_patch(
                FancyBboxPatch(
                    (x0 + rr, yb + rr), size - 2 * rr, size - 2 * rr,
                    boxstyle=f"round,pad={rr}",
                    fc=style.corporate_color,
                    ec="none", zorder=3,
                )
            )
            ax.add_patch(
                Rectangle(
                    (x0 + rr, yb), size - 2 * rr, layout.mm(0.7),
                    fc=style.accent_color, ec="none", zorder=4,
                )
            )
            ax.text(
                x0 + size / 2, yb + size / 2, initials,
                ha="center", va="center", fontsize=layout.pt(7.5),
                fontweight="bold", color="#FFFFFF",
                family=style.title_font, zorder=4, clip_on=True,
            )
            x0 += size + layout.mm(2.4)
        company = self.company if bl.company else None
        date = self._date_text()
        ancho_disp = max(2.0, w - x0 - pad)
        if company and date:
            ancho_necesario = (
                text_width_mm(company, layout.pt(7.0), style.body_font,
                               weight="bold")
                + text_width_mm(date, layout.pt(5.6), style.body_font)
                + layout.mm(1.8)
            )
            if ancho_necesario > ancho_disp * 0.90 and h >= layout.mm(9.5):
                # Narrow card: stack company and date instead of colliding.
                ajustada = fit_text(
                    company, ancho_disp, layout.pt(6.6), style.body_font,
                    weight="bold", min_size=layout.pt(4.4),
                )
                ax.text(
                    x0, h / 2 + layout.mm(1.2), str(ajustada),
                    fontsize=ajustada.size, fontweight="bold", va="center",
                    color=style.text_color,
                    family=style.body_font, clip_on=True,
                )
                ajustada_f = fit_text(
                    date, ancho_disp, layout.pt(5.2), style.body_font,
                    min_size=layout.pt(3.8),
                )
                ax.text(
                    x0, h / 2 - layout.mm(1.4), str(ajustada_f),
                    fontsize=ajustada_f.size, va="center",
                    color=style.muted_color, family=style.body_font,
                    clip_on=True,
                )
            else:
                ancho_emp = ancho_disp * 0.56
                ajustada = fit_text(
                    company, ancho_emp, layout.pt(7.0), style.body_font,
                    weight="bold", min_size=layout.pt(4.6),
                )
                ax.text(
                    x0, h / 2, str(ajustada), fontsize=ajustada.size,
                    fontweight="bold", va="center", color=style.text_color,
                    family=style.body_font, clip_on=True,
                )
                ajustada_f = fit_text(
                    date, max(2.0, ancho_disp - ancho_emp - layout.mm(2.4)),
                    layout.pt(5.6), style.body_font,
                    min_size=layout.pt(4.0),
                )
                ax.text(
                    w - pad, h / 2, str(ajustada_f),
                    fontsize=ajustada_f.size, va="center", ha="right",
                    color=style.muted_color, family=style.body_font,
                    clip_on=True,
                )
        elif company:
            ajustada = fit_text(
                company, ancho_disp, layout.pt(7.0), style.body_font,
                weight="bold", min_size=layout.pt(4.6),
            )
            ax.text(
                x0, h / 2, str(ajustada), fontsize=ajustada.size,
                fontweight="bold", va="center", color=style.text_color,
                family=style.body_font, clip_on=True,
            )
        elif date:
            ajustada = fit_text(
                date, ancho_disp, layout.pt(5.8), style.body_font,
                min_size=layout.pt(4.0),
            )
            ax.text(
                w - pad, h / 2, str(ajustada), fontsize=ajustada.size,
                va="center", ha="right", color=style.muted_color,
                family=style.body_font, clip_on=True,
            )
