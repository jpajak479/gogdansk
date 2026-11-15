#!/usr/bin/env bash
# Formatuje plik zmieniony przez agenta (ścieżka w JSON-ie na stdin, bezwzględna lub względna).
# Błędy formatowania nie blokują pracy.
root="$(cd "$(dirname "$0")/../.." && pwd)"
file=$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))' 2>/dev/null)
[ -n "$file" ] || exit 0
case "$file" in /*) ;; *) file="$root/$file" ;; esac
case "$file" in
  *.py) "$root/backend/.venv/bin/ruff" format "$file" >/dev/null 2>&1 ;;
  *.ts|*.tsx) "$root/frontend/node_modules/.bin/prettier" --write "$file" >/dev/null 2>&1 ;;
esac
exit 0
