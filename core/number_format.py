"""Formato numérico WCG: coma miles, punto decimal, hasta N decimales sin ceros finales."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def _to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError, TypeError):
        return None


def format_wcg_amount(
    value,
    max_decimal_places: int = 3,
    *,
    min_decimal_places: int = 0,
) -> str:
    if value is None:
        return ""
    num = _to_decimal(value)
    if num is None:
        return ""
    places = max(0, int(max_decimal_places))
    min_places = max(0, int(min_decimal_places))
    if min_places > places:
        min_places = places
    q = Decimal(10) ** -places if places else Decimal("1")
    normalized = num.quantize(q, rounding=ROUND_HALF_UP)
    if not places:
        return f"{normalized:,.0f}"
    int_part, frac_part = f"{normalized:,.{places}f}".split(".", 1)
    while len(frac_part) > min_places and frac_part.endswith("0"):
        frac_part = frac_part[:-1]
    if min_places and len(frac_part) < min_places:
        frac_part = frac_part.ljust(min_places, "0")
    if not frac_part:
        return int_part
    return f"{int_part}.{frac_part}"
