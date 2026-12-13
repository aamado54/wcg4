"""Mini-app sensibilidad / proyección 2027 (wc-calculos)."""

from __future__ import annotations

from django.contrib import messages
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from core.access import risk_gerencia_required

from . import calc as engine
from .calc.sensibilidad2027 import DEFAULT_DRIVERS, build_board, parse_drivers
from .views import _bu, _ccy, _fx, _page


SESSION_DRIVERS = "gerencia_sens2027_drivers"
SESSION_COMPARE = "gerencia_sens2027_compare"
SESSION_TITLE = "gerencia_sens_live_title"
SESSION_DESC = "gerencia_sens_live_desc"

SENS_TABS = (
    ("home", "Inicio", "gerencia:sensibilidad"),
    ("parametros", "Parámetros", "gerencia:sensibilidad_parametros"),
    ("resultados", "Resultados", "gerencia:sensibilidad_resultados"),
)


def _load_drivers(request) -> dict:
    drivers = dict(DEFAULT_DRIVERS)
    saved = request.session.get(SESSION_DRIVERS)
    if isinstance(saved, dict):
        drivers.update(saved)
    return drivers


def _legacy_cierre_board(request) -> dict:
    """Bloque cierre 2026 idéntico al de proyección legacy (sin recalcular narrativa)."""
    return engine.board_proyeccion2027(
        drivers=dict(engine.DEFAULT_DRIVERS_2027),
        bu=_bu(request),
        ccy=_ccy(request),
        fx=_fx(),
        preset="base_excel",
    )


def _sens_page(request, tab: str, **extra):
    drivers = extra.pop("drivers", _load_drivers(request))
    compare = list(request.session.get(SESSION_COMPARE) or [])
    live_title = (request.session.get(SESSION_TITLE) or "").strip() or "Escenario base"
    live_description = request.session.get(SESSION_DESC) or ""
    board = build_board(
        drivers,
        live_title=live_title,
        live_description=live_description,
        scenarios=compare,
        fx_usd_gtq=_fx(),
    )
    tabs = [
        {
            "key": k,
            "label": lab,
            "active": k == tab,
            "url_name": url,
        }
        for k, lab, url in SENS_TABS
    ]
    ctx = _page(
        request,
        "whatif",
        board=board,
        drivers=drivers,
        drivers_pct={k: engine.format_pct(v) for k, v in drivers.items()},
        sens_tab=tab,
        sens_tabs=tabs,
        compare_scenarios=compare,
        live_title=live_title,
        live_description=live_description,
        whatif_section="sens2027",
        bu=_bu(request),
        breadcrumbs=[],
        nav_hide=("escenarios", "comando"),
        nav_whatif_switch=True,
        **extra,
    )
    return ctx


def _handle_post(request):
    action = request.POST.get("action") or "run"
    compare = list(request.session.get(SESSION_COMPARE) or [])
    if action == "use_base":
        request.session[SESSION_DRIVERS] = dict(DEFAULT_DRIVERS)
        request.session[SESSION_TITLE] = "Escenario base"
        request.session[SESSION_DESC] = ""
        messages.info(request, "Parámetros del escenario base.")
        return
    if action == "use_scenario":
        raw = request.POST.get("scenario_index", "")
        if str(raw).isdigit():
            idx = int(raw)
            if 0 <= idx < len(compare):
                sc = compare[idx]
                request.session[SESSION_DRIVERS] = dict(sc.get("drivers") or DEFAULT_DRIVERS)
                request.session[SESSION_TITLE] = sc.get("title") or "Escenario"
                request.session[SESSION_DESC] = sc.get("description") or ""
                messages.success(request, f"Activo: «{sc.get('title')}».")
        return
    drivers = parse_drivers(request.POST)
    request.session[SESSION_DRIVERS] = drivers
    live_title = (request.POST.get("live_title") or "").strip()
    live_description = (request.POST.get("live_description") or "").strip()
    if live_title:
        request.session[SESSION_TITLE] = live_title
    if live_description or action in ("run", "add_scenario"):
        request.session[SESSION_DESC] = live_description
    if action == "add_scenario":
        title = live_title or f"Escenario {len(compare) + 1}"
        compare = [
            {
                "title": title,
                "description": live_description,
                "drivers": {k: drivers[k] for k in DEFAULT_DRIVERS},
            }
        ] + compare
        compare = compare[:4]
        request.session[SESSION_COMPARE] = compare
        messages.success(request, f"«{title}» guardado (máx. 4).")
    elif action == "clear_scenarios":
        request.session[SESSION_COMPARE] = []
        messages.info(request, "Escenarios vacíos.")


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def sensibilidad_home(request):
    if request.method == "POST":
        _handle_post(request)
    return render(request, "gerencia/sensibilidad/home.html", _sens_page(request, "home"))


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def sensibilidad_parametros(request):
    if request.method == "POST":
        _handle_post(request)
    return render(request, "gerencia/sensibilidad/parametros.html", _sens_page(request, "parametros"))


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def sensibilidad_resultados(request):
    if request.method == "POST":
        _handle_post(request)
    return render(request, "gerencia/sensibilidad/resultados.html", _sens_page(request, "resultados"))


@risk_gerencia_required
def sensibilidad_grafico(request):
    legacy = _legacy_cierre_board(request)
    ctx = _sens_page(
        request,
        "grafico",
        cierre_board=legacy if legacy.get("status") == "ok" else None,
    )
    return render(request, "gerencia/sensibilidad/grafico.html", ctx)


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def sensibilidad_escenarios(request):
    if request.method == "POST":
        _handle_post(request)
    return render(request, "gerencia/sensibilidad/escenarios.html", _sens_page(request, "escenarios"))


@risk_gerencia_required
def sensibilidad_referencia(request):
    from .calc.sensibilidad2027.baseline import load_baseline

    base = load_baseline()
    return render(
        request,
        "gerencia/sensibilidad/referencia.html",
        _sens_page(request, "referencia", reference=base),
    )