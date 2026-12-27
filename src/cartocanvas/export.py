"""Exportacion del plano a PDF (vectorial) y PNG de alta resolucion."""

from __future__ import annotations

import os

import matplotlib

from .defaults import DPI

# Keep vector text as embedded TrueType glyphs instead of Type 3 paths so the
# PDF is crisp in every viewer and remains selectable/searchable.
matplotlib.rcParams.setdefault("pdf.fonttype", 42)
matplotlib.rcParams.setdefault("ps.fonttype", 42)
# Unhinted glyph advances match the real font metrics used by the layout
# engine at every DPI, so text never grows past its measured box on PNG
# exports (low-DPI hinting can widen lines by ~10%).
matplotlib.rcParams["text.hinting"] = "none"


def export_map(
    fig,
    output_pdf: str,
    *,
    dpi: int = DPI,
    preview_dpi: int | None = None,
    output_png: str | None = None,
    facecolor: str = "#FFFFFF",
    metadata: dict | None = None,
) -> tuple[str, str]:
    """Save the figure as a PDF and a high-resolution PNG.

    ``dpi`` controls the raster resolution used for both the PNG output and
    embedded raster layers; its default is 300 DPI. ``dpi_preview`` is kept as
    a backwards-compatible alias for the PNG DPI (when omitted the PNG uses
    ``dpi``). ``salida_png`` allows an explicit PNG path; otherwise the PNG is
    written beside the PDF with the historical ``_preview.png`` suffix.

    Returns:
        (ruta_pdf, ruta_png).
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_pdf)), exist_ok=True)
    png_path = output_png or (
        os.path.splitext(output_pdf)[0] + "_preview.png"
    )
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    png_dpi = int(preview_dpi if preview_dpi is not None else dpi)
    pdf_meta = {
        "Creator": "CartoCanvas",
        "Producer": "CartoCanvas / matplotlib",
    }
    if metadata:
        for key, value in metadata.items():
            if value is not None:
                pdf_meta[str(key)] = str(value)
    fig.savefig(
        output_pdf, format="pdf", dpi=dpi, facecolor=facecolor,
        metadata=pdf_meta,
    )
    fig.savefig(
        png_path, format="png", dpi=png_dpi, facecolor=facecolor,
    )
    return output_pdf, png_path
