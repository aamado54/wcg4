"""Limpia datos que alimentan alertas «Pendientes» (legacy Objetivos, presupuesto GTQ)."""

from __future__ import annotations

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from pgc.models import PGCPlan
from pgc.admin_recalc import run_smart_recalc_all
from pgc.ops_data_repair import (
    backfill_ingresos_presupuesto_gtq,
    delete_excel_objetivos_requirements,
    retire_objetivos_import_notes,
)


class Command(BaseCommand):
    help = (
        "1) clear_operational_fiction_from_objetivos (VC/MRC Excel). "
        "2) Retira notas «Importado desde Objetivos» en resultados. "
        "3) Rellena presupuesto_gtq en metas de ingresos desde meta miles×1000."
    )

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, required=True)
        parser.add_argument(
            "--months",
            type=str,
            default="1-12",
            help="Meses: 1,2,8 o 1-12",
        )
        parser.add_argument(
            "--skip-fiction",
            action="store_true",
            help="No ejecutar clear_operational_fiction_from_objetivos.",
        )
        parser.add_argument(
            "--skip-notes",
            action="store_true",
            help="No retirar marcas Objetivos en calculation_note.",
        )
        parser.add_argument(
            "--skip-presupuesto",
            action="store_true",
            help="No derivar presupuesto_gtq.",
        )
        parser.add_argument(
            "--skip-excel-reqs",
            action="store_true",
            help="No borrar ManualRequirementsCompliance «Excel Objetivos».",
        )
        parser.add_argument(
            "--smart-recalc",
            action="store_true",
            help="Tras reparar datos, ejecutar recálculo inteligente global.",
        )
        parser.add_argument(
            "--no-recalc",
            action="store_true",
            help="No recalc_pgc tras limpieza de ficción operativa.",
        )
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        year = options["year"]
        months = self._parse_months(options["months"])
        try:
            plan = PGCPlan.objects.get(year=year)
        except PGCPlan.DoesNotExist as exc:
            raise CommandError(f"No existe PGCPlan para {year}") from exc

        if options["dry_run"]:
            self.stdout.write(
                f"DRY-RUN {year} meses={months}: "
                f"fiction=not {options['skip_fiction']}, "
                f"notes=not {options['skip_notes']}, "
                f"presupuesto=not {options['skip_presupuesto']}"
            )
            return

        if not options["skip_fiction"]:
            month_csv = ",".join(str(m) for m in months)
            fiction_kw: dict = {"year": year, "months": month_csv}
            if options["no_recalc"]:
                fiction_kw["no_recalc"] = True
            call_command("clear_operational_fiction_from_objetivos", **fiction_kw)

        if not options["skip_notes"]:
            n = retire_objetivos_import_notes(plan, year, months)
            self.stdout.write(self.style.SUCCESS(f"Notas Objetivos retiradas: {n} fila(s)."))

        if not options["skip_presupuesto"]:
            n = backfill_ingresos_presupuesto_gtq(plan, year, months)
            self.stdout.write(
                self.style.SUCCESS(f"presupuesto_gtq derivado: {n} meta(s).")
            )

        if not options["skip_excel_reqs"]:
            n = delete_excel_objetivos_requirements(plan, year, months)
            self.stdout.write(
                self.style.SUCCESS(f"MRC «Excel Objetivos» eliminados: {n}.")
            )

        if options["smart_recalc"]:
            result = run_smart_recalc_all(force_all=False)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Recálculo inteligente: períodos={result['periods_processed']}, "
                    f"ran={result['ran']}"
                )
            )

        self.stdout.write(self.style.SUCCESS("repair_ops_pending_data listo."))

    def _parse_months(self, raw: str) -> list[int]:
        out: list[int] = []
        for part in raw.replace(" ", "").split(","):
            if not part:
                continue
            if "-" in part:
                a, b = part.split("-", 1)
                try:
                    lo, hi = int(a), int(b)
                except ValueError as exc:
                    raise CommandError(f"Rango inválido: {part!r}") from exc
                if lo > hi:
                    lo, hi = hi, lo
                out.extend(range(lo, hi + 1))
            else:
                try:
                    out.append(int(part))
                except ValueError as exc:
                    raise CommandError(f"Mes inválido: {part!r}") from exc
        out = sorted({m for m in out if 1 <= m <= 12})
        if not out:
            raise CommandError("Indique al menos un mes válido")
        return out