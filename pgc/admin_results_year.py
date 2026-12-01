"""
Matriz anual de resultados (excluye INGRESOS → captura ingresos año).
"""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from core.models import MetricDefinition
from pgc.admin_manual import (
    REQUIREMENTS_MONTH_LABELS_SHORT,
    _get_plan,
    _metrics,
    _unes,
    log_manual_edit,
)
from pgc.admin_utils import parse_decimal_or_none
from pgc.income_conversion import apply_result_achievement
from pgc.models import AdminManualEditLog, MonthlyMetricResult


def _month_headers(year: int) -> list[dict]:
    return [
        {
            "month": m,
            "label": REQUIREMENTS_MONTH_LABELS_SHORT.get(m, str(m)),
            "code": f"{year}-{m:02d}",
        }
        for m in range(1, 13)
    ]


def _year_metrics():
    return [
        m
        for m in _metrics()
        if m.code != MetricDefinition.CODE_INGRESOS
    ]


def get_results_year_context(year: int) -> dict:
    plan = _get_plan(year)
    metrics = _year_metrics()
    unes = _unes()
    value_map: dict[tuple[int, int, int], Decimal | None] = {}
    if plan:
        metric_ids = [m.id for m in metrics]
        for r in MonthlyMetricResult.objects.filter(
            plan=plan,
            year=year,
            month__gte=1,
            month__lte=12,
            metric_id__in=metric_ids,
        ):
            value_map[(r.une_id, r.metric_id, r.month)] = r.measured_value

    metric_tables = []
    for metric in metrics:
        rows = []
        for une in unes:
            cells = [
                {
                    "month": m,
                    "value": value_map.get((une.id, metric.id, m)),
                }
                for m in range(1, 13)
            ]
            rows.append({"une": une, "cells": cells})
        metric_tables.append({"metric": metric, "rows": rows})

    return {
        "year": year,
        "plan": plan,
        "unes": unes,
        "metric_tables": metric_tables,
        "month_headers": _month_headers(year),
        "label": str(year),
    }


@transaction.atomic
def save_results_year(user, year: int, post_data, reason: str = "") -> int:
    if not reason.strip():
        raise ValueError("Debe indicar un motivo para cambios en resultados.")

    plan = _get_plan(year)
    if not plan:
        raise ValueError("No existe plan PGC para este año.")

    changes = 0
    for month in range(1, 13):
        for une in _unes():
            for metric in _year_metrics():
                key = f"result_{une.id}_{metric.id}_{month}"
                raw = (post_data.get(key) or "").strip()
                if raw == "":
                    continue
                parsed = parse_decimal_or_none(raw)
                if parsed is None:
                    raise ValueError(
                        f"Valor inválido en {une.code} / {metric.code} "
                        f"({year}-{month:02d})."
                    )

                obj, created = MonthlyMetricResult.objects.get_or_create(
                    plan=plan,
                    une=une,
                    metric=metric,
                    year=year,
                    month=month,
                    defaults={
                        "measured_value": parsed,
                        "source_currency": "",
                        "conversion_status": MonthlyMetricResult.CONVERSION_NATIVE_USD,
                    },
                )
                old = None if created else obj.measured_value
                if not created and old == parsed:
                    continue
                obj.measured_value = parsed
                obj.calculation_note = (
                    (obj.calculation_note or "")
                    + f" [Matriz anual resultados {year}-{month:02d}]"
                ).strip()
                achievement_fields = apply_result_achievement(obj)
                obj.save(
                    update_fields=[
                        "measured_value",
                        "calculation_note",
                        *achievement_fields,
                        "updated_at",
                    ]
                )
                log_manual_edit(
                    user=user,
                    year=year,
                    month=month,
                    entity_type=AdminManualEditLog.ENTITY_RESULT,
                    entity_id=obj.id,
                    field_name="measured_value",
                    old_value=old,
                    new_value=parsed,
                    reason=reason,
                )
                changes += 1
    return changes