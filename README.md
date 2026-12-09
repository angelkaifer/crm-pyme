# CRM Pyme

CRM con presupuestos y facturación para pymes: clientes, leads con estado
y asesor asignado, presupuestos con líneas e IVA, facturas numeradas,
cobros, panel con totales, búsqueda y filtros, y exportación CSV.

## Probar con interfaz

1. Clona el repositorio (o descarga el código) y entra en la carpeta.
2. Haz doble clic en `iniciar.bat` (Windows) o ejecuta `./iniciar.sh` (Linux/macOS).
3. Se abre el navegador en http://127.0.0.1:8102/ — entra con el usuario
   demo `admin` y la contraseña `admin1234`.

El lanzador crea el entorno virtual, instala las dependencias y siembra
datos de demo (5 clientes, 6 leads, 3 presupuestos y 2 facturas) la
primera vez que arranca con la base vacía. Para detenerlo, pulsa Ctrl+C
en la ventana del servidor.

## Qué hace

- **Clientes:** alta, búsqueda por nombre o email, email único.
- **Leads:** estados `nuevo → contactado → propuesta → ganado / perdido`,
  con transiciones controladas y filtro por estado. Cada lead puede tener
  un **asesor** asignado y una **próxima fecha de seguimiento** (ambos
  opcionales); el filtro `?asesor=<nombre>` muestra la cartera propia de
  cada comercial, y sin filtro se ve la cartera completa.
- **Seguimientos:** `GET /api/seguimientos?dias=7` devuelve los
  seguimientos **vencidos** (fecha pasada y lead aún abierto) y los
  **próximos** dentro de los próximos N días, ordenados por fecha e
  indicando el asesor de cada uno. Los leads ganados o perdidos no
  necesitan seguimiento y no aparecen.
- **Presupuestos:** líneas con cantidad, precio sin IVA y tipo de IVA
  (0, 4, 10 o 21 %). Totales calculados con `Decimal` y redondeo a céntimos
  (HALF_UP). Estados `borrador / enviado / aceptado / rechazado / caducado`.
  **Versión imprimible:** `GET /api/presupuestos/{id}/imprimir` devuelve
  HTML listo para imprimir o guardar como PDF desde el navegador, con
  datos de la empresa, cliente, líneas, base, IVA y total. Sin
  dependencias de PDF.
- **Facturas:** numeración secuencial `AAAA-NNNN`, generadas desde un
  presupuesto aceptado, con los mismos totales.
- **Cobros:** registro parcial o total; el estado pasa de `pendiente` a
  `parcial` y a `pagada`. Nunca se puede cobrar por encima del pendiente.
- **Panel:** ventas del mes, pendiente de cobro, número de facturas,
  clientes y leads, y conversión de leads.
- **Exportación:** facturas en CSV (`/api/exportar/facturas.csv`).
- **Web:** interfaz sencilla en HTML/CSS/JS servida por la propia API,
  sin build de Node.

## Stack y arquitectura

Python 3.12+, FastAPI, SQLAlchemy Core 2.0, Pydantic, pytest, ruff.
SQLite por defecto (demo y tests); Postgres con `CRM_DATABASE_URL`.

```
src/crm_pymes/
  dominio.py      # reglas puras: IVA, redondeo, estados, facturación
  validaciones.py # validación centralizada (una sola vez)
  infra_db.py     # tablas SQLAlchemy Core + seed de demo
  servicios.py    # casos de uso (orquestan dominio y persistencia)
  api.py          # transporte FastAPI fino + web estática
  config.py       # ajustes por variables de entorno
  web/            # index.html, estilos.css, app.js
tests/            # dominio (IVA, redondeo, estados) y API (flujo completo)
```

El dominio no importa FastAPI ni SQLAlchemy: se puede probar y reutilizar
sin el servidor.

## Uso rápido

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
crm-pyme
```

Abrir http://127.0.0.1:8000 — usuario `admin`, contraseña `admin1234`
(demo; cambiar con `CRM_USUARIO` y `CRM_CLAVE`, ver `.env.example`).

Documentación interactiva de la API: http://127.0.0.1:8000/docs

## Variables de entorno

| Variable | Defecto | Descripción |
|---|---|---|
| `CRM_DATABASE_URL` | `sqlite:///./crm.db` | URL de la base de datos (Postgres: `postgresql+psycopg://usuario:clave@host:5432/crm`) |
| `CRM_USUARIO` | `admin` | Usuario de acceso |
| `CRM_CLAVE` | `admin1234` | Contraseña de acceso |
| `CRM_PUERTO` | `8000` | Puerto del servidor |
| `CRM_NOMBRE_EMPRESA` | `Mi Pyme` | Nombre mostrado en `/salud` |

## Tests y lint

```bash
pytest
ruff check src tests
ruff format --check src tests
```

## Docker (opcional)

```bash
docker compose up --build
```

Levanta la API en el puerto 8000 con Postgres. Las credenciales van en
`.env` (copiar `.env.example`); nunca en el código.

## Datos de demo

Al arrancar con una base vacía se siembran 5 clientes, 6 leads en distintos
estados (3 con asesor y fecha de seguimiento, 1 con el seguimiento vencido
y 1 sin asesor ni seguimiento), 3 presupuestos y 2 facturas (una pagada y
una parcial). Es idempotente: si ya hay clientes, no inserta nada.
