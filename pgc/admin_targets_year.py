"""
Matriz anual de metas mensuales (MonthlyTarget) · enero–diciembre.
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
from pgc.models import AdminManualEditLog, MonthlyTarget


def _month_headers(year: int) -> list[dict]:
    return [
        {
            "month": m,
            "label": REQUIREMENTS_MONTH_LABELS_SHORT.get(m, str(m)),
            "code": f"{year}-{m:02d}",
        }
        for m in range(1, 13)
    ]


def get_targets_year_context(year: int) -> dict:
    plan = _get_plan(year)
    metrics = _metrics()
    unes = _unes()
    value_map: dict[tuple[int, int, int], Decimal | None] = {}
    if plan:
        for t in MonthlyTarget.objects.filter(plan=plan, year=year, month__gte=1, month__lte=12):
            value_map[(t.une_id, t.metric_id, t.month)] = t.target_value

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
        "metrics": metrics,
        "metric_tables": metric_tables,
        "month_headers": _month_headers(year),
        "label": str(year),
        "ingresos_code": MetricDefinition.CODE_INGRESOS,
    }


@transaction.atomic
def save_targets_year(user, year: int, post_data, reason: str = "") -> int:
    plan = _get_plan(year)
    if not plan:
        raise ValueError("No existe plan PGC para este año.")

    changes = 0
    for month in range(1, 13):
        for une in _unes():
            for metric in _metrics():
                key = f"target_{une.id}_{metric.id}_{month}"
                raw = (post_data.get(key) or "").strip()
                if raw == "":
                    continue
                parsed = parse_decimal_or_none(raw)
                if parsed is None:
                    raise ValueError(
                        f"Valor inválido en meta {une.code} / {metric.code} "
                        f"({year}-{month:02d})."
                    )

                obj, created = MonthlyTarget.objects.get_or_create(
                    plan=plan,
                    une=une,
                    metric=metric,
                    year=year,
                    month=month,
                    defaults={"target_value": parsed},
                )
                old = obj.target_value
                if old == parsed:
                    continue
                obj.target_value = parsed
                obj.save(update_fields=["target_value", "updated_at"])
                log_manual_edit(
                    user=user,
                    year=year,
                    month=month,
                    entity_type=AdminManualEditLog.ENTITY_TARGET,
                    entity_id=obj.id,
                    field_name="target_value",
                    old_value=old,
                    new_value=parsed,
                    reason=reason or "Matriz anual de metas",
                )
                changes += 1
    return changes