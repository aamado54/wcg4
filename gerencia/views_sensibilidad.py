"""Mini-app sensibilidad / proyección 2027 (wc-calculos)."""

from __future__ import annotations

import re

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from core.access import risk_gerencia_required

from . import calc as engine
from .calc.sensibilidad2027 import (
    DEFAULT_DRIVERS,
    build_board,
    build_scenario_comparison,
    parse_drivers,
)
from .proyeccion2027_store import (
    MAX_SAVED,
    add_for_user,
    delete_for_user,
    codes_for_user,
    get_for_user,
    import_session_scenarios,
    list_for_user,
)
from .views import _bu, _ccy, _fx, _page


SESSION_DRIVERS = "gerencia_sens2027_drivers"
SESSION_COMPARE_LEGACY = "gerencia_sens2027_compare"
SESSION_TITLE = "gerencia_sens_live_title"
SESSION_DESC = "gerencia_sens_live_desc"
SESSION_CODE = "gerencia_sens_live_code"
SESSION_COMPARE_SEL = "gerencia_sens2027_compare_sel"

BASE_SCENARIO_TITLE = "Escenario base"
BASE_SCENARIO_CODE = "BASE"

SENS_TABS = (
    ("parametros", "Parámetros", "gerencia:sensibilidad_parametros"),
    ("resultados", "Resultados", "gerencia:sensibilidad_resultados"),
    ("compara", "Compara escenarios", "gerencia:sensibilidad_compara"),
)


def _normalize_code(raw: str, title: str, *, used: set[str]) -> str:
    code = (raw or "").strip().upper()[:7]
    code = re.sub(r"[^A-Z0-9._-]", "", code)
    if not code:
        base = re.sub(r"[^A-Za-z0-9]", "", (title or "ESC")[:7]).upper() or "ESC"
        code = base[:7]
    n = 2
    original = code
    while code in used:
        suffix = str(n)
        code = (original[: max(1, 7 - len(suffix))] + suffix)[:7]
        n += 1
    used.add(code)
    return code


def _sync_scenarios_from_session(request) -> None:
    legacy = request.session.pop(SESSION_COMPARE_LEGACY, None)
    if legacy:
        import_session_scenarios(request.user, legacy)


def _saved_scenarios(request) -> list[dict]:
    _sync_scenarios_from_session(request)
    return list_for_user(request.user)


def _load_drivers(request) -> dict:
    drivers = dict(DEFAULT_DRIVERS)
    saved = request.session.get(SESSION_DRIVERS)
    if isinstance(saved, dict):
        drivers.update(saved)
    return drivers


def _live_meta(request) -> tuple[str, str, str]:
    title = (request.session.get(SESSION_TITLE) or "").strip() or BASE_SCENARIO_TITLE
    description = request.session.get(SESSION_DESC) or ""
    code = (request.session.get(SESSION_CODE) or "").strip().upper()[:7] or BASE_SCENARIO_CODE
    return title, description, code


def _drivers_match_base(drivers: dict) -> bool:
    d = drivers or {}
    return all(d.get(k) == DEFAULT_DRIVERS.get(k) for k in DEFAULT_DRIVERS)


def _base_compare_column() -> dict:
    return {
        "id": "base",
        "code": BASE_SCENARIO_CODE,
        "title": BASE_SCENARIO_TITLE,
        "description": "",
        "drivers": dict(DEFAULT_DRIVERS),
        "info": BASE_SCENARIO_TITLE,
    }


def _legacy_cierre_board(request) -> dict:
    return engine.board_proyeccion2027(
        drivers=dict(engine.DEFAULT_DRIVERS_2027),
        bu=_bu(request),
        ccy=_ccy(request),
        fx=_fx(),
        preset="base_excel",
    )


def _sens_page(request, tab: str, **extra):
    drivers = extra.pop("drivers", _load_drivers(request))
    compare = _saved_scenarios(request)
    live_title, live_description, live_code = _live_meta(request)
    board = build_board(
        drivers,
        live_title=live_title,
        live_description=live_description,
        scenarios=compare,
        fx_usd_gtq=_fx(),
    )
    tabs = [
        {"key": k, "label": lab, "active": k == tab, "url_name": url}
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
        live_code=live_code,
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
    compare = _saved_scenarios(request)
    if action == "use_base":
        request.session[SESSION_DRIVERS] = dict(DEFAULT_DRIVERS)
        request.session[SESSION_TITLE] = BASE_SCENARIO_TITLE
        request.session[SESSION_DESC] = ""
        request.session[SESSION_CODE] = BASE_SCENARIO_CODE
        messages.info(request, "Parámetros del escenario base.")
        return
    if action == "use_scenario":
        raw = request.POST.get("scenario_id") or request.POST.get("load_scenario", "")
        if str(raw).isdigit():
            sc = get_for_user(request.user, int(raw))
            if sc:
                request.session[SESSION_DRIVERS] = dict(sc.get("drivers") or DEFAULT_DRIVERS)
                request.session[SESSION_TITLE] = sc.get("title") or "Escenario"
                request.session[SESSION_DESC] = sc.get("description") or ""
                request.session[SESSION_CODE] = (sc.get("code") or "ESC")[:7].upper()
                messages.success(request, f"Activo: «{sc.get('title')}».")
        return
    if action == "save_compare_selection":
        picked = []
        if request.POST.get("compare_base") == "on":
            picked.append("base")
        if request.POST.get("compare_live") == "on":
            picked.append("live")
        for sc in compare:
            if request.POST.get(f"compare_pick_{sc['id']}") == "on":
                picked.append(str(sc["id"]))
        request.session[SESSION_COMPARE_SEL] = picked
        messages.info(request, "Selección de comparación actualizada.")
        return
    if action == "delete_scenarios":
        delete_ids = [int(x) for x in request.POST.getlist("delete_pick") if str(x).isdigit()]
        removed = delete_for_user(request.user, delete_ids)
        if removed:
            dead = {str(i) for i in delete_ids}
            sel = request.session.get(SESSION_COMPARE_SEL)
            if isinstance(sel, list):
                request.session[SESSION_COMPARE_SEL] = [
                    x for x in sel if x == "live" or x not in dead
                ]
            messages.success(
                request,
                f"Eliminado{'s' if removed != 1 else ''} {removed} escenario{'s' if removed != 1 else ''}.",
            )
        else:
            messages.warning(request, "Marca al menos un escenario para eliminar.")
        return
    load_id = request.POST.get("load_scenario", "")
    if load_id and str(load_id).isdigit():
        sc = get_for_user(request.user, int(load_id))
        if sc:
            request.session[SESSION_DRIVERS] = dict(sc.get("drivers") or DEFAULT_DRIVERS)
            request.session[SESSION_TITLE] = sc.get("title") or "Escenario"
            request.session[SESSION_DESC] = sc.get("description") or ""
            request.session[SESSION_CODE] = (sc.get("code") or "ESC")[:7].upper()
            messages.success(request, f"Activo: «{sc.get('title')}».")
        return
    drivers = parse_drivers(request.POST)
    request.session[SESSION_DRIVERS] = drivers
    live_title = (request.POST.get("live_title") or "").strip()
    live_description = (request.POST.get("live_description") or "").strip()
    live_code_raw = (request.POST.get("live_code") or "").strip()
    if live_code_raw:
        request.session[SESSION_CODE] = live_code_raw.upper()[:7]
    elif action in ("run", "add_scenario") and not request.session.get(SESSION_CODE):
        request.session[SESSION_CODE] = "BASE"
    if live_title:
        request.session[SESSION_TITLE] = live_title
    if live_description or action in ("run", "add_scenario"):
        request.session[SESSION_DESC] = live_description
    if action == "add_scenario":
        title = live_title or f"Escenario {len(compare) + 1}"
        used = codes_for_user(request.user)
        code = _normalize_code(
            live_code_raw or request.session.get(SESSION_CODE, ""),
            title,
            used=used,
        )
        add_for_user(
            request.user,
            code=code,
            title=title,
            description=live_description,
            drivers=drivers,
        )
        messages.success(request, f"«{title}» ({code}) guardado (máx. {MAX_SAVED}).")


def _columns_for_comparison(request, compare: list[dict]) -> list[dict]:
    sel = request.session.get(SESSION_COMPARE_SEL)
    if not isinstance(sel, list):
        sel = ["base", "live"] + [str(sc["id"]) for sc in compare]
    cols = []
    title, description, code = _live_meta(request)
    drivers = _load_drivers(request)
    if "base" in sel:
        cols.append(_base_compare_column())
    if "live" in sel:
        if "base" in sel and _drivers_match_base(drivers):
            pass
        else:
            cols.append(
                {
                    "id": "live",
                    "code": (code or BASE_SCENARIO_CODE)[:7],
                    "title": title,
                    "description": description,
                    "drivers": drivers,
                    "info": f"{title}\n\n{description}".strip(),
                }
            )
    for sc in compare:
        if str(sc["id"]) not in sel:
            continue
        info = sc.get("title") or ""
        if sc.get("description"):
            info = f"{info}\n\n{sc['description']}" if info else sc["description"]
        cols.append(
            {
                "id": sc["id"],
                "code": (sc.get("code") or "?")[:7],
                "title": sc.get("title") or "",
                "description": sc.get("description") or "",
                "drivers": sc.get("drivers") or DEFAULT_DRIVERS,
                "info": info,
            }
        )
    return cols


@risk_gerencia_required
def sensibilidad_home(request):
    return redirect("gerencia:sensibilidad_parametros")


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
@require_http_methods(["GET", "POST"])
def sensibilidad_compara(request):
    if request.method == "POST":
        _handle_post(request)
    compare = _saved_scenarios(request)
    if request.session.get(SESSION_COMPARE_SEL) is None:
        request.session[SESSION_COMPARE_SEL] = ["base", "live"] + [
            str(sc["id"]) for sc in compare
        ]
    picked = request.session.get(SESSION_COMPARE_SEL) or []
    cols = _columns_for_comparison(request, compare)
    matrix = build_scenario_comparison(cols, fx_usd_gtq=_fx()) if cols else None
    pick_ids = {int(x) for x in picked if str(x).isdigit()}
    ctx = _sens_page(
        request,
        "compara",
        compare_matrix=matrix,
        compare_pick_base="base" in picked,
        compare_pick_live="live" in picked,
        compare_pick_ids=pick_ids,
    )
    return render(request, "gerencia/sensibilidad/compara.html", ctx)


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
    return redirect("gerencia:sensibilidad_compara")


@risk_gerencia_required
def sensibilidad_referencia(request):
    return redirect("gerencia:sensibilidad_parametros")