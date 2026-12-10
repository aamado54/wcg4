"""Proyección anual 2027 — base promedio 2026 vs cierre; calibración forecast.xlsx."""

from __future__ import annotations

from typing import Any

from ..accounts import div_pref_ytd, preferentes_stock
from ..indices import derived_metrics
from ..intermediacion import _intermediation_slice, _rates_for_bu
from ..money import fmt_money, fx_factor, scale_chart, unit_label
from ..utils import BU_LABEL, kpi_row, pct, rates_from_meta
from ..whatif import drivers_as_pct_display, parse_pct
from .cierre2026 import build_cierre_2026
from .funding import funding_snapshot
from .forecast_ref import (
    DEFAULT_DRIVERS_2027,
    apply_excel_preset_drivers,
    load_forecast_ref_from_disk,
)

# La hoja Excel viene en USD enteros; el Centro Gerencial muestra miles (000).
REF_TO_BOARD = 1.0 / 1000.0


def _excel_usd_full_to_board_qtz(v_usd_full: float, fx: float | None) -> float:
    """Excel en USD enteros → miles de quetzales (unidad canónica del financiero WCG)."""
    rate = float(fx) if fx and fx > 0 else 7.75
    return float(v_usd_full) * REF_TO_BOARD * rate


def _fmt_board(v_qtz_thousands: float | None, ccy: str, fx: float | None) -> str:
    if v_qtz_thousands is None:
        return "—"
    return fmt_money(v_qtz_thousands, ccy, fx)


SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "base_excel": {
        "label": "Excel copy ignore → dic 2027",
        "note": "Arranca dic 2026 (col. B) y cierra dic 2027 con la meta del Excel (col. D).",
        "anchor_2027": True,
    },
    "whatif_20": {
        "label": "What-if · cartera +20% (85/15)",
        "note": "Cartera total WCG +20%; mix 85% factoraje / 15% leasing.",
        "override_mix": True,
        "total_growth": 0.20,
        "mix_f": 0.85,
        "mix_l": 0.15,
    },
}


def _periods_year(data: dict, year: str) -> list[str]:
    return [p for p in data.get("periods") or [] if str(p).startswith(year)]


def _latest_in_year(data: dict, year: str) -> str | None:
    ps = _periods_year(data, year)
    return ps[-1] if ps else None


def _scale_usd(values: dict[str, float], factor: float) -> dict[str, float]:
    return {k: v * factor for k, v in values.items()}


def _closing_metrics(
    data: dict,
    bu: str,
    period: str,
    rates: dict,
) -> dict[str, float]:
    prev_idx = (data.get("periods") or []).index(period) if period in (data.get("periods") or []) else -1
    prev = (data.get("periods") or [])[prev_idx - 1] if prev_idx > 0 else None
    prev_m = {}
    if prev:
        row = kpi_row(data, bu, prev)
        prev_m = derived_metrics(
            row,
            bu,
            prev,
            rates,
            inv_proxy=preferentes_stock(data, bu, prev),
            div_ytd=div_pref_ytd(data, bu, prev),
        )
    sl = _intermediation_slice(
        data,
        bu,
        period,
        rates,
        "gerencial",
        prev_period=prev,
        prev_util_c=prev_m.get("utilidades"),
        prev_util_g=prev_m.get("util_gerencial"),
    )
    activa, pasiva = _rates_for_bu(data, bu, period, rates)
    return {
        "cartera": sl["colocaciones"],
        "captacion": sl["captaciones"],
        "ingresos_mes": sl["productos"],
        "util_mes": sl["utilidad"],
        "overhead_mes": sl["overhead_neto"],
        "tasa_activa": activa,
        "tasa_pasiva": pasiva,
    }


def _ytd_metrics(data: dict, bu: str, year: str, rates: dict) -> dict[str, float]:
    ps = _periods_year(data, year)
    if not ps:
        return {"months": 0, "ingresos_ytd": 0.0, "util_ytd": 0.0, "avg_cartera": 0.0, "avg_ingresos_mes": 0.0}
    carteras = []
    ing = 0.0
    util = 0.0
    prev = None
    prev_uc = prev_ug = None
    for p in ps:
        row = kpi_row(data, bu, p)
        pm = derived_metrics(
            row,
            bu,
            p,
            rates,
            inv_proxy=preferentes_stock(data, bu, p),
            div_ytd=div_pref_ytd(data, bu, p),
        ) if prev else {}
        sl = _intermediation_slice(
            data,
            bu,
            p,
            rates,
            "gerencial",
            prev_period=prev,
            prev_util_c=pm.get("utilidades") if prev else None,
            prev_util_g=pm.get("util_gerencial") if prev else None,
        )
        carteras.append(sl["colocaciones"])
        ing += sl["productos"]
        util += sl["utilidad"]
        prev = p
        prev_uc = sl["util_contable"]
        prev_ug = sl["util_gerencial"]
    n_m = len(ps)
    return {
        "months": n_m,
        "ingresos_ytd": ing,
        "util_ytd": util,
        "avg_cartera": sum(carteras) / n_m,
        "avg_ingresos_mes": ing / n_m,
        "avg_util_mes": util / n_m,
        "last_period": ps[-1],
    }


def _annualize_2026(data: dict, bu: str, rates: dict, income_base: str) -> dict[str, Any]:
    ytd = _ytd_metrics(data, bu, "2026", rates)
    latest = _latest_in_year(data, "2026") or (data.get("periods") or [""])[-1]
    close = _closing_metrics(data, bu, latest, rates)
    months = int(ytd["months"] or 1)
    if income_base == "last_month":
        ingresos_ann = close["ingresos_mes"] * 12.0
        util_ann = close["util_mes"] * 12.0
        base_label = f"Último mes ({latest}) × 12"
    else:
        ingresos_ann = ytd["ingresos_ytd"] * (12.0 / months) if months else 0.0
        util_ann = ytd["util_ytd"] * (12.0 / months) if months else 0.0
        base_label = f"Promedio {months} meses 2026 (anualizado)"
    return {
        "period_close": latest,
        "cartera_cierre": close["cartera"],
        "captacion_cierre": close["captacion"],
        "ingresos_anual": ingresos_ann,
        "util_anual": util_ann,
        "overhead_mes_ref": close["overhead_mes"],
        "tasa_activa": close["tasa_activa"],
        "tasa_pasiva": close["tasa_pasiva"],
        "income_base_label": base_label,
        "ytd": ytd,
    }


def _monthly_path_cartera(c0: float, growth: float, months: int = 12) -> list[float]:
    """Cartera al cierre de cada mes (índice 0 = fin mes 1)."""
    out = []
    for m in range(1, months + 1):
        out.append(c0 * ((1.0 + growth) ** (m / months)))
    return out


def _sum_monthly_income(
    c0: float,
    growth: float,
    rate_activa: float,
    method: str,
    capt0: float,
    rate_pasiva: float,
    overhead_month0: float,
    overhead_growth: float,
) -> dict[str, float]:
    months = 12
    cartera_prev = c0
    capt_prev = capt0
    cap_g = growth * 0.85
    prod = cost = oh = 0.0
    for m in range(1, months + 1):
        cartera_end = c0 * ((1.0 + growth) ** (m / months))
        capt_end = capt0 * ((1.0 + cap_g) ** (m / months))
        if method == "closing":
            cartera_eff = cartera_end
            capt_eff = capt_end
        else:
            cartera_eff = 0.5 * (cartera_prev + cartera_end)
            capt_eff = 0.5 * (capt_prev + capt_end)
        prod += cartera_eff * rate_activa / 12.0
        cost += capt_eff * rate_pasiva / 12.0
        oh += overhead_month0 * ((1.0 + overhead_growth) ** (m / months))
        cartera_prev = cartera_end
        capt_prev = capt_end
    return {
        "ingresos": prod,
        "costos": cost,
        "overhead": oh,
        "utilidad": prod - cost - oh,
        "cartera_cierre": cartera_end,
        "captacion_cierre": capt_end,
    }


def _bu_projection(
    base: dict[str, Any],
    drivers: dict[str, float],
    method: str,
    growth_override: float | None = None,
) -> dict[str, Any]:
    bu = base["bu"]
    g = growth_override
    if g is None:
        g = float(drivers["growth_cartera_f"] if bu == "F" else drivers["growth_cartera_l"])
    rate_a = float(drivers["rate_activa_f"] if bu == "F" else drivers["rate_activa_l"])
    rate_p = 0.55 * float(drivers["rate_pasiva_bancos"]) + 0.45 * float(drivers["rate_pasiva_inv"])
    oh0 = max(base["overhead_mes_ref"], 0.0)
    out = _sum_monthly_income(
        base["cartera_cierre"],
        g,
        rate_a,
        method,
        base["captacion_cierre"],
        rate_p,
        oh0,
        float(drivers["growth_overhead"]),
    )
    return {
        "bu": bu,
        "growth": g,
        "rate_activa": rate_a,
        "rate_pasiva": rate_p,
        **out,
        "base_2026": base,
    }


def _pct_delta(actual: float | None, target: float | None) -> float | None:
    if actual is None or target is None or target == 0:
        return None
    return (actual - target) / abs(target)


def _validation_row(
    label: str,
    wcg_qtz: float,
    excel_qtz: float,
    ccy: str,
    fx: float | None,
) -> dict[str, Any]:
    d = _pct_delta(wcg_qtz, excel_qtz)
    return {
        "label": label,
        "wcg": _fmt_board(wcg_qtz, ccy, fx),
        "excel": _fmt_board(excel_qtz, ccy, fx),
        "delta": d,
        "delta_display": pct(d),
    }


def _row_vs_targets(actual: dict[str, float], targets: dict[str, float]) -> dict[str, Any]:
    return {
        "cartera_act": actual.get("cartera"),
        "cartera_tgt": targets.get("cartera"),
        "ingresos_act": actual.get("ingresos"),
        "ingresos_tgt": targets.get("ingresos"),
        "util_act": actual.get("utilidad"),
        "util_tgt": targets.get("utilidad"),
        "delta_cartera": _pct_delta(actual.get("cartera"), targets.get("cartera")),
        "delta_ingresos": _pct_delta(actual.get("ingresos"), targets.get("ingresos")),
        "delta_util": _pct_delta(actual.get("utilidad"), targets.get("utilidad")),
    }


def run_proyeccion2027(
    data: dict,
    drivers: dict[str, float] | None = None,
    bu: str = "T",
    ccy: str = "GTQ",
    fx: float | None = None,
    preset: str = "base_excel",
    method_override: str | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    cmp_ref: str = "cierre2026",
    cmp_focus: str = "current",
    live_title: str | None = None,
    live_description: str | None = None,
    grid_opts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not data.get("periods"):
        return {"status": "empty"}

    d = {**DEFAULT_DRIVERS_2027, **(drivers or {})}
    method = method_override or str(d.get("balance_method") or "avg")
    if method not in ("avg", "closing"):
        method = "avg"
    income_base = str(d.get("income_base") or "ytd_avg")
    if income_base not in ("ytd_avg", "last_month"):
        income_base = "ytd_avg"

    ref = load_forecast_ref_from_disk()
    d = apply_excel_preset_drivers(d, ref, preset)
    rates_meta = rates_from_meta(data)
    rates = {
        **rates_meta,
        "activa_f": float(d["rate_activa_f"]),
        "activa_l": float(d["rate_activa_l"]),
        "pasiva_inv_f": float(d["rate_pasiva_inv"]),
        "pasiva_inv_l": float(d["rate_pasiva_inv"]),
        "pasiva_bancos_f": float(d["rate_pasiva_bancos"]),
        "pasiva_bancos_l": float(d["rate_pasiva_bancos"]),
    }

    tgt26 = ref["2026-12"]["T"]
    cierre_2026 = build_cierre_2026(data, rates, ref, fx)
    cierre_dic = cierre_2026.get("cierre_dic") or {}

    oct_period = _latest_in_year(data, "2026") or "2026-10"
    funding_snap = funding_snapshot(data, oct_period)
    bank_trend = 0.85

    bases: dict[str, dict] = {}
    for b in ("F", "L"):
        b6 = _annualize_2026(data, b, rates, income_base)
        b6["bu"] = b
        bases[b] = b6

    # Punto de partida 2027: cierre estimado dic 2026 (forecast), no solo último mes contable
    tf = bases["F"]
    tl = bases["L"]
    dec_f = _excel_usd_full_to_board_qtz(ref["2026-12"]["F"]["cartera"], fx)
    dec_l = _excel_usd_full_to_board_qtz(ref["2026-12"]["L"]["cartera"], fx)
    bases["F"]["cartera_cierre"] = dec_f
    bases["L"]["cartera_cierre"] = dec_l
    ratio_f = dec_f / tf["cartera_cierre"] if tf["cartera_cierre"] else 1.0
    ratio_l = dec_l / tl["cartera_cierre"] if tl["cartera_cierre"] else 1.0
    bases["F"]["captacion_cierre"] = tf["captacion_cierre"] * ratio_f
    bases["L"]["captacion_cierre"] = tl["captacion_cierre"] * ratio_l

    t_cartera = _excel_usd_full_to_board_qtz(tgt26["cartera"], fx)
    t_ing = _excel_usd_full_to_board_qtz(tgt26["ingresos"], fx)
    t_util = _excel_usd_full_to_board_qtz(tgt26["utilidad"], fx)
    bases["T"] = {
        "bu": "T",
        "period_close": "2026-12 · Excel copy ignore",
        "last_actual_period": cierre_2026.get("last_actual_period"),
        "cartera_cierre": t_cartera,
        "captacion_cierre": cierre_dic.get("captacion") or (bases["F"]["captacion_cierre"] + bases["L"]["captacion_cierre"]),
        "ingresos_anual": t_ing,
        "util_anual": t_util,
        "overhead_mes_ref": tf["overhead_mes_ref"] + tl["overhead_mes_ref"],
        "income_base_label": f"Cierre dic 2026 · {ref.get('sheet') or 'copy ignore'} (col. B)",
        "ytd": {},
    }
    bases["_funding_snap"] = funding_snap
    bases["_bank_trend"] = bank_trend

    preset_cfg = SCENARIO_PRESETS.get(preset, SCENARIO_PRESETS["base_excel"])
    growth_f = float(d["growth_cartera_f"])
    growth_l = float(d["growth_cartera_l"])
    if preset_cfg.get("override_mix"):
        gtot = float(preset_cfg.get("total_growth", 0.20))
        mix_f = float(preset_cfg.get("mix_f", 0.85))
        mix_l = float(preset_cfg.get("mix_l", 0.15))
        c0 = bases["T"]["cartera_cierre"]
        target_f = c0 * (1 + gtot) * mix_f
        target_l = c0 * (1 + gtot) * mix_l
        growth_f = target_f / bases["F"]["cartera_cierre"] - 1 if bases["F"]["cartera_cierre"] else gtot
        growth_l = target_l / bases["L"]["cartera_cierre"] - 1 if bases["L"]["cartera_cierre"] else gtot

    proj_f = _bu_projection(bases["F"], d, method, growth_f)
    proj_l = _bu_projection(bases["L"], d, method, growth_l)
    if preset_cfg.get("anchor_2027"):
        from .report_grid import anchor_bu_projections_to_ref

        anchor_bu_projections_to_ref(
            proj_f,
            proj_l,
            ref,
            lambda usd: _excel_usd_full_to_board_qtz(usd, fx),
        )
    proj_t = {
        "bu": "T",
        "growth": None,
        "ingresos": proj_f["ingresos"] + proj_l["ingresos"],
        "costos": proj_f["costos"] + proj_l["costos"],
        "overhead": proj_f["overhead"] + proj_l["overhead"],
        "utilidad": proj_f["utilidad"] + proj_l["utilidad"],
        "cartera_cierre": proj_f["cartera_cierre"] + proj_l["cartera_cierre"],
        "captacion_cierre": proj_f["captacion_cierre"] + proj_l["captacion_cierre"],
    }

    # Método alterno (para switch comparativo)
    alt_method = "closing" if method == "avg" else "avg"
    alt_f = _bu_projection(bases["F"], d, alt_method, growth_f)
    alt_l = _bu_projection(bases["L"], d, alt_method, growth_l)
    alt_t = {
        "ingresos": alt_f["ingresos"] + alt_l["ingresos"],
        "utilidad": alt_f["utilidad"] + alt_l["utilidad"],
        "cartera_cierre": alt_f["cartera_cierre"] + alt_l["cartera_cierre"],
    }

    fac = fx_factor(ccy, fx)
    fm = lambda v: _fmt_board(v, ccy, fx)
    fx_disp = float(fx) if fx and fx > 0 else 7.75
    period_close = bases["T"]["period_close"]

    tgt27 = ref["2027-12"]["T"]
    actual_2026_t = {
        "cartera": t_cartera,
        "ingresos": t_ing,
        "utilidad": t_util,
    }
    proj_2027_t = {
        "cartera": proj_t["cartera_cierre"],
        "ingresos": proj_t["ingresos"],
        "utilidad": proj_t["utilidad"],
    }
    ref_2026_qtz = {k: _excel_usd_full_to_board_qtz(tgt26[k], fx) for k in ("cartera", "ingresos", "utilidad")}
    ref_2027_qtz = {k: _excel_usd_full_to_board_qtz(tgt27[k], fx) for k in ("cartera", "ingresos", "utilidad")}

    labels_m = [f"Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    monthly_util = []
    monthly_cartera = []
    c0t = bases["T"]["cartera_cierre"]
    g_t = 0.6 * growth_f + 0.4 * growth_l
    prev_c = c0t
    for m in range(1, 13):
        c_end = c0t * ((1.0 + g_t) ** (m / 12.0))
        c_eff = (prev_c + c_end) / 2 if method == "avg" else c_end
        u_piece = c_eff * (0.6 * float(d["rate_activa_f"]) + 0.4 * float(d["rate_activa_l"])) / 12.0 * 0.35
        monthly_util.append(u_piece)
        monthly_cartera.append(c_end)
        prev_c = c_end

    chart_util = {
        "labels": labels_m,
        "datasets": [
            {
                "label": f"Utilidad mensual ({method})",
                "data": monthly_util,
                "borderColor": "#1e4d3a",
                "backgroundColor": "rgba(30, 77, 58, 0.15)",
                "fill": True,
                "tension": 0.35,
            }
        ],
    }
    chart_cartera = {
        "labels": labels_m,
        "datasets": [
            {
                "label": "Cartera cierre mes",
                "data": monthly_cartera,
                "borderColor": "#2f6fab",
                "backgroundColor": "rgba(47, 111, 171, 0.12)",
                "fill": True,
                "tension": 0.35,
            }
        ],
    }

    from .funding import _scale_funding, funding_segment_blocks
    from .report_grid import (
        METRICS,
        SEGMENTS,
        blocks_from_fl_projection,
        blocks_operating_plus_funding,
        build_detail_grid,
        default_column_catalog,
        recompute_total_block,
    )
    from .scenarios import build_comparison_tables, build_scenario_catalog, project_2027_blocks

    cierre_vals = {
        "cartera": actual_2026_t["cartera"],
        "ingresos": actual_2026_t["ingresos"],
        "utilidad": actual_2026_t["utilidad"],
    }
    to_board_usd = lambda usd: _excel_usd_full_to_board_qtz(usd, fx)
    anchor_27 = bool(preset_cfg.get("anchor_2027"))

    def _hybrid_blocks(period_key: str, cf: float | None = None, cl: float | None = None):
        rp = ref[period_key]
        cfa = cf if cf is not None else to_board_usd(rp["F"]["cartera"])
        cla = cl if cl is not None else to_board_usd(rp["L"]["cartera"])
        return blocks_operating_plus_funding(
            rp, to_board_usd, cfa, cla, funding_snap, d, bank_trend=bank_trend
        )

    if anchor_27:
        current_blocks = _hybrid_blocks("2027-12")
    else:
        scaled = _scale_funding(
            funding_snap,
            proj_f["cartera_cierre"],
            proj_l["cartera_cierre"],
            bank_trend=bank_trend,
        )
        fv = funding_segment_blocks(scaled, d)
        ins = {
            "saldo": None,
            "ingresos": to_board_usd(ref["2027-12"]["insurance"]["ingresos"]),
            "utilidad": to_board_usd(ref["2027-12"]["insurance"]["utilidad"]),
        }
        current_blocks = blocks_from_fl_projection(proj_f, proj_l, ins, fv)
        recompute_total_block(current_blocks)

    catalog_ctx = build_scenario_catalog(
        cierre_2026=cierre_vals,
        current={
            "title": live_title,
            "description": live_description,
            "preset": preset,
            "method": method,
            "values": {
                "cartera": current_blocks["T"]["saldo"] or proj_t["cartera_cierre"],
                "ingresos": current_blocks["T"]["ingresos"] or proj_t["ingresos"],
                "utilidad": current_blocks["T"]["utilidad"] or proj_t["utilidad"],
            },
        },
        saved=scenarios or [],
        bases=bases,
        method=method,
        fm=fm,
        ref=ref,
        fx=fx,
    )

    col_catalog = default_column_catalog(
        live_title=live_title or "",
        live_description=live_description or "",
        saved=scenarios or [],
    )
    snap_by_id: dict[str, dict[str, Any]] = {
        "cierre2026": {
            "id": "cierre2026",
            "title": "Cierre dic 2026 (est.)",
            "description": "Hoja copy ignore · columna B (dic 2026).",
            "blocks": _hybrid_blocks("2026-12"),
        },
        "excel_2026": {
            "id": "excel_2026",
            "title": "Excel · dic 2026",
            "description": "copy ignore · columna B + fondeo oct",
            "blocks": _hybrid_blocks("2026-12"),
        },
        "current": {
            "id": "current",
            "title": live_title or "Simulación en pantalla",
            "description": live_description or "",
            "blocks": current_blocks,
        },
        "excel_2027": {
            "id": "excel_2027",
            "title": "Excel · dic 2027",
            "description": "copy ignore · columna D (meta dic 2027)",
            "blocks": _hybrid_blocks("2027-12"),
        },
    }
    for i, sc in enumerate(scenarios or []):
        sd = {**(sc.get("drivers") or {})}
        snap_by_id[f"s{i}"] = {
            "id": f"s{i}",
            "title": sc.get("title") or sc.get("name") or f"Escenario {i + 1}",
            "description": sc.get("description") or "",
            "blocks": project_2027_blocks(
                bases,
                sd,
                str(sc.get("method") or method),
                str(sc.get("preset") or "base_excel"),
                ref,
                fx,
            ),
        }

    gopts = grid_opts or {}
    selected_cols = [c for c in (gopts.get("selected_cols") or ["cierre2026", "current", "excel_2027"]) if c in snap_by_id]
    if not selected_cols:
        selected_cols = ["cierre2026", "current", "excel_2027"]
    snapshots = [snap_by_id[c] for c in selected_cols]
    detail_grid = build_detail_grid(
        snapshots=snapshots,
        mode=gopts.get("mode") or "full",
        orientation=gopts.get("orientation") or "metric_bu",
        metric_filter=gopts.get("metric_filter") or "utilidad",
        focus_seg=gopts.get("focus_seg") or "F",
        fm=lambda v: _fmt_board(v, ccy, fx),
        pct_fn=pct,
    )
    comparisons = build_comparison_tables(catalog_ctx, cmp_ref, cmp_focus)

    nar = cierre_2026.get("narrative") or {}
    oct_pct = pct(nar.get("oct_vs_avg_pct")) if nar.get("oct_vs_avg_pct") is not None else None

    dp = drivers_as_pct_display(
        {k: v for k, v in d.items() if isinstance(v, (int, float))}
    )
    controls_rows = [
        {"label": "Crec. cartera Factoraje", "value": dp["growth_cartera_f"] + " %"},
        {"label": "Crec. cartera Leasing", "value": dp["growth_cartera_l"] + " %"},
        {"label": "Tasa activa Factoraje", "value": dp["rate_activa_f"] + " %"},
        {"label": "Tasa activa Leasing", "value": dp["rate_activa_l"] + " %"},
        {"label": "Tasa pasiva inversionistas", "value": dp["rate_pasiva_inv"] + " %"},
        {"label": "Tasa pasiva bancos", "value": dp["rate_pasiva_bancos"] + " %"},
        {"label": "Crec. overhead", "value": dp["growth_overhead"] + " %"},
        {"label": "Metodología saldo", "value": "Promedio (diente de sierra)" if method == "avg" else "Cierre"},
        {"label": "Preset", "value": preset_cfg.get("label", preset)},
    ]

    story_acts = [
        {
            "act": "1",
            "title": "De enero a octubre — enderezamos el barco",
            "body": (
                "El año arrancó difícil: ene–sep muestran presión en márgenes y utilidad. "
                + (
                    f"Octubre rompe la tendencia: utilidad del mes "
                    f"{fm(nar.get('oct_util'))} frente a ~{fm(nar.get('avg_util_pre_oct'))} de media ene–sep "
                    f"({oct_pct or '—'}). "
                    if nar.get("oct_util") is not None
                    else "Octubre es el mes que marca el giro. "
                )
                + "La captación vive en inversionistas (preferentes/pagarés) y bancos; el Excel mezcla «inversiones» que aquí no usamos. "
                "Estrategia anclas en factoraje (Faktorlab) para reducir dependencia de clientes grandes."
            ),
        },
        {
            "act": "2",
            "title": "Así cerramos 2026",
            "body": (
                "Mes a mes en el gráfico se ve la composición del año —incluido el salto de octubre— "
                "y el cierre estimado a diciembre con las cifras que ya maneja contabilidad."
            ),
        },
        {
            "act": "3",
            "title": "Hacia 2027",
            "body": (
                "Con ese cierre como punto de partida, ajustas parámetros de control (panel izquierdo) "
                "y obtienes el cierre proyectado dic 2027."
            ),
        },
        {
            "act": "4",
            "title": "Comparaciones",
            "body": (
                "Cuadro detallado (5×5 Excel): elige columnas (cierre, Excel, escenarios) y vista completa, compacta o por línea. "
                "Abajo, comparativos resumidos vs cierre 2026 y entre escenarios."
            ),
        },
    ]

    return {
        "status": "ok",
        "bu": bu,
        "bu_label": BU_LABEL.get(bu, bu),
        "unit": unit_label(ccy),
        "drivers": d,
        "drivers_pct": dp,
        "method": method,
        "method_label": "Saldo promedio (diente de sierra)" if method == "avg" else "Saldo de cierre (estilo Excel)",
        "alt_method": alt_method,
        "alt_method_label": "Saldo de cierre (estilo Excel)" if method == "avg" else "Saldo promedio (diente de sierra)",
        "income_base": income_base,
        "preset": preset,
        "preset_label": preset_cfg.get("label", preset),
        "base_2026": bases.get(bu, bases["T"]),
        "projections": {"F": proj_f, "L": proj_l, "T": proj_t},
        "alt_projection_t": alt_t,
        "period_close": period_close,
        "fx_display": fx_disp,
        "validation": {
            "2026": _row_vs_targets(actual_2026_t, ref_2026_qtz),
            "2027": _row_vs_targets(proj_2027_t, ref_2027_qtz),
        },
        "story_acts": story_acts,
        "controls_rows": controls_rows,
        "result_2027": {
            "title": live_title or "Simulación en pantalla",
            "description": live_description or "",
            "metrics": [
                {"label": "Cartera cierre dic 2027", "value": fm(proj_t["cartera_cierre"])},
                {"label": "Ingresos año 2027", "value": fm(proj_t["ingresos"])},
                {"label": "Utilidad neta año 2027", "value": fm(proj_t["utilidad"])},
            ],
        },
        "comparisons": comparisons,
        "detail_grid": detail_grid,
        "grid_column_catalog": col_catalog,
        "grid_segments": [{"id": k, "label": v} for k, v in SEGMENTS],
        "grid_metrics": [{"id": k, "label": v} for k, v in METRICS],
        "grid_options": {
            **gopts,
            "selected_cols": selected_cols,
        },
        "funding_oct": {
            "period": funding_snap["period"],
            "cartera": fm(funding_snap["cartera_t"]),
            "captacion": fm(funding_snap["capt_t"]),
            "inversionistas": fm(funding_snap["inversionistas_f"] + funding_snap["inversionistas_l"]),
            "bancos": fm(funding_snap["bancos_f"] + funding_snap["bancos_l"]),
            "overhead_mes": fm(funding_snap["overhead_mes_t"]),
            "note": (
                "Referencia oct 2026 en libros WCG: fondeo = preferentes (301010106) + pasivo bancario; "
                "no usa «capital levantado» del Excel. Bancos ~15% menos al proyectar (más inversionistas)."
            ),
        },
        "cierre_2026": {
            "story": cierre_2026.get("story"),
            "last_actual": cierre_2026.get("last_actual_period"),
            "highlight_period": cierre_2026.get("highlight_period"),
            "narrative": nar,
            "metrics": [
                {"label": "Cartera cierre dic (est.)", "value": fm(cierre_dic.get("cartera"))},
                {"label": "Ingresos año 2026 (est.)", "value": fm(cierre_dic.get("ingresos_anual"))},
                {"label": "Utilidad neta año 2026 (est.)", "value": fm(cierre_dic.get("util_anual"))},
            ],
            "chart": scale_chart(cierre_2026.get("chart"), fac),
        },
        "validation_display": [
            {
                "year": "2026 · cierre para la empresa",
                "wcg_col": "Cierre estimado dic 2026",
                "excel_col": "Excel base-forecast · dic 2026",
                "wcg_col_help": (
                    "Lo que presentas al directorio: diciembre estimado. "
                    f"Meses reales hasta {cierre_2026.get('last_actual_period')}; "
                    "noviembre extrapolado; diciembre y totales de año alineados al modelo base-forecast "
                    "(cifras ya conocidas por contabilidad). Punto de partida para proyectar 2027."
                ),
                "excel_col_help": (
                    "Columnas B de base-forecast.xlsx (USD totales del modelo contable). "
                    "Misma escala que la columna WCG según Q/$ arriba (miles QTZ o miles USD)."
                ),
                "purpose": "¿Los datos vivos y el modelo de contabilidad hablan de órdenes de magnitud parecidas antes de proyectar?",
                "takeaway": "Δ pequeño: el motor puede calibrarse. Δ grande: revisar imports, mes de cierre o definición de ingreso (YTD vs Excel).",
                "rows": [
                    _validation_row("Cartera cierre", actual_2026_t["cartera"], ref_2026_qtz["cartera"], ccy, fx),
                    _validation_row("Ingresos año", actual_2026_t["ingresos"], ref_2026_qtz["ingresos"], ccy, fx),
                    _validation_row("Utilidad neta año", actual_2026_t["utilidad"], ref_2026_qtz["utilidad"], ccy, fx),
                ],
            },
            {
                "year": "2027 · meta de cierre",
                "wcg_col": "Motor What-if 2027",
                "excel_col": "Excel base-forecast · dic 2027",
                "wcg_col_help": (
                    "Resultado de los drivers actuales (crecimiento, tasas, saldo promedio o cierre). "
                    "Es el escenario que puedes ajustar en vivo."
                ),
                "excel_col_help": "Columna D del mismo Excel: meta de cierre y resultados acumulados 2027.",
                "purpose": "¿Con estos drivers nos acercamos al presupuesto / forecast oficial de 2027?",
                "takeaway": "Si el Δ no cierra, sube o baja drivers o cambia saldo promedio vs cierre antes de presentar al gerente.",
                "rows": [
                    _validation_row("Cartera cierre", proj_2027_t["cartera"], ref_2027_qtz["cartera"], ccy, fx),
                    _validation_row("Ingresos año", proj_2027_t["ingresos"], ref_2027_qtz["ingresos"], ccy, fx),
                    _validation_row("Utilidad neta año", proj_2027_t["utilidad"], ref_2027_qtz["utilidad"], ccy, fx),
                ],
            },
        ],
        "summary_rows": [
            {
                "label": "Cartera cierre",
                "y2026": fm(bases["T"]["cartera_cierre"]),
                "y2027": fm(proj_t["cartera_cierre"]),
                "ref_2026": fm(ref_2026_qtz["cartera"]),
                "ref_2027": fm(ref_2027_qtz["cartera"]),
            },
            {
                "label": "Ingresos (año)",
                "y2026": fm(bases["T"]["ingresos_anual"]),
                "y2027": fm(proj_t["ingresos"]),
                "ref_2026": fm(ref_2026_qtz["ingresos"]),
                "ref_2027": fm(ref_2027_qtz["ingresos"]),
            },
            {
                "label": "Utilidad neta (año)",
                "y2026": fm(bases["T"]["util_anual"]),
                "y2027": fm(proj_t["utilidad"]),
                "ref_2026": fm(ref_2026_qtz["utilidad"]),
                "ref_2027": fm(ref_2027_qtz["utilidad"]),
            },
        ],
        "ui_sections": [
            {
                "id": "cierre2026",
                "step": "1",
                "title": "Cierre 2026 (estimado)",
                "purpose": "Mostrar el año completo con gloria de cierre: real + nov/dic estimados.",
                "direction": "Mensaje: así cerramos 2026; ahora veamos 2027.",
            },
            {
                "id": "calibrate",
                "step": "2",
                "title": "Cuadre con Excel",
                "purpose": "Confirmar que el cierre estimado coincide ~con base-forecast.",
                "direction": "Si cuadra, pasa a drivers y proyección 2027.",
            },
            {
                "id": "summary",
                "step": "3",
                "title": "Resumen 2026 → 2027",
                "purpose": "Ver en una fila el salto de base, proyección y meta Excel.",
                "direction": "Responde: ¿hacia dónde nos llevan los supuestos actuales en cartera, ingresos y utilidad?",
            },
            {
                "id": "methods",
                "step": "4",
                "title": "Saldo promedio vs cierre",
                "purpose": "Mostrar el efecto diente de sierra en utilidad e ingresos (mismos drivers, otra técnica).",
                "direction": "Para el gerente: promedio = prudente; cierre = optimista (como muchos Excel).",
            },
            {
                "id": "scenarios",
                "step": "5",
                "title": "Comparativo de escenarios",
                "purpose": "Guardar variantes (otros %, +20% cartera) y contrastarlas lado a lado.",
                "direction": "Decisiones: ¿nos quedamos con base Excel, what-if +20%, u otro nombre que guardes?",
            },
        ],
        "compare_methods": [
            {
                "label": "Utilidad 2027",
                "primary": fm(proj_t["utilidad"]),
                "alternate": fm(alt_t["utilidad"]),
            },
            {
                "label": "Ingresos 2027",
                "primary": fm(proj_t["ingresos"]),
                "alternate": fm(alt_t["ingresos"]),
            },
        ],
        "scenario_compare": comparisons.get("catalog", []),
        "charts": {
            "utilidad_mensual": scale_chart(chart_util, fac),
            "cartera_mensual": scale_chart(chart_cartera, fac),
        },
        "story": (
            f"Base ingresos: {bases['T']['income_base_label']}. "
            f"Proyección 2027 con {preset_cfg.get('label', preset)} · {('promedio mensual de cartera' if method == 'avg' else 'saldo de cierre')}."
        ),
        "forecast_ref": ref,
    }


def parse_proyeccion_drivers(post) -> dict[str, float | str]:
    d = dict(DEFAULT_DRIVERS_2027)
    float_keys = [
        "growth_cartera_f",
        "growth_cartera_l",
        "growth_cartera_ins",
        "growth_captacion_inv",
        "rate_activa_f",
        "rate_activa_l",
        "rate_pasiva_inv",
        "rate_pasiva_bancos",
        "growth_overhead",
    ]
    for k in float_keys:
        if k in post:
            d[k] = parse_pct(post.get(k), float(d[k]))
    if post.get("balance_method") in ("avg", "closing"):
        d["balance_method"] = post.get("balance_method")
    if post.get("income_base") in ("ytd_avg", "last_month"):
        d["income_base"] = post.get("income_base")
    return d