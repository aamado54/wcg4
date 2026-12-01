"""
Formato numérico solo para presentación (HTML, CSV, Excel, logs legibles).

Regla WCG: los cálculos y el trabajo intermedio usan Decimal sin recortar;
el truncamiento/redondeo visual vive aquí (o en plantillas vía ``wcg_format``).
La acotación al escribir en un ``DecimalField`` usa ``core.money_precision.quantize_store``.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from core.number_format import format_wcg_amount


def format_amount(
    value,
    *,
    max_decimal_places: int = 3,
) -> str:
    """Cadena para reportes / exportaciones (no modifica el valor en BD)."""
    if value is None or value == "":
        return ""
    try:
        num = value if isinstance(value, Decimal) else Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError, TypeError):
        return ""
    return format_wcg_amount(num, max_decimal_places=max(0, max_decimal_places))


def format_whole_number(value) -> str:
    """Enteros mostrados en plantillas (p. ej. clientes, miles × 1000 en verifica)."""
    if value is None or value == "":
        return ""
    try:
        num = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return ""
    shown = num.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if shown == shown.to_integral_value():
        return str(int(shown))
    return format_amount(shown, max_decimal_places=6)