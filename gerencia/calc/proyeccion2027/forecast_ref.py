"""Cifras objetivo del modelo base-forecast.xlsx (columnas B y D; ignora C)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Valores embebidos (USD, año completo acumulado en ingresos/utilidad; saldo en cartera).
FORECAST_REF: dict[str, Any] = {
    "currency": "USD",
    "source": "base-forecast.xlsx",
    "2026-12": {
        "T": {
            "cartera": 77_707_317.67,
            "ingresos": 9_802_872.236,
            "utilidad": 2_364_100.707,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 69_739_601.96,
            "ingresos": 8_883_447.86,
            "utilidad": 2_195_722.6,
            "share_cartera": 0.897_465_0529,
        },
        "L": {
            "cartera": 7_967_715.711,
            "ingresos": 898_197.328,
            "utilidad": 151_999.6011,
            "share_cartera": 0.102_534_9471,
        },
        "insurance": {"ingresos": 21_227.04833, "utilidad": 16_378.50619},
        "investments": {
            "institucionales": 6_559_046.0,
            "inversionistas": 5_875_195.0,
            "capital_total": 12_434_241.0,
        },
        "verify_util_total": 2_517_439.091,  # fila 34 col E en hoja
    },
    "2027-12": {
        "T": {
            "cartera": 87_071_592.58,
            "ingresos": 13_144_244.23,
            "utilidad": 3_477_691.783,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 76_713_562.16,
            "ingresos": 12_008_441.19,
            "utilidad": 3_302_321.327,
            "share_cartera": 0.881_040_0715,
        },
        "L": {
            "cartera": 10_358_030.42,
            "ingresos": 1_035_803.042,
            "utilidad": 155_370.4564,
            "share_cartera": 0.118_959_9285,
        },
        "insurance": {"ingresos": 100_000.0, "utilidad": 20_000.0},
        "investments": {
            "institucionales": 6_000_000.0,
            "inversionistas": 8_200_000.0,
            "capital_total": 14_200_000.0,
        },
        "verify_util_total": 2_517_439.091,
    },
}

DEFAULT_DRIVERS_2027 = {
    "growth_cartera_f": 0.10,
    "growth_cartera_l": 0.08,
    "growth_cartera_ins": 0.0,
    "growth_captacion_inv": 0.0,
    "rate_activa_f": 0.18,
    "rate_activa_l": 0.14,
    "rate_pasiva_inv": 0.09,
    "rate_pasiva_bancos": 0.08,
    "growth_overhead": 0.05,
    "balance_method": "avg",  # avg | closing
    "income_base": "ytd_avg",  # ytd_avg | last_month
}


def load_forecast_ref_from_disk() -> dict[str, Any]:
    """Opcional: releer xlsx en ~/download si existe (no falla el motor)."""
    path = Path.home() / "download" / "base-forecast.xlsx"
    if not path.is_file():
        return dict(FORECAST_REF)
    try:
        import openpyxl
    except ImportError:
        return dict(FORECAST_REF)
    try:
        ws = openpyxl.load_workbook(path, data_only=True)[0]

        def cell(r: int, c: int):
            return ws.cell(r, c).value

        ref = dict(FORECAST_REF)
        ref["2026-12"]["T"].update(
            cartera=float(cell(5, 2)),
            ingresos=float(cell(6, 2)),
            utilidad=float(cell(8, 2)),
        )
        ref["2027-12"]["T"].update(
            cartera=float(cell(5, 4)),
            ingresos=float(cell(6, 4)),
            utilidad=float(cell(8, 4)),
        )
        ref["2026-12"]["F"].update(
            cartera=float(cell(11, 2)),
            ingresos=float(cell(13, 2)),
            utilidad=float(cell(15, 2)),
            share_cartera=float(cell(12, 2)),
        )
        ref["2027-12"]["F"].update(
            cartera=float(cell(11, 4)),
            ingresos=float(cell(13, 4)),
            utilidad=float(cell(15, 4)),
            share_cartera=float(cell(12, 4)),
        )
        ref["2026-12"]["L"].update(
            cartera=float(cell(18, 2)),
            ingresos=float(cell(20, 2)),
            utilidad=float(cell(23, 2)),
            share_cartera=float(cell(19, 2)),
        )
        ref["2027-12"]["L"].update(
            cartera=float(cell(18, 4)),
            ingresos=float(cell(20, 4)),
            utilidad=float(cell(23, 4)),
            share_cartera=float(cell(19, 4)),
        )
        return ref
    except Exception:
        return dict(FORECAST_REF)