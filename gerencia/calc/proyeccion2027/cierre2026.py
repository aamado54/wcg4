"""Cierre 2026 estimado (nov extrapolado, dic según base-forecast) + serie mensual para gráfico."""

from __future__ import annotations

from statistics import mean
from typing import Any

from ..intermediacion import _build_slices, _rates_for_bu

def _excel_usd_full_to_board_qtz(v_usd_full: float, fx: float | None) -> float:
    rate = float(fx) if fx and fx > 0 else 7.75
    return float(v_usd_full) / 1000.0 * rate


def _merge_fl(sf: dict, sl: dict) -> dict[str, Any]:
    return {
        "period": sf["period"],
        "colocaciones": sf["colocaciones"] + sl["colocaciones"],
        "captaciones": sf["captaciones"] + sl["captaciones"],
        "productos": sf["productos"] + sl["productos"],
        "costos": sf["costos"] + sl["costos"],
        "margen_bruto": sf["margen_bruto"] + sl["margen_bruto"],
        "overhead_neto": sf["overhead_neto"] + sl["overhead_neto"],
        "utilidad": sf["utilidad"] + sl["utilidad"],
    }


def _flow_slice(
    period: str,
    colocaciones: float,
    captaciones: float,
    productos: float,
    utilidad: float,
    cost_ratio: float,
    estimated: bool,
) -> dict[str, Any]:
    costos = productos * cost_ratio if cost_ratio else productos * 0.45
    margen = productos - costos
    overhead = margen - utilidad
    return {
        "period": period,
        "colocaciones": colocaciones,
        "captaciones": captaciones,
        "productos": productos,
        "costos": costos,
        "margen_bruto": margen,
        "overhead_neto": overhead,
        "utilidad": utilidad,
        "estimated": estimated,
    }


def build_cierre_2026(
    data: dict,
    rates: dict,
    ref: dict,
    fx: float | None,
) -> dict[str, Any]:
    """Serie ene–dic 2026: real hasta último mes contable; nov estimado; dic cierre forecast."""
    ps = [p for p in data.get("periods") or [] if str(p).startswith("2026")]
    if not ps:
        return {"status": "empty"}

    sf = _build_slices(data, "F", ps, rates, "gerencial")
    sl = _build_slices(data, "L", ps, rates, "gerencial")
    actual = [_merge_fl(sf[i], sl[i]) for i in range(len(sf))]
    for row in actual:
        row["estimated"] = False

    tgt = ref["2026-12"]["T"]
    dec_cartera = _excel_usd_full_to_board_qtz(tgt["cartera"], fx)
    ann_ing = _excel_usd_full_to_board_qtz(tgt["ingresos"], fx)
    ann_util = _excel_usd_full_to_board_qtz(tgt["utilidad"], fx)

    last = actual[-1]
    oct_c = last["colocaciones"]
    oct_cap = last["captaciones"]
    dec_cap = oct_cap * (dec_cartera / oct_c) if oct_c else oct_cap

    nov_c = 0.5 * (oct_c + dec_cartera)
    nov_cap = 0.5 * (oct_cap + dec_cap)

    ytd_prod = sum(r["productos"] for r in actual)
    ytd_util = sum(r["utilidad"] for r in actual)
    ratios = [r["costos"] / r["productos"] for r in actual[-3:] if r["productos"]]
    cost_ratio = mean(ratios) if ratios else 0.45

    nov_prod = mean([r["productos"] for r in actual[-3:]]) if len(actual) >= 3 else 0.0
    nov_util = mean([r["utilidad"] for r in actual[-3:]]) if len(actual) >= 3 else 0.0
    dec_prod = max(0.0, ann_ing - ytd_prod - nov_prod)
    dec_util = max(0.0, ann_util - ytd_util - nov_util)

    nov = _flow_slice("2026-11", nov_c, nov_cap, nov_prod, nov_util, cost_ratio, True)
    dec = _flow_slice("2026-12", dec_cartera, dec_cap, dec_prod, dec_util, cost_ratio, True)

    by_p = {s["period"]: s for s in actual}
    if ps[-1] < "2026-11":
        by_p["2026-11"] = nov
    if ps[-1] < "2026-12":
        by_p["2026-12"] = dec

    months = [f"2026-{m:02d}" for m in range(1, 13)]
    chart_series = [by_p[p] for p in months if p in by_p]
    labels = [s["period"] for s in chart_series]

    chart = {
        "labels": labels,
        "estimated": [bool(s.get("estimated")) for s in chart_series],
        "datasets": [
            {
                "label": "Colocaciones (cierre)",
                "data": [s["colocaciones"] for s in chart_series],
                "borderColor": "#1e4d3a",
                "yAxisID": "y",
                "tension": 0.25,
            },
            {
                "label": "Captaciones (cierre)",
                "data": [s["captaciones"] for s in chart_series],
                "borderColor": "#2f6f9f",
                "yAxisID": "y",
                "tension": 0.25,
            },
            {
                "label": "Margen del mes",
                "data": [s["margen_bruto"] for s in chart_series],
                "borderColor": "#8a6d3b",
                "yAxisID": "y1",
                "tension": 0.25,
            },
            {
                "label": "Utilidad del mes",
                "data": [s["utilidad"] for s in chart_series],
                "borderColor": "#8a3a34",
                "yAxisID": "y1",
                "tension": 0.25,
            },
        ],
    }

    narrative: dict[str, Any] = {}
    oct_row = by_p.get("2026-10")
    if oct_row:
        prior = [by_p[p] for p in months if p in by_p and p < "2026-10" and not by_p[p].get("estimated")]
        if prior:
            avg_u = mean(s["utilidad"] for s in prior)
            avg_m = mean(s["margen_bruto"] for s in prior)
            u_oct = oct_row["utilidad"]
            narrative["oct_util"] = u_oct
            narrative["avg_util_pre_oct"] = avg_u
            narrative["oct_vs_avg_pct"] = (u_oct - avg_u) / abs(avg_u) if avg_u else None
            narrative["oct_margen"] = oct_row["margen_bruto"]
            narrative["avg_margen_pre_oct"] = avg_m

    return {
        "status": "ok",
        "last_actual_period": ps[-1],
        "narrative": narrative,
        "highlight_period": "2026-10" if oct_row else None,
        "cierre_dic": {
            "period": "2026-12 (est.)",
            "cartera": dec_cartera,
            "captacion": dec_cap,
            "ingresos_anual": ann_ing,
            "util_anual": ann_util,
            "source": ref.get("source") or "base-forecast",
        },
        "series": chart_series,
        "chart": chart,
        "story": (
            f"Real hasta {ps[-1]}; noviembre extrapolado (tendencia reciente); "
            f"diciembre alineado a copy ignore (Excel) {tgt['cartera']/1e6:.1f}M USD cartera."
        ),
    }