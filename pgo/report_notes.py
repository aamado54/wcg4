"""Notas metodológicas — reportes PGO."""

from __future__ import annotations

from datetime import datetime


def pgo_tablero_report_notes(
    *,
    global_footnotes: list[dict],
    year: int,
    scorecard_computed_at: datetime | None = None,
) -> list[dict[str, str]]:
    """Tablero por puntos: alcance + notas n.1… del pie histórico."""
    computed = ""
    if scorecard_computed_at:
        computed = (
            f" Puntajes calculados "
            f"{scorecard_computed_at.strftime('%d/%m/%Y %H:%M')}."
        )
    notes: list[dict[str, str]] = [
        {
            "id": "pgo_scope",
            "title": "Alcance del tablero",
            "body": (
                f"Plantillas Legal, Finanzas y Riesgos, Operaciones y Tecnología "
                f"(referencia PGO {year}).{computed} "
                "Las celdas «n.X» en la matriz enlazan al detalle de cada nota abajo."
            ),
        },
        {
            "id": "pgo_resumen",
            "title": "Resumen y meses",
            "body": (
                "Por defecto el resumen usa el último mes con cierre procesado. "
                "Las columnas en blanco = mes sin dato en fuente automatizada o captura."
            ),
        },
    ]
    for fn in global_footnotes:
        num = fn.get("num", "")
        text = fn.get("text", "")
        notes.append(
            {
                "id": f"pgo_fn_{num}",
                "title": f"Fuente de datos (n.{num})",
                "body": text,
            }
        )
    return notes