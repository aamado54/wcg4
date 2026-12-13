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


def hist_value(history: dict, bu: str, key: str, year: int) -> float:
    block = history.get(bu) or {}
    series = block.get(key) or {}
    raw = series.get(str(year))
    if raw is None:
        return 0.0
    return float(raw)