"""
Rango YTD de ingresos: por disponibilidad de datos en BD, no por mes calendario.

Por defecto: enero del año en curso → último mes (≤ hoy) con ingresos medidos
en Factoraje, Leasing o Insurance (plan activo). Diciembre no implica noviembre
si aún no hay ejecución cargada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from django.db.models import Max

from core.models import MetricDefinition
from pgc.chart_export_spec import TV_INGRESOS_UNE_CODES
from pgc.models import MonthlyMetricResult, PGCPlan


@dataclass(frozen=True)
class YtdExportRange:
    periods: list[tuple[int, int]]
    end_year: int
    end_month: int
    calendar_cap_month: int
    data_end_month: int | None
    range_label: str
    month_count: int

    @property
    def description_es(self) -> str:
        if self.data_end_month is not None:
            return (
                f"Ene–{self.range_label} ({self.month_count} meses) "
                f"según último ingreso medido en BD "
                f"(tope calendario {self.end_year}-{self.calendar_cap_month:02d})."
            )
        return (
            f"Ene–{self.range_label} ({self.month_count} meses); "
            f"sin ingresos medidos — tope calendario."
        )


def _active_plan() -> PGCPlan | None:
    plan = PGCPlan.objects.filter(is_active=True).order_by("-year").first()
    if plan:
        return plan
    return PGCPlan.objects.order_by("-year").first()


def _calendar_cap_month(now: datetime) -> int:
    """Último mes del año en curso que ya pasó (no incluye mes actual futuro)."""
    if now.month <= 1:
        return 1
    return min(12, now.month - 1)


def last_month_with_ingresos_measured(year: int, through_month: int) -> int | None:
    """Último mes ≤ through_month con ingresos medidos en F/L/I (plan activo)."""
    plan = _active_plan()
    metric = MetricDefinition.objects.filter(
        code=MetricDefinition.CODE_INGRESOS
    ).first()
    if not plan or not metric:
        return None

    through_month = max(1, min(12, int(through_month)))
    agg = MonthlyMetricResult.objects.filter(
        plan=plan,
        metric=metric,
        year=year,
        month__lte=through_month,
        une__code__in=TV_INGRESOS_UNE_CODES,
        measured_value__isnull=False,
    ).aggregate(last=Max("month"))
    last = agg.get("last")
    return int(last) if last is not None else None


def end_month_from_data_availability(
    year: int,
    *,
    now: datetime | None = None,
) -> tuple[int, int | None]:
    """
    Mes final YTD (ene→N) y último mes con dato en BD.
    N = min(último con ingreso medido, tope calendario).
    """
    now = now or datetime.now()
    cal_cap = _calendar_cap_month(now)
    data_end = last_month_with_ingresos_measured(year, cal_cap)
    if data_end is None:
        data_end = last_month_with_ingresos_measured(year, 12)
    if data_end is not None:
        return min(data_end, cal_cap), data_end
    return cal_cap, None


def build_ytd_periods_to_month(year: int, end_month: int) -> list[tuple[int, int]]:
    end_month = max(1, min(12, int(end_month)))
    return [(year, m) for m in range(1, end_month + 1)]


def cap_periods_to_last_ingresos_data(
    periods: Sequence[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Compat: recorta un rango ya construido al último mes con ingresos."""
    if not periods:
        return []
    end_year, end_month = periods[-1]
    last_data = last_month_with_ingresos_measured(end_year, end_month)
    if last_data is None or last_data >= end_month:
        return list(periods)
    return [
        (y, m)
        for y, m in periods
        if (y < end_year) or (y == end_year and m <= last_data)
    ]


def resolve_ytd_ingresos_export_periods(
    now: datetime | None = None,
) -> YtdExportRange:
    from pgc.views import get_default_report_start

    now = now or datetime.now()
    year, start_month = get_default_report_start(now)
    cal_cap = _calendar_cap_month(now)
    end_month, data_end = end_month_from_data_availability(year, now=now)

    if start_month == 1:
        periods = build_ytd_periods_to_month(year, end_month)
    else:
        from pgc.views import _build_period_range

        periods = _build_period_range(year, start_month, end_month - start_month + 1)
        periods = cap_periods_to_last_ingresos_data(periods)

    label = f"{year}-{end_month:02d}"
    return YtdExportRange(
        periods=periods,
        end_year=year,
        end_month=end_month,
        calendar_cap_month=cal_cap,
        data_end_month=data_end,
        range_label=label,
        month_count=len(periods),
    )


def default_tablero_month_count(now: datetime | None = None) -> int:
    """Meses por defecto en filtros del tablero (disponibilidad de ingresos)."""
    count = resolve_ytd_ingresos_export_periods(now).month_count
    return max(1, min(count, 12))