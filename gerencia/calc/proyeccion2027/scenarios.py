"""Catálogo de escenarios y matrices de comparación."""

from __future__ import annotations

from typing import Any

from ..utils import pct


def _pct_delta(actual: float | None, target: float | None) -> float | None:
    if actual is None or target is None or target == 0:
        return None
    return (actual - target) / abs(target)


def _growth_for_preset(
    d: dict[str, float],
    preset: str,
    bases: dict,
) -> tuple[float, float]:
    from .engine import SCENARIO_PRESETS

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
    return growth_f, growth_l


def project_2027_blocks(
    bases: dict,
    d: dict[str, float],
    method: str,
    preset: str,
    ref: dict,
    fx: float | None,
) -> dict[str, dict[str, float | None]]:
    from .engine import _bu_projection, _excel_usd_full_to_board_qtz
    from .report_grid import blocks_from_fl_projection, project_auxiliary_bu

    from .engine import SCENARIO_PRESETS
    from .report_grid import _blocks_from_ref_usd, anchor_bu_projections_to_ref

    preset_cfg = SCENARIO_PRESETS.get(preset, SCENARIO_PRESETS["base_excel"])
    growth_f, growth_l = _growth_for_preset(d, preset, bases)
    pf = _bu_projection(bases["F"], d, method, growth_f)
    pl = _bu_projection(bases["L"], d, method, growth_l)
    to_board = lambda v: _excel_usd_full_to_board_qtz(v, fx)
    if preset_cfg.get("anchor_2027"):
        anchor_bu_projections_to_ref(pf, pl, ref, to_board)
        ins, inv = project_auxiliary_bu(
            ref["2026-12"], ref["2027-12"], d, to_board, anchor_ref27=True
        )
        return _blocks_from_ref_usd(ref["2027-12"], to_board)
    ins, inv = project_auxiliary_bu(ref["2026-12"], ref["2027-12"], d, to_board)
    return blocks_from_fl_projection(pf, pl, ins, inv)


def project_2027_totals(
    bases: dict,
    d: dict[str, float],
    method: str,
    preset: str,
    ref: dict | None = None,
    fx: float | None = None,
) -> dict[str, float]:
    from .engine import _bu_projection

    if ref is not None:
        blocks = project_2027_blocks(bases, d, method, preset, ref, fx)
        t = blocks.get("T") or {}
        return {
            "cartera": t.get("saldo") or 0,
            "ingresos": t.get("ingresos") or 0,
            "utilidad": t.get("utilidad") or 0,
        }
    growth_f, growth_l = _growth_for_preset(d, preset, bases)
    pf = _bu_projection(bases["F"], d, method, growth_f)
    pl = _bu_projection(bases["L"], d, method, growth_l)
    return {
        "cartera": pf["cartera_cierre"] + pl["cartera_cierre"],
        "ingresos": pf["ingresos"] + pl["ingresos"],
        "utilidad": pf["utilidad"] + pl["utilidad"],
    }


def build_scenario_catalog(
    *,
    cierre_2026: dict[str, float],
    current: dict[str, Any],
    saved: list[dict[str, Any]],
    bases: dict,
    method: str,
    fm,
    ref: dict | None = None,
    fx: float | None = None,
) -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = [
        {
            "id": "cierre2026",
            "title": "Cierre dic 2026",
            "description": "Año que presentamos al directorio (estimado nov–dic). Base de referencia.",
            "values": cierre_2026,
        },
        {
            "id": "current",
            "title": current.get("title") or "Simulación en pantalla",
            "description": current.get("description")
            or "Drivers y preset que tienes ahora en el panel izquierdo.",
            "values": current["values"],
            "preset": current.get("preset"),
            "method": current.get("method"),
        },
    ]
    for i, sc in enumerate(saved):
        sd = {**(sc.get("drivers") or {})}
        totals = project_2027_totals(
            bases,
            sd,
            str(sc.get("method") or method),
            str(sc.get("preset") or "base_excel"),
            ref=ref,
            fx=fx,
        )
        catalog.append(
            {
                "id": f"s{i}",
                "title": sc.get("title") or sc.get("name") or f"Escenario {i + 1}",
                "description": sc.get("description") or "",
                "values": totals,
                "preset": sc.get("preset"),
                "method": sc.get("method"),
            }
        )
    for item in catalog:
        v = item["values"]
        item["display"] = {
            "cartera": fm(v["cartera"]),
            "ingresos": fm(v["ingresos"]),
            "utilidad": fm(v["utilidad"]),
        }
    return catalog


def build_comparison_tables(
    catalog: list[dict[str, Any]],
    cmp_ref: str,
    cmp_focus: str,
) -> dict[str, Any]:
    by_id = {c["id"]: c for c in catalog}
    ref = by_id.get(cmp_ref) or catalog[0]
    focus = by_id.get(cmp_focus) or by_id.get("current") or catalog[-1]

    metrics = [
        ("cartera", "Cartera cierre"),
        ("ingresos", "Ingresos año"),
        ("utilidad", "Utilidad neta año"),
    ]

    v1_rows = []
    cierre = by_id.get("cierre2026")
    current = by_id.get("current")
    if cierre and current:
        for key, label in metrics:
            b = cierre["values"][key]
            f = current["values"][key]
            v1_rows.append(
                {
                    "label": label,
                    "y2026": cierre["display"][key],
                    "y2027": current["display"][key],
                    "delta": pct(_pct_delta(f, b)),
                }
            )

    matrix_rows = []
    for key, label in metrics:
        cells = []
        for c in catalog:
            cells.append({"id": c["id"], "value": c["display"][key]})
        rv = ref["values"][key]
        fv = focus["values"][key]
        matrix_rows.append(
            {
                "label": label,
                "cells": cells,
                "delta": pct(_pct_delta(fv, rv)),
            }
        )

    return {
        "catalog": catalog,
        "cmp_ref": ref["id"],
        "cmp_focus": focus["id"],
        "cmp_ref_title": ref["title"],
        "cmp_focus_title": focus["title"],
        "comparison_v1": v1_rows,
        "comparison_v2": matrix_rows,
        "delta_column_label": f"Δ {focus['title']} vs {ref['title']}",
    }