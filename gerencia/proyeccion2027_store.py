"""Persistencia de escenarios Proyección 2027 (por usuario)."""

from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser

from .calc.sensibilidad2027 import DEFAULT_DRIVERS
from .models import GerenciaProyeccion2027Scenario

MAX_SAVED = 12


def _to_dict(obj: GerenciaProyeccion2027Scenario) -> dict:
    drivers = dict(DEFAULT_DRIVERS)
    if isinstance(obj.drivers, dict):
        drivers.update(obj.drivers)
    return {
        "id": obj.pk,
        "code": obj.code,
        "title": obj.title,
        "description": obj.description,
        "drivers": drivers,
    }


def import_session_scenarios(user: AbstractBaseUser, session_list: list | None) -> None:
    if not user.is_authenticated or not session_list:
        return
    if GerenciaProyeccion2027Scenario.objects.filter(user=user).exists():
        return
    for sc in session_list[:MAX_SAVED]:
        if not isinstance(sc, dict):
            continue
        drivers = {k: sc.get("drivers", {}).get(k, DEFAULT_DRIVERS[k]) for k in DEFAULT_DRIVERS}
        code = (sc.get("code") or "IMP")[:7].upper()
        title = (sc.get("title") or "Importado")[:200]
        if GerenciaProyeccion2027Scenario.objects.filter(user=user, code=code).exists():
            continue
        GerenciaProyeccion2027Scenario.objects.create(
            user=user,
            code=code,
            title=title,
            description=(sc.get("description") or "")[:5000],
            drivers=drivers,
        )


def list_for_user(user: AbstractBaseUser) -> list[dict]:
    if not user.is_authenticated:
        return []
    qs = GerenciaProyeccion2027Scenario.objects.filter(user=user).order_by("-created_at")[
        :MAX_SAVED
    ]
    return [_to_dict(o) for o in qs]


def add_for_user(
    user: AbstractBaseUser,
    *,
    code: str,
    title: str,
    description: str,
    drivers: dict[str, float],
) -> GerenciaProyeccion2027Scenario:
    payload = {k: float(drivers[k]) for k in DEFAULT_DRIVERS}
    obj = GerenciaProyeccion2027Scenario.objects.create(
        user=user,
        code=code[:7].upper(),
        title=title[:200],
        description=(description or "")[:5000],
        drivers=payload,
    )
    overflow = GerenciaProyeccion2027Scenario.objects.filter(user=user).order_by(
        "-created_at"
    )[MAX_SAVED:]
    for old in overflow:
        old.delete()
    return obj


def delete_for_user(user: AbstractBaseUser, ids: list[int]) -> int:
    """Elimina escenarios del usuario por id (solo los que le pertenecen)."""
    if not user.is_authenticated or not ids:
        return 0
    clean = [int(i) for i in ids if str(i).isdigit()]
    if not clean:
        return 0
    qs = GerenciaProyeccion2027Scenario.objects.filter(user=user, pk__in=clean)
    count = qs.count()
    qs.delete()
    return count


def get_for_user(user: AbstractBaseUser, pk: int) -> dict | None:
    if not user.is_authenticated:
        return None
    obj = GerenciaProyeccion2027Scenario.objects.filter(user=user, pk=pk).first()
    return _to_dict(obj) if obj else None


def codes_for_user(user: AbstractBaseUser) -> set[str]:
    if not user.is_authenticated:
        return set()
    return set(
        GerenciaProyeccion2027Scenario.objects.filter(user=user).values_list(
            "code", flat=True
        )
    )