"""Cifras objetivo base-forecast.xlsx · hoja «copy ignore» (cols B y D; ignora C)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

FORECAST_SHEET = "copy ignore"

# USD: ingresos/utilidad = año acumulado; cartera = saldo cierre dic.
FORECAST_REF: dict[str, Any] = {
    "currency": "USD",
    "source": "base-forecast.xlsx",
    "sheet": FORECAST_SHEET,
    "2026-12": {
        "T": {
            "cartera": 77_707_317.67277448,
            "ingresos": 9_802_872.236193547,
            "utilidad": 2_364_100.7073250893,
            "margen": 0.241_164_0843993157,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 69_739_601.962172,
            "ingresos": 8_883_447.859901309,
            "utilidad": 2_195_722.6,
            "margen": 0.247_170_08920727696,
            "share_cartera": 0.897_465_0528518494,
        },
        "L": {
            "cartera": 7_967_715.710602476,
            "ingresos": 898_197.3279662491,
            "utilidad": 151_999.60113043556,
            "margen": 0.169_227_4029300465,
            "share_cartera": 0.102_534_94714815055,
        },
        "insurance": {
            "ingresos": 21_227.04832599021,
            "utilidad": 16_378.506194653228,
            "margen": 0.771_586_6070083578,
        },
        "investments": {
            "institucionales": 6_559_046.0,
            "inversionistas": 5_875_195.0,
            "capital_total": 12_434_241.0,
            "rate_inst": 0.08,
            "rate_inv": 0.09,
        },
        "verify_util_total": 2_517_439.090909091,
    },
    "2027-12": {
        "T": {
            "cartera": 87_071_592.58217242,
            "ingresos": 13_144_244.230888378,
            "utilidad": 3_477_691.783197014,
            "margen": 0.264_579_060013553,
            "share_cartera": 1.0,
        },
        "F": {
            "cartera": 76_713_562.15838921,
            "ingresos": 12_008_441.188510057,
            "utilidad": 3_302_321.3268402657,
            "margen": 0.275,
            "share_cartera": 0.881_040_0715479277,
        },
        "L": {
            "cartera": 10_358_030.42378322,
            "ingresos": 1_035_803.0423783221,
            "utilidad": 155_370.4563567483,
            "margen": 0.15,
            "share_cartera": 0.118_959_9284520723,
        },
        "insurance": {
            "ingresos": 100_000.0,
            "utilidad": 20_000.0,
            "margen": 0.2,
        },
        "investments": {
            "institucionales": 6_000_000.0,
            "inversionistas": 8_200_000.0,
            "capital_total": 16_200_000.0,
            "rate_inst": 0.08,
            "rate_inv": 0.09,
        },
        "verify_util_total": 2_517_439.090909091,
    },
}

DEFAULT_DRIVERS_2027 = {
    "growth_cartera_f": 0.10,
    "growth_cartera_l": 0.30,
    "growth_cartera_ins": 0.0,
    "growth_captacion_inv": 0.302_853_949_830_954_6,
    "rate_activa_f": 0.20,
    "rate_activa_l": 0.10,
    "rate_pasiva_inv": 0.09,
    "rate_pasiva_bancos": 0.08,
    "growth_overhead": 0.05,
    "balance_method": "avg",
    "income_base": "ytd_avg",
}


def _forecast_xlsx_paths() -> list[Path]:
    from django.conf import settings

    root = Path(getattr(settings, "BASE_DIR", Path.cwd()))
    return [
        Path.home() / "download" / "base-forecast.xlsx",
        root / "data" / "forecast" / "base-forecast.xlsx",
    ]


def implied_drivers_from_ref(ref: dict[str, Any]) -> dict[str, float]:
    """Crecimientos implícitos B→D de la hoja copy ignore (cartera / captación)."""
    b26 = ref["2026-12"]
    b27 = ref["2027-12"]

    def g(key_f: str, key_t: str) -> float:
        a = float(b26[key_f][key_t])
        t = float(b27[key_f][key_t])
        return (t / a - 1.0) if a else 0.0

    cap26 = float(b26["investments"]["capital_total"])
    cap27 = float(b27["investments"]["capital_total"])
    g_cap = (cap27 / cap26 - 1.0) if cap26 else 0.0
    ing_i26 = float(b26["insurance"]["ingresos"])
    ing_i27 = float(b27["insurance"]["ingresos"])
    g_ins = (ing_i27 / ing_i26 - 1.0) if ing_i26 else 0.0
    return {
        "growth_cartera_f": g("F", "cartera"),
        "growth_cartera_l": g("L", "cartera"),
        "growth_captacion_inv": g_cap,
        "growth_cartera_ins": g_ins,
    }


def apply_excel_preset_drivers(d: dict, ref: dict[str, Any], preset: str) -> dict:
    if preset != "base_excel":
        return d
    out = {**d}
    for k, v in implied_drivers_from_ref(ref).items():
        out[k] = v
    return out


def _fill_period_from_sheet(ref: dict[str, Any], ws, key: str, col: int) -> None:
    def cell(r: int, c: int):
        v = ws.cell(r, c).value
        return float(v) if v is not None else None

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
    vu = cell(34, 5)
    if vu is not None:
        per["verify_util_total"] = vu


def load_forecast_ref_from_disk() -> dict[str, Any]:
    """Releer xlsx (hoja copy ignore) si existe; si no, FORECAST_REF embebido."""
    try:
        import openpyxl
    except ImportError:
        return dict(FORECAST_REF)

    path = None
    for p in _forecast_xlsx_paths():
        if p.is_file():
            path = p
            break
    if not path:
        return dict(FORECAST_REF)

    try:
        wb = openpyxl.load_workbook(path, data_only=True)
        sheet = FORECAST_SHEET
        if sheet not in wb.sheetnames:
            sheet = wb.sheetnames[0]
        ws = wb[sheet]
        ref = dict(FORECAST_REF)
        ref["sheet"] = sheet
        ref["source"] = f"{path.name} · {sheet}"
        _fill_period_from_sheet(ref, ws, "2026-12", 2)
        _fill_period_from_sheet(ref, ws, "2027-12", 4)
        return ref
    except Exception:
        return dict(FORECAST_REF)