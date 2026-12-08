"""
Generación server-side de wcg-g1..g4.png (misma lógica que Exportación 4 charts).

Período YTD y tipografía: pgc.chart_ytd_periods + pgc.chart_export_spec.

Política de escritura (ver pgc.tv_chart_security):
- Solo cambian con Exportación 4 charts (tablero) o activar set archivado.
- Regeneración matplotlib (servidor) exige PGC_TV_CHARTS_UNLOCK_SECRET + token.
- Imports, recálculos y /tv/*.png NO regeneran ni sobrescriben.
"""

from __future__ import annotations

import hashlib
import io
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from django.db import transaction
from django.utils import timezone

from core.models import MetricDefinition, SystemSetting
from pgc.chart_export_spec import (
    COLOR_META,
    COLOR_REAL,
    COLOR_TEXT,
    EXPORT_SUBTITLE,
    EXPORT_VERSION,
    IMAGE_HEIGHT,
    IMAGE_WIDTH,
    Y_AXIS_DEFAULT,
    matplotlib_style,
    month_abbrev_es,
)
from pgc.chart_ytd_periods import (
    cap_periods_to_last_ingresos_data,
    resolve_ytd_ingresos_export_periods,
)
from pgc.models import MonthlyMetricResult, MonthlyTarget, PGCPlan
from pgc.tv_charts import write_live_bytes

logger = logging.getLogger(__name__)

PGC_TV_CHARTS_FINGERPRINT_KEY = "pgc.tv_charts.ingresos_fingerprint"
PGC_TV_CHARTS_GENERATED_AT_KEY = "pgc.tv_charts.generated_at"

TV_CHART_CONFIGS: tuple[dict, ...] = (
    {"slot": 1, "title": "FACTORING", "une_codes": ("FACTORING",)},
    {"slot": 2, "title": "LEASING", "une_codes": ("LEASING",)},
    {"slot": 3, "title": "INSURANCE", "une_codes": ("INSURANCE",)},
    {
        "slot": 4,
        "title": "GRUPO",
        "une_codes": ("FACTORING", "LEASING", "INSURANCE"),
    },
)

_refresh_lock = threading.Lock()
_refresh_scheduled = False


@dataclass(frozen=True)
class ExportPeriod:
    year: int
    month: int
    label: str
    by_une: dict[str, dict[str, float]]


def _active_plan() -> PGCPlan | None:
    plan = PGCPlan.objects.filter(is_active=True).order_by("-year").first()
    if plan:
        return plan
    return PGCPlan.objects.order_by("-year").first()


def get_tv_ytd_export_context(now: datetime | None = None) -> tuple[list[tuple[int, int]], str]:
    rng = resolve_ytd_ingresos_export_periods(now)
    return rng.periods, rng.range_label


def load_export_ingresos_periods(
    periods: Sequence[tuple[int, int]] | None = None,
) -> tuple[list[ExportPeriod], str]:
    from pgc.views import _build_dashboard_chart_payload

    if periods is None:
        periods, _ = get_tv_ytd_export_context()

    payload = _build_dashboard_chart_payload(periods=list(periods))
    block = (payload.get("metrics") or {}).get(MetricDefinition.CODE_INGRESOS) or {}
    raw_periods = block.get("periods") or []
    y_axis = block.get("y_axis") or Y_AXIS_DEFAULT

    out: list[ExportPeriod] = []
    for p in raw_periods:
        by_une = {}
        for code, item in (p.get("by_une") or {}).items():
            by_une[str(code)] = {
                "real": float(item.get("real") or 0),
                "target": float(item.get("target") or 0),
            }
        out.append(
            ExportPeriod(
                year=int(p["year"]),
                month=int(p["month"]),
                label=str(p.get("label") or f"{p['year']}-{p['month']:02d}"),
                by_une=by_une,
            )
        )
    return out, y_axis


def accumulate(values: Sequence[float]) -> list[float]:
    running = 0.0
    out: list[float] = []
    for v in values:
        running += float(v or 0)
        out.append(running)
    return out


def build_income_series(
    periods: Sequence[ExportPeriod],
    une_codes: Sequence[str],
) -> tuple[list[str], list[float], list[float]]:
    labels: list[str] = []
    reals: list[float] = []
    targets: list[float] = []
    for period in periods:
        labels.append(month_abbrev_es(period.month))
        real_sum = 0.0
        target_sum = 0.0
        for code in une_codes:
            item = period.by_une.get(code) or {}
            real_sum += float(item.get("real") or 0)
            target_sum += float(item.get("target") or 0)
        reals.append(real_sum)
        targets.append(target_sum)
    return labels, accumulate(reals), accumulate(targets)


def compute_ingresos_fingerprint(
    periods: Sequence[tuple[int, int]] | None = None,
) -> str:
    if periods is None:
        periods, _ = get_tv_ytd_export_context()
    if not periods:
        return "empty"

    plan = _active_plan()
    metric = MetricDefinition.objects.filter(
        code=MetricDefinition.CODE_INGRESOS
    ).first()
    if not plan or not metric:
        return "no-plan"

    h = hashlib.sha256()
    from pgc.views import _build_period_q

    period_q = _build_period_q(list(periods))
    une_codes = ("FACTORING", "LEASING", "INSURANCE")

    for row in (
        MonthlyMetricResult.objects.filter(
            plan=plan,
            metric=metric,
        )
        .filter(period_q)
        .filter(une__code__in=une_codes)
        .select_related("une")
        .order_by("year", "month", "une__code")
        .values_list(
            "year",
            "month",
            "une__code",
            "measured_value",
            "target_value",
            "updated_at",
        )
    ):
        h.update(repr(row).encode("utf-8"))

    for row in (
        MonthlyTarget.objects.filter(plan=plan, metric=metric)
        .filter(period_q)
        .filter(une__code__in=une_codes)
        .select_related("une")
        .order_by("year", "month", "une__code")
        .values_list(
            "year", "month", "une__code", "target_value", "updated_at"
        )
    ):
        h.update(repr(row).encode("utf-8"))

    h.update(repr(list(periods)).encode("utf-8"))
    h.update(EXPORT_VERSION.encode("utf-8"))
    return h.hexdigest()


def _stored_fingerprint() -> str:
    row = SystemSetting.objects.filter(key=PGC_TV_CHARTS_FINGERPRINT_KEY).first()
    return (row.value_text or "").strip() if row else ""


def _persist_generation_meta(fingerprint: str) -> None:
    now = timezone.now()
    SystemSetting.objects.update_or_create(
        key=PGC_TV_CHARTS_FINGERPRINT_KEY,
        defaults={
            "value_text": fingerprint,
            "description": "Huella YTD ingresos usada en charts TV vivos",
        },
    )
    SystemSetting.objects.update_or_create(
        key=PGC_TV_CHARTS_GENERATED_AT_KEY,
        defaults={
            "value_text": now.isoformat(),
            "description": "Última generación server-side wcg-g1..g4",
        },
    )


def render_chart_png(
    title: str,
    labels: Sequence[str],
    real_y: Sequence[float],
    target_y: Sequence[float],
    *,
    y_axis: str = Y_AXIS_DEFAULT,
) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    style = matplotlib_style()
    dpi = 100
    fig_w = IMAGE_WIDTH / dpi
    fig_h = IMAGE_HEIGHT / dpi
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)

    x = list(range(len(labels)))
    width = 0.55
    ax.bar(
        x,
        list(real_y),
        width=width,
        color=COLOR_REAL,
        label="Real",
        zorder=2,
    )
    ax.plot(
        x,
        list(target_y),
        color=COLOR_META,
        linewidth=style.meta_line_width,
        linestyle=(0, (8, 6)),
        label="Meta",
        zorder=3,
    )

    ax.set_xticks(x)
    ax.set_xticklabels(list(labels), fontsize=style.tick_font, color=COLOR_TEXT)
    ax.set_ylabel(y_axis, fontsize=style.axis_title_font, color=COLOR_TEXT)
    ax.set_xlabel("")
    ax.tick_params(axis="y", labelsize=style.tick_font, colors=COLOR_TEXT)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{v:,.0f}"))
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color="#e2e8f0", linewidth=1, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.suptitle(
        title,
        fontsize=style.title_font,
        fontweight="bold",
        color=COLOR_TEXT,
        y=0.94,
    )
    fig.text(
        0.5,
        0.885,
        EXPORT_SUBTITLE,
        ha="center",
        fontsize=style.subtitle_font,
        color=COLOR_TEXT,
    )
    leg_handles, leg_labels = ax.get_legend_handles_labels()
    fig.legend(
        leg_handles,
        leg_labels,
        loc="lower center",
        bbox_to_anchor=(0.5, style.legend_paper_y),
        ncol=2,
        frameon=False,
        fontsize=style.legend_font,
    )
    fig.subplots_adjust(
        left=0.08,
        right=0.98,
        top=style.subplot_top,
        bottom=style.subplot_bottom,
    )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor="white", edgecolor="none")
    plt.close(fig)
    return buf.getvalue()


def regenerate_tv_live_charts(
    *,
    force: bool = False,
    unlock_token: str | None = None,
) -> dict:
    from pgc.tv_chart_security import tv_server_regeneration_permitted

    permitted, deny_reason = tv_server_regeneration_permitted(unlock_token)
    if not permitted:
        return {
            "ran": False,
            "reason": deny_reason,
            "fingerprint": compute_ingresos_fingerprint(),
        }

    ytd = resolve_ytd_ingresos_export_periods()
    periods = ytd.periods
    fingerprint = compute_ingresos_fingerprint(periods)
    if not force and fingerprint == _stored_fingerprint():
        return {"ran": False, "reason": "up_to_date", "fingerprint": fingerprint}

    export_periods, y_axis = load_export_ingresos_periods(periods)
    if not export_periods:
        return {"ran": False, "reason": "no_data", "fingerprint": fingerprint}

    stamp = datetime.now().strftime("%y-%m-%d %H-%M")
    written: list[str] = []
    with _refresh_lock:
        for cfg in TV_CHART_CONFIGS:
            labels, real_y, target_y = build_income_series(
                export_periods, cfg["une_codes"]
            )
            png = render_chart_png(
                cfg["title"],
                labels,
                real_y,
                target_y,
                y_axis=y_axis,
            )
            name = write_live_bytes(cfg["slot"], "png", png, stamp=stamp)
            written.append(name)

        _persist_generation_meta(fingerprint)

    logger.info(
        "TV charts regenerated (%s, range=%s, months=%s, files=%s)",
        fingerprint[:12],
        ytd.range_label,
        ytd.month_count,
        written,
    )
    return {
        "ran": True,
        "fingerprint": fingerprint,
        "files": written,
        "range": ytd.range_label,
        "month_count": ytd.month_count,
        "range_note": ytd.description_es,
    }


def ensure_tv_live_charts_current(*, force: bool = False) -> None:
    """Rehidrata disco desde Postgres si hace falta. Nunca regenera matplotlib."""
    from pgc.tv_charts import bootstrap_tv_persistence

    try:
        bootstrap_tv_persistence()
    except Exception:
        logger.exception("ensure_tv_live_charts_current rehydrate failed")


def schedule_tv_charts_refresh(*, reason: str = "") -> None:
    """Obsoleto a propósito: imports/recalc no deben tocar TV (política manual)."""
    if reason:
        logger.debug("TV charts auto-refresh disabled (policy): %s", reason)