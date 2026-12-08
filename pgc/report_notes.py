"""
Notas metodológicas para reportes PGC (UI opcional ⓘ + bloque al pie).
"""

from __future__ import annotations

from pgc.investment_ingresos import (
    INVESTMENT_BANK_LOANS_POLICY_2026_NOTE,
    banks_count_in_investment_growth,
)
from pgc.objetivos_scoring import INSURANCE_REQS_GRACE_NOTE

# Cada ítem: title (corto), body (párrafo legible en pantalla).
INVESTMENT_GROWTH_REPORT_NOTES: list[dict[str, str]] = [
    {
        "id": "captaciones_def",
        "title": "Captaciones (definición)",
        "body": (
            "Captaciones al cierre del mes = saldo dolarizado de inversiones AP+PG "
            "+ saldo dolarizado de préstamos bancarios (archivos Inversiones_crecimiento "
            "y Capital_Bancos / Bancos_Fin_de_mes)."
        ),
    },
    {
        "id": "incremento_hasta_ago_2026",
        "title": "Incremento hasta agosto 2026",
        "body": (
            "Crecimiento mensual PGC = captaciones del mes − captaciones del mes anterior. "
            "Los préstamos bancarios entran en el total de captaciones."
        ),
    },
    {
        "id": "desde_sep_2026",
        "title": "Desde septiembre 2026",
        "body": (
            "Los préstamos bancarios se tratan como cero en captaciones (equivalente a no "
            "sumarlos al total). El incremento PGC es principalmente Δ AP+PG mes a mes. "
            "Septiembre 2026 conserva un puente único: además del Δ AP+PG, suma el "
            "cambio bancario julio→agosto registrado en snapshots cuando agosto no venía "
            "completo en archivo histórico."
        ),
    },
    {
        "id": "codigo",
        "title": "Implementación",
        "body": (
            "Código: pgc/investment_ingresos.py — "
            "banks_count_in_investment_growth(), investment_gross_usd(), "
            "investment_net_growth_usd(). Documentación: docs/pgc-inversiones-captaciones.md."
        ),
    },
]


def _copy_notes(items: list[dict[str, str]]) -> list[dict[str, str]]:
    return [dict(n) for n in items]


def investment_growth_report_notes() -> list[dict[str, str]]:
    """Notas de crecimiento Inversiones (ingresos, tablero, captura anual)."""
    return _copy_notes(INVESTMENT_GROWTH_REPORT_NOTES)


def insurance_reqs_report_notes() -> list[dict[str, str]]:
    """Nota Insurance en tablero / respuesta a requerimientos."""
    return [
        {
            "id": "insurance_reqs",
            "title": "Insurance — respuesta a requerimientos",
            "body": INSURANCE_REQS_GRACE_NOTE,
        }
    ]


def pgc_scoreboard_report_notes() -> list[dict[str, str]]:
    """Tablero principal: Insurance + Inversiones (ingresos en score)."""
    return insurance_reqs_report_notes() + investment_growth_report_notes()


def ingresos_vs_meta_report_notes() -> list[dict[str, str]]:
    return [
        {
            "id": "ingresos_currency",
            "title": "Moneda en pantalla",
            "body": (
                "Montos oficiales del score PGC en miles de US$. La opción GTQ (Objetivos) "
                "solo aplica en la vista lista para contrastar comisiones con la hoja del autor."
            ),
        },
        *investment_growth_report_notes(),
    ]


def clientes_nuevos_report_notes() -> list[dict[str, str]]:
    return [
        {
            "id": "clientes_ingresos_pts",
            "title": "Ingresos vs puntos",
            "body": (
                "En detalle de clientes nuevos, el monto de inversiones referido al score "
                "de ingresos se expresa en USD. El Tablero principal convierte el cumplimiento "
                "mensual a puntos PGC (no confundir con el conteo de clientes de esta métrica)."
            ),
        },
    ]


def venta_cruzada_report_notes() -> list[dict[str, str]]:
    return [
        {
            "id": "vc_alcance",
            "title": "Venta cruzada",
            "body": (
                "Meta y real provienen del plan PGC y del import Venta cruzada. "
                "El puntaje mensual usa la misma regla de proporción/absolutos que el tablero."
            ),
        },
    ]


def ingresos_year_capture_report_notes(year: int) -> list[dict[str, str]]:
    """Captura ingresos año (ops): unidades + metodología Inversiones."""
    inv_tail = (
        "Tres columnas en miles USD: saldo AP+PG, préstamos bancarios (referencia) "
        "y Δ captaciones (incremento que puntúa el PGC)."
    )
    if year == 2026:
        inv_tail += (
            " Hasta agosto 2026 el Δ incluye bancos en captaciones; desde septiembre "
            "los préstamos no entran (equivalente a cero), con puente único en sep 2026."
            " «sin import AP/PG» = falta CSV de crecimiento; «sin bancos» = falta snapshot "
            "solo en meses ene–ago; desde sep la columna Préstamos puede mostrar "
            "«N/D — Δ solo AP+PG» (referencia opcional, no bloquea el puntaje)."
        )
    elif year > 2026:
        inv_tail += " Δ solo AP+PG (sin bancos en captaciones para el incremento)."

    units = [
        {
            "id": "ingresos_units",
            "title": "Unidades y formato (PGC)",
            "body": (
                "Todas las cifras de ingresos para el score PGC están en miles de US$, "
                "no en millones ni en dólares enteros del saldo bruto. "
                "Factoraje, Leasing y Seguros: celdas en Q o $; el tablero usa miles USD "
                "(línea USD bajo la celda en modo Q). "
                + inv_tail
                + " Formato: coma miles, punto decimal; mínimo 3 decimales en F/L/Seguros."
            ),
        },
        {
            "id": "ingresos_matrix",
            "title": "Matriz anual",
            "body": (
                "Filas = 12 meses. Columna TC = tipo de cambio del mes (1 USD = X GTQ), editable."
            ),
        },
    ]
    return units + investment_growth_report_notes()


def investment_growth_method_label(year: int, month: int) -> str:
    """Etiqueta corta para columna Método (Ingresos vs meta)."""
    if banks_count_in_investment_growth(year, month):
        return "Crecimiento neto mensual (AP + PG + bancos, miles USD)"
    if year == 2026 and month == 9:
        return (
            "Crecimiento neto mensual (AP + PG + puente bancario jul→ago, miles USD)"
        )
    return "Crecimiento neto mensual (solo AP + PG, miles USD)"


def investment_growth_period_summary(year: int, month: int) -> str:
    """Una línea para columna Observación / contexto por período."""
    if banks_count_in_investment_growth(year, month):
        return (
            "Δ captaciones (AP+PG + préstamos) vs mes anterior; miles USD en el score."
        )
    if year == 2026 and month == 9:
        return (
            "Δ AP+PG + puente bancario jul→ago; préstamos sep no entran al total. "
            + INVESTMENT_BANK_LOANS_POLICY_2026_NOTE
        )
    return (
        "Δ solo AP+PG (préstamos bancarios = 0 en captaciones para el incremento). "
        "Ver nota metodológica ⓘ."
    )