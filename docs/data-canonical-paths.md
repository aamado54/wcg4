# Dónde viven los datos (una sola verdad)

## Regla corta

| Qué | Ruta canónica | No usar |
|-----|---------------|---------|
| Operación mensual PGC/PGO/GER | `~/wc/wcg4/data/` | Copias sueltas en `~/download` |
| Bandeja del mes | `data/now/` | — |
| Archivo por mes (layout) | `data/1-pgc/`, `data/2-pgo/`, `data/3-ger/…` | — |
| EEFF entrada (WC*-ER/BG) | `data/eeff/source/` | `~/download/eeff/` (legado) |
| EEFF trabajo (wcout, JSON temp) | `data/eeff/work/` | `dashboard/data/wcg/financiero/` |
| EEFF salida revisión + **0 BOLAS** | `data/eeff/output/` (`estados_financieros_tabla.xlsx`, **`0bolas.xlsx`**) | `~/download/eeff/other/` |
| Kit integración (wcsource, merge-base) | `~/wc/wcg4/integracion-eeff/` → enlace a `~/wc/otros/integracion-eeff` | — |
| JSON que lee wcg.lol (gerencia) | `dashboard/risk/financiero/seed/` (en git) | — |
| Código Django | `~/wc/wcg4/dashboard/` | — |

El código oficial usa `repo_data_root()` → **`wcg4/data`**, no `dashboard/data`.

`dashboard/data/` solo quedó como resto histórico (p. ej. JSON de recuperación PGC1). **No** guardar ahí datos nuevos.

## Por qué había “dos data”

1. **`wcg4/data`** (~285 MB): inventario real (`now`, `1-pgc`, `done`, …). Es lo que usan imports, auditoría y scripts con ruta absoluta `/home/caa/wc/wcg4/data`.

2. **`dashboard/data`**: casi vacío; el pipeline EEFF escribía en `dashboard/data/wcg/financiero/` por configuración vieja. No es una segunda copia del archivo mensual.

3. **`~/download/eeff`**: copia histórica de Excels EEFF; el pipeline la tenía hardcodeada. Los BG/ER de oct 2026 ya están también en `data/now/`.

## Migración (una vez, en Penguin)

```bash
cd ~/wc/wcg4/dashboard
chmod +x scripts/migrate_data_paths.sh
bash scripts/migrate_data_paths.sh          # muestra qué haría
bash scripts/migrate_data_paths.sh --apply  # ejecuta mv + enlaces
```

Después:

```bash
cd ~/wc/wcg4/dashboard
source ../.venv/bin/activate   # o tu venv
python manage.py refresh_estados_financieros --override-from 2610
```

Comprueba `data/eeff/output/` y luego commit de `risk/financiero/seed/*.json` si cuadra gerencia.

## Duplicados `data/now` vs `../data/now` en comandos

Algunos management commands prueban **dos rutas relativas** al cwd (`dashboard/`) por compatibilidad. Ambas apuntan al **mismo árbol** `wcg4/data/now` si trabajas desde `dashboard/`. No hay que mantener dos carpetas; ejecuta siempre desde `~/wc/wcg4/dashboard`.

## Limpieza futura (cuando todo pase)

- Borrar `~/download/eeff.bak-*` tras validar el enlace.
- Mover `dashboard/data/pgc1_pgc_data_RECOVERED_PARTIAL.json` a `data/done/` si ya no lo necesitas abierto.
- Alinear nombres `1-pgc` vs doc `pgc/` cuando toque una pasada de `apply_data_layout_moves` (política en `docs/data-layout.md`).