"""Vista anual por UNE para reportes de meta vs ejecución (clientes, VC, reqs)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from django.db.models import Q

from core.models import MetricDefinition, UNE
from imports.models import NewClientImportRow
from imports.new_client_rules import aggregate_clientes_nuevos_counts
from pgc.models import (
    ManualRequirementsCompliance,
    MonthlyMetricResult,
    MonthlyMetricScore,
    MonthlyTarget,
    PGCPlan,
)
from pgc.objetivos_scoring import (
    resolve_respuesta_reqs_compliance,
    respuesta_reqs_points_awarded,
)

METRIC_ANUAL_UNE_ORDER = (
    UNE.CODE_FACTORING,
    UNE.CODE_LEASING,
    UNE.CODE_INSURANCE,
    UNE.CODE_INVESTMENT,
)

MONTH_ABBR_ES = (
    "Ene", "Feb", "Mzo", "Abr", "May", "Jun",
    "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
)


def _active_plan() -> PGCPlan | None:
    plan = PGCPlan.objects.filter(is_active=True).order_by("-year").first()
    return plan or PGCPlan.objects.order_by("-year").first()

METRIC_VIEW_LIST = "lista"
METRIC_VIEW_ANUAL = "anual"
METRIC_VIEW_OPTIONS = (METRIC_VIEW_LIST, METRIC_VIEW_ANUAL)
METRIC_DEFAULT_VIEW = METRIC_VIEW_ANUAL


def get_metric_report_view(request, session_key: str, *, default: str = METRIC_DEFAULT_VIEW) -> str:
    raw = (
        request.GET.get("view")
        or request.session.get(session_key)
        or default
    )
    view = str(raw).strip().lower()
    if view not in METRIC_VIEW_OPTIONS:
        view = default
    request.session[session_key] = view
    return view


def _sum_present(values) -> Decimal | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return sum((Decimal(str(v)) for v in present), Decimal("0"))


def _clientes_detail_keys_for_year(year: int) -> set[tuple[int, int]]:
    """(une_id, month) con al menos una fila importada de clientes nuevos."""
    detail_rows = NewClientImportRow.objects.filter(une__isnull=False).filter(
        Q(year=year) | Q(header__year=year)
    )
    keys: set[tuple[int, int]] = set()
    for row in detail_rows.select_related("header"):
        row_year = row.year or (row.header.year if row.header else None)
        row_month = row.month or (row.header.month if row.header else None)
        if row.une_id and row_year == year and row_month:
            keys.add((row.une_id, row_month))
    return keys


def _clientes_real_override_map(year: int) -> dict[tuple[int, int], Decimal]:
    """(une_id, month) → conteo import clientes (inversiones)."""
    investment_une = (
        UNE.objects.filter(code__in=["INVESTMENT", "INVESTMENTS", "INVERSIONES"])
        .order_by("sort_order", "id")
        .first()
    )
    if not investment_une:
        return {}
    detail_rows = NewClientImportRow.objects.filter(une__isnull=False).filter(
        Q(year=year) | Q(header__year=year)
    )
    metric_counts = aggregate_clientes_nuevos_counts(
        detail_rows.select_related("une", "header", "currency")
    )
    out: dict[tuple[int, int], Decimal] = {}
    for (row_year, row_month, une_id), count in metric_counts.items():
        if row_year == year and une_id == investment_une.id:
            out[(une_id, row_month)] = Decimal(str(count))
    return out


def build_meta_metric_annual_tables(
    year: int,
    metric_code: str,
    *,
    mode: str = "modo2",
    exclude_une_codes: frozenset[str] | None = None,
) -> list[dict]:
    """
  12 columnas (meses) × filas Meta / Ejecutado / Cumple / Puntos por UNE.
    """
    active_plan = _active_plan()
    if not active_plan:
        return []

    exclude = exclude_une_codes or frozenset()
    unes = list(
        UNE.objects.filter(code__in=METRIC_ANUAL_UNE_ORDER, is_active=True)
    )
    une_by_code = {u.code: u for u in unes}
    ordered = [
        une_by_code[c]
        for c in METRIC_ANUAL_UNE_ORDER
        if c in une_by_code and c not in exclude
    ]
    if not ordered:
        return []

    une_ids = [u.id for u in ordered]
    targets = MonthlyTarget.objects.filter(
        plan=active_plan,
        year=year,
        metric__code=metric_code,
        une_id__in=une_ids,
    )
    results = MonthlyMetricResult.objects.filter(
        plan=active_plan,
        year=year,
        metric__code=metric_code,
        une_id__in=une_ids,
    )
    scores = MonthlyMetricScore.objects.filter(
        plan=active_plan,
        year=year,
        mode=mode,
        metric__code=metric_code,
        une_id__in=une_ids,
    )
    target_map = {(t.une_id, t.month): t for t in targets}
    result_map = {(r.une_id, r.month): r for r in results}
    score_map = {(s.une_id, s.month): s for s in scores}

    manual_map: dict[tuple[int, int], ManualRequirementsCompliance] = {}
    if metric_code == MetricDefinition.CODE_RESPUESTA_REQS:
        for m in ManualRequirementsCompliance.objects.filter(
            plan=active_plan, year=year, une_id__in=une_ids
        ):
            manual_map[(m.une_id, m.month)] = m

    clientes_override = (
        _clientes_real_override_map(year)
        if metric_code == MetricDefinition.CODE_CLIENTES_NUEVOS
        else {}
    )
    clientes_detail_keys = (
        _clientes_detail_keys_for_year(year)
        if metric_code == MetricDefinition.CODE_CLIENTES_NUEVOS
        else set()
    )

    now = datetime.now()
    tables = []

    for une in ordered:
        meta_row = []
        real_row = []
        cumple_row = []
        puntos_row = []

        for month in range(1, 13):
            period_pending = (year > now.year) or (year == now.year and month > now.month)
            tgt = target_map.get((une.id, month))
            res = result_map.get((une.id, month))
            sc = score_map.get((une.id, month))

            if period_pending and not tgt and not res:
                meta_row.append(None)
                real_row.append(None)
                cumple_row.append(None)
                puntos_row.append(None)
                continue

            meta_val = tgt.target_value if tgt and tgt.target_value is not None else None
            meta_row.append(meta_val)

            real_val = None
            achieved = None
            pts = sc.points_awarded if sc and sc.points_awarded is not None else None

            if metric_code == MetricDefinition.CODE_RESPUESTA_REQS:
                mrc = manual_map.get((une.id, month))
                is_ok, _ = resolve_respuesta_reqs_compliance(une.code, mrc)
                achieved = is_ok
                real_val = Decimal("1") if is_ok else Decimal("0")
                if tgt:
                    pts = respuesta_reqs_points_awarded(
                        une.code, year, month, tgt.points_if_achieved, is_ok
                    )
            else:
                if metric_code == MetricDefinition.CODE_CLIENTES_NUEVOS:
                    ov = clientes_override.get((une.id, month))
                    if ov is not None:
                        real_val = ov
                    elif res and res.measured_value is not None:
                        real_val = res.measured_value
                elif res and res.measured_value is not None:
                    real_val = res.measured_value
                achieved = bool(res.is_achieved) if res else None
                if sc and sc.points_awarded is not None:
                    pts = sc.points_awarded

            real_row.append(real_val)
            cumple_row.append(achieved if not period_pending else None)
            puntos_row.append(pts)

        table_payload = {
            "title": une.name_es,
            "une_code": une.code,
            "une_id": une.id,
            "month_labels": MONTH_ABBR_ES,
            "meta": meta_row,
            "real": real_row,
            "cumple": cumple_row,
            "puntos": puntos_row,
            "meta_total": _sum_present(meta_row),
            "real_total": _sum_present(real_row),
            "puntos_total": _sum_present(puntos_row),
        }
        if metric_code == MetricDefinition.CODE_CLIENTES_NUEVOS:
            table_payload["detail_has"] = [
                (une.id, month) in clientes_detail_keys for month in range(1, 13)
            ]
        tables.append(table_payload)

    return tables