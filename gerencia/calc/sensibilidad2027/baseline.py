from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_SEED = Path(__file__).resolve().parents[2] / "seed" / "wc_calculos_baseline.json"


@lru_cache(maxsize=1)
def load_baseline() -> dict[str, Any]:
    with _SEED.open(encoding="utf-8") as f:
        return json.load(f)


def fx_usd_gtq_for_projection(override: float | None = None) -> float:
    if override and float(override) > 0:
        return float(override)
    meta = load_baseline().get("meta") or {}
    fx = meta.get("fx_usd_gtq_2027")
    if fx and float(fx) > 0:
        return float(fx)
    return 7.75


def hist_value(history: dict, bu: str, key: str, year: int) -> float:
    block = history.get(bu) or {}
    series = block.get(key) or {}
    raw = series.get(str(year))
    if raw is None:
        return 0.0
    return float(raw)


def gtq_thousands_to_usd_thousands(gtq_val: float, fx_usd_gtq: float) -> float:
    if fx_usd_gtq <= 0:
        return gtq_val
    return gtq_val / fx_usd_gtq