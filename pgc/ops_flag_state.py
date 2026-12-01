"""Estado de alertas operativas: archivadas por usuario (no borran la condición en BD)."""

from __future__ import annotations

from django.utils import timezone

from core.models import SystemSetting

OPS_FLAGS_DISMISSED_KEY = "ops_flags_dismissed_v1"


def flag_storage_key(code: str, year: int | None, month: int | None) -> str:
    if year is not None and month is not None:
        return f"{code}:{year}-{month:02d}"
    return str(code)


def _load_store() -> dict:
    row = SystemSetting.objects.filter(key=OPS_FLAGS_DISMISSED_KEY).first()
    if not row or not row.value_json:
        return {}
    if not isinstance(row.value_json, dict):
        return {}
    return row.value_json


def _save_store(data: dict, user) -> None:
    SystemSetting.objects.update_or_create(
        key=OPS_FLAGS_DISMISSED_KEY,
        defaults={
            "value_json": data,
            "description": "Alertas del centro de operaciones marcadas como atendidas por usuario",
            "updated_by": user,
        },
    )


def dismissed_keys_for_user(user) -> dict[str, str]:
    """Mapa flag_key → ISO timestamp de archivo."""
    if not user or not getattr(user, "pk", None):
        return {}
    store = _load_store()
    uid = str(user.pk)
    raw = store.get(uid) or {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items()}


def dismiss_flag(user, flag_key: str) -> None:
    store = _load_store()
    uid = str(user.pk)
    per_user = dict(store.get(uid) or {})
    per_user[flag_key] = timezone.now().isoformat()
    store[uid] = per_user
    _save_store(store, user)


def restore_flag(user, flag_key: str) -> None:
    store = _load_store()
    uid = str(user.pk)
    per_user = dict(store.get(uid) or {})
    per_user.pop(flag_key, None)
    store[uid] = per_user
    _save_store(store, user)


def enrich_flags_with_state(user, flags: list[dict]) -> list[dict]:
    dismissed = dismissed_keys_for_user(user)
    out: list[dict] = []
    for item in flags:
        code = item.get("code") or ""
        key = flag_storage_key(code, item.get("year"), item.get("month"))
        row = dict(item)
        row["flag_key"] = key
        ts = dismissed.get(key)
        row["dismissed"] = bool(ts)
        row["dismissed_at"] = ts
        out.append(row)
    return out