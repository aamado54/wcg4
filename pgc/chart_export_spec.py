"""
Especificación única para exportación 4 charts (Plotly en tablero) y gráficas TV (matplotlib).

Cualquier cambio de tipografía, colores o tamaño de lienzo debe hacerse aquí.
El tablero recibe `export_spec` en chartPayload; TV usa `matplotlib_style()`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EXPORT_VERSION = "v30-footer-legend"

IMAGE_WIDTH = 1920
IMAGE_HEIGHT = 1080

EXPORT_SUBTITLE = (
    "Real vs meta por período. Cifras acumuladas dentro del rango."
)
Y_AXIS_DEFAULT = "Cifras en miles de US$"

COLOR_TEXT = "#3D3F3F"
COLOR_REAL = "#1D284A"
COLOR_META = "#010202"

MONTH_ABBR_ES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)

# Tamaños Plotly (px sobre lienzo IMAGE_HEIGHT).
PLOTLY_AXIS_TITLE_SIZE = 48
PLOTLY_TICK_SIZE = 40
PLOTLY_LEGEND_SIZE = 48
PLOTLY_TITLE_SIZE = 180
PLOTLY_SUBTITLE_SIZE = 44
PLOTLY_LEGEND_PAPER_Y = 0.028
PLOTLY_YAXIS_DOMAIN_BOTTOM = 0.21
PLOTLY_MARGIN_B = 172
PLOTLY_MARGIN_R = 80
PLOTLY_MARGIN_L_BASE = 100
PLOTLY_HEADER_TOP_PAD_PX = 12
PLOTLY_TITLE_YSHIFT = 27
PLOTLY_SUBTITLE_ABOVE_PLOT_PX = 6

# Conversión Plotly px → matplotlib pt en figura 1920×1080 @ 100 dpi.
PLOTLY_TO_MATPLOTLIB_SCALE = 0.30

TV_INGRESOS_UNE_CODES = ("FACTORING", "LEASING", "INSURANCE")


def month_abbrev_es(month: int) -> str:
    if 1 <= month <= 12:
        return MONTH_ABBR_ES[month - 1]
    return str(month)


def _mpl(plotly_px: int | float) -> float:
    return float(plotly_px) * PLOTLY_TO_MATPLOTLIB_SCALE


@dataclass(frozen=True)
class MatplotlibTvStyle:
    title_font: float
    subtitle_font: float
    axis_title_font: float
    tick_font: float
    legend_font: float
    legend_paper_y: float
    meta_line_width: float
    subplot_top: float
    subplot_bottom: float


def matplotlib_style() -> MatplotlibTvStyle:
    return MatplotlibTvStyle(
        title_font=_mpl(PLOTLY_TITLE_SIZE),
        subtitle_font=_mpl(PLOTLY_SUBTITLE_SIZE),
        axis_title_font=_mpl(PLOTLY_AXIS_TITLE_SIZE),
        tick_font=_mpl(PLOTLY_TICK_SIZE),
        legend_font=_mpl(PLOTLY_LEGEND_SIZE),
        legend_paper_y=PLOTLY_LEGEND_PAPER_Y,
        meta_line_width=4.0,
        subplot_top=0.80,
        subplot_bottom=0.18,
    )


def export_spec_for_client() -> dict[str, Any]:
    """Dict embebido en chartPayload.export_spec (tablero / Exportación 4 charts)."""
    return {
        "version": EXPORT_VERSION,
        "width": IMAGE_WIDTH,
        "height": IMAGE_HEIGHT,
        "subtitle": EXPORT_SUBTITLE,
        "yAxisDefault": Y_AXIS_DEFAULT,
        "monthAbbrEs": list(MONTH_ABBR_ES),
        "colors": {
            "text": COLOR_TEXT,
            "real": COLOR_REAL,
            "meta": COLOR_META,
        },
        "plotly": {
            "axisTitleSize": PLOTLY_AXIS_TITLE_SIZE,
            "tickSize": PLOTLY_TICK_SIZE,
            "legendSize": PLOTLY_LEGEND_SIZE,
            "titleSize": PLOTLY_TITLE_SIZE,
            "subtitleSize": PLOTLY_SUBTITLE_SIZE,
            "legendPaperY": PLOTLY_LEGEND_PAPER_Y,
            "yaxisDomainBottom": PLOTLY_YAXIS_DOMAIN_BOTTOM,
            "marginB": PLOTLY_MARGIN_B,
            "marginR": PLOTLY_MARGIN_R,
            "marginLBase": PLOTLY_MARGIN_L_BASE,
            "headerTopPadPx": PLOTLY_HEADER_TOP_PAD_PX,
            "titleYshift": PLOTLY_TITLE_YSHIFT,
            "subtitleAbovePlotPx": PLOTLY_SUBTITLE_ABOVE_PLOT_PX,
        },
    }