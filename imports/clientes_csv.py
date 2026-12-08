"""Lectura CSV ClientesNuevos tolerante a exportes Excel (coma + espacio + comilla)."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Iterator

from imports.client_rates import row_get

# Excel y copias manuales suelen escribir `, "campo"`; el csv de Python parte
# campos con coma interna (`"MAUX, S.A."`) en dos columnas.
_LOOSE_COMMA_QUOTE = re.compile(r",\s+\"")
_LOOSE_QUOTE_COMMA = re.compile(r"\"\s+,")


def normalize_clientes_csv_text(text: str) -> str:
    """Ajusta separadores sin tocar el interior de campos ya bien citados."""
    out: list[str] = []
    for line in text.splitlines():
        line = _LOOSE_COMMA_QUOTE.sub(',"', line)
        line = _LOOSE_QUOTE_COMMA.sub('",', line)
        out.append(line)
    body = "\n".join(out)
    if text.endswith(("\n", "\r\n")):
        body += "\n"
    return body


def dict_rows_from_clientes_csv(path: Path) -> tuple[list[str], Iterator[dict]]:
    """
    Devuelve (fieldnames, iterator de filas).
    Usa coma estándar; fallback a Sniffer solo si falta AnioMes.
    """
    raw = path.read_text(encoding="utf-8-sig")
    normalized = normalize_clientes_csv_text(raw)
    sample = normalized[:4096]

    def _open_reader(buf: io.StringIO) -> csv.DictReader:
        try:
            reader = csv.DictReader(buf)
            peek = next(iter(reader), None)
            buf.seek(0)
            reader = csv.DictReader(buf)
            if peek is None or not row_get(peek, "AnioMes", "anio_mes"):
                raise ValueError("encabezado no reconocido con coma")
            return reader
        except (StopIteration, ValueError, csv.Error):
            buf.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=[",", "\t", ";"])
            return csv.DictReader(buf, dialect=dialect)

    buf = io.StringIO(normalized)
    reader = _open_reader(buf)
    fields = list(reader.fieldnames or [])
    return fields, iter(reader)