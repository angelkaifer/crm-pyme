#!/bin/sh
# Lanzador CRM Pyme (Linux/macOS): crea el entorno, instala dependencias,
# arranca el servidor en el puerto 8102 y abre el navegador.
# Gasto 0 EUR: todo local, sin servicios externos.
set -eu
cd "$(dirname "$0")"
export CRM_PUERTO=8102

if ! command -v python3 >/dev/null 2>&1; then
  echo "No se encontró python3. Instala Python 3.12 o superior."
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creando entorno virtual .venv ..."
  python3 -m venv .venv
fi

if [ ! -f .env ] && [ -f .env.example ]; then
  echo "Copiando .env.example a .env ..."
  cp .env.example .env
fi

echo "Instalando dependencias ..."
.venv/bin/python -m pip install -q -e ".[dev]"

echo
echo "CRM Pyme en http://127.0.0.1:8102/  (usuario demo: admin / admin1234)"
echo "Pulsa Ctrl+C para detener el servidor."
if command -v xdg-open >/dev/null 2>&1; then
  (sleep 2 && xdg-open "http://127.0.0.1:8102/") &
elif command -v open >/dev/null 2>&1; then
  (sleep 2 && open "http://127.0.0.1:8102/") &
fi
.venv/bin/python -m crm_pymes.main
