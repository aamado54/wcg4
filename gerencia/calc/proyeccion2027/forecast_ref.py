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
            "margen": 0.241_164_0844,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 69_739_601.96,
            "ingresos": 8_883_447.86,
            "utilidad": 2_195_722.6,
            "margen": 0.247_170_0892,
            "share_cartera": 0.897_465_0529,
        },
        "L": {
            "cartera": 7_967_715.711,
            "ingresos": 898_197.328,
            "utilidad": 151_999.6011,
            "margen": 0.169_227_4029,
            "share_cartera": 0.102_534_9471,
        },
        "insurance": {"ingresos": 21_227.04833, "utilidad": 16_378.50619, "margen": 0.771_586_607},
        "investments": {
            "institucionales": 6_559_046.0,
            "inversionistas": 5_875_195.0,
            "capital_total": 12_434_241.0,
            "rate_inst": 0.08,
            "rate_inv": 0.09,
        },
        "verify_util_total": 2_517_439.091,  # fila 34 col E en hoja
    },
    "2027-12": {
        "T": {
            "cartera": 87_071_592.58,
            "ingresos": 13_144_244.23,
            "utilidad": 3_477_691.783,
            "margen": 0.264_579_06,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 76_713_562.16,
            "ingresos": 12_008_441.19,
            "utilidad": 3_302_321.327,
            "margen": 0.275,
            "share_cartera": 0.881_040_0715,
        },
        "L": {
            "cartera": 10_358_030.42,
            "ingresos": 1_035_803.042,
            "utilidad": 155_370.4564,
            "margen": 0.15,
            "share_cartera": 0.118_959_9285,
        },
        "insurance": {"ingresos": 100_000.0, "utilidad": 20_000.0, "margen": 0.2},
        "investments": {
            "institucionales": 6_000_000.0,
            "inversionistas": 8_200_000.0,
            "capital_total": 14_200_000.0,
            "rate_inst": 0.08,
            "rate_inv": 0.09,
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
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb["1"] if "1" in wb.sheetnames else wb[0]

        def cell(r: int, c: int):
            v = ws.cell(r, c).value
            return float(v) if v is not None else None

        ref = dict(FORECAST_REF)

        def _fill_period(key: str, col: int) -> None:
            per = ref[key]
            per["T"].update(
                cartera=cell(5, col),
                ingresos=cell(6, col),
                margen=cell(7, col),
                utilidad=cell(8, col),
            )
            per["F"].update(
                cartera=cell(11, col),
                ingresos=cell(13, col),
                margen=cell(14, col),
                utilidad=cell(15, col),
                share_cartera=cell(12, col),
            )
            per["L"].update(
                cartera=cell(18, col),
                ingresos=cell(20, col),
                margen=cell(22, col),
                utilidad=cell(23, col),
                share_cartera=cell(19, col),
            )
            per["insurance"].update(
                ingresos=cell(31, col),
                margen=cell(32, col),
                utilidad=cell(33, col),
            )
            per["investments"].update(
                institucionales=cell(26, col),
                inversionistas=cell(27, col),
                capital_total=cell(28, col),
                rate_inst=cell(26, 5),
                rate_inv=cell(27, 5),
            )
            vu = cell(34, 5 if col == 2 else 5)
            if vu is not None:
                per["verify_util_total"] = vu

        _fill_period("2026-12", 2)
        _fill_period("2027-12", 4)
        ref["source"] = str(path)
        return ref
    except Exception:
        return dict(FORECAST_REF)