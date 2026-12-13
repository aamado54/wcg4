import json

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from core.access import risk_gerencia_required

from . import calc as engine
from .calc.money import fmt_money, latest_usd_gtq, unit_label
from .models import GerenciaScenario, GerenciaSettings, GerenciaStressReport
from .report_notes import gerencia_config_report_notes, gerencia_page_report_notes


def _bu(request) -> str:
    bu = (request.GET.get("bu") or request.POST.get("bu") or "T").upper()
    return bu if bu in ("T", "F", "L") else "T"


def _vista(request) -> str:
    v = (request.GET.get("vista") or "contable").lower()
    return "gerencial" if v == "gerencial" else "contable"


def _ccy(request) -> str:
    c = (request.session.get("gerencia_ccy") or "GTQ").upper()
    return "USD" if c == "USD" else "GTQ"


def _fx(period: str | None = None) -> float | None:
    return latest_usd_gtq(period)


def _strict() -> bool:
    try:
        return bool(GerenciaSettings.get().strict_gerencial)
    except Exception:
        return False


def _nav(active: str) -> list[dict]:
    items = [
        ("intermediacion", "Intermediación", "gerencia:intermediacion", None),
        ("liquidez", "Liquidez", "gerencia:liquidez", None),
        ("estructura", "Estructura", "gerencia:estructura", None),
        ("indices", "Índices", "gerencia:indices", None),
        ("whatif", "What-if", "gerencia:whatif", None),
        ("detalle", "Detalle", "gerencia:detalle", None),
        ("escenarios", "Escenarios", "gerencia:escenarios", "secondary"),
        ("comando", "✦ Comando", "gerencia:comando", "primary"),
    ]
    return [
        {"key": k, "label": lab, "url_name": u, "active": k == active, "launch": launch}
        for k, lab, u, launch in items
    ]


def _crumbs(*labels):
    crumbs = [
        {"label": "Panel principal", "url": "/panel/"},
        {"label": "Centro Gerencial", "url": "/gerencia/"},
    ]
    for lab in labels:
        crumbs.append({"label": lab})
    return crumbs


def _page(request, active: str, **extra):
    ccy = _ccy(request)
    fx = _fx()
    strict = _strict()
    nav_hide = extra.pop("nav_hide", None)
    nav_whatif_switch = extra.pop("nav_whatif_switch", False)
    board = extra.get("board")
    vista = extra.get("vista")
    if active == "config":
        report_notes = gerencia_config_report_notes()
    else:
        report_notes = gerencia_page_report_notes(
            active,
            strict=strict,
            board=board if isinstance(board, dict) else None,
            vista=vista,
        )
    nav = _nav(active)
    if nav_hide:
        hide = set(nav_hide)
        nav = [i for i in nav if i["key"] not in hide]
    ctx = {
        "nav": nav,
        "nav_whatif_switch": nav_whatif_switch,
        "ccy": ccy,
        "fx": fx,
        "unit_label": unit_label(ccy),
        "strict_gerencial": strict,
        "report_notes": report_notes,
        **extra,
    }
    return ctx


@risk_gerencia_required
def home(request):
    return redirect("gerencia:intermediacion")


@risk_gerencia_required
def set_ccy(request):
    ccy = (request.GET.get("ccy") or "GTQ").upper()
    request.session["gerencia_ccy"] = "USD" if ccy == "USD" else "GTQ"
    nxt = request.META.get("HTTP_REFERER") or reverse("gerencia:intermediacion")
    return redirect(nxt)


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def config(request):
    settings_obj = GerenciaSettings.get()
    if request.method == "POST":
        settings_obj.strict_gerencial = request.POST.get("strict_gerencial") == "on"
        settings_obj.updated_by = request.user
        settings_obj.save()
        messages.success(
            request,
            "Vista gerencial estricta "
            + ("activada." if settings_obj.strict_gerencial else "desactivada."),
        )
        return redirect("gerencia:config")
    return render(
        request,
        "gerencia/config.html",
        _page(
            request,
            "config",
            settings_obj=settings_obj,
            breadcrumbs=_crumbs("Ajustes"),
        ),
    )


@risk_gerencia_required
def intermediacion(request):
    bu = _bu(request)
    months = int(request.GET.get("months") or 12)
    months = max(1, min(36, months))
    mode = request.GET.get("mode") or "gerencial"
    end = request.GET.get("end") or None
    ccy = _ccy(request)
    board = engine.board_intermediacion(
        bu=bu, months=months, end_period=end, mode=mode, ccy=ccy, fx=_fx(end)
    )
    pasivas = engine.board_pasivas_growth(end_period=end or board.get("end_period"), months=months)
    return render(
        request,
        "gerencia/intermediacion.html",
        _page(
            request,
            "intermediacion",
            board=board,
            pasivas_board=pasivas,
            bu=bu,
            months=months,
            mode=mode,
            end=end or (board.get("end_period") if board else None),
            chart_json=json.dumps(board.get("chart") or {}),
            chart_q_json=json.dumps(board.get("chart_quarterly") or {}),
            chart_a_json=json.dumps(board.get("chart_annual") or {}),
            breadcrumbs=_crumbs("Intermediación"),
        ),
    )


@risk_gerencia_required
def liquidez(request):
    bu = _bu(request)
    vista = _vista(request)
    ccy = _ccy(request)
    board = engine.board_liquidez(
        bu=bu, vista=vista, strict=_strict(), ccy=ccy, fx=_fx()
    )
    return render(
        request,
        "gerencia/liquidez.html",
        _page(
            request,
            "liquidez",
            board=board,
            bu=bu,
            vista=vista,
            chart_json=json.dumps(board.get("chart") or {}),
            z_json=json.dumps(board.get("z_series") or {}),
            breadcrumbs=_crumbs("Liquidez"),
        ),
    )


@risk_gerencia_required
def estructura(request):
    bu = _bu(request)
    vista = _vista(request)
    ccy = _ccy(request)
    board = engine.board_estructura(
        bu=bu, vista=vista, strict=_strict(), ccy=ccy, fx=_fx()
    )
    return render(
        request,
        "gerencia/estructura.html",
        _page(
            request,
            "estructura",
            board=board,
            bu=bu,
            vista=vista,
            chart_fondeo_json=json.dumps(board.get("chart_fondeo") or {}),
            chart_activos_json=json.dumps(board.get("chart_activos") or {}),
            chart_deuda_json=json.dumps(board.get("chart_deuda") or {}),
            breadcrumbs=_crumbs("Estructura"),
        ),
    )


@risk_gerencia_required
def escenarios(request):
    reportes = GerenciaStressReport.objects.all()
    return render(
        request,
        "gerencia/escenarios.html",
        _page(
            request,
            "escenarios",
            breadcrumbs=_crumbs("Escenarios"),
            reportes=reportes,
        ),
    )


@risk_gerencia_required
def escenario_reporte_pdf(request, slug: str):
    rep = get_object_or_404(GerenciaStressReport, slug=slug)
    if not rep.pdf_available():
        raise Http404("PDF no disponible")
    path = rep.pdf_path()
    return FileResponse(
        path.open("rb"),
        as_attachment=False,
        filename=path.name,
        content_type="application/pdf",
    )


def _parse_shock_set(request, prefix: str) -> dict[str, float]:
    from .calc.escenarios import default_shocks, parse_shock

    base = default_shocks()
    g = request.GET
    keys = default_shocks().keys()
    return {k: parse_shock(g.get(f"{prefix}_{k}"), base[k]) for k in keys}


@risk_gerencia_required
def escenario_nov2026(request):
    preset_base = (request.GET.get("preset_base") or "").strip().lower()
    preset_vivo = (request.GET.get("preset_vivo") or "").strip().lower()
    shocks_base = _parse_shock_set(request, "base")
    shocks_vivo = _parse_shock_set(request, "vivo")
    if preset_base in engine.ESCENARIO_BASE_PRESETS:
        preset = engine.ESCENARIO_BASE_PRESETS[preset_base]
        for k in shocks_base:
            if k in preset:
                shocks_base[k] = float(preset[k])
    if preset_vivo in engine.ESCENARIO_VIVO_PRESETS:
        preset = engine.ESCENARIO_VIVO_PRESETS[preset_vivo]
        for k in shocks_vivo:
            if k in preset:
                shocks_vivo[k] = float(preset[k])
    ccy = _ccy(request)
    fx = _fx("2026-08")
    board = engine.board_escenario_nov2026(
        shocks_base=shocks_base,
        shocks_vivo=shocks_vivo,
        bu="T",
        ccy=ccy,
        fx=fx,
    )
    return render(
        request,
        "gerencia/escenario_nov2026.html",
        _page(
            request,
            "escenarios",
            board=board,
            shocks_base=shocks_base,
            shocks_vivo=shocks_vivo,
            preset_base=preset_base,
            preset_vivo=preset_vivo,
            driver_fields=board.get("driver_fields") or engine.ESCENARIO_DRIVER_FIELDS,
            driver_rows=[
                {
                    **f,
                    "base_val": shocks_base.get(f["key"], 0),
                    "vivo_val": shocks_vivo.get(f["key"], 0),
                }
                for f in (board.get("driver_fields") or engine.ESCENARIO_DRIVER_FIELDS)
            ],
            chart_json=json.dumps(board.get("chart_timeline") or {}),
            breadcrumbs=_crumbs("Escenarios", "Noviembre 2026"),
        ),
    )


@risk_gerencia_required
def escenario_nov2026_precaucion(request, slug: str):
    article = engine.get_precaution_article(slug)
    if not article:
        raise Http404
    return render(
        request,
        "gerencia/escenario_precaucion.html",
        _page(
            request,
            "escenarios",
            article=article,
            slug=slug,
            breadcrumbs=_crumbs("Escenarios", "Noviembre 2026", article["title"]),
        ),
    )


@risk_gerencia_required
def comando(request):
    board = engine.board_comando()
    return render(
        request,
        "gerencia/comando.html",
        _page(
            request,
            "comando",
            board=board,
            breadcrumbs=_crumbs("Comando"),
        ),
    )


@risk_gerencia_required
def indices(request):
    bu = _bu(request)
    vista = _vista(request)
    board = engine.board_indices(bu=bu, vista=vista, strict=_strict())
    return render(
        request,
        "gerencia/indices.html",
        _page(
            request,
            "indices",
            board=board,
            bu=bu,
            vista=vista,
            series_json=json.dumps(board.get("series") or {}),
            breadcrumbs=_crumbs("Índices"),
        ),
    )


def _whatif_numeric(board: dict) -> list[dict]:
    return list(board.get("raw_rows") or [])


def _compare_rows(prev: dict | None, cur: dict, ccy: str, fx: float | None) -> list[dict]:
    if not prev:
        return []
    prev_map = {r["key"]: r for r in prev.get("raw_rows") or []}
    out = []
    for row in cur.get("raw_rows") or []:
        old = prev_map.get(row["key"]) or {}
        b0, b1 = old.get("base"), row.get("base")
        p0, p1 = old.get("proj"), row.get("proj")
        money = row.get("money")
        if money:
            d_proj = (p1 - p0) if p0 is not None and p1 is not None else None
            out.append(
                {
                    "label": row["label"],
                    "prev_base": fmt_money(b0, ccy, fx),
                    "prev_proj": fmt_money(p0, ccy, fx),
                    "cur_base": fmt_money(b1, ccy, fx),
                    "cur_proj": fmt_money(p1, ccy, fx),
                    "delta_proj": fmt_money(d_proj, ccy, fx) if d_proj is not None else "—",
                }
            )
        else:
            def rx(v):
                return f"{v:.2f}×" if v is not None else "—"

            d_proj = (p1 - p0) if p0 is not None and p1 is not None else None
            out.append(
                {
                    "label": row["label"],
                    "prev_base": rx(b0),
                    "prev_proj": rx(p0),
                    "cur_base": rx(b1),
                    "cur_proj": rx(p1),
                    "delta_proj": f"{d_proj:+.2f}×" if d_proj is not None else "—",
                }
            )
    return out


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def whatif(request):
    bu = _bu(request)
    ccy = _ccy(request)
    fx = _fx()
    drivers = dict(engine.DEFAULT_DRIVERS)
    saved = request.session.pop("gerencia_whatif", None)
    if isinstance(saved, dict):
        drivers.update({k: float(v) for k, v in saved.items() if k in drivers})
    show_compare = False
    if request.method == "POST":
        for k in drivers:
            if k in request.POST:
                drivers[k] = engine.parse_pct(request.POST.get(k), drivers[k])
        if request.POST.get("action") == "save":
            name = (request.POST.get("scenario_name") or "").strip() or "Escenario"
            sc = GerenciaScenario(
                name=name,
                notes=request.POST.get("notes") or "",
                growth_cartera_f=drivers["growth_cartera_f"],
                growth_cartera_l=drivers["growth_cartera_l"],
                rate_activa_f=drivers["rate_activa_f"],
                rate_activa_l=drivers["rate_activa_l"],
                rate_pasiva_inv=drivers["rate_pasiva_inv"],
                rate_pasiva_bancos=drivers["rate_pasiva_bancos"],
                growth_overhead=drivers["growth_overhead"],
                created_by=request.user,
            )
            result = engine.board_whatif(drivers=drivers, bu=bu, ccy=ccy, fx=fx)
            sc.result_snapshot = {
                "projected": result.get("projected"),
                "deltas": result.get("deltas"),
                "bu": bu,
            }
            sc.save()
            messages.success(request, f"Escenario «{sc.name}» guardado.")
            return redirect("gerencia:whatif")
        if request.POST.get("action") == "run":
            last = request.session.get("gerencia_whatif_last")
            if isinstance(last, dict) and last.get("raw_rows"):
                request.session["gerencia_whatif_prev"] = last
        if request.POST.get("action") == "compare":
            show_compare = True

    board = engine.board_whatif(drivers=drivers, bu=bu, ccy=ccy, fx=fx)
    request.session["gerencia_whatif_last"] = {
        "drivers": drivers,
        "raw_rows": _whatif_numeric(board),
        "bu": bu,
    }
    prev = request.session.get("gerencia_whatif_prev")
    if request.GET.get("compare") == "1":
        show_compare = True
    compare_rows = _compare_rows(prev if isinstance(prev, dict) else None, board, ccy, fx)
    scenarios = GerenciaScenario.objects.all()[:12]
    return render(
        request,
        "gerencia/whatif.html",
        _page(
            request,
            "whatif",
            board=board,
            bu=bu,
            drivers=drivers,
            drivers_pct={k: engine.format_pct(v) for k, v in drivers.items()},
            scenarios=scenarios,
            compare_rows=compare_rows,
            show_compare=show_compare and bool(compare_rows),
            has_prev=bool(compare_rows),
            whatif_section="hub",
            breadcrumbs=_crumbs("What-if"),
        ),
    )


@risk_gerencia_required
@require_http_methods(["GET", "POST"])
def whatif_proyeccion2027(request):
    bu = _bu(request)
    ccy = _ccy(request)
    fx = _fx()
    drivers = dict(engine.DEFAULT_DRIVERS_2027)
    saved = request.session.get("gerencia_proy2027_drivers")
    if isinstance(saved, dict):
        drivers.update(saved)
    preset = request.GET.get("preset") or request.POST.get("preset") or "base_excel"
    if preset not in engine.PROYECCION_PRESETS:
        preset = "base_excel"
    method = drivers.get("balance_method", "avg")
    income_base = drivers.get("income_base", "ytd_avg")

    compare_scenarios: list[dict] = list(request.session.get("gerencia_proy2027_compare") or [])
    cmp_ref = request.GET.get("cmp_ref") or request.POST.get("cmp_ref") or "cierre2026"
    cmp_focus = request.GET.get("cmp_focus") or request.POST.get("cmp_focus") or "current"
    live_title = (request.session.get("gerencia_proy_live_title") or "").strip()
    if not live_title:
        live_title = engine.PROYECCION_PRESETS.get(preset, {}).get(
            "label", "Escenario dic 2027"
        )
    live_description = request.session.get("gerencia_proy_live_desc") or ""

    if request.method == "POST":
        drivers = engine.parse_proyeccion_drivers(request.POST)
        method = str(drivers.get("balance_method") or "avg")
        income_base = str(drivers.get("income_base") or "ytd_avg")
        preset = request.POST.get("preset") or preset
        if preset not in engine.PROYECCION_PRESETS:
            preset = "base_excel"
        request.session["gerencia_proy2027_drivers"] = {
            k: drivers[k] for k in drivers if k in engine.DEFAULT_DRIVERS_2027 or k in ("balance_method", "income_base")
        }
        action = request.POST.get("action") or "run"
        meta_title = (request.POST.get("live_title") or "").strip()
        meta_desc = (request.POST.get("live_description") or "").strip()
        if meta_title:
            live_title = meta_title
        if meta_desc or action in ("run", "add_scenario", "set_live_meta"):
            live_description = meta_desc
        if action in ("run", "set_live_meta", "add_scenario"):
            request.session["gerencia_proy_live_title"] = live_title
            request.session["gerencia_proy_live_desc"] = live_description
        if action == "add_scenario":
            title = live_title or f"Escenario {len(compare_scenarios) + 1}"
            description = live_description
            compare_scenarios = [
                {
                    "name": title,
                    "title": title,
                    "description": description,
                    "drivers": {k: drivers[k] for k in engine.DEFAULT_DRIVERS_2027},
                    "method": method,
                    "preset": preset,
                }
            ] + compare_scenarios
            compare_scenarios = compare_scenarios[:4]
            request.session["gerencia_proy2027_compare"] = compare_scenarios
            messages.success(request, f"«{title}» añadido al comparativo (máx. 4).")
        elif action == "clear_scenarios":
            compare_scenarios = []
            request.session["gerencia_proy2027_compare"] = compare_scenarios
            messages.info(request, "Comparativo vacío.")

    from gerencia.calc.proyeccion2027.report_grid import parse_grid_options

    def _qp_get(name: str):
        return request.GET.get(name) or request.POST.get(name)

    def _qp_getlist(name: str):
        vals = request.GET.getlist(name)
        return vals if vals else request.POST.getlist(name)

    grid_opts = parse_grid_options(
        getlist=_qp_getlist,
        get=_qp_get,
        default_cols=["cierre2026", "current"],
    )

    proy_scroll_raw = request.GET.get("proy_scroll") or request.POST.get("proy_scroll") or ""
    proy_scroll_restore = (
        int(proy_scroll_raw)
        if str(proy_scroll_raw).isdigit() and int(proy_scroll_raw) >= 0
        else None
    )

    board = engine.board_proyeccion2027(
        drivers=drivers,
        bu=bu,
        ccy=ccy,
        fx=fx,
        preset=preset,
        method_override=method,
        scenarios=compare_scenarios,
        cmp_ref=cmp_ref,
        cmp_focus=cmp_focus,
        live_title=live_title,
        live_description=live_description,
        grid_opts=grid_opts,
    )
    page_ctx = _page(
        request,
        "whatif",
        board=board,
        bu=bu,
        drivers=drivers,
        drivers_pct={
            k: engine.format_pct(v)
            for k, v in drivers.items()
            if isinstance(v, (int, float))
        },
        preset=preset,
        presets=engine.PROYECCION_PRESETS,
        compare_scenarios=compare_scenarios,
        cmp_ref=cmp_ref,
        cmp_focus=cmp_focus,
        live_title=live_title,
        live_description=live_description,
        grid_opts=grid_opts,
        proy_scroll_restore=proy_scroll_restore,
        proy_cierre_only=True,
        whatif_section="proy2027",
        breadcrumbs=[],
        nav_hide=("escenarios", "comando"),
        nav_whatif_switch=True,
    )
    if request.GET.get("partial") == "cuadro":
        if board.get("status") != "ok":
            from django.http import HttpResponse

            return HttpResponse("", status=404)
        return render(request, "gerencia/_proy_cuadro_fragment.html", page_ctx)
    return render(request, "gerencia/whatif_proyeccion2027.html", page_ctx)


@risk_gerencia_required
def load_scenario(request, pk: int):
    sc = get_object_or_404(GerenciaScenario, pk=pk)
    request.session["gerencia_whatif"] = {
        "growth_cartera_f": sc.growth_cartera_f,
        "growth_cartera_l": sc.growth_cartera_l,
        "rate_activa_f": sc.rate_activa_f,
        "rate_activa_l": sc.rate_activa_l,
        "rate_pasiva_inv": sc.rate_pasiva_inv,
        "rate_pasiva_bancos": sc.rate_pasiva_bancos,
        "growth_overhead": sc.growth_overhead,
    }
    messages.info(request, f"Cargado escenario «{sc.name}».")
    return redirect("gerencia:whatif")


@risk_gerencia_required
def detalle(request):
    bu = _bu(request)
    mode = request.GET.get("mode") or "gerencial"
    vista = _vista(request)
    ccy = _ccy(request)
    fx = _fx()
    trim = engine.board_trimestral(bu=bu, mode=mode)
    idx = engine.board_indices(bu=bu, periods=18, vista=vista, strict=_strict())
    inter = engine.board_intermediacion(bu=bu, months=18, mode=mode, ccy=ccy, fx=fx)
    return render(
        request,
        "gerencia/detalle.html",
        _page(
            request,
            "detalle",
            trim=trim,
            idx=idx,
            inter=inter,
            bu=bu,
            mode=mode,
            vista=vista,
            breadcrumbs=_crumbs("Detalle"),
        ),
    )
