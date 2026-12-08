"""
Charts TV: archivo archivados con sello + copias vivas wcg-g1..g4.png|.svg.

Layout en disco (MEDIA_ROOT/tv):
  media/tv/archive/wcg-g1 YY-MM HH-MM.png
  media/tv/archive/wcg-g1 YY-MM HH-MM.svg
  media/tv/live/wcg-g1.png … wcg-g4.png
  media/tv/live/wcg-g1.svg … wcg-g4.svg

URL pública (televisor / capturador):
  /tv/wcg-g1.png … /tv/wcg-g4.png
  /tv/wcg-g1.svg … /tv/wcg-g4.svg

Permanencia: cada vivo también se guarda en Postgres (TvLiveChart). Tras un
redeploy que vacíe el disco, se rehidrata live/ desde la DB automáticamente.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import OperationalError, ProgrammingError
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from core.access import can_access_ops
from pgc.admin_utils import admin_period_context, parse_admin_period

logger = logging.getLogger(__name__)

LIVE_SLOT_COUNT = 4
LIVE_EXTS = ("png", "svg")
# Miniaturas admin (JPEG): mucho más livianas que PNG 1920×1080 en pantalla.
ADMIN_PREVIEW_MAX_WIDTH = 560
LIVE_NAMES = {
    ext: {n: f"wcg-g{n}.{ext}" for n in range(1, LIVE_SLOT_COUNT + 1)}
    for ext in LIVE_EXTS
}
# Soporta sello nuevo YY-MM-DD HH-MM y legado YY-MM HH-MM; PNG o SVG.
ARCHIVE_NAME_RE = re.compile(
    r"^wcg-g([1-4]) (\d{2}-\d{2}(?:-\d{2})? \d{2}-\d{2})\.(png|svg)$"
)


def tv_root() -> Path:
    root = Path(settings.MEDIA_ROOT) / "tv"
    (root / "archive").mkdir(parents=True, exist_ok=True)
    (root / "live").mkdir(parents=True, exist_ok=True)
    return root


def archive_dir() -> Path:
    return tv_root() / "archive"


def live_dir() -> Path:
    return tv_root() / "live"


def live_path(slot: int, ext: str = "png") -> Path:
    if ext not in LIVE_NAMES:
        raise ValueError(f"ext inválida: {ext}")
    if slot not in LIVE_NAMES[ext]:
        raise ValueError(f"slot inválido: {slot}")
    return live_dir() / LIVE_NAMES[ext][slot]


def parse_live_name(name: str) -> tuple[int, str] | None:
    for ext in LIVE_EXTS:
        for slot, live_name in LIVE_NAMES[ext].items():
            if live_name == name:
                return slot, ext
    return None


def persist_live_to_db(slot: int, ext: str, raw: bytes, stamp: str = "") -> None:
    """Guarda/actualiza el respaldo en Postgres. No falla la petición si la tabla aún no existe."""
    try:
        from pgc.models import TvLiveChart

        TvLiveChart.objects.update_or_create(
            slot=slot,
            ext=ext,
            defaults={
                "content": raw,
                "stamp": stamp or "",
                "byte_size": len(raw),
            },
        )
    except (OperationalError, ProgrammingError) as exc:
        logger.warning("TvLiveChart persist skipped (%s)", exc)


def write_live_bytes(slot: int, ext: str, raw: bytes, stamp: str = "") -> str:
    """Escribe disco live/ + respaldo Postgres. Devuelve el nombre vivo."""
    live_dir()
    dest = live_path(slot, ext)
    dest.write_bytes(raw)
    persist_live_to_db(slot, ext, raw, stamp=stamp)
    return LIVE_NAMES[ext][slot]


def load_live_from_db(slot: int, ext: str) -> bytes | None:
    try:
        from pgc.models import TvLiveChart

        row = TvLiveChart.objects.filter(slot=slot, ext=ext).only("content").first()
        if not row or not row.content:
            return None
        return bytes(row.content)
    except (OperationalError, ProgrammingError):
        return None


def ensure_live_on_disk(slot: int, ext: str) -> bool:
    """Si falta el archivo en disco, rehidrata desde Postgres. True si el archivo queda disponible."""
    path = live_path(slot, ext)
    if path.is_file() and path.stat().st_size > 0:
        return True
    raw = load_live_from_db(slot, ext)
    if not raw:
        return False
    live_dir()
    path.write_bytes(raw)
    return True


def seed_db_from_disk() -> int:
    """Si hay vivos en disco y faltan en DB, los copia a Postgres. Devuelve cuántos sembrados."""
    seeded = 0
    for ext in LIVE_EXTS:
        for slot in range(1, LIVE_SLOT_COUNT + 1):
            path = live_path(slot, ext)
            if not path.is_file():
                continue
            raw = path.read_bytes()
            if not raw:
                continue
            existing = load_live_from_db(slot, ext)
            if existing:
                continue
            persist_live_to_db(slot, ext, raw)
            seeded += 1
    return seeded


def rehydrate_live_from_db() -> int:
    """Reescribe live/ desde Postgres cuando falte el archivo. Devuelve cuántos restaurados."""
    restored = 0
    for ext in LIVE_EXTS:
        for slot in range(1, LIVE_SLOT_COUNT + 1):
            path = live_path(slot, ext)
            if path.is_file() and path.stat().st_size > 0:
                continue
            if ensure_live_on_disk(slot, ext):
                restored += 1
    return restored


def bootstrap_tv_persistence() -> dict:
    """Sembrar DB desde disco si hace falta, luego rehidratar disco desde DB."""
    seeded = seed_db_from_disk()
    restored = rehydrate_live_from_db()
    return {"seeded": seeded, "restored": restored}


def db_backup_status() -> dict:
    """Conteo de respaldos en Postgres para el admin."""
    try:
        from pgc.models import TvLiveChart

        rows = list(TvLiveChart.objects.all().only("slot", "ext", "byte_size", "updated_at"))
        by_key = {(r.slot, r.ext): r for r in rows}
        return {
            "available": True,
            "count": len(rows),
            "complete": len(rows) >= LIVE_SLOT_COUNT * len(LIVE_EXTS),
            "by_key": by_key,
        }
    except (OperationalError, ProgrammingError):
        return {"available": False, "count": 0, "complete": False, "by_key": {}}


def parse_archive_name(name: str) -> tuple[int, str, str] | None:
    match = ARCHIVE_NAME_RE.match(name)
    if not match:
        return None
    return int(match.group(1)), match.group(2), match.group(3)


def is_safe_archive_name(name: str) -> bool:
    return parse_archive_name(name) is not None


def sibling_archive_name(name: str, new_ext: str) -> str | None:
    parsed = parse_archive_name(name)
    if not parsed or new_ext not in LIVE_EXTS:
        return None
    slot, stamp, _ext = parsed
    return f"wcg-g{slot} {stamp}.{new_ext}"


@dataclass
class ArchiveFile:
    name: str
    slot: int
    stamp: str
    size: int
    mtime: float


@dataclass
class ArchiveSet:
    stamp: str
    files: dict[int, ArchiveFile]

    @property
    def complete(self) -> bool:
        return all(n in self.files for n in range(1, LIVE_SLOT_COUNT + 1))

    @property
    def slots_present(self) -> list[int]:
        return sorted(self.files)


def list_archive_files() -> list[ArchiveFile]:
    """Lista solo PNG: agrupan los sets de selección TV (SVG viaja como hermano)."""
    items: list[ArchiveFile] = []
    for path in sorted(archive_dir().glob("wcg-g*.png"), key=lambda p: p.stat().st_mtime, reverse=True):
        parsed = parse_archive_name(path.name)
        if not parsed:
            continue
        slot, stamp, _ext = parsed
        st = path.stat()
        items.append(
            ArchiveFile(
                name=path.name,
                slot=slot,
                stamp=stamp,
                size=st.st_size,
                mtime=st.st_mtime,
            )
        )
    return items


def group_archive_sets(files: list[ArchiveFile] | None = None) -> list[ArchiveSet]:
    files = files if files is not None else list_archive_files()
    by_stamp: dict[str, dict[int, ArchiveFile]] = {}
    order: list[str] = []
    for item in files:
        if item.stamp not in by_stamp:
            by_stamp[item.stamp] = {}
            order.append(item.stamp)
        by_stamp[item.stamp][item.slot] = item
    return [ArchiveSet(stamp=stamp, files=by_stamp[stamp]) for stamp in order]


def live_status() -> list[dict]:
    db_status = db_backup_status()
    by_key = db_status.get("by_key") or {}
    rows = []
    for slot in range(1, LIVE_SLOT_COUNT + 1):
        variants = []
        for ext in LIVE_EXTS:
            name = LIVE_NAMES[ext][slot]
            # Rehidrata en silencio para que el admin muestre la verdad usable.
            ensure_live_on_disk(slot, ext)
            path = live_path(slot, ext)
            db_row = by_key.get((slot, ext))
            variants.append(
                {
                    "ext": ext,
                    "name": name,
                    "exists": path.is_file(),
                    "size": path.stat().st_size if path.is_file() else 0,
                    "url": f"/tv/{name}",
                    "db_backed": bool(db_row),
                    "db_updated": db_row.updated_at if db_row else None,
                }
            )
        rows.append(
            {
                "slot": slot,
                "name": LIVE_NAMES["png"][slot],
                "variants": variants,
                "exists": any(v["exists"] for v in variants),
                "png": variants[0],
                "svg": variants[1],
            }
        )
    return rows


def save_archive_upload(filename: str, raw: bytes, *, activate_live: bool = True) -> dict:
    """
    Guarda PNG o SVG con sello en archive/.
    Si activate_live=True, también actualiza media/tv/live/ + Postgres.
    """
    parsed = parse_archive_name(filename)
    if not parsed:
        raise ValueError(
            "Nombre inválido. Use: wcg-gN YY-MM HH-MM.png|.svg "
            "(N=1..4; también acepta YY-MM-DD)."
        )
    slot, stamp, ext = parsed
    dest = archive_dir() / filename
    dest.write_bytes(raw)
    live_name = None
    if activate_live:
        live_name = write_live_bytes(slot, ext, raw, stamp=stamp)
    return {
        "filename": filename,
        "slot": slot,
        "stamp": stamp,
        "ext": ext,
        "live": live_name,
    }


def promote_latest_complete_set() -> list[str] | None:
    """Si hay un set g1–g4 completo, copia el más reciente a live. None si no hay."""
    for aset in group_archive_sets():
        if aset.complete:
            names = [aset.files[n].name for n in range(1, LIVE_SLOT_COUNT + 1)]
            return copy_archives_to_live(names)
    return None


def copy_archives_to_live(filenames: list[str]) -> list[str]:
    """
    Copia PNG de archive → live + Postgres.
    Si existe el SVG hermano del mismo sello, también lo copia.
    """
    copied: list[str] = []
    seen_slots: set[int] = set()
    for name in filenames:
        parsed = parse_archive_name(name)
        if not parsed:
            raise ValueError(f"Nombre no permitido: {name}")
        slot, stamp, ext = parsed
        if ext != "png":
            raise ValueError(
                f"Seleccione PNG para activar en TV (inválido: {name})."
            )
        src = archive_dir() / name
        if not src.is_file():
            raise FileNotFoundError(f"No existe en archivo: {name}")
        if slot in seen_slots:
            raise ValueError(f"Seleccionó más de un archivo para wcg-g{slot}.")
        seen_slots.add(slot)
        raw = src.read_bytes()
        copied.append(write_live_bytes(slot, "png", raw, stamp=stamp))

        svg_name = sibling_archive_name(name, "svg")
        if svg_name:
            svg_src = archive_dir() / svg_name
            if svg_src.is_file():
                copied.append(
                    write_live_bytes(slot, "svg", svg_src.read_bytes(), stamp=stamp)
                )
    return copied


def delete_archives(filenames: list[str]) -> list[str]:
    """Borra los nombres dados; si es PNG, también borra el SVG hermano del mismo sello."""
    deleted: list[str] = []
    to_delete: list[str] = []
    for name in filenames:
        if not is_safe_archive_name(name):
            raise ValueError(f"Nombre no permitido: {name}")
        to_delete.append(name)
        sib = sibling_archive_name(name, "svg")
        if sib and sib not in to_delete:
            to_delete.append(sib)
    for name in to_delete:
        path = archive_dir() / name
        if path.is_file():
            path.unlink()
            deleted.append(name)
    return deleted


def _ops_user(user) -> bool:
    return can_access_ops(user)


@require_GET
def tv_live_png(request, name: str):
    """Sirve wcg-g1.png|.svg … wcg-g4.png|.svg sin autenticación (TV / capturador)."""
    parsed_live = parse_live_name(name)
    if not parsed_live:
        raise Http404("Archivo TV no encontrado.")
    slot, ext = parsed_live
    # No regenerar al servir /tv/*: el capturador consulta en bucle y volvería a
    # pisar export Plotly / tipografía unificada (matplotlib server-side).
    path = live_path(slot, ext)
    if not path.is_file() or path.stat().st_size == 0:
        # Disco vacío (redeploy): rehidratar desde Postgres.
        if not ensure_live_on_disk(slot, ext):
            try:
                promote_latest_complete_set()
            except Exception as exc:
                logger.warning("promote_latest_complete_set failed: %s", exc)
            if not ensure_live_on_disk(slot, ext) and not (
                path.is_file() and path.stat().st_size > 0
            ):
                raw = load_live_from_db(slot, ext)
                if not raw:
                    raise Http404("Aún no hay chart vivo para ese slot/formato.")
                content_type = "image/svg+xml" if ext == "svg" else "image/png"
                response = HttpResponse(raw, content_type=content_type)
                response["Cache-Control"] = "no-cache, no-store, must-revalidate"
                response["Pragma"] = "no-cache"
                return response
    content_type = "image/svg+xml" if ext == "svg" else "image/png"
    response = FileResponse(path.open("rb"), content_type=content_type)
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    try:
        from pgc.models import TvLiveChart

        row = TvLiveChart.objects.filter(slot=slot, ext=ext).only(
            "updated_at", "byte_size"
        ).first()
        if row and row.updated_at:
            response["Last-Modified"] = row.updated_at.strftime(
                "%a, %d %b %Y %H:%M:%S GMT"
            )
            response["ETag"] = f'"{slot}-{ext}-{row.byte_size}-{int(row.updated_at.timestamp())}"'
    except (OperationalError, ProgrammingError):
        pass
    return response


def _admin_preview_cache_path(source: Path) -> Path:
    st = source.stat()
    key = f"{source.name}-{st.st_mtime_ns}-{st.st_size}-w{ADMIN_PREVIEW_MAX_WIDTH}.jpg"
    return tv_root() / ".preview" / key


def _admin_png_preview_response(source: Path) -> HttpResponse:
    """JPEG reducido para la UI admin; las TVs siguen usando PNG/SVG completos."""
    if not source.is_file() or source.stat().st_size == 0:
        raise Http404("Archivo no encontrado.")
    cache = _admin_preview_cache_path(source)
    if cache.is_file():
        response = FileResponse(cache.open("rb"), content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=86400"
        return response
    try:
        from PIL import Image
    except ImportError:
        response = FileResponse(source.open("rb"), content_type="image/png")
        response["Cache-Control"] = "private, max-age=300"
        return response
    import io

    with Image.open(source) as im:
        im = im.convert("RGB")
        im.thumbnail(
            (ADMIN_PREVIEW_MAX_WIDTH, ADMIN_PREVIEW_MAX_WIDTH),
            Image.Resampling.LANCZOS,
        )
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=82, optimize=True)
        data = buf.getvalue()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)
    response = HttpResponse(data, content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=86400"
    return response


@login_required
@user_passes_test(_ops_user)
@require_GET
def tv_archive_png(request, name: str):
    if not is_safe_archive_name(name):
        raise Http404("Nombre inválido.")
    path = archive_dir() / name
    if not path.is_file():
        raise Http404("Archivo no encontrado.")
    parsed = parse_archive_name(name)
    content_type = "image/svg+xml" if parsed and parsed[2] == "svg" else "image/png"
    return FileResponse(path.open("rb"), content_type=content_type)


@login_required
@user_passes_test(_ops_user)
@require_GET
def tv_archive_preview(request, name: str):
    parsed = parse_archive_name(name)
    if not parsed or parsed[2] != "png":
        raise Http404("Solo vista previa PNG.")
    return _admin_png_preview_response(archive_dir() / name)


@login_required
@user_passes_test(_ops_user)
@require_GET
def tv_live_preview(request, slot: int):
    if slot not in range(1, LIVE_SLOT_COUNT + 1):
        raise Http404("Slot inválido.")
    if not ensure_live_on_disk(slot, "png"):
        raise Http404("Sin PNG vivo.")
    return _admin_png_preview_response(live_path(slot, "png"))


@login_required
@require_POST
def tv_charts_upload(request):
    """Recibe PNG/SVG desde Exportación 4 charts → archive/ (+ live/ si activate)."""
    uploaded = request.FILES.get("file") or request.FILES.get("png")
    if not uploaded:
        return JsonResponse({"ok": False, "error": "Falta archivo."}, status=400)
    filename = (uploaded.name or "").strip()
    filename = Path(filename).name
    activate = (request.POST.get("activate") or "1").strip() != "0"
    try:
        result = save_archive_upload(filename, uploaded.read(), activate_live=activate)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    except OSError as exc:
        return JsonResponse(
            {"ok": False, "error": f"No se pudo escribir en media/tv/: {exc}"},
            status=500,
        )
    return JsonResponse({"ok": True, **result})


@login_required
@user_passes_test(_ops_user)
def admin_tv_charts(request):
    period = parse_admin_period(request)

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        selected = [n.strip() for n in request.POST.getlist("files") if n.strip()]

        if action == "promote":
            if not selected:
                messages.error(request, "Seleccione al menos un archivo con sello.")
            else:
                try:
                    copied = copy_archives_to_live(selected)
                    messages.success(
                        request,
                        f"Copiado a TV: {len(copied)} archivo(s).",
                    )
                except (ValueError, FileNotFoundError) as exc:
                    messages.error(request, str(exc))
            return redirect("pgc:admin_tv_charts")

        if action == "delete":
            if not selected:
                messages.error(request, "Seleccione archivos archivados para borrar.")
            else:
                try:
                    deleted = delete_archives(selected)
                    if deleted:
                        messages.success(
                            request,
                            f"Borrados {len(deleted)} archivo(s) archivado(s) "
                            f"(PNG y SVG hermano si existía).",
                        )
                    else:
                        messages.info(request, "Nada que borrar.")
                except ValueError as exc:
                    messages.error(request, str(exc))
            return redirect("pgc:admin_tv_charts")

        if action == "regenerate_server":
            from pgc.tv_charts_generate import regenerate_tv_live_charts

            unlock = (request.POST.get("tv_unlock_token") or "").strip()
            result = regenerate_tv_live_charts(
                force=True, unlock_token=unlock
            )
            reason = result.get("reason", "")
            if result.get("ran"):
                messages.success(
                    request,
                    f"Regenerados desde servidor (matplotlib): "
                    f"{', '.join(result.get('files') or [])} · "
                    f"{result.get('range')} ({result.get('month_count')} meses).",
                )
            elif reason == "unlock_secret_not_configured":
                messages.error(
                    request,
                    "Regeneración servidor deshabilitada: configure "
                    "PGC_TV_CHARTS_UNLOCK_SECRET en Railway (solo usted).",
                )
            elif reason in ("unlock_token_invalid", "unlock_token_required"):
                messages.error(request, "Clave de regeneración incorrecta o vacía.")
            else:
                messages.warning(
                    request,
                    f"Sin regenerar: {reason or '?'}.",
                )
            return redirect("pgc:admin_tv_charts")

        if action == "promote_stamp":
            stamp = (request.POST.get("stamp") or "").strip()
            sets = {s.stamp: s for s in group_archive_sets()}
            aset = sets.get(stamp)
            if not aset or not aset.complete:
                messages.error(
                    request,
                    "Ese sello no tiene los 4 PNG (g1–g4). Seleccione un set completo.",
                )
            else:
                names = [aset.files[n].name for n in range(1, LIVE_SLOT_COUNT + 1)]
                try:
                    copied = copy_archives_to_live(names)
                    messages.success(
                        request,
                        f"Set «{stamp}» publicado en TV ({len(copied)} archivos).",
                    )
                except (ValueError, FileNotFoundError) as exc:
                    messages.error(request, str(exc))
            return redirect("pgc:admin_tv_charts")

        messages.error(request, "Acción no reconocida.")
        return redirect("pgc:admin_tv_charts")

    archive_sets = []
    for aset in group_archive_sets():
        slots = []
        for n in range(1, LIVE_SLOT_COUNT + 1):
            f = aset.files.get(n)
            svg_name = sibling_archive_name(f.name, "svg") if f else None
            svg_exists = bool(svg_name and (archive_dir() / svg_name).is_file())
            slots.append(
                {
                    "slot": n,
                    "file": f,
                    "name": f.name if f else None,
                    "svg_name": svg_name if svg_exists else None,
                    "svg_exists": svg_exists,
                    "preview_url": (
                        reverse("pgc:tv_archive_preview", kwargs={"name": f.name})
                        if f
                        else None
                    ),
                }
            )
        archive_sets.append(
            {
                "stamp": aset.stamp,
                "complete": aset.complete,
                "slots": slots,
            }
        )

    from pgc.chart_ytd_periods import resolve_ytd_ingresos_export_periods

    live_slots = live_status()
    db_status = db_backup_status()
    ytd_range = resolve_ytd_ingresos_export_periods()
    from pgc.tv_chart_security import (
        tv_policy_summary_es,
        tv_unlock_secret_configured,
    )

    context = {
        **admin_period_context(period),
        "live_slots": live_slots,
        "live_all_empty": not any(s["exists"] for s in live_slots),
        "archive_sets": archive_sets,
        "tv_db_backup": db_status,
        "supports_month_range": False,
        "tv_ytd_range": ytd_range,
        "tv_policy_summary": tv_policy_summary_es(),
        "tv_unlock_configured": tv_unlock_secret_configured(),
    }
    return render(request, "pgc/admin_tv_charts.html", context)
