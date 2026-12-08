"""Reparaciones de datos para limpiar banderas operativas (pendientes)."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from core.models import MetricDefinition
from pgc.models import (
    ManualRequirementsCompliance,
    MonthlyMetricResult,
    MonthlyTarget,
    PGCPlan,
)
from pgc.ops_flags import OBJETIVOS_IMPORT_NOTE

RETIRED_OBJETIVOS_NOTE = (
    "Ejecución conservada; marca de import Excel Objetivos retirada "
    "(política operativa 2026)."
)


def backfill_ingresos_presupuesto_gtq(
    plan: PGCPlan,
    year: int,
    months: list[int],
    *,
    metric_id: int | None = None,
) -> int:
    """Deriva presupuesto_gtq = meta miles × 1000 cuando falta (misma regla que import_ingresos)."""
    if metric_id is None:
        row = MetricDefinition.objects.filter(code=MetricDefinition.CODE_INGRESOS).first()
        if not row:
            return 0
        metric_id = row.id

    updated = 0
    for month in months:
        targets = MonthlyTarget.objects.filter(
            plan=plan,
            metric_id=metric_id,
            year=year,
            month=month,
        )
        for target in targets:
            if target.presupuesto_gtq is not None and target.presupuesto_gtq > 0:
                continue
            if target.target_value is None or target.target_value <= 0:
                continue
            target.presupuesto_gtq = Decimal(str(target.target_value)) * Decimal("1000")
            target.save(update_fields=["presupuesto_gtq", "updated_at"])
            updated += 1
    return updated


@transaction.atomic
def retire_objetivos_import_notes(
    plan: PGCPlan,
    year: int,
    months: list[int],
) -> int:
    """Quita el marcador «Importado desde … Objetivos» sin alterar measured_value."""
    count = 0
    for month in months:
        qs = MonthlyMetricResult.objects.filter(
            plan=plan, year=year, month=month
        ).filter(OBJETIVOS_IMPORT_NOTE)
        for row in qs:
            row.calculation_note = RETIRED_OBJETIVOS_NOTE
            row.save(update_fields=["calculation_note", "updated_at"])
            count += 1
    return count


@transaction.atomic
def delete_excel_objetivos_requirements(
    plan: PGCPlan,
    year: int,
    months: list[int],
) -> int:
    """Elimina MRC con nota «Excel Objetivos» (p. ej. Insurance heredado)."""
    deleted, _ = (
        ManualRequirementsCompliance.objects.filter(
            plan=plan,
            year=year,
            month__in=months,
            incident_note__icontains="Excel Objetivos",
        ).delete()
    )
    return deleted