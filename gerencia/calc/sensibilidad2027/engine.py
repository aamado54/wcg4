from __future__ import annotations

from typing import Any

from ..whatif import format_pct, parse_pct
from .baseline import (
    fx_usd_gtq_for_projection,
    gtq_thousands_to_usd_thousands,
    hist_value,
    load_baseline,
)

DRIVER_KEYS = (
    "growth_cartera_f",
    "growth_cartera_l",
    "growth_fondeo_inv_f",
    "growth_fondeo_inv_l",
    "growth_fondeo_bancos_f",
    "growth_fondeo_bancos_l",
    "growth_admin_f",
    "growth_admin_l",
    "growth_admin_i",
    "growth_admin_s",
    "rate_activa_f",
    "rate_activa_l",
    "rate_pasiva_inv_f",
    "rate_pasiva_inv_l",
    "rate_pasiva_bancos_f",
    "rate_pasiva_bancos_l",
)


def _default_drivers() -> dict[str, float]:
    base = load_baseline()
    params = dict(base.get("params_default") or {})
    out = {k: float(params[k]) for k in DRIVER_KEYS if k in params}
    for k in DRIVER_KEYS:
        out.setdefault(k, 0.0)
    return out


DEFAULT_DRIVERS = _default_drivers()


def parse_drivers(post) -> dict[str, float]:
    d = dict(DEFAULT_DRIVERS)
    for key in DRIVER_KEYS:
        raw = post.get(key)
        if raw is None or raw == "":
            continue
        if key.startswith("rate_") or key.startswith("growth_"):
            d[key] = parse_pct(raw, float(d[key]))
        else:
            d[key] = float(raw)
    return d


def _proj_fl(
    bu: str, hist: dict, d: dict[str, float], fx_usd_gtq: float
) -> dict[str, float]:
    pf = bu.lower()
    cartera_26 = hist_value(hist, bu, "cartera", 2026)
    cartera_27 = cartera_26 * (1.0 + d[f"growth_cartera_{pf}"])
    fi_26 = hist_value(hist, bu, "fondeo_inv", 2026)
    fi_27 = fi_26 * (1.0 + d[f"growth_fondeo_inv_{pf}"])
    fb_26 = hist_value(hist, bu, "fondeo_bancos", 2026)
    fb_27 = fb_26 * (1.0 + d[f"growth_fondeo_bancos_{pf}"])
    avg_c = (cartera_26 + cartera_27) / 2.0
    productos_27 = avg_c * d[f"rate_activa_{pf}"]
    avg_fi_usd = gtq_thousands_to_usd_thousands((fi_26 + fi_27) / 2.0, fx_usd_gtq)
    avg_fb_usd = gtq_thousands_to_usd_thousands((fb_26 + fb_27) / 2.0, fx_usd_gtq)
    gastos_27 = -(
        avg_fi_usd * d[f"rate_pasiva_inv_{pf}"]
        + avg_fb_usd * d[f"rate_pasiva_bancos_{pf}"]
    )
    admin_27 = hist_value(hist, bu, "gasto_admin", 2026) * (
        1.0 + d[f"growth_admin_{pf}"]
    )
    otros_27 = hist_value(hist, bu, "otros", 2027)
    util_27 = productos_27 + gastos_27 + admin_27 + otros_27
    return {
        "cartera": cartera_27,
        "fondeo_inv": fi_27,
        "fondeo_bancos": fb_27,
        "productos": productos_27,
        "gastos_fin": gastos_27,
        "gasto_admin": admin_27,
        "otros": otros_27,
        "utilidad": util_27,
    }


def _proj_i(hist: dict, d: dict[str, float]) -> dict[str, float]:
    productos_27 = hist_value(hist, "I", "productos", 2026)
    admin_27 = hist_value(hist, "I", "gasto_admin", 2026) * (1.0 + d["growth_admin_i"])
    otros_27 = hist_value(hist, "I", "otros", 2027)
    util_27 = productos_27 + admin_27 + otros_27
    return {
        "productos": productos_27,
        "gasto_admin": admin_27,
        "otros": otros_27,
        "utilidad": util_27,
    }


def _proj_s(hist: dict) -> dict[str, float]:
    util_27 = hist_value(hist, "S", "utilidad", 2026)
    return {"utilidad": util_27}


def project_2027(
    drivers: dict[str, float] | None = None,
    *,
    fx_usd_gtq: float | None = None,
) -> dict[str, Any]:
    d = {**DEFAULT_DRIVERS, **(drivers or {})}
    fx = fx_usd_gtq_for_projection(fx_usd_gtq)
    hist = load_baseline()["history"]
    f27 = _proj_fl("F", hist, d, fx)
    l27 = _proj_fl("L", hist, d, fx)
    i27 = _proj_i(hist, d)
    s27 = _proj_s(hist)

    fondeo_26 = (
        hist_value(hist, "F", "fondeo_inv", 2026)
        + hist_value(hist, "F", "fondeo_bancos", 2026)
        + hist_value(hist, "L", "fondeo_inv", 2026)
        + hist_value(hist, "L", "fondeo_bancos", 2026)
    )
    fondeo_27 = f27["fondeo_inv"] + f27["fondeo_bancos"] + l27["fondeo_inv"] + l27["fondeo_bancos"]
    inv_26 = hist_value(hist, "T", "inversiones", 2026)
    if fondeo_26 > 0:
        inv_27 = inv_26 * (fondeo_27 / fondeo_26)
    else:
        inv_27 = inv_26

    t27 = {
        "cartera": f27["cartera"] + l27["cartera"],
        "inversiones": inv_27,
        "productos": f27["productos"] + l27["productos"] + i27["productos"],
        "gastos_fin": f27["gastos_fin"] + l27["gastos_fin"],
        "gasto_admin": f27["gasto_admin"] + l27["gasto_admin"] + i27["gasto_admin"],
        "otros": f27["otros"] + l27["otros"] + i27["otros"],
        "utilidad": f27["utilidad"] + l27["utilidad"] + i27["utilidad"] + s27["utilidad"],
    }
    return {
        "drivers": d,
        "by_bu": {"T": t27, "F": f27, "L": l27, "I": i27, "S": s27},
    }


def _fmt_thousands_usd(v: float | None) -> str:
    if v is None:
        return "—"
    sign = "-" if v < 0 else ""
    return f"{sign}{abs(v):,.1f}"


def _delta_pct(v26: float, v27: float) -> str:
    if not v26:
        return "—"
    pct = (v27 - v26) / abs(v26) * 100.0
    return f"{pct:+.1f}%"


def _row_history(
    hist: dict,
    bu: str,
    key: str,
    proj: float | None,
) -> dict[str, Any]:
    cells = []
    for y in (2023, 2024, 2025):
        cells.append(
            {
                "year": y,
                "display": _fmt_thousands_usd(hist_value(hist, bu, key, y)),
                "tone": "past",
            }
        )
    cells.append(
        {
            "year": 2026,
            "display": _fmt_thousands_usd(hist_value(hist, bu, key, 2026)),
            "tone": "focus",
        }
    )
    cells.append(
        {
            "year": 2027,
            "display": _fmt_thousands_usd(proj),
            "tone": "focus",
            "is_proj": True,
        }
    )
    v26 = hist_value(hist, bu, key, 2026)
    return {
        "key": key,
        "label": _LABELS.get(key, key),
        "cells": cells,
        "delta_display": _delta_pct(v26, proj or 0.0) if proj is not None else "—",
    }


_LABELS = {
    "cartera": "Cartera total",
    "inversiones": "Inversiones / capital levantado",
    "productos": "Productos financieros",
    "gastos_fin": "Gastos financieros",
    "gasto_admin": "Gastos de administración",
    "otros": "Otros productos-gastos",
    "utilidad": "Utilidad antes de impuestos",
}


_SECTIONS = [
    ("T", "Consolidado", ("cartera", "inversiones", "productos", "gastos_fin", "gasto_admin", "otros", "utilidad")),
    ("F", "Factoraje", ("cartera", "productos", "gastos_fin", "gasto_admin", "otros", "utilidad")),
    ("L", "Leasing", ("cartera", "productos", "gastos_fin", "gasto_admin", "otros", "utilidad")),
    ("I", "Inversiones", ("productos", "gasto_admin", "otros", "utilidad")),
    ("S", "Servicios", ("utilidad",)),
]


def _projection_for_drivers(
    drivers: dict[str, float], fx_usd_gtq: float | None
) -> dict[str, dict[str, float]]:
    return project_2027(drivers, fx_usd_gtq=fx_usd_gtq)["by_bu"]


def build_scenario_comparison(
    scenario_columns: list[dict[str, Any]],
    *,
    fx_usd_gtq: float | None = None,
) -> dict[str, Any]:
    """Tabla multi-escenario: col. 2026 + una por escenario (dic 2027)."""
    hist = load_baseline()["history"]
    columns = []
    for sc in scenario_columns:
        drivers = sc.get("drivers") or DEFAULT_DRIVERS
        by_bu = _projection_for_drivers(drivers, fx_usd_gtq)
        columns.append(
            {
                "id": sc.get("id"),
                "code": sc.get("code") or "?",
                "title": sc.get("title") or "",
                "description": sc.get("description") or "",
                "info": sc.get("info")
                or f"{sc.get('title') or ''}"
                + (
                    f"\n\n{sc.get('description')}"
                    if sc.get("description")
                    else ""
                ),
                "by_bu": by_bu,
            }
        )
    sections = []
    for code, title, keys in _SECTIONS:
        rows = []
        for key in keys:
            row = {
                "key": key,
                "label": _LABELS.get(key, key),
                "y2026": _fmt_thousands_usd(hist_value(hist, code, key, 2026)),
                "scenario_cells": [
                    _fmt_thousands_usd(col["by_bu"].get(code, {}).get(key))
                    for col in columns
                ],
            }
            rows.append(row)
        sections.append({"code": code, "title": title, "rows": rows})
    return {"columns": columns, "sections": sections}


def build_results_table(projection: dict[str, Any]) -> list[dict[str, Any]]:
    hist = load_baseline()["history"]
    by_bu = projection["by_bu"]
    sections = []
    for code, title, keys in _SECTIONS:
        rows = []
        for key in keys:
            proj_val = by_bu[code].get(key)
            rows.append(_row_history(hist, code, key, proj_val))
        sections.append({"code": code, "title": title, "rows": rows})
    return sections


def build_driver_rows(drivers: dict[str, float]) -> list[dict[str, str]]:
    labels = {
        "growth_cartera_f": "Crec. cartera Factoraje",
        "growth_cartera_l": "Crec. cartera Leasing",
        "growth_fondeo_inv_f": "Crec. fondeo inversionistas · F",
        "growth_fondeo_inv_l": "Crec. fondeo inversionistas · L",
        "growth_fondeo_bancos_f": "Crec. fondeo bancos · F",
        "growth_fondeo_bancos_l": "Crec. fondeo bancos · L",
        "growth_admin_f": "Crec. gasto admin · F",
        "growth_admin_l": "Crec. gasto admin · L",
        "growth_admin_i": "Crec. gasto admin · Inversiones",
        "growth_admin_s": "Crec. (servicios)",
        "rate_activa_f": "Tasa activa Factoraje",
        "rate_activa_l": "Tasa activa Leasing",
        "rate_pasiva_inv_f": "Tasa pasiva inversionistas · F",
        "rate_pasiva_inv_l": "Tasa pasiva inversionistas · L",
        "rate_pasiva_bancos_f": "Tasa pasiva bancos · F",
        "rate_pasiva_bancos_l": "Tasa pasiva bancos · L",
    }
    return [
        {"key": k, "label": labels[k], "value": format_pct(drivers[k]) + "%"}
        for k in DRIVER_KEYS
        if k in drivers
    ]


def build_compare_chart(
    projection: dict[str, Any],
    scenarios: list[dict] | None,
    *,
    fx_usd_gtq: float | None = None,
) -> dict[str, Any]:
    hist = load_baseline()["history"]
    labels = ["Cierre 2026", "Dic 2027 (sim.)"]
    u26 = hist_value(hist, "T", "utilidad", 2026)
    u27 = projection["by_bu"]["T"]["utilidad"]
    datasets = [
        {
            "label": "Utilidad consolidada (miles USD)",
            "data": [round(u26, 1), round(u27, 1)],
            "backgroundColor": ["#2d6a4f", "#40916c"],
        }
    ]
    colors = ["#c9a227", "#6c757d", "#c44a2d", "#457b9d"]
    for i, sc in enumerate(scenarios or []):
        if i >= len(colors):
            break
        p = project_2027(sc.get("drivers") or {}, fx_usd_gtq=fx_usd_gtq)
        u = p["by_bu"]["T"]["utilidad"]
        labels.append(sc.get("title") or f"Escenario {i + 1}")
        datasets[0]["data"].append(round(u, 1))
        datasets[0]["backgroundColor"].append(colors[i])
    return {"labels": labels, "datasets": datasets}


def build_board(
    drivers: dict[str, float] | None = None,
    *,
    live_title: str = "Escenario base",
    live_description: str = "",
    scenarios: list[dict] | None = None,
    fx_usd_gtq: float | None = None,
) -> dict[str, Any]:
    projection = project_2027(drivers, fx_usd_gtq=fx_usd_gtq)
    excel = load_baseline().get("excel_row_2027", {}).get("T", {})
    u_excel = (excel.get("utilidad") or {}).get("2027")
    return {
        "status": "ok",
        "unit": "Miles USD",
        "live_title": live_title,
        "live_description": live_description,
        "projection": projection,
        "results_sections": build_results_table(projection),
        "driver_rows": build_driver_rows(projection["drivers"]),
        "compare_chart": build_compare_chart(
            projection, scenarios, fx_usd_gtq=fx_usd_gtq
        ),
        "fx_usd_gtq": fx_usd_gtq_for_projection(fx_usd_gtq),
        "excel_ref_util_2027": _fmt_thousands_usd(float(u_excel)) if u_excel is not None else None,
    }