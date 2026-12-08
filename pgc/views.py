# pgc/views.py

import json
import re
from .models import (
    PGCPlan,
    MonthlyMetricResult,
    MonthlyScorecard,
    MonthlyTarget,
    MonthlyMetricScore,
    MonthlyModeScorecard,
    MonthlyExchangeRate,
    ManualRequirementsCompliance,
)
from accounts.models import UserUNEPermission
from core.models import MetricDefinition, UNE, SystemSetting

from datetime import datetime
from decimal import Decimal, ROUND_DOWN, ROUND_FLOOR, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.management import call_command
from django.db.models import Q
from django.http import HttpResponse, HttpResponseForbidden, Http404
from django.shortcuts import get_object_or_404, render, redirect
from django.template.loader import get_template
from django.urls import reverse
from django.utils.encoding import smart_str
from imports.models import NewClientImportRow, CrossSaleImportRow


DEFAULT_MONTH_COUNT = 4
MAX_MONTH_COUNT = 12

REPORT_DATE_ORDER_OPTIONS = ("asc", "desc")
REPORT_GROUP_MODE_OPTIONS = ("une", "period")

DEFAULT_REPORT_DATE_ORDER = "asc"
DEFAULT_REPORT_GROUP_MODE = "une"

report_une_order = {
    "FACTORING": 1,
    "FACTORAJE": 1,
    "LEASING": 2,
    "INSURANCE": 3,
    "INVESTMENT": 4,
    "INVESTMENTS": 4,
    "INVERSIONES": 4,
}

PGC_MODE_KEY = "pgc.mode"
PGC_DEFAULT_MODE = "modo2"
PGC_MODES = frozenset({"modo1", "modo2"})
# Orden en selector: Proporción arriba, Absolutos abajo.
PGC_MODE_OPTIONS = ("modo2", "modo1")
PGC_MODE_LABELS = {
    "modo1": "Absolutos",
    "modo2": "Proporción",
}
DEFAULT_PGC_MODE = "modo2"

DASHBOARD_VIEW_LIST = "lista"
DASHBOARD_VIEW_ANUAL = "anual"
DASHBOARD_VIEW_OPTIONS = (DASHBOARD_VIEW_LIST, DASHBOARD_VIEW_ANUAL)
DASHBOARD_DEFAULT_VIEW = DASHBOARD_VIEW_ANUAL

DASHBOARD_ANUAL_UNE_ORDER = (
    UNE.CODE_FACTORING,
    UNE.CODE_LEASING,
    UNE.CODE_INSURANCE,
    UNE.CODE_INVESTMENT,
)


from core.money_precision import MONEY_STORE_PLACES, quantize_store
from pgc.income_conversion import evaluate_result_achievement
from pgc.objetivos_scoring import (
    insurance_respuesta_reqs_excluded_from_score,
    resolve_respuesta_reqs_compliance,
    respuesta_reqs_points_awarded,
)
from pgc.investment_ingresos import (
    build_fx_map,
    convert_row_amount_to_usd,
    get_investment_une,
    investment_real_map_for_periods,
)
from pgc.report_notes import (
    clientes_nuevos_report_notes,
    ingresos_vs_meta_report_notes,
    insurance_reqs_report_notes,
    pgc_scoreboard_report_notes,
    venta_cruzada_report_notes,
)
from pgc.metric_report_annual import (
    METRIC_VIEW_ANUAL as METRIC_REPORT_VIEW_ANUAL,
    METRIC_VIEW_LIST as METRIC_REPORT_VIEW_LIST,
    build_meta_metric_annual_tables,
    get_metric_report_view,
)

SESSION_CLIENTES_VIEW = "pgc_clientes_view_v2"
SESSION_VENTA_VIEW = "pgc_venta_cruzada_view_v2"
SESSION_REQS_VIEW = "pgc_respuesta_reqs_view_v2"


def _convert_row_amount_to_usd(row, fx_map):
    """Compat: delega al helper compartido con la vista/comando de Investment."""
    return convert_row_amount_to_usd(row, fx_map)
  

def _get_pgc_mode(request):
    """Modalidad del tablero: solo ?mode= en la petición actual; default Proporción (modo2)."""
    raw = request.GET.get("mode")
    if raw is None:
        return DEFAULT_PGC_MODE
    value = raw.strip().lower()
    if value not in PGC_MODES:
        return DEFAULT_PGC_MODE
    return value
  

def get_pgc_mode():
    setting = SystemSetting.objects.filter(key=PGC_MODE_KEY).first()
    if not setting or not setting.value_text:
        return PGC_DEFAULT_MODE
    value = setting.value_text.strip().lower()
    return value if value in PGC_MODES else PGC_DEFAULT_MODE

def set_pgc_mode(mode: str):
    if mode not in PGC_MODES:
        mode = PGC_DEFAULT_MODE
    SystemSetting.objects.update_or_create(
        key=PGC_MODE_KEY,
        defaults={"value_text": mode},
    )


def get_default_month_count(now=None):
    """Meses por defecto: ene → último mes con ingresos medidos (no mes calendario)."""
    from pgc.chart_ytd_periods import default_tablero_month_count

    return default_tablero_month_count(now)


def get_default_report_start(now=None):
    """Desde por defecto: enero del año en curso."""
    now = now or datetime.now()
    return now.year, 1


def get_active_pgc_plan():
    plan = PGCPlan.objects.filter(is_active=True).order_by("-year").first()
    if plan:
        return plan
    return PGCPlan.objects.order_by("-year").first()


def parse_decimal_or_none(raw_value):
    if raw_value is None:
        return None

    text = str(raw_value).strip()
    if text == "":
        return None

    text = text.replace(" ", "")

    if "," in text and "." in text:
        text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def _get_active_pgc_plan():
    return get_active_pgc_plan()


def _display_respuesta_reqs_points(une_code, metrics) -> Decimal:
    if insurance_respuesta_reqs_excluded_from_score(une_code):
        return Decimal("0")
    metric = metrics.get(MetricDefinition.CODE_RESPUESTA_REQS)
    return Decimal(str(getattr(metric, "points_awarded", 0) or 0))


def _display_total_points(une_code, scorecard, metrics) -> Decimal:
    total = Decimal(str(getattr(scorecard, "total_points", 0) or 0))
    if insurance_respuesta_reqs_excluded_from_score(une_code):
        metric = metrics.get(MetricDefinition.CODE_RESPUESTA_REQS)
        if metric is not None and metric.points_awarded:
            total -= Decimal(str(metric.points_awarded))
    return total


def _get_dashboard_rows(periods=None, mode=DEFAULT_PGC_MODE):
    active_plan = _get_active_pgc_plan()
    if not active_plan:
        return []

    scorecards = (
        MonthlyModeScorecard.objects
        .select_related("une", "plan")
        .filter(plan=active_plan, mode=mode)
        .order_by("-year", "-month", "une__sort_order", "une__name_es")
    )

    metric_results = (
        MonthlyMetricScore.objects
        .select_related("une", "metric", "plan")
        .filter(plan=active_plan, mode=mode)
    )

    if periods:
        period_q = _build_period_q(periods)
        scorecards = scorecards.filter(period_q)
        metric_results = metric_results.filter(period_q)

    use_legacy = not scorecards.exists()

    if use_legacy:
        scorecards = (
            MonthlyScorecard.objects
            .select_related("une", "plan")
            .filter(plan=active_plan)
            .order_by("-year", "-month", "une__sort_order", "une__name_es")
        )

        metric_results = (
            MonthlyMetricResult.objects
            .select_related("une", "metric", "plan")
            .filter(plan=active_plan)
        )

        if periods:
            period_q = _build_period_q(periods)
            scorecards = scorecards.filter(period_q)
            metric_results = metric_results.filter(period_q)

    metric_map = {}
    for metric_result in metric_results:
        key = (
            metric_result.plan_id,
            metric_result.une_id,
            metric_result.year,
            metric_result.month,
        )
        metric_map.setdefault(key, {})
        metric_map[key][metric_result.metric.code] = metric_result

    rows = []
    for scorecard in scorecards:
        key = (
            scorecard.plan_id,
            scorecard.une_id,
            scorecard.year,
            scorecard.month,
        )
        metrics = metric_map.get(key, {})
        une_code = scorecard.une.code

        rows.append(
            {
                "scorecard": scorecard,
                "year": scorecard.year,
                "month": scorecard.month,
                "une": scorecard.une,
                "p_ingresos": getattr(
                    metrics.get(MetricDefinition.CODE_INGRESOS),
                    "points_awarded",
                    0,
                ),
                "p_clientes": getattr(
                    metrics.get(MetricDefinition.CODE_CLIENTES_NUEVOS),
                    "points_awarded",
                    0,
                ),
                "p_venta_cruzada": getattr(
                    metrics.get(MetricDefinition.CODE_VENTA_CRUZADA),
                    "points_awarded",
                    0,
                ),
                "p_respuesta_reqs": _display_respuesta_reqs_points(une_code, metrics),
                "total_points": _display_total_points(une_code, scorecard, metrics),
                "is_month_qualified": getattr(scorecard, "is_month_qualified", False),
                "show_respuesta_reqs": not insurance_respuesta_reqs_excluded_from_score(
                    une_code
                ),
            }
        )

    return rows



def get_report_row_meta(row):
    if row.get("is_separator"):
        return None

    source = row.get("target") or row.get("scorecard") or row.get("result")
    if source is None:
        raise ValueError("No se pudo inferir target, scorecard o result para ordenar la fila.")

    une = getattr(source, "une", None)
    year = getattr(source, "year", None)
    month = getattr(source, "month", None)

    une_code = (getattr(une, "code", "") or "").upper()
    une_name = (
        getattr(une, "name_es", None)
        or getattr(une, "name", None)
        or une_code
    )

    une_sort_order = report_une_order.get(une_code)
    if une_sort_order is None:
        une_sort_order = getattr(une, "sort_order", None)
    if une_sort_order is None:
        une_sort_order = getattr(une, "sort_order", None)
    if une_sort_order is None:
        une_sort_order = 999999

    return {
        "une_code": une_code,
        "une_name": une_name,
        "une_sort_order": une_sort_order,
        "year": year,
        "month": month,
    }


def sort_report_rows(rows, report_sort):
    date_order = report_sort["date_order"]
    group_mode = report_sort["group_mode"]
    reverse_date = date_order == "desc"

    enriched_rows = []
    for row in rows:
        row_meta = get_report_row_meta(row)
        enriched_rows.append((row_meta, row))

    if group_mode == "une":
        enriched_rows.sort(
            key=lambda item: (
                item[0]["une_sort_order"],
                item[0]["une_name"].lower(),
                -item[0]["year"] if reverse_date else item[0]["year"],
                -item[0]["month"] if reverse_date else item[0]["month"],
            )
        )
    else:
        enriched_rows.sort(
            key=lambda item: (
                -item[0]["year"] if reverse_date else item[0]["year"],
                -item[0]["month"] if reverse_date else item[0]["month"],
                item[0]["une_sort_order"],
                item[0]["une_name"].lower(),
            )
        )

    sorted_rows = [row for _, row in enriched_rows]

    if group_mode != "une":
        return sorted_rows

    separated_rows = []
    previous_une_key = None

    for row in sorted_rows:
        row_meta = get_report_row_meta(row)
        current_une_key = (
            row_meta["une_sort_order"],
            row_meta["une_name"].lower(),
        )

        if previous_une_key is not None and current_une_key != previous_une_key:
            separated_rows.append({"is_separator": True})

        separated_rows.append(row)
        previous_une_key = current_une_key

    return separated_rows


def get_report_sort(request):
    raw_date_order = (
        request.GET.get("date_order")
        or ""
    ).strip().lower()

    raw_group_mode = (
        request.GET.get("group_mode")
        or ""
    ).strip().lower()

    session_date_order = (
        request.session.get("pgc_report_date_order")
        or DEFAULT_REPORT_DATE_ORDER
    ).strip().lower()

    session_group_mode = (
        request.session.get("pgc_report_group_mode")
        or DEFAULT_REPORT_GROUP_MODE
    ).strip().lower()

    date_order = raw_date_order or session_date_order
    group_mode = raw_group_mode or session_group_mode

    if date_order not in REPORT_DATE_ORDER_OPTIONS:
        date_order = DEFAULT_REPORT_DATE_ORDER

    if group_mode not in REPORT_GROUP_MODE_OPTIONS:
        group_mode = DEFAULT_REPORT_GROUP_MODE

    request.session["pgc_report_date_order"] = date_order
    request.session["pgc_report_group_mode"] = group_mode

    return {
        "date_order": date_order,
        "group_mode": group_mode,
    }


def get_ingresos_row_meta(row):
    source = row.get("target") or row.get("scorecard")
    if source is None:
        raise KeyError("La fila no contiene ni 'target' ni 'scorecard'.")

    une = source.une
    une_code = (getattr(une, "code", "") or "").upper()
    une_name = getattr(une, "name_es", "") if hasattr(une, "name_es") else getattr(une, "name_es", "")

    une_sort_order = report_une_order.get(une_code)
    if une_sort_order is None:
        une_sort_order = getattr(une, "sort_order", None) if hasattr(une, "sort_order") else getattr(une, "sort_order", None)
    if une_sort_order is None:
        une_sort_order = 999999

    return {
        "une_code": une_code,
        "une_name": une_name or une_code,
        "une_sort_order": une_sort_order,
        "year": source.year,
        "month": source.month,
    }


def sort_ingresos_rows(rows, report_sort):
    date_order = report_sort["date_order"]
    group_mode = report_sort["group_mode"]

    reverse_date = date_order == "desc"

    enriched_rows = []
    for row in rows:
        row_meta = get_ingresos_row_meta(row)
        enriched_rows.append((row_meta, row))

    if group_mode == "une":
        enriched_rows.sort(
            key=lambda item: (
                item[0]["une_sort_order"],
                item[0]["une_name"].lower(),
                -item[0]["year"] if reverse_date else item[0]["year"],
                -item[0]["month"] if reverse_date else item[0]["month"],
            )
        )
    else:
        enriched_rows.sort(
            key=lambda item: (
                -item[0]["year"] if reverse_date else item[0]["year"],
                -item[0]["month"] if reverse_date else item[0]["month"],
                item[0]["une_sort_order"],
                item[0]["une_name"].lower(),
            )
        )

    sorted_rows = [row for _, row in enriched_rows]

    if group_mode != "une":
        return sorted_rows

    separated_rows = []
    previous_une_key = None

    for row in sorted_rows:
        row_meta = get_ingresos_row_meta(row)
        current_une_key = (
            row_meta["une_sort_order"],
            row_meta["une_name"].lower(),
        )

        if previous_une_key is not None and current_une_key != previous_une_key:
            separated_rows.append({"is_separator": True})

        separated_rows.append(row)
        previous_une_key = current_une_key

    return separated_rows


def _safe_int(value, default=None):
    try:
        return int(str(value).replace(",", "").replace(" ", "").replace("\u00a0", ""))
    except (TypeError, ValueError):
        return default


def _build_period_range(start_year, start_month, month_count):
  
    periods = []
    year = start_year
    month = start_month

    for _ in range(month_count):
        periods.append((year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1

    return periods


def _period_range_end(start_year, start_month, month_count):
    """Mes final inclusivo del rango (start + month_count - 1)."""
    periods = _build_period_range(start_year, start_month, month_count)
    if not periods:
        return start_year, start_month
    return periods[-1]


def _build_ytd_period_range(end_year, end_month):
    """Enero del año del mes final → mes final (inclusive)."""
    end_month = max(1, min(12, int(end_month)))
    return [(end_year, m) for m in range(1, end_month + 1)]


def _build_period_q(periods):
    query = Q()
    for year, month in periods:
        query |= Q(year=year, month=month)
    return query  


def _get_available_periods(mode=None):
    active_plan = _get_active_pgc_plan()
    periods = []

    if active_plan:
        periods = list(
            MonthlyModeScorecard.objects
            .filter(plan=active_plan, mode=mode or DEFAULT_PGC_MODE)
            .order_by("-year", "-month")
            .values_list("year", "month")
            .distinct()
        )

        if not periods:
            periods = list(
                MonthlyScorecard.objects
                .filter(plan=active_plan)
                .order_by("-year", "-month")
                .values_list("year", "month")
                .distinct()
            )

    # Asegurar que el año en curso (ene–dic) siempre esté en el selector "Desde".
    now = datetime.now()
    seen = set(periods)
    for month in range(1, 13):
        key = (now.year, month)
        if key not in seen:
            periods.append(key)
            seen.add(key)

    periods.sort(key=lambda ym: (ym[0], ym[1]), reverse=True)

    return [
        {
            "year": year,
            "month": month,
            "key": f"{year}-{month:02d}",
        }
        for year, month in periods
    ]


MONTH_COUNT_OPTIONS = list(range(1, 13))


def shift_month(year, month, delta):
    total = year * 12 + (month - 1) + delta
    new_year = total // 12
    new_month = total % 12 + 1
    return new_year, new_month
  

def _get_report_filter(request, mode=DEFAULT_PGC_MODE):
    dynamic_default_month_count = get_default_month_count()
    default_start_year, default_start_month = get_default_report_start()

    get_start_year = _safe_int(request.GET.get("start_year"))
    get_start_month = _safe_int(request.GET.get("start_month"))
    get_month_count = _safe_int(request.GET.get("month_count"))

    session_start_year = _safe_int(request.session.get("pgc_report_start_year"))
    session_start_month = _safe_int(request.session.get("pgc_report_start_month"))
    session_month_count = _safe_int(request.session.get("pgc_report_month_count"))

    # Preferir GET; si no, defaults YTD (ene → mes anterior). Session solo si ya hay GET parcial.
    has_get_filter = any(
        request.GET.get(k) not in (None, "")
        for k in ("start_year", "start_month", "month_count")
    )

    if get_month_count:
        month_count = get_month_count
    elif has_get_filter and session_month_count:
        month_count = session_month_count
    else:
        month_count = dynamic_default_month_count

    if month_count < 1:
        month_count = dynamic_default_month_count
    if month_count > MAX_MONTH_COUNT:
        month_count = MAX_MONTH_COUNT

    if get_start_year and get_start_month:
        start_year, start_month = get_start_year, get_start_month
    elif has_get_filter and session_start_year and session_start_month:
        start_year, start_month = session_start_year, session_start_month
    else:
        start_year, start_month = default_start_year, default_start_month

    if start_month < 1 or start_month > 12:
        start_year, start_month = default_start_year, default_start_month

    request.session["pgc_report_start_year"] = start_year
    request.session["pgc_report_start_month"] = start_month
    request.session["pgc_report_month_count"] = month_count

    return {
        "start_year": start_year,
        "start_month": start_month,
        "month_count": month_count,
    }


@login_required
def pgc_home(request):
    """Acceso directo al tablero PGC (sin pantalla intermedia)."""
    return redirect("pgc:dashboard")


def splash(request):
    """
    Pantalla inicial: muestra splash y, al primer click/tecla,
    redirige al tablero principal.
    """
    # Si ya está autenticado, igual mostramos splash una vez.
    return render(request, "splash.html")


@login_required
def pgc_dashboard_export_md(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    selected_mode = _get_pgc_mode(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    rows = _get_dashboard_rows(periods=periods, mode=selected_mode)
    rows = sort_report_rows(rows, report_sort)

    content = _build_dashboard_markdown(
        rows,
        report_filter,
        selected_mode=selected_mode,
    )

    generated_suffix = datetime.now().strftime("%Y%m%d-%H%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]

    filename = (
        f"pgc-tablero-principal-"
        f"{selected_mode}-"
        f"fy{start_year}-m{start_month:02d}-n{month_count}-"
        f"{generated_suffix}.md"
    )

    response = HttpResponse(
        smart_str(content),
        content_type="text/plain; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
def pgc_dashboard(request):
    selected_mode = _get_pgc_mode(request)
    report_filter = _get_report_filter(request, mode=selected_mode)
    report_sort = get_report_sort(request)
    board_view = _get_dashboard_view(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    rows = _get_dashboard_rows(periods=periods, mode=selected_mode)
    rows = sort_report_rows(rows, report_sort)

    annual_year = report_filter["start_year"]
    annual_tables = (
        _build_dashboard_annual_tables(annual_year, mode=selected_mode)
        if board_view == DASHBOARD_VIEW_ANUAL
        else []
    )

    chart_payload = _build_dashboard_chart_payload(
        periods=periods,
        mode=selected_mode,
    )

    from pgc.chart_export_spec import export_spec_for_client
    from pgc.chart_ytd_periods import resolve_ytd_ingresos_export_periods

    chart_payload["export_spec"] = export_spec_for_client()

    # Export / TV: rango por datos en BD (no solo filtro calendario del usuario).
    ytd_range = resolve_ytd_ingresos_export_periods()
    ytd_payload = _build_dashboard_chart_payload(
        periods=ytd_range.periods,
        mode=selected_mode,
    )
    ingresos_ytd = (ytd_payload.get("metrics") or {}).get(
        MetricDefinition.CODE_INGRESOS, {}
    )
    chart_payload["export_ingresos"] = {
        "end_year": ytd_range.end_year,
        "end_month": ytd_range.end_month,
        "month_count": ytd_range.month_count,
        "range_label": ytd_range.range_label,
        "range_note": ytd_range.description_es,
        "periods": ingresos_ytd.get("periods") or [],
        "y_axis": ingresos_ytd.get("y_axis") or "Cifras en miles de US$",
    }

    context = {
        "rows": rows,
        "report_filter": report_filter,
        "report_sort": report_sort,
        "selected_mode": selected_mode,
        "selected_mode_label": PGC_MODE_LABELS.get(selected_mode, selected_mode),
        "mode_options": PGC_MODE_OPTIONS,
        "mode_choices": [(m, PGC_MODE_LABELS[m]) for m in PGC_MODE_OPTIONS],
        "available_periods": _get_available_periods(mode=selected_mode),
        "month_count_options": MONTH_COUNT_OPTIONS,
        "board_view": board_view,
        "view_lista": DASHBOARD_VIEW_LIST,
        "view_anual": DASHBOARD_VIEW_ANUAL,
        "annual_year": annual_year,
        "annual_tables": annual_tables,
        "report_notes": pgc_scoreboard_report_notes(),
        "chart_payload_json": json.dumps(chart_payload, ensure_ascii=False),
        "chart_rows": [
            {
                "une": row["une"].name_es,
                "periodo": f"{row['year']}-{row['month']:02d}",              
                "p_ingresos": row["p_ingresos"],
                "p_clientes": row["p_clientes"],
                "p_venta_cruzada": row["p_venta_cruzada"],
                "p_respuesta_reqs": (
                    row["p_respuesta_reqs"]
                    if row.get("show_respuesta_reqs", True)
                    else None
                ),
                "total": row["total_points"],
            }
            for row in rows
            if not row.get("is_separator")
        ],
    }
    return render(request, "pgc/dashboard.html", context)
  

def _get_dashboard_view(request) -> str:
    raw = (
        request.GET.get("view")
        or request.session.get("pgc_dashboard_view_v2")
        or request.session.get("pgc_dashboard_view")
        or DASHBOARD_DEFAULT_VIEW
    )
    view = str(raw).strip().lower()
    if view not in DASHBOARD_VIEW_OPTIONS:
        view = DASHBOARD_DEFAULT_VIEW
    request.session["pgc_dashboard_view_v2"] = view
    request.session["pgc_dashboard_view"] = view
    return view


def _sum_or_none_decimal(values) -> Decimal | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return sum(present, Decimal("0"))


def _build_dashboard_annual_tables(year: int, mode: str = DEFAULT_PGC_MODE) -> list:
    """
    Tablero anual por UNE: columnas = meses, filas = puntos por métrica + total + clasifica.
    """
    active_plan = _get_active_pgc_plan()
    if not active_plan:
        return []

    unes = list(
        UNE.objects.filter(code__in=DASHBOARD_ANUAL_UNE_ORDER, is_active=True)
    )
    une_by_code = {u.code: u for u in unes}
    ordered_unes = [
        une_by_code[c] for c in DASHBOARD_ANUAL_UNE_ORDER if c in une_by_code
    ]
    if not ordered_unes:
        return []

    une_ids = [u.id for u in ordered_unes]
    metric_scores = (
        MonthlyMetricScore.objects.filter(
            plan=active_plan,
            year=year,
            mode=mode,
            une_id__in=une_ids,
            metric__code__in=(
                MetricDefinition.CODE_INGRESOS,
                MetricDefinition.CODE_CLIENTES_NUEVOS,
                MetricDefinition.CODE_VENTA_CRUZADA,
                MetricDefinition.CODE_RESPUESTA_REQS,
            ),
        ).select_related("metric", "une")
    )
    scorecards = MonthlyModeScorecard.objects.filter(
        plan=active_plan,
        year=year,
        mode=mode,
        une_id__in=une_ids,
    )
    income_results = MonthlyMetricResult.objects.filter(
        plan=active_plan,
        year=year,
        une_id__in=une_ids,
        metric__code=MetricDefinition.CODE_INGRESOS,
    )
    fx_rows = MonthlyExchangeRate.objects.filter(year=year)

    pts_map: dict[tuple[int, int, str], Decimal] = {}
    for s in metric_scores:
        pts_map[(s.une_id, s.month, s.metric.code)] = Decimal(
            str(s.points_awarded or 0)
        )

    card_map: dict[tuple[int, int], object] = {}
    for sc in scorecards:
        card_map[(sc.une_id, sc.month)] = sc

    # TC del mes presente y ≠ 0.
    fx_ok_months: set[int] = set()
    for fx in fx_rows:
        if fx.usd_to_gtq is not None and Decimal(str(fx.usd_to_gtq)) != 0:
            fx_ok_months.add(fx.month)

    # Ingresos del mes por UNE: measured_value presente y ≠ 0.
    income_ok: set[tuple[int, int]] = set()
    for r in income_results:
        if r.measured_value is not None and Decimal(str(r.measured_value)) != 0:
            income_ok.add((r.une_id, r.month))

    tables = []
    for une in ordered_unes:
        p_ingresos = []
        p_clientes = []
        p_venta = []
        p_reqs = []
        totals = []
        clasifica = []

        for month in range(1, 13):
            card = card_map.get((une.id, month))
            # Mostrar mes solo con TC≠0 e ingresos≠0 (ambos ingresados).
            has_info = month in fx_ok_months and (une.id, month) in income_ok

            if not has_info:
                p_ingresos.append(None)
                p_clientes.append(None)
                p_venta.append(None)
                p_reqs.append(None)
                totals.append(None)
                clasifica.append(None)
                continue

            def _pts(code):
                key = (une.id, month, code)
                if key not in pts_map:
                    return None
                return pts_map[key]

            p_ingresos.append(_pts(MetricDefinition.CODE_INGRESOS))
            p_clientes.append(_pts(MetricDefinition.CODE_CLIENTES_NUEVOS))
            p_venta.append(_pts(MetricDefinition.CODE_VENTA_CRUZADA))
            if insurance_respuesta_reqs_excluded_from_score(une.code):
                p_reqs.append(None)
            else:
                p_reqs.append(_pts(MetricDefinition.CODE_RESPUESTA_REQS))
            if card is not None and card.total_points is not None:
                total_mes = Decimal(str(card.total_points))
                if insurance_respuesta_reqs_excluded_from_score(une.code):
                    raw_reqs = pts_map.get(
                        (une.id, month, MetricDefinition.CODE_RESPUESTA_REQS),
                        Decimal("0"),
                    )
                    total_mes -= raw_reqs
                totals.append(total_mes)
            else:
                req_part = (
                    None
                    if insurance_respuesta_reqs_excluded_from_score(une.code)
                    else p_reqs[-1]
                )
                parts = [
                    v
                    for v in (
                        p_ingresos[-1],
                        p_clientes[-1],
                        p_venta[-1],
                        req_part,
                    )
                    if v is not None
                ]
                totals.append(sum(parts, Decimal("0")) if parts else None)
            if card is not None:
                clasifica.append(bool(card.is_month_qualified))
            else:
                clasifica.append(None)

        show_respuesta_reqs = not insurance_respuesta_reqs_excluded_from_score(une.code)
        tables.append(
            {
                "une": une,
                "title": une.name_es,
                "month_labels": list(MONTH_ABBR_ES),
                "p_ingresos": p_ingresos,
                "p_clientes": p_clientes,
                "p_venta": p_venta,
                "p_reqs": p_reqs,
                "totals": totals,
                "clasifica": clasifica,
                "show_respuesta_reqs": show_respuesta_reqs,
                "p_ingresos_total": _sum_or_none_decimal(p_ingresos),
                "p_clientes_total": _sum_or_none_decimal(p_clientes),
                "p_venta_total": _sum_or_none_decimal(p_venta),
                "p_reqs_total": (
                    _sum_or_none_decimal(p_reqs) if show_respuesta_reqs else None
                ),
                "totals_ytd": _sum_or_none_decimal(totals),
            }
        )

    return tables

def _decimal_to_number(value):
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _build_dashboard_chart_payload(periods=None, mode=DEFAULT_PGC_MODE):
    active_plan = get_active_pgc_plan()
    if not active_plan:
        return {"periods": [], "unes": [], "metrics": {}}

    metric_codes = [
        MetricDefinition.CODE_INGRESOS,
        MetricDefinition.CODE_CLIENTES_NUEVOS,
        MetricDefinition.CODE_VENTA_CRUZADA,
    ]

    targets = (
        MonthlyTarget.objects
        .select_related("une", "plan", "metric")
        .filter(plan=active_plan, metric__code__in=metric_codes)
    )

    results = (
        MonthlyMetricResult.objects
        .select_related("une", "plan", "metric")
        .filter(plan=active_plan, metric__code__in=metric_codes)
    )

    if periods:
        period_q = _build_period_q(periods)
        targets = targets.filter(period_q)
        results = results.filter(period_q)

    target_map = {}
    for t in targets:
        key = (t.metric.code, t.year, t.month, t.une.code)
        target_map[key] = _decimal_to_number(t.target_value)

    result_map = {}
    for r in results:
        key = (r.metric.code, r.year, r.month, r.une.code)
        result_map[key] = _decimal_to_number(r.measured_value)

    une_map = {}
    for t in targets:
        une_map[t.une.code] = {
            "code": t.une.code,
            "name_es": t.une.name_es,
            "sort_order": t.une.sort_order,
        }
    for r in results:
        une_map[r.une.code] = {
            "code": r.une.code,
            "name_es": r.une.name_es,
            "sort_order": r.une.sort_order,
        }

    unes = sorted(
        une_map.values(),
        key=lambda x: (x["sort_order"] if x["sort_order"] is not None else 999999, x["name_es"])
    )

    periods_list = []
    for year, month in (periods or []):
        periods_list.append({
            "year": year,
            "month": month,
            "key": f"{year}-{month:02d}",
            "label": f"{year}-{month:02d}",
        })

    series = {}
    for metric_code in metric_codes:
        metric_periods = []
        for year, month in (periods or []):
            by_une = {}
            for une in unes:
                une_code = une["code"]
                by_une[une_code] = {
                    "target": target_map.get((metric_code, year, month, une_code), 0),
                    "real": result_map.get((metric_code, year, month, une_code), 0),
                }

            metric_periods.append({
                "year": year,
                "month": month,
                "key": f"{year}-{month:02d}",
                "label": f"{year}-{month:02d}",
                "by_une": by_une,
            })

        series[metric_code] = metric_periods
    return {
        "periods": periods_list,
        "unes": [
            {"code": u["code"], "name_es": u["name_es"]}
            for u in unes
        ],
        "metrics": {
            MetricDefinition.CODE_INGRESOS: {
                "title": "Ingresos brutos",
                "subtitle": "Real vs meta por período",
                "y_axis": "Cifras en miles de US$",
                "metric_code": MetricDefinition.CODE_INGRESOS,
                "periods": series[MetricDefinition.CODE_INGRESOS],
            },
            MetricDefinition.CODE_CLIENTES_NUEVOS: {
                "title": "Clientes nuevos",
                "subtitle": "Real vs meta por período",
                "y_axis": "Cantidad de clientes",
                "metric_code": MetricDefinition.CODE_CLIENTES_NUEVOS,
                "periods": series[MetricDefinition.CODE_CLIENTES_NUEVOS],
            },
            MetricDefinition.CODE_VENTA_CRUZADA: {
                "title": "Venta cruzada",
                "subtitle": "Real vs meta por período",
                "y_axis": "Cantidad",
                "metric_code": MetricDefinition.CODE_VENTA_CRUZADA,
                "periods": series[MetricDefinition.CODE_VENTA_CRUZADA],
            },
        },
    }


def _build_dashboard_markdown(rows, report_filter, selected_mode="modo2"):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]

    periods = _build_period_range(start_year, start_month, month_count)
    end_year, end_month = periods[-1]

    lines = [
        "PGC - Tablero principal de puntos por UNE y mes",
        "",
        f"Generado: {generated_at}",
        "",
        "Filtros",
        f"- Modalidad: {PGC_MODE_LABELS.get(selected_mode, selected_mode)}",
        f"- Desde: {start_year}-{start_month:02d}",
        f"- Hasta: {end_year}-{end_month:02d}",
        f"- Meses incluidos: {month_count}",
        "",
        "Descripción",
        "Resumen mensual de puntos por UNE y periodo.",
        "",
        "Datos",
        "",
        "| UNE | Periodo | Puntos ingresos | Puntos clientes nuevos | Puntos venta cruzada | Puntos respuesta reqs | Total | Clasifica |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    if not rows:
        lines.append("| Sin datos | - | - | - | - | - | - | - |")
    else:
        for row in rows:
            if row.get("is_separator"):
                continue

            clasifica = "Sí" if row["is_month_qualified"] else "No"
            periodo = f"{row['year']}-{row['month']:02d}"
            reqs_pts = (
                "N/A"
                if insurance_respuesta_reqs_excluded_from_score(row["une"].code)
                else row["p_respuesta_reqs"]
            )

            lines.append(
                f"| {row['une'].name_es} | {periodo} | "
                f"{row['p_ingresos']} | {row['p_clientes']} | "
                f"{row['p_venta_cruzada']} | {reqs_pts} | "
                f"{row['total_points']} | {clasifica} |"
            )

    lines.extend([
        "",
        "Nota",
        "Este reporte muestra el puntaje total y sus componentes por UNE y periodo.",
        "",
    ])

    return "\n".join(lines)


@login_required
def clientes_nuevos_report(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    report_view = get_metric_report_view(request, SESSION_CLIENTES_VIEW)
    selected_mode = _get_pgc_mode(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    metric, rows = _get_clientes_nuevos_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    annual_year = report_filter["start_year"]
    annual_tables = (
        build_meta_metric_annual_tables(
            annual_year,
            MetricDefinition.CODE_CLIENTES_NUEVOS,
            mode=selected_mode,
        )
        if report_view == METRIC_REPORT_VIEW_ANUAL
        else []
    )

    context = {
        "rows": rows,
        "metric": metric,
        "report_filter": report_filter,
        "report_sort": report_sort,
        "available_periods": _get_available_periods(),
        "month_count_options": MONTH_COUNT_OPTIONS,
        "report_view": report_view,
        "view_lista": METRIC_REPORT_VIEW_LIST,
        "view_anual": METRIC_REPORT_VIEW_ANUAL,
        "annual_year": annual_year,
        "annual_tables": annual_tables,
        "selected_mode": selected_mode,
        "selected_mode_label": PGC_MODE_LABELS.get(selected_mode, selected_mode),
        "mode_choices": [(m, PGC_MODE_LABELS[m]) for m in PGC_MODE_OPTIONS],
        "annual_intro": "Conteo de clientes nuevos por mes (meta vs reales).",
        "real_row_label": "Clientes reales",
        "meta_row_label": "Meta clientes",
        "report_notes": clientes_nuevos_report_notes(),
    }
    return render(request, "pgc/clientes_nuevos.html", context)


def _get_clientes_nuevos_rows(periods=None):
    try:
        metric = MetricDefinition.objects.get(code=MetricDefinition.CODE_CLIENTES_NUEVOS)
    except MetricDefinition.DoesNotExist:
        metric = None

    targets = MonthlyTarget.objects.select_related("une", "plan").filter(
        metric__code=MetricDefinition.CODE_CLIENTES_NUEVOS
    )
    results = MonthlyMetricResult.objects.select_related("une", "plan", "metric").filter(
        metric__code=MetricDefinition.CODE_CLIENTES_NUEVOS
    )
    scorecards = MonthlyScorecard.objects.select_related("une", "plan")

    if periods:
        period_q = _build_period_q(periods)
        targets = targets.filter(period_q)
        results = results.filter(period_q)
        scorecards = scorecards.filter(period_q)

    result_map = {}
    for r in results:
        key = (r.plan_id, r.une_id, r.year, r.month)
        result_map[key] = r

    score_map = {}
    for sc in scorecards:
        key = (sc.plan_id, sc.une_id, sc.year, sc.month)
        score_map[key] = sc

    detail_rows = NewClientImportRow.objects.filter(une__isnull=False)

    if periods:
        detail_period_q = Q()
        for year, month in periods:
            detail_period_q |= Q(year=year, month=month)
            detail_period_q |= Q(header__year=year, header__month=month)
        detail_rows = detail_rows.filter(detail_period_q)

    detail_keys = set()

    for row in detail_rows.select_related("header"):
        row_year = row.year or (row.header.year if row.header else None)
        row_month = row.month or (row.header.month if row.header else None)

        if row.une_id and row_year and row_month:
            detail_keys.add((row.une_id, row_year, row_month))

    from imports.new_client_rules import aggregate_clientes_nuevos_counts

    investment_new_clients_map = {}
    investment_ingresos_map = {}

    investment_une = (
        UNE.objects.filter(code__in=["INVESTMENT", "INVESTMENTS", "INVERSIONES"])
        .order_by("sort_order", "id")
        .first()
    )
    
    fx_map = {
        (item.year, item.month): item.usd_to_gtq
        for item in MonthlyExchangeRate.objects.all()
    }
    
    metric_counts = aggregate_clientes_nuevos_counts(
        detail_rows.select_related("une", "header", "currency")
    )
    if investment_une:
        for (row_year, row_month, une_id), count in metric_counts.items():
            if une_id == investment_une.id:
                investment_new_clients_map[(une_id, row_year, row_month)] = count

        for row in detail_rows.select_related("currency", "header"):
            row_year = row.year or (row.header.year if row.header else None)
            row_month = row.month or (row.header.month if row.header else None)

            if row.une_id != investment_une.id or not row_year or not row_month:
                continue

            key = (row.une_id, row_year, row_month)
            investment_ingresos_map[key] = (
                investment_ingresos_map.get(key, Decimal("0"))
                + _convert_row_amount_to_usd(row, fx_map)
            )
  
    rows = []
    for t in targets.order_by("year", "month", "une__sort_order"):
        key = (t.plan_id, t.une_id, t.year, t.month)
        mr = result_map.get(key)
        sc = score_map.get(key)

        real_value_override = None
        if investment_une and t.une_id == investment_une.id:
            real_value_override = investment_new_clients_map.get((t.une_id, t.year, t.month), 0)
      
        rows.append(
            {
                "target": t,
                "result": mr,
                "scorecard": sc,
                "has_detail": (t.une_id, t.year, t.month) in detail_keys,
                "investment_ingresos": investment_ingresos_map.get((t.une_id, t.year, t.month)),
                "real_value_override": real_value_override,
            }
        )
      
    return metric, rows


def _build_clientes_nuevos_markdown(rows, report_filter):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    periods = _build_period_range(start_year, start_month, month_count)
    end_year, end_month = periods[-1]

    lines = [
        "# PGC - Clientes nuevos vs meta",
        "",
        f"Generado: {generated_at}",
        "",
        "## Filtros",
        f"- Desde: {start_year}-{start_month:02d}",
        f"- Hasta: {end_year}-{end_month:02d}",
        f"- Meses incluidos: {month_count}",
        "",
        "## Descripción",
        "Meta y resultado mensual de clientes nuevos por UNE y periodo.",
        "",
        "## Datos",
        "",
        "| UNE | Periodo | Meta clientes | Clientes reales | Cumple | Puntos asignados | Total del mes |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    if not rows:
        lines.append("| Sin datos | - | - | - | - | - | - |")
    else:
        for row in rows:
            if row.get("is_separator"):
                continue
        
            target = row["target"]
            result = row["result"]
            scorecard = row["scorecard"]

            periodo = f"{target.year}-{target.month:02d}"
            meta = int(target.target_value) if target.target_value is not None else "-"
            
            real_override = row.get("real_value_override", None)
            if real_override is not None:
                reales = int(real_override)
            else:
                reales = int(result.measured_value) if result and result.measured_value is not None else "-"
          
            cumple = "Sí" if result and result.is_achieved else "No"
            puntos = result.points_awarded if result else 0
            total_mes = scorecard.total_points if scorecard else 0

            lines.append(
                f"| {target.une.name_es} | {periodo} | {meta} | {reales} | {cumple} | {puntos} | {total_mes} |"
            )

    lines.extend([
        "",
        "## Nota",
        "Este reporte muestra la meta mensual de clientes nuevos, el resultado observado y su impacto en el puntaje total del mes.",
        "",
    ])
    return "\n".join(lines)


@login_required
def clientes_nuevos_export_md(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )
    metric, rows = _get_clientes_nuevos_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    content = _build_clientes_nuevos_markdown(rows, report_filter)

    generated_suffix = datetime.now().strftime("%Y%m%d-%H%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    filename = (
        f"pgc-clientes-nuevos-"
        f"fy{start_year}-m{start_month:02d}-n{month_count}-"
        f"{generated_suffix}.md"
    )

    response = HttpResponse(
        smart_str(content),
        content_type="text/plain; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _get_venta_cruzada_rows(periods=None):
    try:
        metric = MetricDefinition.objects.get(code=MetricDefinition.CODE_VENTA_CRUZADA)
    except MetricDefinition.DoesNotExist:
        metric = None

    targets = MonthlyTarget.objects.select_related("une", "plan").filter(
        metric__code=MetricDefinition.CODE_VENTA_CRUZADA
    )
    results = MonthlyMetricResult.objects.select_related("une", "plan", "metric").filter(
        metric__code=MetricDefinition.CODE_VENTA_CRUZADA
    )
    scorecards = MonthlyScorecard.objects.select_related("une", "plan")

    if periods:
        period_q = _build_period_q(periods)
        targets = targets.filter(period_q)
        results = results.filter(period_q)
        scorecards = scorecards.filter(period_q)

    result_map = {}
    for r in results:
        key = (r.plan_id, r.une_id, r.year, r.month)
        result_map[key] = r

    score_map = {}
    for sc in scorecards:
        key = (sc.plan_id, sc.une_id, sc.year, sc.month)
        score_map[key] = sc

    rows = []
    for t in targets.order_by("year", "month", "une__sort_order"):
        key = (t.plan_id, t.une_id, t.year, t.month)
        mr = result_map.get(key)
        sc = score_map.get(key)
        rows.append({
            "target": t,
            "result": mr,
            "scorecard": sc,
        })

    return metric, rows
  

@login_required
def venta_cruzada_report(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    report_view = get_metric_report_view(request, SESSION_VENTA_VIEW)
    selected_mode = _get_pgc_mode(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    metric, rows = _get_venta_cruzada_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    annual_year = report_filter["start_year"]
    annual_tables = (
        build_meta_metric_annual_tables(
            annual_year,
            MetricDefinition.CODE_VENTA_CRUZADA,
            mode=selected_mode,
        )
        if report_view == METRIC_REPORT_VIEW_ANUAL
        else []
    )

    context = {
        "rows": rows,
        "metric": metric,
        "report_filter": report_filter,
        "report_sort": report_sort,
        "available_periods": _get_available_periods(),
        "month_count_options": MONTH_COUNT_OPTIONS,
        "report_view": report_view,
        "view_lista": METRIC_REPORT_VIEW_LIST,
        "view_anual": METRIC_REPORT_VIEW_ANUAL,
        "annual_year": annual_year,
        "annual_tables": annual_tables,
        "selected_mode": selected_mode,
        "selected_mode_label": PGC_MODE_LABELS.get(selected_mode, selected_mode),
        "mode_choices": [(m, PGC_MODE_LABELS[m]) for m in PGC_MODE_OPTIONS],
        "annual_intro": "Referidos / venta cruzada por mes.",
        "real_row_label": "Ejecutado",
        "meta_row_label": "Meta VC",
        "report_notes": venta_cruzada_report_notes(),
    }
    return render(request, "pgc/venta_cruzada.html", context)


def _build_venta_cruzada_markdown(rows, report_filter):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    periods = _build_period_range(start_year, start_month, month_count)
    end_year, end_month = periods[-1]

    lines = [
        "# PGC - Venta cruzada vs meta",
        "",
        f"Generado: {generated_at}",
        "",
        "## Filtros",
        f"- Desde: {start_year}-{start_month:02d}",
        f"- Hasta: {end_year}-{end_month:02d}",
        f"- Meses incluidos: {month_count}",
        "",
        "## Descripción",
        "Meta y resultado mensual de venta cruzada por UNE y periodo.",
        "",
        "## Datos",
        "",
        "| UNE | Periodo | Meta venta cruzada | Venta cruzada real | Cumple | Puntos asignados | Total del mes |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    if not rows:
        lines.append("| Sin datos | - | - | - | - | - | - |")
    else:
        for row in rows:
            if row.get("is_separator"):
                continue
        
            target = row["target"]
            result = row["result"]
            scorecard = row["scorecard"]          

            periodo = f"{target.year}-{target.month:02d}"
            meta = int(target.target_value) if target.target_value is not None else "-"
            reales = int(result.measured_value) if result and result.measured_value is not None else "-"
            cumple = "Sí" if result and result.is_achieved else "No"
            puntos = result.points_awarded if result else 0
            total_mes = scorecard.total_points if scorecard else 0

            lines.append(
                f"| {target.une.name_es} | {periodo} | {meta} | {reales} | {cumple} | {puntos} | {total_mes} |"
            )

    lines.extend([
        "",
        "## Nota",
        "Este reporte muestra la meta mensual de venta cruzada, el resultado observado y su impacto en el puntaje total del mes.",
        "",
    ])
    return "\n".join(lines)


@login_required
def venta_cruzada_export_md(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )
    metric, rows = _get_venta_cruzada_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    content = _build_venta_cruzada_markdown(rows, report_filter)

    generated_suffix = datetime.now().strftime("%Y%m%d-%H%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    filename = (
        f"pgc-venta-cruzada-"
        f"fy{start_year}-m{start_month:02d}-n{month_count}-"
        f"{generated_suffix}.md"
    )

    response = HttpResponse(
        smart_str(content),
        content_type="text/plain; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _get_respuesta_reqs_rows(periods=None):
    try:
        metric = MetricDefinition.objects.get(code=MetricDefinition.CODE_RESPUESTA_REQS)
    except MetricDefinition.DoesNotExist:
        metric = None

    targets = (
        MonthlyTarget.objects.select_related("une", "plan")
        .filter(metric__code=MetricDefinition.CODE_RESPUESTA_REQS)
        .exclude(une__code=UNE.CODE_INSURANCE)
    )
    results = MonthlyMetricResult.objects.select_related("une", "plan", "metric").filter(
        metric__code=MetricDefinition.CODE_RESPUESTA_REQS
    )
    scorecards = MonthlyScorecard.objects.select_related("une", "plan")
    manuals = ManualRequirementsCompliance.objects.select_related("une", "plan")

    if periods:
        period_q = _build_period_q(periods)
        targets = targets.filter(period_q)
        results = results.filter(period_q)
        scorecards = scorecards.filter(period_q)
        manuals = manuals.filter(period_q)

    result_map = {}
    for r in results:
        key = (r.plan_id, r.une_id, r.year, r.month)
        result_map[key] = r

    score_map = {}
    for sc in scorecards:
        key = (sc.plan_id, sc.une_id, sc.year, sc.month)
        score_map[key] = sc

    manual_map = {}
    for m in manuals:
        key = (m.plan_id, m.une_id, m.year, m.month)
        manual_map[key] = m

    rows = []
    for t in targets.order_by("year", "month", "une__sort_order"):
        key = (t.plan_id, t.une_id, t.year, t.month)
        mr = result_map.get(key)
        sc = score_map.get(key)
        mrc = manual_map.get(key)
        is_compliant, _ = resolve_respuesta_reqs_compliance(t.une.code, mrc)
        is_achieved = is_compliant
        points = respuesta_reqs_points_awarded(
            t.une.code, t.year, t.month, t.points_if_achieved, is_compliant
        )
        measured = Decimal("1") if is_compliant else Decimal("0")
        rows.append({
            "target": t,
            "result": mr,
            "scorecard": sc,
            "manual": mrc,
            "is_achieved": is_achieved,
            "points_awarded": points,
            "measured_value": measured,
        })

    return metric, rows
  

@login_required
def respuesta_reqs_report(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    report_view = get_metric_report_view(request, SESSION_REQS_VIEW)
    selected_mode = _get_pgc_mode(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    metric, rows = _get_respuesta_reqs_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    annual_year = report_filter["start_year"]
    annual_tables = (
        build_meta_metric_annual_tables(
            annual_year,
            MetricDefinition.CODE_RESPUESTA_REQS,
            mode=selected_mode,
            exclude_une_codes=frozenset({UNE.CODE_INSURANCE}),
        )
        if report_view == METRIC_REPORT_VIEW_ANUAL
        else []
    )

    context = {
        "rows": rows,
        "metric": metric,
        "report_filter": report_filter,
        "report_sort": report_sort,
        "available_periods": _get_available_periods(),
        "month_count_options": MONTH_COUNT_OPTIONS,
        "report_view": report_view,
        "view_lista": METRIC_REPORT_VIEW_LIST,
        "view_anual": METRIC_REPORT_VIEW_ANUAL,
        "annual_year": annual_year,
        "annual_tables": annual_tables,
        "selected_mode": selected_mode,
        "selected_mode_label": PGC_MODE_LABELS.get(selected_mode, selected_mode),
        "mode_choices": [(m, PGC_MODE_LABELS[m]) for m in PGC_MODE_OPTIONS],
        "annual_intro": "Cumplimiento binario (0/1) y puntos de requerimientos.",
        "real_row_label": "Real (0/1)",
        "meta_row_label": "Meta",
        "report_notes": insurance_reqs_report_notes(),
    }
    return render(request, "pgc/respuesta_reqs.html", context)


def _build_respuesta_reqs_markdown(rows, report_filter):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    periods = _build_period_range(start_year, start_month, month_count)
    end_year, end_month = periods[-1]

    lines = [
        "# PGC - Respuesta a requerimientos vs meta",
        "",
        f"Generado: {generated_at}",
        "",
        "## Filtros",
        f"- Desde: {start_year}-{start_month:02d}",
        f"- Hasta: {end_year}-{end_month:02d}",
        f"- Meses incluidos: {month_count}",
        "",
        "## Descripción",
        "Meta y resultado mensual de respuesta a requerimientos por UNE y periodo.",
        "",
        "## Datos",
        "",
        "| UNE | Periodo | Meta respuesta reqs | Respuesta reqs real | Cumple | Puntos asignados | Total del mes |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    if not rows:
        lines.append("| Sin datos | - | - | - | - | - | - |")
    else:
        for row in rows:
            if row.get("is_separator"):
                continue
        
            target = row["target"]
            result = row["result"]
            scorecard = row["scorecard"]
          
            periodo = f"{target.year}-{target.month:02d}"
            meta = int(target.target_value) if target.target_value is not None else "-"
            measured = row.get("measured_value")
            if measured is None and result is not None:
                measured = result.measured_value
            reales = int(measured) if measured is not None else "-"
            cumple = "Sí" if row.get("is_achieved") else "No"
            puntos = row.get("points_awarded", 0)
            total_mes = scorecard.total_points if scorecard else 0

            lines.append(
                f"| {target.une.name_es} | {periodo} | {meta} | {reales} | {cumple} | {puntos} | {total_mes} |"
            )

    lines.extend([
        "",
        "## Nota",
        "Este reporte muestra la meta mensual de respuesta a requerimientos, el resultado observado y su impacto en el puntaje total del mes.",
        "",
    ])
    return "\n".join(lines)


@login_required
def respuesta_reqs_export_md(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )
    metric, rows = _get_respuesta_reqs_rows(periods=periods)
    rows = sort_report_rows(rows, report_sort)

    content = _build_respuesta_reqs_markdown(rows, report_filter)

    generated_suffix = datetime.now().strftime("%Y%m%d-%H%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    filename = (
        f"pgc-respuesta-reqs-"
        f"fy{start_year}-m{start_month:02d}-n{month_count}-"
        f"{generated_suffix}.md"
    )

    response = HttpResponse(
        smart_str(content),
        content_type="text/plain; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


INGRESOS_DECIMAL_OPTIONS = (1, 2, 3)
# 1 decimal en vista anual trunca miles con HALF_UP y parece .X0 cuando el dato tiene más precisión.
INGRESOS_DEFAULT_DECIMALS = 1
# Inversiones: mínimo de decimales en fila Capital / Ejecutado (no afecta otras UNE).
INGRESOS_INVESTMENT_MIN_DECIMALS = 3
INVESTMENT_UNE_CODES_ANUAL = frozenset(
    {"INVESTMENT", "INVESTMENTS", "INVERSIONES"}
)
INGRESOS_CURRENCY_USD = "usd"
INGRESOS_CURRENCY_GTQ = "gtq"
INGRESOS_CURRENCY_OPTIONS = (INGRESOS_CURRENCY_USD, INGRESOS_CURRENCY_GTQ)
INGRESOS_DEFAULT_CURRENCY = INGRESOS_CURRENCY_USD
INGRESOS_VIEW_LIST = "lista"
INGRESOS_VIEW_ANUAL = "anual"
INGRESOS_VIEW_OPTIONS = (INGRESOS_VIEW_LIST, INGRESOS_VIEW_ANUAL)
INGRESOS_DEFAULT_VIEW = INGRESOS_VIEW_ANUAL

MONTH_ABBR_ES = (
    "Ene", "Feb", "Mzo", "Abr", "May", "Jun",
    "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
)

# Orden de tablas anuales: Factoraje → Leasing → Insurance → Inversiones
INGRESOS_ANUAL_UNE_ORDER = (
    UNE.CODE_FACTORING,
    UNE.CODE_LEASING,
    UNE.CODE_INSURANCE,
    UNE.CODE_INVESTMENT,
)

INGRESOS_INCOME_LABEL = {
    UNE.CODE_FACTORING: "Comisiones",
    UNE.CODE_LEASING: "Comisiones",
    UNE.CODE_INSURANCE: "Comisiones",
    UNE.CODE_INVESTMENT: "Capital",
}


def _get_ingresos_report_settings(request):
    """Settings de presentación del reporte ingresos vs meta (GET + session)."""
    raw_decimals = _safe_int(request.GET.get("decimals"))
    if raw_decimals in INGRESOS_DECIMAL_OPTIONS:
        decimals = raw_decimals
    else:
        session_dec = _safe_int(request.session.get("pgc_ingresos_decimals"))
        decimals = session_dec if session_dec in INGRESOS_DECIMAL_OPTIONS else INGRESOS_DEFAULT_DECIMALS

    raw_view = (
        request.GET.get("view")
        or request.session.get("pgc_ingresos_view_v2")
        or INGRESOS_DEFAULT_VIEW
    ).strip().lower()
    view = raw_view if raw_view in INGRESOS_VIEW_OPTIONS else INGRESOS_DEFAULT_VIEW

    if "show_detail_cols" in request.GET:
        show_detail_cols = request.GET.get("show_detail_cols") not in ("0", "false", "off", "")
    elif "pgc_ingresos_show_detail_cols" in request.session:
        show_detail_cols = bool(request.session.get("pgc_ingresos_show_detail_cols"))
    else:
        show_detail_cols = True

    raw_currency = (
        request.GET.get("moneda")
        or request.session.get("pgc_ingresos_currency")
        or INGRESOS_DEFAULT_CURRENCY
    ).strip().lower()
    currency = (
        raw_currency
        if raw_currency in INGRESOS_CURRENCY_OPTIONS
        else INGRESOS_DEFAULT_CURRENCY
    )

    request.session["pgc_ingresos_decimals"] = decimals
    request.session["pgc_ingresos_view_v2"] = view
    request.session["pgc_ingresos_show_detail_cols"] = show_detail_cols
    request.session["pgc_ingresos_currency"] = currency

    return {
        "decimals": decimals,
        "view": view,
        "show_detail_cols": show_detail_cols,
        "currency": currency,
        "currency_usd": INGRESOS_CURRENCY_USD,
        "currency_gtq": INGRESOS_CURRENCY_GTQ,
        "currency_options": INGRESOS_CURRENCY_OPTIONS,
        "decimal_options": INGRESOS_DECIMAL_OPTIONS,
        "view_options": INGRESOS_VIEW_OPTIONS,
    }


def _build_ingresos_annual_tables(year, *, decimals: int = INGRESOS_DEFAULT_DECIMALS):
    """
    Formato anual horizontal por UNE (estilo PRESUPUESTO de referencia):
    Comisiones Meta / Ejecutado (YTD) / % / Cumple.
    """
    active_plan = get_active_pgc_plan()
    if not active_plan:
        return []

    investment_une = get_investment_une()
    fx_map = build_fx_map()
    periods = [(year, m) for m in range(1, 13)]
    investment_real_map = investment_real_map_for_periods(
        periods, une=investment_une, fx_map=fx_map
    )

    unes = list(
        UNE.objects.filter(code__in=INGRESOS_ANUAL_UNE_ORDER, is_active=True)
    )
    une_by_code = {u.code: u for u in unes}
    ordered_unes = [une_by_code[c] for c in INGRESOS_ANUAL_UNE_ORDER if c in une_by_code]

    targets = MonthlyTarget.objects.filter(
        plan=active_plan,
        year=year,
        metric__code__in=(
            MetricDefinition.CODE_INGRESOS,
            MetricDefinition.CODE_CLIENTES_NUEVOS,
        ),
        une_id__in=[u.id for u in ordered_unes],
    ).select_related("une", "metric")

    results = MonthlyMetricResult.objects.filter(
        plan=active_plan,
        year=year,
        metric__code=MetricDefinition.CODE_INGRESOS,
        une_id__in=[u.id for u in ordered_unes],
    ).select_related("une", "metric")

    target_map = {}
    for t in targets:
        target_map[(t.une_id, t.metric.code, t.month)] = t.target_value

    result_map = {}
    for r in results:
        result_map[(r.une_id, r.month)] = r

    tables = []
    for une in ordered_unes:
        clients_meta = []
        income_meta = []
        for month in range(1, 13):
            clients_meta.append(target_map.get((une.id, MetricDefinition.CODE_CLIENTES_NUEVOS, month)))
            raw_income_meta = target_map.get(
                (une.id, MetricDefinition.CODE_INGRESOS, month)
            )
            if une.code in {"INVESTMENT", "INVESTMENTS", "INVERSIONES"}:
                from pgc.investment_ingresos import investment_ingresos_target_miles

                raw_income_meta = investment_ingresos_target_miles(raw_income_meta)
            income_meta.append(raw_income_meta)

        annual_income = sum((v or Decimal("0")) for v in income_meta)
        is_investment_une = une.code in INVESTMENT_UNE_CODES_ANUAL
        if not is_investment_une:
            pct_row = []
            for v in income_meta:
                if v is None or annual_income == 0:
                    pct_row.append(None)
                else:
                    pct_row.append(
                        (Decimal(v) / annual_income * Decimal("100")).quantize(
                            Decimal("1"), rounding=ROUND_DOWN
                        )
                    )

        now = datetime.now()
        ejecutado = []
        cumple = []
        for month in range(1, 13):
            real = None
            achieved = None
            # Meses futuros del año en curso: sin ejecución aún → en blanco.
            period_pending = (year > now.year) or (year == now.year and month > now.month)
            if not period_pending:
                if une.code in {"INVESTMENT", "INVESTMENTS", "INVERSIONES"}:
                    inv_key = (year, month, une.id)
                    if inv_key in investment_real_map:
                        real = investment_real_map[inv_key]
                    else:
                        result = result_map.get((une.id, month))
                        if result is not None and result.measured_value is not None:
                            real = result.measured_value
                    if real is not None:
                        meta_v = income_meta[month - 1]
                        if meta_v is not None:
                            achieved = real >= meta_v
                        else:
                            achieved = False
                else:
                    result = result_map.get((une.id, month))
                    if result is not None and result.measured_value is not None:
                        real = result.measured_value
                        meta_v = income_meta[month - 1]
                        achieved, _pts = evaluate_result_achievement(real, meta_v)
                        # Si no hay meta, no forzar No: dejar blank vía None solo si falta real.
                        if meta_v is None:
                            achieved = bool(result.is_achieved)

            ejecutado.append(real)
            cumple.append(achieved)

        if is_investment_une:
            pct_row = []
            for month in range(12):
                meta_v = income_meta[month]
                real = ejecutado[month]
                if meta_v is None or meta_v == 0 or real is None:
                    pct_row.append(None)
                else:
                    pct_row.append(
                        (real / meta_v * Decimal("100")).quantize(
                            Decimal("1"), rounding=ROUND_FLOOR
                        )
                    )

        def _sum_or_none(values):
            present = [v for v in values if v is not None]
            if not present:
                return None
            return sum(present, Decimal("0"))

        income_decimals = decimals
        if une.code in INVESTMENT_UNE_CODES_ANUAL:
            income_decimals = max(decimals, INGRESOS_INVESTMENT_MIN_DECIMALS)

        income_total = _sum_or_none(income_meta)
        ejecutado_total = _sum_or_none(ejecutado)
        if is_investment_une:
            if income_total and income_total != 0 and ejecutado_total is not None:
                pct_total = (ejecutado_total / income_total * Decimal("100")).quantize(
                    Decimal("1"), rounding=ROUND_DOWN
                )
            else:
                pct_total = None
        else:
            pct_total = Decimal("100") if annual_income else None

        tables.append({
            "une": une,
            "title": une.name_es,
            "show_investment_growth_notes": une.code in INVESTMENT_UNE_CODES_ANUAL,
            "income_label": INGRESOS_INCOME_LABEL.get(une.code, "Comisiones"),
            "income_decimals": income_decimals,
            "month_labels": list(MONTH_ABBR_ES),
            "clients_meta": clients_meta,
            "clients_total": _sum_or_none(clients_meta),
            "income_meta": income_meta,
            "income_total": income_total,
            "pct_row": pct_row,
            "pct_total": pct_total,
            "ejecutado": ejecutado,
            "ejecutado_total": ejecutado_total,
            "cumple": cumple,
        })

    return tables


def _get_ingresos_rows(periods=None, *, display_decimals: int = INGRESOS_DEFAULT_DECIMALS):

    investment_une = get_investment_une()
    fx_map = build_fx_map()
    investment_real_map = investment_real_map_for_periods(
        periods, une=investment_une, fx_map=fx_map
    )

  
    try:
        metric = MetricDefinition.objects.get(code=MetricDefinition.CODE_INGRESOS)
    except MetricDefinition.DoesNotExist:
        metric = None

    targets = MonthlyTarget.objects.select_related("une", "plan", "metric").filter(
        metric__code=MetricDefinition.CODE_INGRESOS
    )
    results = MonthlyMetricResult.objects.select_related("une", "plan", "metric").filter(
        metric__code=MetricDefinition.CODE_INGRESOS
    )
    scorecards = MonthlyScorecard.objects.select_related("une", "plan")

    if periods:
        period_q = _build_period_q(periods)
        targets = targets.filter(period_q)
        results = results.filter(period_q)
        scorecards = scorecards.filter(period_q)

    result_map = {}
    for r in results:
        key = (r.plan_id, r.une_id, r.year, r.month)
        result_map[key] = r

    score_map = {}
    for sc in scorecards:
        key = (sc.plan_id, sc.une_id, sc.year, sc.month)
        score_map[key] = sc

    rows = []
    for target in targets.order_by("-year", "-month", "une__sort_order", "une__name_es"):
        key = (target.plan_id, target.une_id, target.year, target.month)
        result = result_map.get(key)
        scorecard = score_map.get(key)

        meta = target.target_value if target.target_value is not None else None
        real = result.measured_value if result and result.measured_value is not None else None

        investment_codes = {"INVESTMENT", "INVESTMENTS", "INVERSIONES"}

        if target.une.code in investment_codes and meta is not None:
            from pgc.investment_ingresos import investment_ingresos_target_miles

            meta = investment_ingresos_target_miles(meta)

        if target.une.code in investment_codes:
            inv_key = (target.year, target.month, target.une_id)
            if inv_key in investment_real_map:
                real = investment_real_map[inv_key]
            elif real is not None:
                # Sin Δ calculable (p. ej. mes anterior sin saldos); conservar PGC guardado.
                pass
            else:
                real = None

        # Ingresos vs meta — solo presentación (no afecta scoring ni MonthlyMetric* en BD):
        # Insurance: meta/real/diferencia truncados a 3 dec (ROUND_DOWN), como la hoja histórica.
        # F/L/INV: quantize_store (MONEY_STORE_PLACES, 6 dec) solo para filas del reporte.
        # Puntos y proporción: objetivos_scoring + recalc_pgc usan miles USD completos (6 dec).
        if target.une.code == "INSURANCE":
            if meta is not None:
                meta = meta.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
            if real is not None:
                real = real.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
        else:
            if meta is not None:
                meta = quantize_store(meta, places=MONEY_STORE_PLACES)
            if real is not None:
                real = quantize_store(real, places=MONEY_STORE_PLACES)

        if meta is not None and real is not None:
            diferencia = real - meta
            if target.une.code == "INSURANCE":
                diferencia = diferencia.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
            cumple, _pts = evaluate_result_achievement(real, meta)
        else:
            diferencia = None
            cumple = bool(result.is_achieved) if result else False

        if target.une.code in {"INVESTMENT", "INVESTMENTS", "INVERSIONES"}:
            from pgc.report_notes import (
                investment_growth_method_label,
                investment_growth_period_summary,
            )

            metodo = investment_growth_method_label(target.year, target.month)
            observacion = investment_growth_period_summary(target.year, target.month)
            observacion_base = observacion
            tc_label = ""
        else:
            metodo = "Estado de resultados"
            observacion = ""
            observacion_base = ""
            tc_label = ""
            if result and result.calculation_note:
                note = result.calculation_note.strip()

                base_note = note
                tc_text = ""

                if "[FX_APPLIED]" in note and "GTQ a USD:" in note:
                    base_note = note.split("[FX_APPLIED]")[0].strip()

                    try:
                        fx_part = note.split("/")[1].split("=")[0].strip()
                        fx_value = Decimal(fx_part).quantize(Decimal("0.00001"), rounding=ROUND_DOWN)
                        tc_text = f"TC {fx_value}"
                    except Exception:
                        tc_text = ""

                if base_note and tc_text:
                    observacion = f"{base_note} {tc_text}"
                elif base_note:
                    observacion = base_note
                elif tc_text:
                    observacion = tc_text

                observacion_base = base_note
                tc_label = tc_text

        # Presentación: TC desde captura manual GTQ→USD si no vino en calculation_note.
        if not tc_label and result and getattr(result, "exchange_rate_used", None):
            try:
                tc_label = f"TC {Decimal(result.exchange_rate_used).quantize(Decimal('0.00001'), rounding=ROUND_DOWN)}"
            except Exception:
                tc_label = f"TC {result.exchange_rate_used}"

        if not tc_label and observacion:
            m = re.search(r"TC[= ]\s*([0-9]+(?:\.[0-9]+)?)", observacion, flags=re.IGNORECASE)
            if m:
                tc_label = f"TC {m.group(1)}"

        # Evitar duplicar el TC en el texto cuando ya hay badge.
        display_base = observacion_base or observacion or ""
        if tc_label and display_base:
            display_base = re.sub(
                r"\s*TC[= ]\s*[0-9]+(?:\.[0-9]+)?\s*",
                " ",
                display_base,
                flags=re.IGNORECASE,
            ).strip()

        source_gtq = None
        if (
            result
            and getattr(result, "source_currency", "") == "GTQ"
            and getattr(result, "source_value", None) is not None
        ):
            source_gtq = result.source_value

        meta_gtq = None
        if target and getattr(target, "presupuesto_gtq", None):
            meta_gtq = target.presupuesto_gtq
        elif (
            meta is not None
            and result
            and getattr(result, "exchange_rate_used", None)
        ):
            try:
                meta_gtq = Decimal(str(meta)) * Decimal("1000") * Decimal(
                    str(result.exchange_rate_used)
                )
            except Exception:
                meta_gtq = None

        row_decimals = display_decimals
        is_investment = target.une.code in INVESTMENT_UNE_CODES_ANUAL
        if is_investment:
            row_decimals = max(display_decimals, INGRESOS_INVESTMENT_MIN_DECIMALS)

        rows.append({
            "target": target,
            "result": result,
            "scorecard": scorecard,
            "meta": meta,
            "real": real,
            "diferencia": diferencia,
            "cumple": cumple,
            "metodo": metodo,
            "observacion": observacion,
            "observacion_base": display_base,
            "tc_label": tc_label,
            "source_gtq": source_gtq,
            "meta_gtq": meta_gtq,
            "is_insurance": target.une.code == "INSURANCE",
            "is_investment": is_investment,
            "display_decimals": row_decimals,
        })

    return metric, rows


def build_ingresos_markdown(rows, report_filter):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]
    periods = _build_period_range(start_year, start_month, month_count)
    end_year, end_month = periods[-1]

    lines = [
        "# PGC - Ingresos vs meta por UNE",
        "",
        f"Generado: {generated_at}",
        "",
        "## Filtros",
        f"- Desde: {start_year}-{start_month:02d}",
        f"- Hasta: {end_year}-{end_month:02d}",
        f"- Meses incluidos: {month_count}",
        "",
        "## Datos",
        "",
        "| UNE | Periodo | Meta USD | Ejec.USD | Dif. USD | Cumple | Método de cálculo | Observación |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    if not rows:
        lines.append("| Sin datos | - | - | - | - | - | - | - |")
    else:
        for row in rows:
            if row.get("is_separator"):
                continue

            target = row["target"]
            period = f"{target.year}-{target.month:02d}"
            meta = row["meta"]
            real = row["real"]
            diferencia = row["diferencia"]

            def _fmt(v):
                if v is None:
                    return "-"
                try:
                    return f"{Decimal(v):,.2f}"
                except Exception:
                    return str(v)

            lines.append(
                f"| {target.une.name_es if hasattr(target.une, 'name_es') else target.une.name_es} | "
                f"{period} | "
                f"{_fmt(meta)} | "
                f"{_fmt(real)} | "
                f"{_fmt(diferencia)} | "
                f"{'Sí' if row['cumple'] else 'No'} | "
                f"{row['metodo']} | "
                f"{row['observacion'] or '-'} |"
            )

    lines.extend([
        "",
        "## Nota",
        "Este reporte muestra la meta de ingresos, el valor ejecutado observado y el método usado para explicar el puntaje mensual.",
        "",
    ])
    return "\n".join(lines)


@login_required
def ingresos_report(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)
    report_settings = _get_ingresos_report_settings(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    metric, rows = _get_ingresos_rows(
        periods=periods, display_decimals=report_settings["decimals"]
    )
    rows = sort_ingresos_rows(rows, report_sort)

    annual_year = report_filter["start_year"]
    annual_tables = (
        _build_ingresos_annual_tables(
            annual_year, decimals=report_settings["decimals"]
        )
        if report_settings["view"] == INGRESOS_VIEW_ANUAL
        else []
    )

    context = {
        "rows": rows,
        "metric": metric,
        "report_filter": report_filter,
        "report_sort": report_sort,
        "report_settings": report_settings,
        "decimals": report_settings["decimals"],
        "available_periods": _get_available_periods(),
        "month_count_options": MONTH_COUNT_OPTIONS,
        "annual_year": annual_year,
        "annual_tables": annual_tables,
        "view_lista": INGRESOS_VIEW_LIST,
        "view_anual": INGRESOS_VIEW_ANUAL,
        "report_notes": ingresos_vs_meta_report_notes(),
    }

    return render(request, "pgc/ingresos.html", context)


@login_required
def ingresos_export_md(request):
    report_filter = _get_report_filter(request)
    report_sort = get_report_sort(request)

    periods = _build_period_range(
        report_filter["start_year"],
        report_filter["start_month"],
        report_filter["month_count"],
    )

    metric, rows = _get_ingresos_rows(periods=periods)
    rows = sort_ingresos_rows(rows, report_sort)

    content = build_ingresos_markdown(rows, report_filter)

    generated_suffix = datetime.now().strftime("%Y%m%d-%H%M")
    start_year = report_filter["start_year"]
    start_month = report_filter["start_month"]
    month_count = report_filter["month_count"]

    filename = (
        f"pgc-ingresos-vs-meta-"
        f"fy{start_year}-m{start_month:02d}-n{month_count}-"
        f"{generated_suffix}.md"
    )

    response = HttpResponse(
        smart_str(content),
        content_type="text/plain; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def user_can_view_une_summary(user, une):
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)  # related_name real
    if profile and profile.default_all_une_access:
        return True
    return user.une_permissions.filter(une=une, can_view_summary=True).exists()


def user_can_view_une_detail(user, une):
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    if profile and profile.default_all_une_access:
        # si decides que este flag también implica ver detalle
        return True
    return user.une_permissions.filter(une=une, can_view_detail=True).exists()


def user_can_view_detail(user, une):
    if user.is_superuser:
        return True

    profile = getattr(user, "profile", None)
    if profile and getattr(profile, "default_all_une_access", False):
        return True

    return UserUNEPermission.objects.filter(
        user=user,
        une=une,
        can_view_detail=True,
    ).exists()


@login_required
def clientes_nuevos_detail(request):

    une_id = request.GET.get("une_id") or request.GET.get("une")
    year_raw = request.GET.get("year")
    month_raw = request.GET.get("month")
    
    if not une_id or not year_raw or not month_raw:
        raise Http404("Faltan parámetros obligatorios: une_id, year, month.")
    
    try:
        # Tolerar "2,026" si alguna plantilla localizó el año con miles.
        une_id = int(str(une_id).replace(",", "").replace(" ", ""))
        year = int(str(year_raw).replace(",", "").replace(" ", ""))
        month = int(str(month_raw).replace(",", "").replace(" ", ""))
    except (TypeError, ValueError):
        raise Http404("Parámetros inválidos: une_id, year, month.")

    if month < 1 or month > 12:
        raise Http404("Mes inválido.")

    une = get_object_or_404(UNE, pk=une_id)

    if not user_can_view_detail(request.user, une):
        return HttpResponseForbidden("No tienes permiso para ver detalle de esta UNE.")

    rows_queryset = (
        NewClientImportRow.objects
        .select_related("header", "currency", "une")
        .filter(une=une)
        .filter(
            Q(header__year=year, header__month=month) |
            Q(year=year, month=month)
        )
        .order_by("client_name", "operation_code", "id")
    )

    detail_rows = []
    for row in rows_queryset:
        detail_rows.append({
            "id": row.id,
            "client_name": row.client_name or "",
            "nit": row.nit or "",
            "operation_code": row.operation_code or "",
            "currency_code": row.currency.code if row.currency else "",
            "amount": row.amount,
            "previous_contracts": row.previous_contracts,
            "counts_as_new": row.counts_as_new,
            "raw_une_value": row.raw_une_value or "",
            "observations": row.observations or "",
            "source_row_number": row.source_row_number,
            "header_year": getattr(row.header, "year", None),
            "header_month": getattr(row.header, "month", None),
            "row_year": getattr(row, "year", None),
            "row_month": getattr(row, "month", None),
        })

    fx_map = {
      (item.year, item.month): item.usd_to_gtq
      for item in MonthlyExchangeRate.objects.all()
    }

    investment_ingresos_total = Decimal("0")
    for row in rows_queryset:
        investment_ingresos_total += _convert_row_amount_to_usd(row, fx_map)
  
    context = {
        "une": une,
        "year": year,
        "month": month,
        "rows": detail_rows,
        "row_count": len(detail_rows),
        "investment_ingresos_total": investment_ingresos_total,
    }

    return render(request, "pgc/clientes_nuevos_detail.html", context)


@login_required
def venta_cruzada_detail(request):
    year = request.GET.get("year")
    month = request.GET.get("month")
    une = request.GET.get("une")

    rows = CrossSaleImportRow.objects.select_related(
        "une_origin",
        "une_destination",
        "currency",
    ).all()

    if year:
        rows = rows.filter(year=year)
    if month:
        rows = rows.filter(month=month)
    if une:
        rows = rows.filter(une_origin__code=une)

    rows = rows.order_by(
        "year",
        "month",
        "une_origin__sort_order",
        "une_destination__sort_order",
        "client_name",
        "operation_code",
    )

    available_years = (
        CrossSaleImportRow.objects.order_by("-year")
        .values_list("year", flat=True)
        .distinct()
    )
    unes = UNE.objects.order_by("sort_order")

    context = {
        "rows": rows,
        "available_years": available_years,
        "months": range(1, 13),
        "unes": unes,
        "selected_year": year or "",
        "selected_month": month or "",
        "selected_une": une or "",
    }
    return render(request, "pgc/venta_cruzada_detail.html", context)


