"""Política de escritura de gráficas TV: solo manual o regeneración con clave."""

from __future__ import annotations

import hmac
import secrets

from django.conf import settings


def tv_unlock_secret_configured() -> bool:
    secret = (getattr(settings, "PGC_TV_CHARTS_UNLOCK_SECRET", None) or "").strip()
    return bool(secret)


def verify_tv_unlock_token(token: str | None) -> bool:
    """True solo si el token coincide con PGC_TV_CHARTS_UNLOCK_SECRET (timing-safe)."""
    expected = (getattr(settings, "PGC_TV_CHARTS_UNLOCK_SECRET", None) or "").strip()
    if not expected:
        return False
    provided = (token or "").strip()
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def tv_server_regeneration_permitted(unlock_token: str | None) -> tuple[bool, str]:
    """
    Regeneración matplotlib (servidor) requiere clave en entorno + token correcto.
    Sin clave configurada, la regeneración servidor está deshabilitada (seguro por defecto).
    """
    if not tv_unlock_secret_configured():
        return False, "unlock_secret_not_configured"
    if not verify_tv_unlock_token(unlock_token):
        return False, "unlock_token_invalid"
    return True, ""


def tv_policy_summary_es() -> str:
    if not tv_unlock_secret_configured():
        return (
            "Los gráficos TV solo cambian con Exportación 4 charts o al activar un set "
            "archivado. Regeneración servidor deshabilitada (falta PGC_TV_CHARTS_UNLOCK_SECRET)."
        )
    return (
        "Los gráficos TV solo cambian con Exportación 4 charts, activar archivo, o "
        "regeneración servidor con su clave de desbloqueo. Imports y recálculos no los tocan."
    )