"""
Matriz anual de correcciones sobre filas importadas (clientes nuevos / venta cruzada).
"""

from __future__ import annotations

from imports.models import CrossSaleImportRow, NewClientImportRow
from pgc.admin_manual import (
    _unes,
    get_pending_alias_values,
    save_import_rows,
)


IMPORT_YEAR_ROW_LIMIT = 3000


def get_imports_year_context(year: int) -> dict:
    unes = _unes()
    new_client_rows = list(
        NewClientImportRow.objects.filter(year=year)
        .select_related("une", "currency")
        .order_by("month", "une__sort_order", "client_name")[:IMPORT_YEAR_ROW_LIMIT]
    )
    cross_sale_rows = list(
        CrossSaleImportRow.objects.filter(year=year)
        .select_related("une_destination", "une_origin", "currency")
        .order_by("month", "client_name")[:IMPORT_YEAR_ROW_LIMIT]
    )
    truncated = (
        NewClientImportRow.objects.filter(year=year).count() > IMPORT_YEAR_ROW_LIMIT
        or CrossSaleImportRow.objects.filter(year=year).count() > IMPORT_YEAR_ROW_LIMIT
    )
    return {
        "year": year,
        "unes": unes,
        "new_client_rows": new_client_rows,
        "cross_sale_rows": cross_sale_rows,
        "pending_aliases": get_pending_alias_values(year, 12, month_from=1),
        "row_limit": IMPORT_YEAR_ROW_LIMIT,
        "truncated": truncated,
        "label": str(year),
    }


def save_imports_year(user, year: int, post_data, reason: str = "") -> int:
    return save_import_rows(
        user,
        year,
        12,
        post_data,
        reason or "Matriz anual importaciones",
        month_from=1,
    )