# Registro de auditoría: truncamiento vs presentación (wcg.lol)

**Fecha:** 2026-12-01  
**Repo:** `dashboard/` (producción wcg.lol)  
**Objetivo del operador:** ningún recorte de decimales dentro del **cálculo o almacenamiento lógico**; el truncamiento/redondeo visual solo en **capa de presentación** (reportes, HTML, CSV, Excel). El motor conserva `Decimal` con la precisión del campo al persistir.

**Política adoptada (resumen):**

| Capa | Mecanismo | ¿Permitido? |
|------|-----------|-------------|
| Cálculo / scoring / agregados | `Decimal` sin `quantize` intermedio | **Sí (obligatorio)** |
| Escritura en `DecimalField` | `quantize_store` (6 dec montos; ORM acota puntos a 4 dec) | **Sí** — límite del modelo, no “reporte” |
| HTML / CSV / logs / validación visual | `core.number_format`, `core.templatetags.wcg_format`, `core.presentation_precision` | **Sí** |
| Comparaciones tolerantes | `money_equal` | **Sí** |

**Referencia histórica:** `docs/precision-and-audit-scope-20261118.md`, `docs/PRECISION-AUDIT-COMPLETION-20261118.md`.

---

## Cambios aplicados en este barrido (2026-12-01)

### 1. Política y utilidades

| Archivo | Estatus anterior | Qué se hizo | Estatus nuevo |
|---------|------------------|-------------|---------------|
| `core/money_precision.py` | `quantize_store` sin política escrita | Docstring de política WCG | Límite de campo documentado |
| `core/presentation_precision.py` | *(no existía)* | `format_amount`, `format_whole_number` solo para salida | Punto único de formato “reporte” reutilizable |

### 2. PGC — scoring (afectaba **datos almacenados**)

| Archivo | Estatus anterior | Qué se hizo | Estatus nuevo |
|---------|------------------|-------------|---------------|
| `pgc/objetivos_scoring.py` | Puntos proporcionales con `quantize(0.01)`; ingresos con `quantize_store` en meta/ejecutado **antes** de la proporción | Eliminado `POINTS_QUANTIZE`; `pts = full * ratio`; ingresos usa miles USD completos sin `quantize_store` en el pipeline | Puntos con hasta 4 dec al guardar en `MonthlyMetricScore` |
| `core/management/commands/recalc_pgc.py` | Modo1 ingresos: `quantize_store` luego `>=` | `money_equal` + comparación directa en `Decimal` | Cumplimiento modo1 sin recorte previo |

### 3. PGO — agregados operativos

| Archivo | Estatus anterior | Qué se hizo | Estatus nuevo |
|---------|------------------|-------------|---------------|
| `pgo/periodo.py` | Horas con `round(..., 2)`; SLA % con `quantize(0.01)` antes de `update_or_create` | Horas y SLA como `Decimal` completo; ORM acota a `decimal_places` del modelo | Cálculo interno sin recorte explícito |
| `apps/pgo/imports/tickets.py` | Duración import con `quantize(0.01)` | Duración en horas sin quantize en import | Valor completo al crear ticket |
| `reports/services/pgo_results.py` | `round(..., 2)` para columna “Horas ciclo” en export | `Decimal` para comparar SLA; cadena de presentación sin redondear el dato de negocio | Solo formato de celda en reporte |

### 4. PGC — export verifica (solo lectura BD)

| Archivo | Estatus anterior | Qué se hizo | Estatus nuevo |
|---------|------------------|-------------|---------------|
| `pgc/verifica_export.py` | `quantize(1)` en miles→USD para columnas E/F | `_ingresos_exec_usd_full` sin quantize; enteros vía `format_whole_number` al armar CSV | Agregados WCG usan suma con precisión completa; CSV muestra enteros |

---

## Inventario por módulo (estatus tras auditoría)

Leyenda de **clasificación**:

- **STORE** — `quantize_store` al importar o guardar (aceptable).
- **PRESENT** — solo reporte/UI/export.
- **CALC-FIXED** — corregido en este barrido.
- **DEFER** — pendiente o fuera de ledger (legacy / escenario).

### PGC

| Ubicación | Clasificación | Estatus anterior | Estatus nuevo |
|-----------|---------------|------------------|---------------|
| `pgc/objetivos_scoring.py` — `proportional_points` | CALC-FIXED | 2 dec antes de guardar score | Sin quantize |
| `pgc/objetivos_scoring.py` — `_ingresos_vs_meta_inputs` | CALC-FIXED | 6 dec forzados en cálculo | Decimales completos |
| `pgc/income_conversion.py` — `gtq_*`, normalización | STORE | quantize 6 dec en cada conversión | Sin cambio; acotación al persistir `measured_value` / `source_value` (6 dec). *Fase 2 opcional:* funciones `*_raw` + quantize solo en `.save()` |
| `pgc/investment_ingresos.py` — `_decimal_or_none` | STORE | `quantize_store` al leer AP/PG | Aceptable en límite de campo |
| `pgc/management/import_pgc_metas.py`, `import_pgc_objetivos.py` | STORE | `quantize_store` en celdas TSV | Sin cambio |
| `pgc/management/import_pgc_objetivos.py` — `_points_int` | STORE | puntos enteros en `MonthlyMetricResult` (modelo `PositiveIntegerField`) | Diferido: migrar modelo si se requieren puntos decimales en result legacy |
| `pgc/views.py` — reporte ingresos anual / Insurance 3 dec | PRESENT | quantize en filas de plantilla | Sin cambio de código; **solo presentación** (no escribe BD). Refactor sugerido: mover a `presentation_precision` |
| `pgc/verifica_export.py` — `_fmt_num`, GTQ auxiliar | PRESENT / STORE | mezcla formato y conversión | Export corregido; `_fmt_num` sigue siendo formato CSV |
| `pgc/tv_charts_generate.py` | — | sin quantize en serie | OK |

### Imports / Core

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `imports/.../import_clientes_nuevos.py` | STORE | `quantize_store` en `amount` |
| `imports/.../recalc_investment_ingresos_from_new_clients.py` | STORE | total USD al guardar métrica |
| `core/services/column_map.py` — `pick_money_decimal` | STORE | parse CSV → 6 dec |
| `core/number_format.py`, `templatetags/wcg_format.py` | PRESENT | filtros `wcg_amount`, `wcg_miles` |

### PGO

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `pgo/periodo.py` | CALC-FIXED | ver arriba |
| `pgo/scorecard_cache.py` | STORE | celdas caché `Decimal(6)` |
| `pgo/models.py` | — | SLA 2 dec en esquema; ORM redondea al guardar |
| `apps/pgo/services.py` — `_q2` | DEFER | legacy wcgone; quantize 0.01 en scoring PGO paralelo |
| `reports/services/pgo_results.py` | CALC-FIXED | export tickets |

### Risk

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `risk/services.py` | STORE | `pick_money_decimal` / 6 dec en import |
| `risk/evaluacion/portfolio.py` | PRESENT | `round` en KPIs dashboard Altman (no ledger) |
| `risk/financiero/reports.py` | PRESENT | revisar al tocar reportes; sin cambio en este barrido |

### Gerencia

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `gerencia/calc/*.py`, `nov2026.py` | DEFER | escenarios what-if con `FloatField` / `round` en JSON de vista; **no ledger PGC** |
| `gerencia/models.py` | — | 8× `FloatField` tasas |

### Reports

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `reports/services/common.py` | PRESENT | % cambio con 1 dec en texto |

### Herramientas / fuera de prod

| Ubicación | Clasificación | Notas |
|-----------|---------------|-------|
| `tools/pgc/validate_ejecucion_excel.py` | PRESENT | tolerancias comparación Excel |
| `scripts/build_investment_reconciliation_workbook.py` | PRESENT | libro local |
| `scripts/compare_verifica_prod.py` | PRESENT | tolerancias diff |

---

## Procedimientos operativos (referencia)

| Procedimiento | ¿Truncaba al calcular? | Estatus |
|---------------|------------------------|---------|
| `recalc_pgc` modo2 (objetivos) | Sí (puntos 2 dec; ingresos 6 dec en ratio) | **Reparado** en scoring; requiere `recalc_pgc --year Y --month M --mode modo2` tras deploy |
| `recalc_pgc` modo1 ingresos | Sí (`quantize_store` antes de `>=`) | **Reparado** |
| `import_pgc_metas` / `import_pgc_objetivos` | Solo al persistir celdas | **OK** (STORE) |
| `income_conversion` backfill ingresos | quantize en conversión GTQ→USD | **STORE**; no trunca a 3 dec en scoring |
| `recalc_investment_ingresos_from_new_clients` | quantize al escribir total | **OK** |
| `import_clientes_nuevos` | quantize amount | **OK** |
| Export **verifica.csv** (`pgc:export_verifica_csv`) | Sí (enteros en comisiones) | **Reparado** suma interna; formato en CSV |
| Tablero **Ingresos vs meta** (`pgc/views.py`) | No escribe BD; quantize en filas | **PRESENT** |
| `recalculate_pgo_periodos` | Sí (horas/SLA) | **Reparado**; correr tras deploy si se usan KPI PGO |
| PGO export tickets (`reports`) | `round` horas | **Reparado** |

---

## Verificación recomendada

```bash
cd dashboard
.venv/bin/python manage.py test core.tests_money_precision pgc.tests.ObjetivosScoringTests -v1
```

Tras deploy en Railway Console:

```bash
for m in $(seq 1 12); do
  .venv/bin/python manage.py recalc_pgc --year 2026 --month $m --mode modo2
done
```

Exportar `verifica.csv` y contrastar con plantilla; puntos CN/VC/ingresos pueden diferir en el 3.er decimal respecto al Excel si la hoja truncaba antes del total.

---

## Pendiente (fase 2, no bloqueante)

1. **`income_conversion`:** funciones de conversión sin quantize + `quantize_store` únicamente en asignación a `MonthlyMetricResult`.
2. **`pgc/views.py`:** sustituir `quantize` inline por `format_amount` / filtros sin mutar `Decimal` de trabajo.
3. **`MonthlyMetricResult.points_awarded`:** `PositiveIntegerField` fuerza enteros en capa legacy; alinear con `MonthlyMetricScore` (4 dec) si el operador lo pide.
4. **`apps/pgo/*`:** migrar o aislar legacy; eliminar `_q2` en cálculos si se activan rutas wcgone.
5. **Gerencia:** opcional migración `FloatField` → `DecimalField` si escenarios deben ser auditables con misma política.

---

## Archivo de registro

**Nombre:** `precision-truncation-registry-20261201.md`  
**Ubicación:** `dashboard/docs/precision-truncation-registry-20261201.md`