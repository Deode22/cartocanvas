"""CartoCanvas: professional cartographic map generation.

Usage::

    import cartocanvas as cc

    map_obj = cc.CartoMap(
        title="...",
        subtitle="...",
        company="...",
        legend=cc.Legend(title="...", entries=[...]),
        metadata=[cc.DataRow("Area", "")],
    )
    map_obj.generate()
"""

from ._version import __version__
from .canvas import CartoMap, DataRow
from .exceptions import (
    CartoCanvasError,
    CRSError,
    GeometryError,
    LayerError,
    LayoutError,
    NoValidDataError,
    RasterError,
)
from .export import export_map
from .i18n import (
    format_integer,
    format_text,
    normalize_language,
    translate,
)
from .layers import BaseLayer
from .styles import (
    Blocks,
    Geometry,
    Legend,
    LegendClass,
    LegendText,
    RasterPalette,
    RasterRamp,
    Style,
    TitleStyle,
)

__all__ = [
    "BaseLayer",
    "Blocks",
    "CRSError",
    "CartoCanvasError",
    "CartoMap",
    "DataRow",
    "Geometry",
    "GeometryError",
    "LayerError",
    "LayoutError",
    "Legend",
    "LegendClass",
    "LegendText",
    "NoValidDataError",
    "RasterError",
    "RasterPalette",
    "RasterRamp",
    "Style",
    "TitleStyle",
    "__version__",
    "export_map",
    "format_integer",
    "format_text",
    "normalize_language",
    "translate",
]
