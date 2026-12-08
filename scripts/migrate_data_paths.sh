#!/usr/bin/env bash
# Migra EEFF de ~/download/eeff → wcg4/data/eeff y enlaces de compatibilidad.
set -euo pipefail

WCG4="${WCG4:-$HOME/wc/wcg4}"
DOWNLOAD_EEFF="$HOME/download/eeff"
INTEG_OTROS="${INTEG_OTROS:-$HOME/wc/otros/integracion-eeff}"
APPLY=0
if [[ "${1:-}" == "--apply" ]]; then
  APPLY=1
fi

eeff_src="$WCG4/data/eeff/source"
eeff_work="$WCG4/data/eeff/work"
eeff_out="$WCG4/data/eeff/output"
legacy_work="$WCG4/dashboard/data/wcg/financiero"

run() {
  if [[ "$APPLY" == 1 ]]; then
    echo "+ $*"
    "$@"
  else
    echo "  $*"
  fi
}

echo "WCG4=$WCG4  APPLY=$APPLY"
echo ""
echo "Crear árbol EEFF bajo data/:"
run mkdir -p "$eeff_src" "$eeff_work" "$eeff_out"

if [[ -d "$DOWNLOAD_EEFF" && ! -L "$DOWNLOAD_EEFF" ]]; then
  echo ""
  echo "Copiar WC*.xlsx desde $DOWNLOAD_EEFF → $eeff_src"
  run rsync -a --ignore-existing "$DOWNLOAD_EEFF"/WC*.xlsx "$eeff_src/" 2>/dev/null || true
  if [[ -d "$DOWNLOAD_EEFF/other" ]]; then
    echo "Copiar other/ → $eeff_out"
    run rsync -a "$DOWNLOAD_EEFF/other/" "$eeff_out/"
  fi
  if [[ "$APPLY" == 1 ]]; then
    bak="$HOME/download/eeff.bak-$(date +%Y%m%d)"
    echo "Respaldo carpeta download: mv $DOWNLOAD_EEFF → $bak"
    mv "$DOWNLOAD_EEFF" "$bak"
    ln -sfn "$eeff_src" "$DOWNLOAD_EEFF"
    echo "Enlace: $DOWNLOAD_EEFF → $eeff_src"
  fi
elif [[ -L "$DOWNLOAD_EEFF" ]]; then
  echo "OK: $DOWNLOAD_EEFF ya es enlace."
else
  echo "Aviso: no existe $DOWNLOAD_EEFF (seguir con data/eeff/source)."
fi

# Oct 2026 en now → source si faltan en source
now="$WCG4/data/now"
if [[ -d "$now" ]]; then
  echo ""
  echo "Completar source con WC*-2610 de data/now si faltan:"
  for f in "$now"/WC*.xlsx; do
    [[ -f "$f" ]] || continue
    base=$(basename "$f")
    if [[ ! -f "$eeff_src/$base" ]]; then
      run cp -n "$f" "$eeff_src/$base"
    fi
  done
fi

ref_mod5="$WCG4/data/ref/wc-mod5c.xlsx"
if [[ -f "$ref_mod5" && ! -f "$eeff_work/wc-mod5c.xlsx" ]]; then
  echo ""
  echo "Enlazar historial wc-mod5c en work:"
  if [[ "$APPLY" == 1 ]]; then
    ln -sfn "$ref_mod5" "$eeff_work/wc-mod5c.xlsx"
  else
    echo "  ln -sfn $ref_mod5 $eeff_work/wc-mod5c.xlsx"
  fi
fi

if [[ -d "$legacy_work" ]] && [[ "$(ls -A "$legacy_work" 2>/dev/null || true)" ]]; then
  echo ""
  echo "Mover trabajo legacy $legacy_work → $eeff_work"
  run rsync -a "$legacy_work/" "$eeff_work/"
fi

if [[ ! -e "$WCG4/integracion-eeff" && -d "$INTEG_OTROS" ]]; then
  echo ""
  echo "Enlace integracion-eeff:"
  run ln -sfn "$INTEG_OTROS" "$WCG4/integracion-eeff"
fi

if [[ "$APPLY" == 0 ]]; then
  echo ""
  echo "Dry-run. Para ejecutar: $0 --apply"
else
  echo ""
  echo "Listo. Prueba:"
  echo "  cd $WCG4/dashboard && python manage.py refresh_estados_financieros --override-from 2610"
fi