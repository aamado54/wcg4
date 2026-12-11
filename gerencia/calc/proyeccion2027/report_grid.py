"""Cuadro detallado estilo base-forecast · hoja 2 (5×5 + inversiones/insurance)."""

from __future__ import annotations

from typing import Any, Callable

# Orden canónico WCG en reportes
SEGMENTS: list[tuple[str, str]] = [
    ("F", "Factoraje"),
    ("L", "Leasing"),
    ("I", "Insurance"),
    ("V", "Fondeo"),
    ("T", "Total"),
]

METRICS: list[tuple[str, str]] = [
    ("saldo", "Saldo"),
    ("ingresos", "Ingresos / gastos"),
    ("margen", "Margen neto"),
    ("utilidad", "Utilidad neta"),
]


def _margin(util: float | None, ing: float | None) -> float | None:
    if util is None or ing is None or ing == 0:
        return None
    return util / ing


def recompute_total_block(blocks: dict[str, dict[str, float | None]]) -> None:
    """Total WCG: cartera F+L; ingresos/util suman F+L+Insurance+fondeo."""
    t_saldo = (blocks["F"]["saldo"] or 0) + (blocks["L"]["saldo"] or 0)
    t_ing = sum(blocks[s]["ingresos"] or 0 for s in ("F", "L", "I", "V"))
    t_util = sum(blocks[s]["utilidad"] or 0 for s in ("F", "L", "I", "V"))
    blocks["T"].update(
        {
            "saldo": t_saldo,
            "ingresos": t_ing,
            "utilidad": t_util,
            "margen": _margin(t_util, t_ing),
        }
    )


def _blocks_from_ref_usd(ref_period: dict, to_board: Callable[[float], float]) -> dict[str, dict[str, float | None]]:
    """Bloques F/L/I/T desde Excel; V (fondeo) se reemplaza con funding.py."""
    t = ref_period.get("T") or {}
    f = ref_period.get("F") or {}
    le = ref_period.get("L") or {}
    ins = ref_period.get("insurance") or {}
    inv = ref_period.get("investments") or {}

    inst = float(inv.get("institucionales") or 0)
    invst = float(inv.get("inversionistas") or 0)
    cap = float(inv.get("capital_total") or (inst + invst))
    rb = float(inv.get("rate_inst") or ref_period.get("rate_pasiva_bancos") or 0.08)
    ri = float(inv.get("rate_inv") or ref_period.get("rate_pasiva_inv") or 0.09)
    cost = inst * rb + invst * ri

    f_ing = float(f.get("ingresos") or 0)
    f_util = float(f.get("utilidad") or 0)
    l_ing = float(le.get("ingresos") or 0)
    l_util = float(le.get("utilidad") or 0)
    i_ing = float(ins.get("ingresos") or 0)
    i_util = float(ins.get("utilidad") or 0)

    f_c = to_board(float(f.get("cartera") or 0))
    l_c = to_board(float(le.get("cartera") or 0))
    t_c = to_board(float(t.get("cartera") or 0)) or (f_c + l_c)

    blocks = {
        "F": {
            "saldo": f_c,
            "ingresos": to_board(f_ing),
            "margen": f.get("margen") if f.get("margen") is not None else _margin(f_util, f_ing),
            "utilidad": to_board(f_util),
        },
        "L": {
            "saldo": to_board(float(le.get("cartera") or 0)),
            "ingresos": to_board(l_ing),
            "margen": le.get("margen") if le.get("margen") is not None else _margin(l_util, l_ing),
            "utilidad": to_board(l_util),
        },
        "I": {
            "saldo": None,
            "ingresos": to_board(i_ing),
            "margen": ins.get("margen") if ins.get("margen") is not None else _margin(i_util, i_ing),
            "utilidad": to_board(i_util),
        },
        "V": {
            "saldo": None,
            "ingresos": None,
            "margen": None,
            "utilidad": None,
        },
        "T": {
            "saldo": t_c,
            "ingresos": to_board(float(t.get("ingresos") or 0)),
            "margen": t.get("margen") if t.get("margen") is not None else _margin(float(t.get("utilidad") or 0), float(t.get("ingresos") or 0)),
            "utilidad": to_board(float(t.get("utilidad") or 0)),
        },
    }
    return blocks


def apply_wcg_funding_block(
    blocks: dict[str, dict[str, float | None]],
    funding_v: dict[str, float | None],
) -> dict[str, dict[str, float | None]]:
    blocks = {**blocks, "V": {k: funding_v.get(k) for k in ("saldo", "ingresos", "margen", "utilidad")}}
    recompute_total_block(blocks)
    return blocks


def blocks_operating_plus_funding(
    ref_period: dict,
    to_board: Callable[[float], float],
    cartera_f: float,
    cartera_l: float,
    snap: dict,
    drivers: dict[str, float],
    *,
    bank_trend: float = 0.85,
) -> dict[str, dict[str, float | None]]:
    from .funding import _scale_funding, funding_segment_blocks

    base = _blocks_from_ref_usd(ref_period, to_board)
    scaled = _scale_funding(snap, cartera_f, cartera_l, bank_trend=bank_trend)
    fv = funding_segment_blocks(scaled, drivers)
    return apply_wcg_funding_block(base, fv)


def blocks_from_fl_projection(
    proj_f: dict[str, Any],
    proj_l: dict[str, Any],
    insurance: dict[str, float | None],
    investments: dict[str, float | None],
) -> dict[str, dict[str, float | None]]:
    f_ing = float(proj_f.get("ingresos") or 0)
    f_util = float(proj_f.get("utilidad") or 0)
    l_ing = float(proj_l.get("ingresos") or 0)
    l_util = float(proj_l.get("utilidad") or 0)
    blocks = {
        "F": {
            "saldo": proj_f.get("cartera_cierre"),
            "ingresos": f_ing,
            "margen": _margin(f_util, f_ing),
            "utilidad": f_util,
        },
        "L": {
            "saldo": proj_l.get("cartera_cierre"),
            "ingresos": l_ing,
            "margen": _margin(l_util, l_ing),
            "utilidad": l_util,
        },
        "I": {
            "saldo": insurance.get("saldo"),
            "ingresos": insurance.get("ingresos"),
            "margen": _margin(insurance.get("utilidad"), insurance.get("ingresos")),
            "utilidad": insurance.get("utilidad"),
        },
        "V": {
            "saldo": investments.get("saldo"),
            "ingresos": investments.get("ingresos"),
            "margen": investments.get("margen"),
            "utilidad": investments.get("utilidad"),
        },
    }
    t_saldo = (blocks["F"]["saldo"] or 0) + (blocks["L"]["saldo"] or 0)
    t_ing = sum(blocks[s]["ingresos"] or 0 for s in ("F", "L", "I", "V"))
    t_util = sum(blocks[s]["utilidad"] or 0 for s in ("F", "L", "I", "V"))
    blocks["T"] = {
        "saldo": t_saldo,
        "ingresos": t_ing,
        "margen": _margin(t_util, t_ing),
        "utilidad": t_util,
    }
    return blocks


def auxiliary_from_ref_period(
    ref_period: dict,
    to_board: Callable[[float], float],
) -> tuple[dict[str, float | None], dict[str, float | None]]:
    """Insurance + inversiones tal cual un periodo del Excel (copy ignore)."""
    ins = ref_period.get("insurance") or {}
    inv = ref_period.get("investments") or {}
    inst = float(inv.get("institucionales") or 0)
    invst = float(inv.get("inversionistas") or 0)
    cap = float(inv.get("capital_total") or (inst + invst))
    rb = float(inv.get("rate_inst") or 0.08)
    ri = float(inv.get("rate_inv") or 0.09)
    cost = inst * rb + invst * ri
    insurance = {
        "saldo": None,
        "ingresos": to_board(float(ins.get("ingresos") or 0)),
        "utilidad": to_board(float(ins.get("utilidad") or 0)),
    }
    investments = {
        "saldo": to_board(cap),
        "ingresos": to_board(-cost),
        "margen": None,
        "utilidad": to_board(-cost),
    }
    return insurance, investments


def anchor_bu_projections_to_ref(
    proj_f: dict[str, Any],
    proj_l: dict[str, Any],
    ref: dict[str, Any],
    to_board: Callable[[float], float],
) -> None:
    """Ajusta proyección F/L al cierre dic 2027 del Excel (columna D)."""
    for bu, proj in (("F", proj_f), ("L", proj_l)):
        r = ref["2027-12"][bu]
        proj["cartera_cierre"] = to_board(float(r["cartera"]))
        proj["ingresos"] = to_board(float(r["ingresos"]))
        proj["utilidad"] = to_board(float(r["utilidad"]))


def project_auxiliary_bu(
    ref26: dict,
    ref27: dict,
    drivers: dict[str, float],
    to_board: Callable[[float], float],
    *,
    anchor_ref27: bool = False,
) -> tuple[dict[str, float | None], dict[str, float | None]]:
    if anchor_ref27:
        return auxiliary_from_ref_period(ref27, to_board)
    ins26 = ref26.get("insurance") or {}
    ins27 = ref27.get("insurance") or {}
    g_ins = float(drivers.get("growth_cartera_ins") or 0)
    ing_i = float(ins26.get("ingresos") or 0) * (1.0 + g_ins)
    if ins26.get("ingresos"):
        util_i = ing_i * (float(ins26.get("utilidad") or 0) / float(ins26["ingresos"]))
    else:
        util_i = float(ins27.get("utilidad") or 0)

    inv26 = ref26.get("investments") or {}
    g_cap = float(drivers.get("growth_captacion_inv") or 0)
    inst = float(inv26.get("institucionales") or 0) * (1.0 + g_cap)
    invst = float(inv26.get("inversionistas") or 0) * (1.0 + g_cap)
    cap = inst + invst
    rb = float(drivers.get("rate_pasiva_bancos") or 0.08)
    ri = float(drivers.get("rate_pasiva_inv") or 0.09)
    cost = inst * rb + invst * ri

    insurance = {
        "saldo": None,
        "ingresos": to_board(ing_i),
        "utilidad": to_board(util_i),
    }
    investments = {
        "saldo": to_board(cap),
        "ingresos": to_board(-cost),
        "margen": None,
        "utilidad": to_board(-cost),
    }
    return insurance, investments


# Filas «completas» (hoja 2)
FULL_ROW_SPEC: list[dict[str, Any]] = [
    {"section": "WCG", "label": "Cartera", "seg": "T", "metric": "saldo", "saldo_label": True},
    {"section": "WCG", "label": "Ingresos", "seg": "T", "metric": "ingresos"},
    {"section": "WCG", "label": "Margen neto", "seg": "T", "metric": "margen", "is_margin": True},
    {"section": "WCG", "label": "Utilidad neta", "seg": "T", "metric": "utilidad"},
    {"section": "Factoraje", "label": "Cartera", "seg": "F", "metric": "saldo"},
    {"section": "Factoraje", "label": "Ingresos", "seg": "F", "metric": "ingresos"},
    {"section": "Factoraje", "label": "Margen neto", "seg": "F", "metric": "margen", "is_margin": True},
    {"section": "Factoraje", "label": "Utilidad neta", "seg": "F", "metric": "utilidad"},
    {"section": "Leasing", "label": "Cartera", "seg": "L", "metric": "saldo"},
    {"section": "Leasing", "label": "Ingresos", "seg": "L", "metric": "ingresos"},
    {"section": "Leasing", "label": "Margen neto", "seg": "L", "metric": "margen", "is_margin": True},
    {"section": "Leasing", "label": "Utilidad neta", "seg": "L", "metric": "utilidad"},
    {"section": "Insurance", "label": "Comisiones", "seg": "I", "metric": "ingresos"},
    {"section": "Insurance", "label": "Margen neto", "seg": "I", "metric": "margen", "is_margin": True},
    {"section": "Insurance", "label": "Utilidad neta", "seg": "I", "metric": "utilidad"},
    {"section": "Fondeo", "label": "Fondeo necesario (inv. + bancos)", "seg": "V", "metric": "saldo"},
    {"section": "Fondeo", "label": "Costo financiero (inversionistas + bancos)", "seg": "V", "metric": "ingresos", "expense": True},
    {"section": "TOTAL", "label": "Utilidad neta", "seg": "T", "metric": "utilidad", "total_only": True},
]


def _fmt_cell(
    value: float | None,
    *,
    is_margin: bool,
    fm: Callable[[float | None], str],
    pct_fn: Callable[[float | None], str],
) -> dict[str, Any]:
    if value is None:
        return {"display": "—", "raw": None, "kind": "na"}
    if is_margin:
        return {"display": pct_fn(value), "raw": value, "kind": "pct"}
    return {"display": fm(value), "raw": value, "kind": "money"}


def build_detail_grid(
    *,
    snapshots: list[dict[str, Any]],
    mode: str,
    orientation: str,
    metric_filter: str,
    focus_seg: str,
    fm: Callable[[float | None], str],
    pct_fn: Callable[[float | None], str],
) -> dict[str, Any]:
    """
    snapshots: [{id, title, description?, blocks: {seg -> {metric -> val}}}]
    mode: full | compact | segment
    orientation: metric_bu | bu_metric  (solo compact/segment)
  metric_filter: saldo|ingresos|margen|utilidad (compact)
    """
    if not snapshots:
        return {"headers": [], "rows": [], "mode": mode}

    headers = [
        {"id": s["id"], "title": s["title"], "description": s.get("description") or ""}
        for s in snapshots
    ]

    rows_out: list[dict[str, Any]] = []

    if mode == "full":
        prev_section = None
        for spec in FULL_ROW_SPEC:
            sec = spec["section"]
            section_break = sec != prev_section
            prev_section = sec
            cells = []
            for snap in snapshots:
                blk = snap["blocks"].get(spec["seg"], {})
                val = blk.get(spec["metric"])
                cells.append(
                    _fmt_cell(
                        val,
                        is_margin=bool(spec.get("is_margin")),
                        fm=fm,
                        pct_fn=pct_fn,
                    )
                )
            rows_out.append(
                {
                    "label": spec["label"],
                    "section": sec,
                    "section_break": section_break,
                    "seg": spec["seg"],
                    "metric": spec["metric"],
                    "row_class": "ge-grid-section" if section_break else "",
                    "cells": cells,
                }
            )
        return {
            "headers": headers,
            "rows": rows_out,
            "mode": mode,
            "grid_title": "Cuadro completo (todas las líneas)",
        }

    if mode == "segment":
        seg = focus_seg if focus_seg in dict(SEGMENTS) else "F"
        seg_label = dict(SEGMENTS)[seg]
        for m_key, m_label in METRICS:
            cells = []
            for snap in snapshots:
                val = snap["blocks"].get(seg, {}).get(m_key)
                cells.append(
                    _fmt_cell(val, is_margin=(m_key == "margen"), fm=fm, pct_fn=pct_fn)
                )
            rows_out.append(
                {
                    "label": m_label,
                    "section": seg_label,
                    "section_break": m_key == "saldo",
                    "seg": seg,
                    "metric": m_key,
                    "row_class": "",
                    "cells": cells,
                }
            )
        return {
            "headers": headers,
            "rows": rows_out,
            "mode": mode,
            "focus_seg": seg,
            "grid_title": seg_label,
            "grid_subtitle": "Métricas por columna de escenario",
        }

    # compact — filas = segmentos; una métrica (o las 4 si metric_filter=all)
    mf = metric_filter if metric_filter in dict(METRICS) else "utilidad"
    if orientation == "bu_metric":
        # columnas = snapshots ya; filas = metricas; sub-columnas por segmento — simplificado: una columna por snap, celda = valor seg+metric
        for m_key, m_label in METRICS:
            if metric_filter != "all" and m_key != mf:
                continue
            cells = []
            for snap in snapshots:
                parts = []
                for s_code, s_lab in SEGMENTS:
                    v = snap["blocks"].get(s_code, {}).get(m_key)
                    fc = _fmt_cell(v, is_margin=(m_key == "margen"), fm=fm, pct_fn=pct_fn)
                    parts.append(f"{s_lab}: {fc['display']}")
                cells.append({"display": " · ".join(parts), "kind": "composite"})
            rows_out.append({"label": m_label, "section": "", "cells": cells, "metric": m_key})
        mf_label = dict(METRICS).get(mf, mf)
        return {
            "headers": headers,
            "rows": rows_out,
            "mode": mode,
            "orientation": orientation,
            "grid_title": mf_label,
            "grid_subtitle": "Desglose por línea dentro de cada columna",
        }

    for s_code, s_lab in SEGMENTS:
        cells = []
        if metric_filter == "all":
            inner_rows = METRICS
        else:
            inner_rows = [(mf, dict(METRICS)[mf])]
        for snap in snapshots:
            if metric_filter == "all":
                parts = []
                for m_key, m_lab in METRICS:
                    v = snap["blocks"].get(s_code, {}).get(m_key)
                    fc = _fmt_cell(v, is_margin=(m_key == "margen"), fm=fm, pct_fn=pct_fn)
                    parts.append(f"{m_lab}: {fc['display']}")
                cells.append({"display": " · ".join(parts), "kind": "composite"})
            else:
                v = snap["blocks"].get(s_code, {}).get(mf)
                cells.append(_fmt_cell(v, is_margin=(mf == "margen"), fm=fm, pct_fn=pct_fn))
        label = s_lab if metric_filter != "all" else s_lab
        rows_out.append(
            {
                "label": label,
                "section": dict(METRICS).get(mf, ""),
                "seg": s_code,
                "metric": mf,
                "cells": cells,
            }
        )
    mf_label = dict(METRICS).get(mf, mf) if metric_filter != "all" else "Todas las métricas"
    return {
        "headers": headers,
        "rows": rows_out,
        "mode": mode,
        "metric_filter": metric_filter,
        "orientation": orientation,
        "grid_title": mf_label,
        "grid_subtitle": "Filas = líneas de negocio · columnas = escenarios",
    }


def build_scenario_summary_table(
    blocks: dict[str, dict[str, float | None]],
    *,
    fm: Callable[[float | None], str],
    pct_fn: Callable[[float | None], str],
) -> dict[str, Any]:
    """Resumen dic 2027 por línea para la cajita «Hacia 2027»."""
    cols = [
        ("F", "Factoraje"),
        ("L", "Leasing"),
        ("I", "Insurance"),
        ("V", "Inversiones"),
        ("T", "Total"),
    ]

    def cell(seg: str, metric: str, *, allow_margin: bool = True) -> dict[str, str]:
        if not allow_margin and metric in ("margen", "utilidad"):
            return {"display": "—"}
        blk = blocks.get(seg) or {}
        val = blk.get(metric)
        if val is None:
            return {"display": "—"}
        if metric == "margen":
            return {"display": pct_fn(val)}
        return {"display": fm(val)}

    rows = [
        {
            "label": "Cartera / saldo",
            "cells": [
                cell(c[0], "saldo", allow_margin=True) if c[0] != "I" else {"display": "—"}
                for c in cols
            ],
        },
        {
            "label": "Ingresos (producto) / gasto",
            "cells": [cell(c[0], "ingresos") for c in cols],
        },
        {
            "label": "Margen de utilidad",
            "cells": [
                cell(c[0], "margen", allow_margin=(c[0] != "V"))
                for c in cols
            ],
        },
        {
            "label": "Utilidad neta",
            "cells": [
                cell(c[0], "utilidad", allow_margin=(c[0] != "V"))
                for c in cols
            ],
        },
    ]
    return {"columns": [{"id": c[0], "label": c[1]} for c in cols], "rows": rows}


def snapshot_blocks_equal(
    a: dict[str, dict[str, float | None]],
    b: dict[str, dict[str, float | None]],
    *,
    tol: float = 0.05,
) -> bool:
    """True si todas las métricas numéricas coinciden (p. ej. sim anclada = meta Excel)."""
    segs = set(a.keys()) | set(b.keys())
    for seg in segs:
        ma, mb = a.get(seg) or {}, b.get(seg) or {}
        for metric in ("saldo", "ingresos", "margen", "utilidad"):
            va, vb = ma.get(metric), mb.get(metric)
            if va is None and vb is None:
                continue
            if va is None or vb is None:
                return False
            if abs(float(va) - float(vb)) > tol:
                return False
    return True


def column_catalog_for_snapshots(
    catalog: list[dict[str, str]],
    snap_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Oculta meta Excel dic 2027 si la simulación en pantalla ya es la misma columna."""
    cur = snap_by_id.get("current", {}).get("blocks")
    meta = snap_by_id.get("excel_2027", {}).get("blocks")
    if cur and meta and snapshot_blocks_equal(cur, meta):
        return [c for c in catalog if c["id"] != "excel_2027"]
    return catalog


def default_column_catalog(
    *,
    live_title: str,
    live_description: str,
    saved: list[dict[str, Any]],
) -> list[dict[str, str]]:
    cols = [
        {
            "id": "cierre2026",
            "title": "Cierre dic 2026 (est.)",
            "description": "Cierre presentado al directorio (ref.Excel col. B + ajustes WCG).",
        },
        {
            "id": "current",
            "title": live_title or "Escenario en pantalla",
            "description": live_description or "Nombre y parámetros del panel izquierdo · cierre dic 2027.",
        },
        {
            "id": "excel_2027",
            "title": "Meta ref.Excel · dic 2027",
            "description": "Columna D del modelo · referencia fija (no es tu simulación).",
        },
    ]
    for i, sc in enumerate(saved):
        cols.append(
            {
                "id": f"s{i}",
                "title": sc.get("title") or sc.get("name") or f"Escenario {i + 1}",
                "description": sc.get("description") or "",
            }
        )
    return cols


def parse_grid_options(
    *,
    getlist: Callable[[str], list[str]] | None,
    get: Callable[[str], str | None],
    default_cols: list[str],
) -> dict[str, Any]:
    mode = (get("grid_mode") or "full").strip()
    if mode not in ("full", "compact", "segment"):
        mode = "full"
    orientation = (get("grid_ori") or "metric_bu").strip()
    if orientation not in ("metric_bu", "bu_metric"):
        orientation = "metric_bu"
    metric_filter = (get("grid_metric") or "utilidad").strip()
    if metric_filter not in ("saldo", "ingresos", "margen", "utilidad", "all"):
        metric_filter = "utilidad"
    focus_seg = (get("grid_seg") or "F").strip().upper()
    if focus_seg not in dict(SEGMENTS):
        focus_seg = "F"
    selected: list[str] = []
    if getlist:
        selected = [c for c in getlist("grid_col") if c]
    if not selected:
        one = get("grid_col")
        if one:
            selected = [one]
    if not selected:
        selected = list(default_cols)
    return {
        "mode": mode,
        "orientation": orientation,
        "metric_filter": metric_filter,
        "focus_seg": focus_seg,
        "selected_cols": selected,
    }