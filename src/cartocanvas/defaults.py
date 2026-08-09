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
    500000,
]

# Escala por defecto del mapa de situacion.
ESCALA_SITUACION_DEFECTO = 8_000_000

# Pasos de reticula (metros) segun el ancho del mapa principal.
PASOS_RETICULA = [100, 250, 500, 1000, 2000, 5000]
PASOS_RETICULA_SITUACION = [100_000, 250_000, 500_000]

# Barra de escala: tramo minimo por segmento (evita solape de etiquetas) y
# ancho maximo total de la barra.
TRAMO_OBJETIVO_SEG_MM = 6.0
ANCHO_MAX_BARRA_MM = 60.0

# Identidad visual por defecto.
COLOR_CORPORATIVO = "#1f3864"
COLOR_GRIS = "#9aa5b6"
COLOR_TEXTO = "#1a1a1a"
COLOR_MUTED = "#555555"
COLOR_LINEA = "#c9cfdb"
COLOR_FONDO = "#FDFAF5"
COLOR_MARCADOR = "#e0121a"
FUENTE_TITULOS = "DejaVu Sans"
FUENTE_CUERPO = "DejaVu Sans"

# Valores por defecto del render.
DPI = 300
DPI_PREVIEW = 150
