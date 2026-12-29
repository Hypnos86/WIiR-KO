#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "Ta paczka wymaga Linuksa x86_64." >&2
  exit 1
fi
glibc_version="$(getconf GNU_LIBC_VERSION | awk '{print $2}')"
if [[ "$(printf '%s\n' 2.28 "$glibc_version" | sort -V | head -n 1)" != "2.28" ]]; then
  echo "Ta paczka wymaga glibc 2.28 lub nowszej (wykryto $glibc_version)." >&2
  exit 1
fi
if [[ -d .venv && ! -x .venv/bin/python ]]; then
  echo "W katalogu .venv jest środowisko z innego systemu. Przenieś je poza projekt i uruchom skrypt ponownie." >&2
  exit 1
fi
if [[ ! -f PoliceUnitsMaintenanceCards/.env ]]; then
  echo "Utwórz PoliceUnitsMaintenanceCards/.env z SECRET_KEY i ALLOWED_HOSTS przed instalacją." >&2
  exit 1
fi

runtime_archive='cpython-3.13.18+20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'
runtime_files="$project_dir/deployment/offline/python"
wheel_files="$project_dir/deployment/offline/wheels"
runtime_dir="$project_dir/deployment/runtime"

(
  cd "$runtime_files"
  sha256sum -c python.sha256
)
(
  cd "$wheel_files"
  sha256sum -c SHA256SUMS
)
if [[ ! -x "$runtime_dir/python/bin/python3.13" ]]; then
  mkdir -p "$runtime_dir"
  tar -xzf "$runtime_files/$runtime_archive" -C "$runtime_dir"
fi
runtime_python="$runtime_dir/python/bin/python3.13"
"$runtime_python" -c 'import ssl, sqlite3, sys; assert sys.version_info[:2] == (3, 13); print(sys.version.split()[0], ssl.OPENSSL_VERSION, sqlite3.sqlite_version)'

"$runtime_python" -m venv .venv
.venv/bin/python -m pip install --no-index --find-links "$wheel_files" -r requirements-linux.txt
.venv/bin/python -m pip check
.venv/bin/python manage.py check
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py init_data
.venv/bin/python manage.py collectstatic --noinput

echo 'Instalacja zakończona. Uruchom Gunicorn i skonfiguruj Nginx zgodnie z README.md.'
