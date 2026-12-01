"""Catálogo de rutinas del Centro de operaciones (textos de ayuda ☁)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OpsRoutine:
    id: str
    title: str
    summary: str
    help: str
    group: str


def _r(id: str, title: str, summary: str, help: str, group: str) -> OpsRoutine:
    return OpsRoutine(id=id, title=title, summary=summary, help=help, group=group)


OPS_ROUTINES: dict[str, OpsRoutine] = {
    r.id: r
    for r in (
        _r(
            "monthly",
            "Tablero mensual",
            "Ruta del mes: cargas, metas, recálculo y revisión.",
            "Punto de partida del cierre. Sube archivos por bloque (ingresos, clientes, "
            "venta cruzada), revisa el checklist y lanza «Recalcular período» antes de publicar. "
            "Los pendientes del sistema se listan en el botón «Pendientes».",
            "pgc",
        ),
        _r(
            "ingresos_year",
            "Ingresos (año completo)",
            "Matriz anual de comisiones, presupuesto GTQ y tipos de cambio.",
            "Captura o corrige comisiones por UNE y mes. El presupuesto en quetzales alimenta "
            "reportes; la ejecución mensual debe venir de import_ingresos (Factoraje/Leasing), "
            "no del Excel Objetivos.",
            "pgc",
        ),
        _r(
            "requirements_year",
            "Requerimientos (año)",
            "Cumplimiento mensual de respuesta a requerimientos por UNE.",
            "Registre si cada UNE cumplió la respuesta a requerimientos del mes. "
            "No use la hoja Excel Objetivos para esto en producción.",
            "pgc",
        ),
        _r(
            "manual",
            "Edición manual",
            "Ajustes puntuales: metas, resultados y notas del período.",
            "Corrija una celda sin reimportar todo el archivo. Todo queda en bitácora. "
            "Úsalo después de validar en tablero o verifica.csv.",
            "pgc",
        ),
        _r(
            "clients_browse",
            "Clientes nuevos (registros)",
            "Detalle fila a fila de clientes nuevos importados.",
            "Consulte y filtre lo cargado con import_clientes_nuevos. "
            "Los conteos alimentan la métrica CLIENTES_NUEVOS del tablero.",
            "pgc",
        ),
        _r(
            "clients_une",
            "Clientes nuevos (por UNE)",
            "Totales por unidad de negocio en el período.",
            "Vista agregada para contrastar con metas y con el Excel de validación.",
            "pgc",
        ),
        _r(
            "log",
            "Bitácora del período",
            "Historial de acciones en el mes seleccionado.",
            "Quién importó, editó o recalculó y cuándo. Útil para auditoría interna.",
            "pgc",
        ),
        _r(
            "tv_charts",
            "Gráficas para TV",
            "PNG de ingresos y serie para pantallas.",
            "Genera o actualiza gráficos mostrados en TV. Depende de datos PGC ya recalculados.",
            "pgc",
        ),
        _r(
            "import_hub",
            "Importación general",
            "Subida única con detección automática de tipo.",
            "Arrastre CSV/XLSX: el sistema detecta clientes nuevos, VC, inversiones, CRM, PGO, etc. "
            "Si hay duda, elija el tipo manualmente y vuelva a subir.",
            "import",
        ),
        _r(
            "duplicates",
            "Revisar duplicados",
            "Posibles filas repetidas tras cargas.",
            "Elimine duplicados antes de recalcular para no inflar conteos.",
            "import",
        ),
        _r(
            "import_audit",
            "Auditoría de importaciones",
            "Quién importó qué archivo y si fue exitoso.",
            "Trazabilidad operativa; no sustituye verifica.csv ni el validador Excel.",
            "import",
        ),
        _r(
            "data_audit",
            "Auditoría de datos",
            "Cobertura del repositorio data/ vs eventos.",
            "Compruebe que los archivos esperados existen y que los hooks de auditoría registraron la carga.",
            "import",
        ),
        _r(
            "export_verifica",
            "Exportar verifica.csv",
            "Descarga operativa alineada a plantilla verifica (modo2).",
            "Úselo para cuadrar contra su libro; no importa puntos del Excel a la base.",
            "import",
        ),
        _r(
            "estado",
            "Estado del sistema",
            "Salud resumida de módulos y datos.",
            "Vista rápida antes de un cierre de mes.",
            "system",
        ),
        _r(
            "ayuda",
            "Guía de uso",
            "Documentación orientada al operador.",
            "Enlaces y pasos del flujo WCG.",
            "system",
        ),
        _r(
            "django_admin",
            "Soporte técnico (Django)",
            "Admin avanzado de modelos.",
            "Solo superusuarios: tablas, configuraciones, emergencias.",
            "system",
        ),
        _r(
            "gerencia_config",
            "Ajustes de interpretación",
            "Parámetros del centro gerencial.",
            "Escenarios y lecturas; no modifica el ledger PGC.",
            "gerencia",
        ),
    )
}


def routine_help(link_id: str) -> str | None:
    row = OPS_ROUTINES.get(link_id)
    return row.help if row else None


def routine_summary(link_id: str) -> str | None:
    row = OPS_ROUTINES.get(link_id)
    return row.summary if row else None