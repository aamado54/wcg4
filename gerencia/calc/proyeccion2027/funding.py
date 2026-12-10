"""Fondeo WCG: bancos + inversionistas (preferentes), no «capital levantado» del Excel."""

from __future__ import annotations

from typing import Any

from ..accounts import preferentes_stock
from ..escenarios.nov2026 import _bancos_pasivo
from ..intermediacion import _build_slices
from ..utils import rates_from_meta


def funding_snapshot(data: dict, period: str) -> dict[str, Any]:
    """Saldos al cierre del mes (miles QTZ), desglosados."""
    rates = rates_from_meta(data)
    sf = _build_slices(data, "F", [period], rates, "gerencial")[0]
    sl = _build_slices(data, "L", [period], rates, "gerencial")[0]
    return {
        "period": period,
        "cartera_f": float(sf["colocaciones"]),
        "cartera_l": float(sl["colocaciones"]),
        "cartera_t": float(sf["colocaciones"]) + float(sl["colocaciones"]),
        "capt_f": float(sf["captaciones"]),
        "capt_l": float(sl["captaciones"]),
        "capt_t": float(sf["captaciones"]) + float(sl["captaciones"]),
        "inversionistas_f": float(preferentes_stock(data, "F", period)),
        "inversionistas_l": float(preferentes_stock(data, "L", period)),
        "bancos_f": float(_bancos_pasivo(data, "F", period)),
        "bancos_l": float(_bancos_pasivo(data, "L", period)),
        "overhead_mes_f": float(sf["overhead_neto"]),
        "overhead_mes_l": float(sl["overhead_neto"]),
        "overhead_mes_t": float(sf["overhead_neto"]) + float(sl["overhead_neto"]),
    }


def _scale_funding(
    snap: dict[str, Any],
    cartera_f: float,
    cartera_l: float,
    *,
    bank_trend: float = 0.85,
) -> dict[str, float]:
    """
    Captación ≈ lo necesario para sostener cartera (ratio oct).
    Bancos tienden a bajar (bank_trend < 1); el resto en inversionistas.
    """
    c0 = snap["cartera_t"] or (snap["cartera_f"] + snap["cartera_l"]) or 1.0
    c1 = max(cartera_f + cartera_l, 0.0)
    g = c1 / c0 if c0 else 1.0

    inv0 = snap["inversionistas_f"] + snap["inversionistas_l"]
    bank0 = snap["bancos_f"] + snap["bancos_l"]
    capt0 = snap["capt_t"] or (inv0 + bank0) or 1.0
    need = capt0 * g

    bank1 = bank0 * g * bank_trend
    bank1 = min(bank1, need * 0.45)
    inv1 = max(need - bank1, inv0 * g)

    return {
        "cartera_f": cartera_f,
        "cartera_l": cartera_l,
        "inversionistas": inv1,
        "bancos": bank1,
        "captacion": need,
        "overhead_mes": (snap["overhead_mes_t"] or 0.0) * g,
    }


def funding_segment_blocks(
    scaled: dict[str, float],
    drivers: dict[str, float],
) -> dict[str, float | None]:
    """Bloque «Inversiones» = costo financiero de bancos + inversionistas (no saldo Excel)."""
    inv = scaled["inversionistas"]
    bank = scaled["bancos"]
    ri = float(drivers.get("rate_pasiva_inv") or 0.08)
    rb = float(drivers.get("rate_pasiva_bancos") or 0.08)
    cost_ann = inv * ri + bank * rb
    return {
        "saldo": inv + bank,
        "ingresos": -cost_ann,
        "margen": None,
        "utilidad": -cost_ann,
        "inversionistas_saldo": inv,
        "bancos_saldo": bank,
        "captacion_necesaria": scaled["captacion"],
    }


def insurance_blocks_minimal(ref_ins: dict | None) -> dict[str, float | None]:
    if not ref_ins:
        return {"saldo": None, "ingresos": 0.0, "margen": None, "utilidad": 0.0}
    return {
        "saldo": None,
        "ingresos": float(ref_ins.get("ingresos") or 0),
        "margen": ref_ins.get("margen"),
        "utilidad": float(ref_ins.get("utilidad") or 0),
    }