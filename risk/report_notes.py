"""Notas metodológicas — reportes Riesgo."""

from __future__ import annotations


def risk_comando_balon_report_notes() -> list[dict[str, str]]:
    return [
        {
            "id": "balon_unidad",
            "title": "Unidad monetaria",
            "body": "Montos en quetzales (GTQ) salvo indicación contraria en detalle.",
        },
        {
            "id": "balon_alcance",
            "title": "Alcance",
            "body": (
                "Operativo: cartera, mora y alertas. No sustituye la evaluación "
                "financiera institucional ni el módulo Clientes (Z-score)."
            ),
        },
    ]


def risk_financiero_institucional_notes(
    *,
    story: str | None = None,
    strategy_notes: list[str] | None = None,
    projection_note: str | None = None,
) -> list[dict[str, str]]:
    notes = [
        {
            "id": "fi_alcance",
            "title": "Estados financieros institucionales",
            "body": (
                "Comparativo contable vs gerencial y señales de liquidez/apalancamiento "
                "para la unidad seleccionada."
            ),
        },
    ]
    if story:
        notes.append({"id": "fi_story", "title": "Resumen del período", "body": story})
    for i, text in enumerate(strategy_notes or [], start=1):
        notes.append(
            {
                "id": f"fi_strategy_{i}",
                "title": "Estrategia / riesgo",
                "body": text,
            }
        )
    if projection_note:
        notes.append(
            {
                "id": "fi_projection",
                "title": "Proyección",
                "body": projection_note,
            }
        )
    return notes