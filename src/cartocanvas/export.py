"""Exportacion del plano a PDF (vectorial) y PNG de previsualizacion."""

from __future__ import annotations

import logging
import os

from .defaults import DPI, DPI_PREVIEW

logger = logging.getLogger(__name__)


def exportar(
    fig,
    salida_pdf: str,
    *,
    dpi: int = DPI,
    dpi_preview: int = DPI_PREVIEW,
) -> tuple[str, str]:
    """Guarda la figura como PDF y PNG de previsualizacion junto al PDF.

    Returns:
        (ruta_pdf, ruta_png).
    """
    os.makedirs(os.path.dirname(os.path.abspath(salida_pdf)), exist_ok=True)
    fig.savefig(salida_pdf, format="pdf", dpi=dpi, facecolor="#FFFFFF")
    preview = os.path.splitext(salida_pdf)[0] + "_preview.png"
    try:
        fig.savefig(preview, format="png", dpi=dpi_preview, facecolor="#FFFFFF")
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo exportar el PNG de previsualizacion: %s", exc)
    return salida_pdf, preview
