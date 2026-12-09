# Verificación — CRM Pyme

Fecha: 2026-12-09 · Entorno: VM Linux, Python 3.12.3 · Gasto: 0 €

## Instalación

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Instalación correcta (FastAPI 0.166.0, SQLAlchemy 2.1.10, pytest 9.2.0,
ruff 0.17.6, uvicorn 0.56.0, httpx 0.29.0).

## Tests

```bash
.venv/bin/python -m pytest -q
```

Resultado: **31 passed** (15 de dominio + 10 de API + 6 de asesor,
seguimientos y presupuesto imprimible), 1 aviso no bloqueante
de `starlette.testclient` (deprecación de `httpx` en favor de `httpx2`,
ajena al proyecto).

Dominio cubierto: IVA 21 % y redondeo HALF_UP, IVA no permitido, suma de
líneas con distintos IVA, presupuesto sin líneas, aceptar solo desde
borrador/enviado, transiciones de lead permitidas y prohibidas, email
inválido, factura desde presupuesto aceptado, cobros parcial/total,
cobro por encima del pendiente, numeración `AAAA-NNNN`, conversión de
leads y redondeo.

API cubierta: `/salud`, panel con y sin autenticación, crear y buscar
cliente, email duplicado, filtro y transición de lead, flujo completo
presupuesto → aceptar → facturar → cobro, presupuesto sin líneas (422),
exportación CSV y web principal.

Asesor y seguimientos cubiertos (`tests/test_seguimientos.py`): filtro
de leads por asesor (incluido combinado con estado y asesor inexistente),
seguimientos próximos ordenados por fecha dentro del horizonte en días,
parámetro `dias` que limita el horizonte, vencidos que excluyen leads
cerrados (ganado/perdido), HTML imprimible del presupuesto con totales
correctos y 404 si no existe, y lead sin asesor ni seguimiento que no
rompe los listados ni aparece en los seguimientos.

## Lint y formato

```bash
.venv/bin/ruff check src tests   # All checks passed!
.venv/bin/ruff format --check src tests   # 11 files already formatted
```

## Revisión 2026-12-09: asesor, seguimientos y presupuesto imprimible

Cambios: `Lead` con `asesor` y `proximo_seguimiento` opcionales
(`dominio.py`, `validaciones.py`), columnas nuevas en la tabla `leads`
con seed coherente (`infra_db.py`), `listar_leads` con filtro por asesor
y servicios `seguimientos_proximos` / `seguimientos_vencidos`
(`servicios.py`), endpoints `GET /api/leads?asesor=`, `GET
/api/seguimientos?dias=` y `GET /api/presupuestos/{id}/imprimir`
(`api.py`), y 6 tests nuevos en `tests/test_seguimientos.py`.

Servidor arrancado con base temporal en `/tmp/crm-verif2.db` y puerto
8124 (base eliminada tras las pruebas):

```bash
CRM_DATABASE_URL="sqlite:////tmp/crm-verif2.db" CRM_PUERTO=8124 .venv/bin/python -m crm_pymes.main
```

| Comprobación | Resultado |
|---|---|
| `GET /api/seguimientos?dias=7` | 200, vencidos: Jorge Díaz (2026-12-07, sin asesor); próximos en orden: Luis Ruiz 2026-12-10 (Carmen López), Marta Gil 2026-12-12 (Carmen López), Pedro Sánchez 2026-12-14 (Diego Martín) |
| `GET /api/leads?asesor=Carmen López` | 200, 3 leads: Ana Torres, Luis Ruiz, Marta Gil |
| `GET /api/presupuestos/1/imprimir` | 200 `text/html`, título `Presupuesto 1 — Mi Pyme`, cliente Cafetería La Plaza, base 580.00 €, IVA 121.80 €, total 701.80 €, botón `window.print()` |
| `GET /api/presupuestos/999/imprimir` | 404 |

Servidores de verificación detenidos tras las pruebas; ningún proceso
quedó en ejecución.

## Servidor en vivo (curl)

Servidor arrancado con base temporal en `/tmp/crm-verif.db` y puerto 8123
(el puerto 8001 estaba ocupado por otro servicio de la VM, ajeno al
proyecto; su `/salud` devolvía otro JSON).

```bash
CRM_DATABASE_URL="sqlite:////tmp/crm-verif.db" CRM_PUERTO=8123 .venv/bin/python -m crm_pymes.main
```

| Comprobación | Resultado |
|---|---|
| `GET /salud` | 200 `{"estado":"ok","empresa":"Mi Pyme"}` |
| `GET /` | 200, título `CRM Pyme — clientes, presupuestos y facturas` |
| `GET /api/panel` sin auth | 401 |
| `GET /api/panel` con `admin:admin1234` | 200, ventas del mes `1306.80`, pendiente `405.00`, 2 facturas, 5 clientes, 6 leads, conversión `16.67 %` |
| `POST /api/clientes` | 201, cliente creado con `id: 6` |
| `GET /api/exportar/facturas.csv` | 200, cabecera y 2 facturas (`2026-0001` pagada, `2026-0002` parcial) |
| `GET /docs` | 200 |

Servidores de verificación detenidos tras las pruebas; ningún proceso
quedó en ejecución.

## Revisión 2026-12-09: interfaz web completa y lanzadores

La interfaz servida en `/` solo permitía probar parte del CRM: panel,
clientes (listar/buscar/crear), leads (listar y filtrar por estado),
presupuestos (solo listar) y facturas (listar y registrar cobro). No se
podía crear leads, cambiar su estado, filtrar por asesor, ver
seguimientos, crear presupuestos, aceptarlos, facturarlos ni imprimirlos;
y el enlace CSV era directo, por lo que el navegador volvía a pedir las
credenciales (la autenticación va en la cabecera de `fetch`).

Cambios (`src/crm_pymes/web/index.html`, `app.js`, `estilos.css`):
formulario de nuevo lead (estado, origen, importe estimado, cliente,
asesor, próximo seguimiento); filtro por asesor (opciones tomadas de los
leads existentes); cambio de estado por lead con solo las transiciones
permitidas; sección de seguimientos con vencidos y próximos y horizonte
en días configurable; formulario de nuevo presupuesto con líneas
dinámicas (concepto, cantidad, precio sin IVA, tipo de IVA 0/4/10/21 %);
botones Imprimir (abre el HTML imprimible en una ventana nueva),
Aceptar y Facturar por presupuesto; botón Cobrar por factura que
rellena el formulario de cobro; descarga CSV con la sesión actual
(`fetch` + blob, sin pedir credenciales de nuevo). Ningún endpoint
nuevo: todos ya existían; solo se ha añadido el test
`test_web_incluye_formularios_y_secciones` en `tests/test_api.py`
(32 tests en total). Sin cambios en la lógica de dominio.

Lanzadores nuevos en la raíz: `iniciar.bat` (Windows, doble clic; prueba
`python` y si falla usa `py`) e `iniciar.sh` (Linux/macOS). Ambos crean
`.venv` si no existe, instalan con `pip install -e ".[dev]"`, copian
`.env.example` a `.env` si no existe, arrancan con `CRM_PUERTO=8102` y
abren el navegador en http://127.0.0.1:8102/. README con sección
«Probar con interfaz» al principio (3 pasos).

Servidor arrancado con base temporal en `/tmp/crm-verif3.db` y puerto
8102 (seed automático: 5 clientes, 6 leads, 2 facturas; base eliminada
tras las pruebas):

```bash
CRM_DATABASE_URL="sqlite:////tmp/crm-verif3.db" CRM_PUERTO=8102 .venv/bin/python -m crm_pymes.main
```

| Comprobación | Resultado |
|---|---|
| `GET /` | 200, HTML con `form-lead`, `filtro-asesor`, `lista-seguimientos-vencidos`, `form-presupuesto`, `boton-csv` |
| `GET /salud` | 200 `{"estado":"ok","empresa":"Mi Pyme"}` |
| `GET /api/panel` sin auth / con `admin:admin1234` | 401 / 200 (ventas 1306.80, pendiente 405.00, 2 facturas, 5 clientes, 6 leads, conversión 16.67 %) |
| `GET /api/leads?asesor=Carmen López` | 200, 3 leads: Ana Torres, Luis Ruiz, Marta Gil |
| `GET /api/seguimientos?dias=7` | 200, vencido: Jorge Díaz (2026-12-07); próximos en orden: Luis Ruiz 2026-12-10, Marta Gil 2026-12-12, Pedro Sánchez 2026-12-14 |
| `POST /api/leads` + `PATCH /api/leads/7` | 201 lead con asesor y seguimiento 2026-12-20; cambio nuevo → contactado 200 |
| Flujo `POST /api/presupuestos` → aceptar → imprimir → facturar → cobro | 201 presupuesto 4 (base 200.00, IVA 42.00, total 242.00) → aceptado → 200 HTML «Presupuesto nº 4», total 242.00 → factura `2026-0003` → cobro 100 €, pendiente 142.00, estado parcial |
| `GET /api/exportar/facturas.csv` | 200, cabecera y facturas `2026-0001` pagada, `2026-0002` parcial |
| `GET /app.js`, `GET /estilos.css` | 200 y 200 |

`iniciar.sh` probado de extremo a extremo con base temporal en
`/tmp/crm-verif4.db` (base eliminada tras las pruebas): copió
`.env.example` a `.env`, instaló dependencias, arrancó en el puerto
8102 con seed correcto (`GET /` 200, `/salud` 200, panel con 5 clientes
y 6 leads) y se detuvo al expirar el tiempo de prueba sin dejar
procesos. En esta VM sin escritorio `xdg-open` no encontró navegador
(esperable; en un equipo con escritorio abre http://127.0.0.1:8102/).
`iniciar.bat` no se ha ejecutado: no hay Windows en esta VM; su
contenido sigue el mismo flujo que `iniciar.sh`, verificado.

Servidores de verificación detenidos tras las pruebas; ningún proceso
quedó en ejecución.

## Rediseño de la interfaz (2026-12-09)

Identidad visual propia — **oficina comercial / pizarra de ventas**,
distinta del proyecto 1 (azul petróleo + ámbar, serif, barra lateral) y
del proyecto 2 (papel + tinta + sello rojo, Palatino). Documentada en el
comentario al principio de `src/crm_pymes/web/estilos.css`: pizarra
`#17202e`, naranja de cierre `#e4572e`, fondo gris frío `#eef1f4`,
tarjetas blancas, cifras de dinero en monoespaciada tabular como un
marcador de ventas. Sin CDNs ni dependencias de pago; CSS/JS propios.

Cambios (`src/crm_pymes/web/index.html`, `app.js`, `estilos.css`):

- Barra superior oscura con marca «Cartera comercial» y navegación por
  secciones (Panel / Clientes / Leads / Seguimientos / Presupuestos /
  Facturas), más botón Salir que cierra la sesión guardada.
- Panel protagonista al entrar: marcador con las 6 cifras (ventas del
  mes destacada en verde), franja «Llamadas de hoy» (vencidos en rojo,
  próximos en ámbar) y embudo de ventas (barra segmentada
  nuevo → contactado → propuesta → ganado / perdido, con leyenda y
  cifras por estado).
- Leads como tarjetas de pipeline: nombre, insignia de estado con
  color, importe estimado, asesor, fecha de seguimiento (en rojo si está
  vencida) y cambio de estado con solo las transiciones permitidas.
- Presupuestos como fichas con el total grande y botones
  Imprimir / Aceptar / Facturar; el formulario calcula el total estimado
  en vivo al escribir las líneas.
- Facturas como tabla con barra de cobrado (qué parte está pagada) y
  botón Cobrar por fila.
- Formularios con etiquetas visibles, placeholders con ejemplo y textos
  de ayuda; estados vacíos que guían («Ningún lead con esos filtros.
  Crea uno nuevo…»); mensajes de confirmación visibles arriba.
- Accesibilidad: foco visible naranja, `aria-label` en los selectores de
  estado y en el embudo, `prefers-reduced-motion` respetado, tablas con
  scroll horizontal en móvil. Sin endpoints nuevos ni cambios de dominio;
  solo se ha añadido el test `test_web_rediseno_cartera_comercial` en
  `tests/test_api.py` (33 tests en total). Un test existente exigía la
  cadena «CRM Pyme» en el HTML: se mantiene como subtítulo de la marca.

Servidor arrancado con base temporal en `/tmp/crm-rediseno3.db` y puerto
8142 (seed automático: 5 clientes, 6 leads, 2 facturas; base eliminada
tras las pruebas):

```bash
CRM_DATABASE_URL="sqlite:////tmp/crm-rediseno3.db" CRM_PUERTO=8142 .venv/bin/python -m crm_pymes.main
```

| Comprobación | Resultado |
|---|---|
| `GET /` | 200, HTML nuevo con `Cartera comercial`, `lista-llamadas-hoy`, `embudo`, `total-presupuesto`, `boton-salir` |
| `GET /salud` | 200 `{"estado":"ok","empresa":"Mi Pyme"}` |
| `GET /estilos.css`, `GET /app.js` | 200 y 200 (CSS con `#e4572e`) |
| `GET /api/panel` con `admin:admin1234` | 200, ventas 1306.80, pendiente 405.00, 2 facturas, 5 clientes, 6 leads, conversión 16.67 % |
| `GET /api/leads?asesor=Carmen López` | 200, 3 leads: Ana Torres, Luis Ruiz, Marta Gil |
| `GET /api/seguimientos?dias=7` | 200, vencido: Jorge Díaz (2026-12-07); próximos en orden: Luis Ruiz 2026-12-10, Marta Gil 2026-12-12, Pedro Sánchez 2026-12-14 |
| `POST /api/leads` | 201 lead «Prueba Rediseño» con asesor Carmen López y seguimiento 2026-12-20 |
| Flujo `POST /api/presupuestos` → aceptar → imprimir → facturar → cobro | 201 presupuesto 4 (base 200.00, IVA 42.00, total 242.00) → aceptado → 200 HTML «Presupuesto nº 4», total 242.00 → factura `2026-0003` → cobro 100 €, pendiente 142.00, estado parcial |
| `GET /api/exportar/facturas.csv` | 200 |

Servidor detenido tras las pruebas; ningún proceso quedó en ejecución.

## Pendiente / no verificado

- `docker compose up`: Docker no está instalado en esta VM, por lo que
  el `Dockerfile` y `docker-compose.yml` no se han ejecutado; solo se ha
  revisado su contenido. Verificar en un equipo con Docker antes de
  usarlos en una demo.
- Postgres real: el código es portable (el filtro por mes del panel se
  hace en Python, no con funciones de SQLite), pero solo se ha probado
  con SQLite.
- `iniciar.bat`: no ejecutado en esta VM (no hay Windows); verificar con
  doble clic en un equipo Windows antes de darlo por cerrado.

## Corrección: salida de la vista de impresión (2026-12-09)

Problema reportado por Angel: al pulsar Imprimir en un presupuesto, la vista
de impresión se abría en una pestaña nueva sin ninguna forma cómoda de volver;
si se pulsaba por error, el usuario se quedaba bloqueado ahí.

Corrección: la vista de impresión ahora tiene una barra superior con un botón
"← Volver a la cartera" (cierra la pestaña si se abrió desde la app, o vuelve
a "/" si se abrió directamente) y un texto que explica que la cartera sigue
abierta en la otra pestaña. La barra no sale impresa. Además, si el navegador
bloquea la ventana emergente, la app avisa con un mensaje en vez de fallar
en silencio.

Verificación: 33 tests en verde (el test de imprimir comprueba "Volver a la
cartera" y "window.close()"), ruff limpio, y GET /api/presupuestos/1/imprimir
en vivo 200 con el botón Volver presente.
