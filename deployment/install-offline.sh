#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo 'Pakiet wymaga systemu x86_64.' >&2
  exit 1
fi

if [[ ! -f /etc/os-release ]]; then
  echo 'Nie można ustalić wersji systemu.' >&2
  exit 1
fi
. /etc/os-release
if [[ "$ID" != 'ubuntu' || "$VERSION_ID" != '22.04' ]]; then
  echo "Pakiet przygotowano dla Ubuntu 22.04 x86_64, wykryto: ${PRETTY_NAME:-$ID}." >&2
  exit 1
fi

python_bin="$(command -v python3.10 || true)"
if [[ -z "$python_bin" ]]; then
  echo 'Brak python3.10 w systemie. Sprawdź /usr/bin/python3.10 na serwerze.' >&2
  exit 1
fi
"$python_bin" -c 'import sys; assert sys.version_info[:2] == (3, 10), sys.version'

if [[ ! -f PoliceUnitsMaintenanceCards/.env ]]; then
  echo 'Utwórz PoliceUnitsMaintenanceCards/.env z SECRET_KEY i ALLOWED_HOSTS.' >&2
  exit 1
fi

wheel_dir="$project_dir/deployment/offline/wheels-py310"
(
  cd "$wheel_dir"
  sha256sum -c SHA256SUMS
)

runtime_venv="$project_dir/.venv-runtime"
if [[ -f "$runtime_venv/pyvenv.cfg" ]] && ! grep -Eq '^version = 3\.10\.' "$runtime_venv/pyvenv.cfg"; then
  echo 'Istniejące .venv-runtime używa innej wersji Pythona. Przenieś je poza projekt przed instalacją.' >&2
  exit 1
fi
if ! "$python_bin" -m venv --clear "$runtime_venv"; then
  echo 'Nie udało się utworzyć .venv-runtime. Sprawdź dostępność modułu venv dla Python 3.10.' >&2
  exit 1
fi
env_python="$runtime_venv/bin/python"
"$env_python" -m pip install --no-cache-dir --no-index --find-links "$wheel_dir" -r requirements-linux.txt
"$env_python" -m pip check
"$env_python" manage.py check

db_file="$("$env_python" - <<'PY'
import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'PoliceUnitsMaintenanceCards.settings')
from django.conf import settings

database = settings.DATABASES['default']
if database['ENGINE'] != 'django.db.backends.sqlite3':
    raise SystemExit('Instalator obsługuje kopię zapasową tylko dla SQLite.')
print(database['NAME'])
PY
)"
if [[ -f "$db_file" ]]; then
  backup_dir="$project_dir/deployment/backups"
  mkdir -p "$backup_dir"
  backup_file="$backup_dir/db-$(date -u +%Y%m%dT%H%M%SZ)-$$.sqlite3"
  DB_SOURCE="$db_file" DB_BACKUP="$backup_file" "$env_python" - <<'PY'
import os
import sqlite3

source = sqlite3.connect(f"file:{os.environ['DB_SOURCE']}?mode=ro", uri=True)
target = sqlite3.connect(os.environ['DB_BACKUP'])
try:
    source.backup(target)
finally:
    target.close()
    source.close()
PY
  echo "Kopia bazy: $backup_file"
fi

"$env_python" manage.py migrate --noinput
"$env_python" manage.py init_data
"$env_python" manage.py collectstatic --noinput

echo 'Instalacja zakończona. Uruchom Gunicorn i Nginx zgodnie z README.md.'
