import json

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView

from core.access import RiskGerenciaRequiredMixin, risk_gerencia_required
from core.wcg_models import Entidad

from .evaluacion import build_portfolio_view, load_evaluacion
from .evaluacion.service import refresh_evaluacion_from_uploads, resolve_evaluacion_dataset
from .evaluacion.storage import save_uploaded_plantilla
from .forms import EvaluacionPlantillaUploadForm
from .models import EvaluacionPlantilla, ProgramacionPago, RiskOperationSnapshot
from .selectors import latest_snapshots_queryset, snapshot_summary


@risk_gerencia_required
def comando_balon(request):
    qs = latest_snapshots_queryset(request)
    summary = snapshot_summary(qs)
    operaciones = list(qs[:100])
    alertas = [s for s in operaciones if s.alerta]
    mora_alta = sorted(
        [s for s in operaciones if s.dias_mora >= 30],
        key=lambda s: s.dias_mora,
        reverse=True,
    )[:50]
    pagos_vencidos = (
        ProgramacionPago.objects.filter(fecha_programada__lt=timezone.now().date())
        .select_related("entidad")
        .order_by("fecha_programada")[:40]
    )
    from risk.report_notes import risk_comando_balon_report_notes

    return render(
        request,
        "risk/riskcommandobalon.html",
        {
            "operaciones": operaciones,
            "snapshots": operaciones,
            "summary": summary,
            "alertas": alertas,
            "mora_alta": mora_alta,
            "pagos_vencidos": pagos_vencidos,
            "niveles": RiskOperationSnapshot.NIVEL_CHOICES,
            "report_notes": risk_comando_balon_report_notes(),
            "breadcrumbs": [
                {"label": "Panel principal", "url": "/panel/"},
                {"label": "Riesgo — Comando Balón"},
            ],
        },
    )


class ClienteListView(RiskGerenciaRequiredMixin, ListView):
    model = Entidad
    template_name = "risk/riskclientlist.html"
    context_object_name = "clientes"
    paginate_by = 50

    def get_queryset(self):
        ids = (
            RiskOperationSnapshot.objects.values_list("entidad_id", flat=True).distinct()
        )
        return Entidad.objects.filter(id__in=ids).order_by("nombre")


class ClienteDetailView(RiskGerenciaRequiredMixin, DetailView):
    model = Entidad
    template_name = "risk/riskclientdetail.html"
    context_object_name = "entidad"
    slug_field = "codigo"
    slug_url_kwarg = "codigo"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        entidad = self.object
        ctx["estados"] = entidad.estados_financieros.order_by("-periodo")[:12]
        ctx["programaciones"] = entidad.programaciones_pago.order_by("-fecha_programada")[:20]
        ctx["pagos"] = entidad.pagos_realizados.order_by("-fecha_pago")[:20]
        ctx["snapshots"] = entidad.risk_snapshots.select_related("producto").order_by(
            "-fecha_snapshot"
        )[:20]
        ctx["contactos_cobranza"] = entidad.contactos_cobranza.filter(activo=True)
        return ctx


class OperacionDetailView(RiskGerenciaRequiredMixin, DetailView):
    model = RiskOperationSnapshot
    template_name = "risk/riskoperationdetail.html"
    context_object_name = "snapshot"
    pk_url_kwarg = "pk"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        snap = self.object
        ref = snap.referencia_operacion
        ctx["historial"] = RiskOperationSnapshot.objects.filter(
            entidad=snap.entidad,
            referencia_operacion=ref,
        ).order_by("-fecha_snapshot")
        # Rentas/cuotas del contrato: referencia empieza con el código de operación
        ctx["pagos_programados"] = ProgramacionPago.objects.filter(
            entidad=snap.entidad,
            referencia__startswith=ref,
        ).order_by("-fecha_programada")[:30]
        from risk.models import PagoRealizado

        ctx["pagos_realizados"] = PagoRealizado.objects.filter(
            entidad=snap.entidad,
            referencia__startswith=ref,
        ).order_by("-fecha_pago")[:30]
        ctx["breadcrumbs"] = [
            {"label": "Panel principal", "url": "/panel/"},
            {"label": "Balón de Riesgo", "url": "/risk/"},
            {"label": "Clientes", "url": "/risk/clientes/"},
            {"label": snap.entidad.nombre, "url": f"/risk/cliente/{snap.entidad.codigo}/"},
            {"label": ref},
        ]
        return ctx


@risk_gerencia_required
def evaluacion_clientes(request):
    """Extensión aislada: evaluación financiera / Z Altman desde plantilla Excel."""
    if request.method == "POST":
        action = (request.POST.get("action") or "upload").strip()
        if action == "delete":
            return _evaluacion_delete_plantilla(request)
        return _evaluacion_handle_upload(request)

    cliente = (request.GET.get("cliente") or "").strip() or None
    source_mode = (request.GET.get("source") or "auto").strip().lower()
    resolved_source = source_mode
    try:
        dataset, resolved_source = resolve_evaluacion_dataset(source_mode)
        portfolio = build_portfolio_view(dataset, cliente=cliente)
    except Exception:
        # Última red de seguridad: nunca tumbar wcg4 por esta extensión.
        from risk.evaluacion.portfolio import PortfolioView

        portfolio = PortfolioView(
            source="",
            primary_z_key="z_emergentes",
            primary_model_name="Z'' No manufactureras / mercados emergentes",
            thresholds={"alto_lt": 1.23, "bajo_gte": 2.90},
            summary={
                "clientes": 0,
                "alto": 0,
                "moderado": 0,
                "bajo": 0,
                "sin_dato": 0,
                "z_promedio": None,
                "deterioro": 0,
                "mejora": 0,
                "concentracion_pct": None,
                "en_riesgo": 0,
            },
            headline="No se pudo cargar la evaluación.",
            ranking=[],
            alerts=[],
            falling=[],
            improving=[],
            chart_z_evolution={"labels": [], "datasets": [], "has_series": False},
            chart_zone_mix={
                "labels": ["Alto", "Moderado", "Bajo", "Sin dato"],
                "values": [0, 0, 0, 0],
                "colors": ["#b4534a", "#c4a35a", "#4a7c6f", "#94a3b8"],
            },
            errors=["Ocurrió un error inesperado al leer la plantilla."],
            sheets_read=[],
            status="error",
        )

    selected = None
    if cliente and portfolio.ranking:
        selected = portfolio.ranking[0]

    plantillas = list(
        EvaluacionPlantilla.objects.filter(is_active=True).order_by("-created_at")[:30]
    )
    source_labels = {
        "auto": "Automático",
        "upload": "Plantillas subidas",
        "plantillas": "Directorio de ejemplos",
        "consolidado": "Excel consolidado",
        "db": "Última importación en BD",
    }

    return render(
        request,
        "risk/evaluacion_clientes.html",
        {
            "portfolio": portfolio,
            "selected": selected,
            "chart_z_json": json.dumps(portfolio.chart_z_evolution),
            "chart_mix_json": json.dumps(portfolio.chart_zone_mix),
            "upload_form": EvaluacionPlantillaUploadForm(),
            "plantillas": plantillas,
            "source_mode": source_mode,
            "source_label": source_labels.get(resolved_source, resolved_source),
            "breadcrumbs": [
                {"label": "Panel principal", "url": "/panel/"},
                {"label": "Balón de Riesgo", "url": "/risk/"},
                {"label": "Evaluación financiera"},
            ],
        },
    )


@require_POST
@risk_gerencia_required
def _evaluacion_handle_upload(request):
    files = request.FILES.getlist("plantillas")
    if not files:
        messages.error(request, "Seleccione al menos un archivo .xlsx.")
        return redirect("risk:evaluacion_clientes")

    saved = 0
    errors: list[str] = []
    for uploaded in files:
        name = (uploaded.name or "").lower()
        if not name.endswith(".xlsx"):
            errors.append(f"Formato no permitido: {uploaded.name}")
            continue
        try:
            save_uploaded_plantilla(uploaded, user=request.user)
            saved += 1
        except ValueError as exc:
            errors.append(str(exc))

    if saved:
        dataset = refresh_evaluacion_from_uploads(user=request.user)
        if dataset and dataset.companies:
            messages.success(
                request,
                f"Se guardaron {saved} plantilla(s). "
                f"Consolidado: {len(dataset.companies)} empresa(s).",
            )
        else:
            messages.warning(
                request,
                f"Se guardaron {saved} plantilla(s), pero la consolidación no produjo empresas.",
            )
    for err in errors[:5]:
        messages.error(request, err)

    return redirect("risk:evaluacion_clientes")


@require_POST
@risk_gerencia_required
def _evaluacion_delete_plantilla(request):
    plantilla_id = request.POST.get("plantilla_id")
    plantilla = get_object_or_404(EvaluacionPlantilla, pk=plantilla_id, is_active=True)
    plantilla.is_active = False
    plantilla.save(update_fields=["is_active", "updated_at"])
    try:
        plantilla.stored_file.delete(save=False)
    except Exception:
        pass
    refresh_evaluacion_from_uploads(user=request.user)
    messages.success(request, f"Plantilla eliminada: {plantilla.original_filename}")
    return redirect("risk:evaluacion_clientes")


@risk_gerencia_required
def financiero_institucional(request):
    """Tablero institucional: histórico + importación + contable vs gerencial.

    Extensión aislada del Comando Balón (mismo patrón que evaluación clientes).
    """
    import json

    from .financiero import build_financiero_board, load_combined

    bu = (request.GET.get("bu") or "T").strip().upper()
    try:
        data = load_combined()
        board = build_financiero_board(data, bu=bu)
    except Exception:
        from .financiero.reports import FinancieroBoard

        board = FinancieroBoard(
            status="error",
            unit="000 quetzales",
            source_path="",
            headline="No se pudo armar el tablero financiero",
            story="Revise data/wcg/financiero/combined_series.json.",
            errors=["Error inesperado al construir el tablero."],
        )

    bu_choices = [
        ("T", "Total"),
        ("F", "Factoraje"),
        ("L", "Leasing"),
        ("I", "Insurance"),
        ("S", "Services"),
    ]
    if bu not in dict(bu_choices):
        bu = "T"

    from risk.report_notes import risk_financiero_institucional_notes

    report_notes = risk_financiero_institucional_notes(
        story=getattr(board, "story", None),
        strategy_notes=getattr(board, "strategy_notes", None),
        projection_note=getattr(board, "projection_note", None),
    )

    return render(
        request,
        "risk/financiero_institucional.html",
        {
            "board": board,
            "bu": bu,
            "bu_choices": bu_choices,
            "report_notes": report_notes,
            "chart_activo_json": json.dumps(board.chart_activo),
            "chart_util_json": json.dumps(board.chart_util),
            "chart_riesgo_json": json.dumps(board.chart_riesgo),
            "breadcrumbs": [
                {"label": "Panel principal", "url": "/panel/"},
                {"label": "Balón de Riesgo", "url": "/risk/"},
                {"label": "Financiero institucional"},
            ],
        },
    )


@risk_gerencia_required
def financiero_export_tabla(request):
    """Descarga Excel: una fila por cuenta, columnas = períodos (+ KPIs y advertencias)."""
    from pathlib import Path

    from django.http import FileResponse, Http404

    from .financiero.quality import tabla_xlsx_path

    path = tabla_xlsx_path()
    if not path:
        raise Http404("Tabla Excel no disponible")
    return FileResponse(
        path.open("rb"),
        as_attachment=True,
        filename="estados_financieros_tabla.xlsx",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@risk_gerencia_required
def importar(request):
    return redirect("imports:import_hub")


@risk_gerencia_required
def export_comando_balon(request):
    import csv

    qs = latest_snapshots_queryset(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="comando_balon.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "fecha",
            "cliente",
            "operacion",
            "producto",
            "saldo",
            "exigible",
            "dias_mora",
            "nivel",
            "alerta",
        ]
    )
    for s in qs:
        writer.writerow(
            [
                s.fecha_snapshot,
                s.entidad.nombre,
                s.referencia_operacion,
                s.producto.nombre if s.producto else "",
                s.saldo,
                s.monto_exigible,
                s.dias_mora,
                s.nivel_riesgo,
                "1" if s.alerta else "0",
            ]
        )
    return response
