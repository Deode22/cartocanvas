"""Valores por defecto: capas base, escalas, colores y fuentes."""

from __future__ import annotations

# Capas base por defecto (se pueden sustituir por completo en CartoMap).
# Mapa principal: Esri World Imagery (XYZ) + ortofoto IGN (WMS).
DEFAULT_CAPAS_PRINCIPALES: list[dict] = [
    {
        "tipo": "xyz",
        "url": (
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        "nombre": "Esri World Imagery",
        "zoom_ajuste": 2,
        "atribucion": "Esri World Imagery",
    },
    {
        "tipo": "wms",
        "url": "https://www.ign.es/wms-inspire/ign-base",
        "capa": "IGNBaseOrto",
        "opacidad": 1.0,
        "atribucion": "(C) IGN Espana (WMS IGN-Base)",
    },
]

# Mapa de situacion: Esri Community Map (teselas vectoriales MVT, con estilo).
DEFAULT_CAPAS_SITUACION: list[dict] = [
    {
        "tipo": "xyzvectortiles",
        "url": (
            "https://basemaps.arcgis.com/arcgis/rest/services/"
            "World_Basemap_v2/VectorTileServer/tile/{z}/{y}/{x}.pbf"
        ),
        "estilo_url": (
            "https://www.arcgis.com/sharing/rest/content/items/"
            "273bf8d5c8ac400183fc24e109d20bcf/resources/styles/root.json"
        ),
        "nombre": "Esri Community Map",
        "max_zoom": 14,
        "atribucion": "(C) Esri Community Map",
    },
]

# Escalas redondas aceptadas para el mapa principal.
ESCALAS = [
    1000,
    2000,
    2500,
    5000,
    7500,
    10000,
    12500,
    15000,
    20000,
    25000,
    30000,
    40000,
    50000,
    75000,
    100000,
    200000,
    250000,
    300000,
    400000,
    500000,
    600000,
    750000,
    1000000,
    1500000,
    2000000,
]

# Escala por defecto del mapa de situacion.
ESCALA_SITUACION_DEFECTO = 8_000_000

# Pasos de reticula (metros) segun el ancho del mapa principal.
PASOS_RETICULA = [
    100, 250, 500, 1000, 2000, 5000, 10000, 25000, 50000, 100000,
    250000, 500000, 1000000,
]
PASOS_RETICULA_SITUACION = [100_000, 250_000, 500_000, 1_000_000]
# Target number of coordinate labels on each edge of the main map. Both axes
# are computed independently so the bottom and left edges show a similar count
# regardless of extent, paper size, orientation or template.
RETICULA_ETIQUETAS_OBJETIVO = 6

# Barra de escala: tramo minimo por segmento (evita solape de etiquetas) y
# ancho maximo total de la barra.
TRAMO_OBJETIVO_SEG_MM = 6.0
ANCHO_MAX_BARRA_MM = 60.0

# Identidad visual por defecto.
# Palette: deep navy for structure, warm paper for maps, a single terracotta
# accent, and neutral greys for rules and secondary type.
COLOR_CORPORATIVO = "#1f3864"
COLOR_ACENTO = "#C8553D"
COLOR_GRIS = "#9aa5b6"
COLOR_TEXTO = "#1a1a1a"
COLOR_MUTED = "#555555"
COLOR_LINEA = "#c9cfdb"
COLOR_FONDO = "#FDFAF5"
COLOR_MARCADOR = "#e0121a"
COLOR_PAPEL = "#FFFFFF"
COLOR_PANEL = "#FFFFFF"
COLOR_PANEL_SUAVE = "#F4F6FA"
FUENTE_TITULOS = "DejaVu Sans"
FUENTE_CUERPO = "DejaVu Sans"

# ---------------------------------------------------------------------------
# Design system (A4 reference, scaled by Layout.factor_tipografico)
# ---------------------------------------------------------------------------

# Spacing rhythm.
MARGEN_MM = 7.0
PANEL_PADDING_MM = 3.0
CABECERA_MM = 4.5
ROW_MM = 5.0

# Stroke weights (points).
HAIRLINE_PT = 0.4
BORDER_PT = 0.6
MAP_FRAME_PT = 0.8
PANEL_RULE_PT = 0.8

# Type hierarchy (points, A4).
TYPE_TITLE_PT = 14.0
TYPE_SUBTITLE_PT = 8.0
TYPE_PANEL_PT = 6.5
TYPE_BODY_PT = 6.0
TYPE_CAPTION_PT = 5.5

# Valores por defecto del render.
DPI = 300
DPI_PREVIEW = 150
