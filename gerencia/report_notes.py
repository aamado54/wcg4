"""Notas metodológicas — Centro Gerencial."""

from __future__ import annotations

_GERENCIA_NORMAL = (
    "Vista gerencial (normal): los estados quedan como en libros. "
    "La única diferencia es restar de la utilidad (302) el costo de preferentes: "
    "max(0, Δ 102020301) en Factoraje y Leasing. El overhead no cambia."
)

_GERENCIA_STRICT_EXTRA = (
    "Vista gerencial estricta: además, el saldo de 301010106 "
    "(Inversionistas Factoraje / Leasing — acciones preferentes) sale del patrimonio "
    "y entra a pasivo a 1 año. Índices, gráficos y estructura se recalculan con esa "
    "reclasificación."
)


def gerencia_vista_notes(*, strict: bool) -> list[dict[str, str]]:
    notes = [
        {
            "id": "ge_vista_normal",
            "title": "Vista gerencial (normal)",
            "body": _GERENCIA_NORMAL,
        },
        {
            "id": "ge_vista_estricta",
            "title": "Vista gerencial estricta",
            "body": _GERENCIA_STRICT_EXTRA,
        },
    ]
    if strict:
        notes.append(
            {
                "id": "ge_estricta_on",
                "title": "Estado actual",
                "body": "Vista estricta ACTIVA — preferentes en pasivo a 1 año.",
            }
        )
    return notes


def gerencia_config_report_notes() -> list[dict[str, str]]:
    return gerencia_vista_notes(strict=False)


def gerencia_page_report_notes(
    page_key: str,
    *,
    strict: bool,
    board: dict | None = None,
    vista: str | None = None,
) -> list[dict[str, str]]:
    notes = list(gerencia_vista_notes(strict=strict))
    if page_key == "whatif":
        notes.append(
            {
                "id": "ge_whatif",
                "title": "Cómo se calcula",
                "body": (
                    "Simulación desde el último mes de estados financieros. "
                    "Campos en porcentaje (10 = 10%). Estima productos = cartera × tasa activa; "
                    "costos = fondeo × tasa pasiva; fondeo crece ~80% del crecimiento de cartera; "
                    "overhead parte del residual actual; utilidad ≈ margen − overhead; liquidez ≈ AC/PC. "
                    "No es modelo contable completo: orientación gerencial, no presupuesto oficial."
                ),
            }
        )
        notes.append(
            {
                "id": "ge_proy2027",
                "title": "Proyecciones 2027 (beta)",
                "body": (
                    "Ingresos 2026 desde promedio mensual del año (no el pico de un solo mes). "
                    "Balance de partida: último cierre disponible. Proyección mensual con saldo "
                    "promedio (diente de sierra) o saldo de cierre (como Excel). "
                    "Columna Excel = base-forecast.xlsx en miles USD. "
                    "Quitar el módulo: borrar gerencia/calc/proyeccion2027/ y rutas whatif/proyeccion-2027/."
                ),
            }
        )
    if page_key == "intermediacion":
        notes.append(
            {
                "id": "ge_intermediacion",
                "title": "Cuadros C–E",
                "body": (
                    "Los cuadros C–E acumulan productos, costos, margen, overhead y utilidad "
                    "del período elegido (terminando en la fecha indicada). Colocaciones y "
                    "captaciones son saldos al cierre."
                ),
            }
        )
    if vista in ("contable", "gerencial"):
        notes.append(
            {
                "id": "ge_vista_selector",
                "title": "Vista contable vs gerencial",
                "body": (
                    f"Este reporte muestra la vista «{vista}». "
                    "Contable = balances sin ajuste preferentes; gerencial = aplica "
                    "costo preferentes en utilidad (y estricta si está activa)."
                ),
            }
        )
    if board and isinstance(board, dict):
        story = board.get("story")
        if story:
            notes.append(
                {
                    "id": "ge_story",
                    "title": "Interpretación del período",
                    "body": str(story),
                }
            )
        break_note = board.get("break_note")
        if break_note:
            notes.append(
                {
                    "id": "ge_break",
                    "title": "Salto estructural",
                    "body": str(break_note),
                }
            )
        for key, title in (
            ("timeline_note", "Línea de tiempo"),
            ("corte_note", "Corte de datos"),
            ("results_note", "Resultados"),
            ("sim_note", "Simulación"),
            ("projection_note", "Proyección"),
        ):
            val = board.get(key)
            if val:
                notes.append({"id": f"ge_{key}", "title": title, "body": str(val)})
        fondeo = board.get("fondeo_detalle") or {}
        if isinstance(fondeo, dict) and fondeo.get("note"):
            notes.append(
                {
                    "id": "ge_fondeo",
                    "title": "Detalle fondeo",
                    "body": str(fondeo["note"]),
                }
            )
    return notes