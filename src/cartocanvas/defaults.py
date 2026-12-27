"""Valores por defecto: capas base, escalas, colores y fuentes."""

from __future__ import annotations

# Capas base por defecto (se pueden sustituir por completo en CartoMap).
# Mapa principal: Esri World Imagery (teselas XYZ globales de satélite).
# PNOA (IGN WMS) solo cubre España; se puede configurar explícitamente en
# main_layers cuando se necesite ortófoto oficial española.
DEFAULT_MAIN_LAYERS: list[dict] = [
    {
        "type": "xyz",
        "url": (
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        "name": "Esri World Imagery",
        "max_zoom": 19,
        "opacity": 1.0,
        "attribution": "© Esri, Maxar, Earthstar Geographics",
    },
]

# Default locator: Esri Community Map (ArcGIS vector tiles).
DEFAULT_LOCATOR_LAYERS: list[dict] = [
    {
        "type": "xyzvectortiles",
        "url": (
            "https://basemaps.arcgis.com/arcgis/rest/services/"
            "World_Basemap_v2/VectorTileServer/tile/{z}/{y}/{x}.pbf"
        ),
        "style_url": (
            "https://www.arcgis.com/sharing/rest/content/items/"
            "273bf8d5c8ac400183fc24e109d20bcf/resources/styles/root.json"
        ),
        "name": "Esri Community Map",
        "max_zoom": 14,
        "attribution": "(C) Esri Community Map",
    },
]

# Escalas redondas aceptadas para el mapa principal.
SCALES = [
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
DEFAULT_LOCATOR_SCALE = 8_000_000

# Pasos de reticula (metros) segun el ancho del mapa principal.
GRID_STEPS = [
    100, 250, 500, 1000, 2000, 5000, 10000, 25000, 50000, 100000,
    250000, 500000, 1000000,
]
LOCATOR_GRID_STEPS = [100_000, 250_000, 500_000, 1_000_000]
# Target number of coordinate labels on each edge of the main map. Both axes
# are computed independently so the bottom and left edges show a similar count
# regardless of extent, paper size, orientation or template.
TARGET_GRID_LABELS = 6

# Barra de escala: tramo minimo por segmento (evita solape de etiquetas) y
# ancho maximo total de la barra.
TARGET_SEGMENT_MM = 6.0
MAX_SCALE_BAR_WIDTH_MM = 60.0

# Identidad visual por defecto.
# Palette: deep navy for structure, warm paper for maps, a single terracotta
# accent, and neutral greys for rules and secondary type.
CORPORATE_COLOR = "#1f3864"
ACCENT_COLOR = "#C8553D"
GRID_COLOR = "#9aa5b6"
TEXT_COLOR = "#1a1a1a"
MUTED_COLOR = "#555555"
LINE_COLOR = "#c9cfdb"
BACKGROUND_COLOR = "#FDFAF5"
MARKER_COLOR = "#e0121a"
PAPER_COLOR = "#FFFFFF"
PANEL_COLOR = "#FFFFFF"
SOFT_PANEL_COLOR = "#F4F6FA"
TITLE_FONT = "DejaVu Sans"
BODY_FONT = "DejaVu Sans"

# ---------------------------------------------------------------------------
# Design system (A4 reference, scaled by Layout.factor_tipografico)
# ---------------------------------------------------------------------------

# Spacing rhythm.
MARGIN_MM = 7.0
PANEL_PADDING_MM = 3.0
HEADER_MM = 4.5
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
