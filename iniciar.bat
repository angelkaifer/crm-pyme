@echo off
REM Lanzador CRM Pyme (Windows, doble clic): crea el entorno, instala
REM dependencias, arranca el servidor en el puerto 8102 y abre el navegador.
REM Gasto 0 EUR: todo local, sin servicios externos.
setlocal
cd /d "%~dp0"
set CRM_PUERTO=8102

REM Elegir interprete: python, y si no existe, py.
set PY=python
python --version >nul 2>&1
if errorlevel 1 set PY=py
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo No se encontro Python. Instala Python 3.12 o superior desde https://www.python.org/downloads/
  echo y marca la casilla "Add python.exe to PATH" durante la instalacion.
  pause
  exit /b 1
)

if not exist .venv (
  echo Creando entorno virtual .venv ...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo No se pudo crear el entorno virtual.
    pause
    exit /b 1
  )
)

if not exist .env (
  if exist .env.example (
    echo Copiando .env.example a .env ...
    copy .env.example .env >nul
  )
)

echo Instalando dependencias ...
.venv\Scripts\python.exe -m pip install -q -e ".[dev]"
if errorlevel 1 (
  echo La instalacion fallo. Revisa el mensaje anterior.
  pause
  exit /b 1
)

echo.
echo CRM Pyme en http://127.0.0.1:8102/  (usuario demo: admin / admin1234)
echo Pulsa Ctrl+C en esta ventana para detener el servidor.
start "" /min cmd /c "timeout /t 2 /nobreak >nul && start "" "http://127.0.0.1:8102/""
.venv\Scripts\python.exe -m crm_pymes.main
pause
