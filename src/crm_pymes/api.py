"""Transporte HTTP: FastAPI fino. Toda la lógica vive en dominio y servicios."""

from __future__ import annotations

import csv
import html
import io
import secrets
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from . import servicios
from .config import ajustes
from .infra_db import crear_motor, crear_tablas, sembrar_demo

seguridad = HTTPBasic()


class ClienteEntrada(BaseModel):
    nombre: str
    email: str
    telefono: str | None = None
    nif: str | None = None


class LeadEntrada(BaseModel):
    nombre: str
    email: str
    estado: str = "nuevo"
    origen: str | None = None
    importe_estimado: Decimal = Decimal("0")
    cliente_id: int | None = None
    asesor: str | None = None
    proximo_seguimiento: date | None = None


class EstadoEntrada(BaseModel):
    estado: str


class LineaEntrada(BaseModel):
    concepto: str
    cantidad: int = Field(ge=1)
    precio_sin_iva: Decimal = Field(ge=0)
    tipo_iva: Decimal


class PresupuestoEntrada(BaseModel):
    cliente_id: int
    lineas: list[LineaEntrada] = Field(min_length=1)
    estado: str = "borrador"


class CobroEntrada(BaseModel):
    importe: Decimal = Field(gt=0)
    metodo: str | None = None


WEB_DIR = Path(__file__).parent / "web"


def _html_presupuesto(datos: dict) -> str:
    """HTML listo para imprimir (o guardar como PDF desde el navegador).

    Sin dependencias de PDF: el navegador imprime con Ctrl+P / «Guardar
    como PDF». Todos los datos se escapan para no inyectar HTML.
    """
    esc = html.escape
    cliente = datos["cliente"] or {}
    filas = "".join(
        "<tr><td>{concepto}</td><td>{cantidad}</td><td>{precio} €</td>"
        "<td>{iva} %</td><td>{total} €</td></tr>".format(
            concepto=esc(linea["concepto"]),
            cantidad=linea["cantidad"],
            precio=linea["precio_sin_iva"],
            iva=linea["tipo_iva"],
            total=linea["total"],
        )
        for linea in datos["lineas"]
    )
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Presupuesto {datos["id"]} — {esc(datos["empresa"])}</title>
<style>
  body {{ font-family: sans-serif; max-width: 700px; margin: 2rem auto; color: #222; }}
  h1 {{ font-size: 1.4rem; }} table {{ width: 100%; border-collapse: collapse; margin: 1rem 0; }}
  th, td {{ border-bottom: 1px solid #ccc; padding: .4rem; text-align: left; }}
  td:nth-child(n+2), th:nth-child(n+2) {{ text-align: right; }}
  td:first-child, th:first-child {{ text-align: left; }}
  .totales {{ margin-left: auto; width: 16rem; }}
  .totales div {{ display: flex; justify-content: space-between; padding: .2rem 0; }}
  .totales .total {{ font-weight: bold; border-top: 2px solid #222; }}
  button {{ margin-top: 1rem; padding: .5rem 1rem; }}
  .barra {{ display: flex; gap: .5rem; flex-wrap: wrap; align-items: center;
    margin-bottom: 1rem; padding: .6rem .8rem; background: #eef1f4;
    border: 1px solid #d5dce3; border-radius: .5rem; }}
  .barra p {{ margin: 0; font-size: .9rem; color: #444; }}
  .barra .volver {{ background: #17202e; color: #fff; border: none;
    border-radius: .4rem; cursor: pointer; }}
  @media print {{ button, .barra {{ display: none; }} body {{ margin: 0; }} }}
</style>
</head>
<body>
<div class="barra">
<button class="volver" onclick="volverACartera()">← Volver a la cartera</button>
<button onclick="window.print()">Imprimir / guardar como PDF</button>
<p>Esta vista es solo para imprimir. La cartera sigue abierta en la otra pestaña.</p>
</div>
<script>
function volverACartera() {{
  if (window.opener) {{ window.close(); }} else {{ window.location.href = "/"; }}
}}
</script>
<h1>Presupuesto nº {datos["id"]}</h1>
<p><strong>{esc(datos["empresa"])}</strong><br>
Fecha: {esc(datos["fecha"])} · Estado: {esc(datos["estado"])}</p>
<p><strong>Cliente:</strong> {esc(cliente.get("nombre", ""))}<br>
{esc(cliente.get("email", ""))}
{"<br>NIF: " + esc(cliente["nif"]) if cliente.get("nif") else ""}
{"<br>Teléfono: " + esc(cliente["telefono"]) if cliente.get("telefono") else ""}</p>
<table>
<thead><tr><th>Concepto</th><th>Cant.</th><th>Precio sin IVA</th><th>IVA</th>
<th>Total</th></tr></thead>
<tbody>{filas}</tbody>
</table>
<div class="totales">
<div><span>Base imponible</span><span>{datos["base"]} €</span></div>
<div><span>IVA</span><span>{datos["cuota_iva"]} €</span></div>
<div class="total"><span>Total</span><span>{datos["total"]} €</span></div>
</div>
<button onclick="window.print()">Imprimir / guardar como PDF</button>
</body>
</html>"""


def crear_app(motor: Engine | None = None) -> FastAPI:
    """Crea la aplicación; si no se pasa motor, usa la base configurada."""
    motor = motor or crear_motor(ajustes.database_url)
    crear_tablas(motor)
    sembrar_demo(motor)
    app = FastAPI(
        title="CRM Pyme",
        version="0.1.0",
        description="CRM con presupuestos y facturación para pymes",
    )
    app.state.motor = motor

    def autenticar(credenciales: HTTPBasicCredentials = Depends(seguridad)) -> str:
        """Autenticación básica por usuario/contraseña (variables CRM_USUARIO/CRM_CLAVE)."""
        usuario_ok = secrets.compare_digest(credenciales.username, ajustes.usuario)
        clave_ok = secrets.compare_digest(credenciales.password, ajustes.clave)
        if not (usuario_ok and clave_ok):
            raise HTTPException(
                status_code=401,
                detail="Credenciales no válidas",
                headers={"WWW-Authenticate": "Basic"},
            )
        return credenciales.username

    def motor_app(request: Request) -> Engine:
        return request.app.state.motor

    @app.get("/salud")
    def salud() -> dict:
        return {"estado": "ok", "empresa": ajustes.nombre_empresa}

    @app.get("/")
    def inicio() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", media_type="text/html")

    @app.get("/estilos.css")
    def estilos() -> FileResponse:
        return FileResponse(WEB_DIR / "estilos.css", media_type="text/css")

    @app.get("/app.js")
    def js() -> FileResponse:
        return FileResponse(WEB_DIR / "app.js", media_type="text/javascript")

    @app.get("/api/panel")
    def panel(request: Request, _usuario: str = Depends(autenticar)) -> dict:
        return servicios.panel(motor_app(request))

    @app.get("/api/clientes")
    def listar_clientes(
        request: Request,
        busqueda: str | None = Query(default=None),
        _usuario: str = Depends(autenticar),
    ) -> list[dict]:
        return servicios.listar_clientes(motor_app(request), busqueda)

    @app.post("/api/clientes", status_code=201)
    def crear_cliente(
        entrada: ClienteEntrada, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.crear_cliente(motor_app(request), entrada.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/leads")
    def listar_leads(
        request: Request,
        estado: str | None = Query(default=None),
        asesor: str | None = Query(default=None),
        _usuario: str = Depends(autenticar),
    ) -> list[dict]:
        return servicios.listar_leads(motor_app(request), estado, asesor)

    @app.get("/api/seguimientos")
    def seguimientos(
        request: Request,
        dias: int = Query(default=7, ge=0, le=365),
        _usuario: str = Depends(autenticar),
    ) -> dict:
        """Seguimientos vencidos y próximos (con el asesor de cada lead).

        ``dias`` es el horizonte en días para los próximos (por defecto 7).
        """
        motor = motor_app(request)
        return {
            "vencidos": servicios.seguimientos_vencidos(motor),
            "proximos": servicios.seguimientos_proximos(motor, dias=dias),
            "dias": dias,
        }

    @app.post("/api/leads", status_code=201)
    def crear_lead(
        entrada: LeadEntrada, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.crear_lead(motor_app(request), entrada.model_dump())
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/api/leads/{lead_id}")
    def cambiar_lead(
        lead_id: int, entrada: EstadoEntrada, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.cambiar_estado_lead(motor_app(request), lead_id, entrada.estado)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/presupuestos")
    def listar_presupuestos(request: Request, _usuario: str = Depends(autenticar)) -> list[dict]:
        return servicios.listar_presupuestos(motor_app(request))

    @app.post("/api/presupuestos", status_code=201)
    def crear_presupuesto(
        entrada: PresupuestoEntrada, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.crear_presupuesto(motor_app(request), entrada.model_dump())
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/presupuestos/{presupuesto_id}/imprimir")
    def imprimir_presupuesto(
        presupuesto_id: int, request: Request, _usuario: str = Depends(autenticar)
    ) -> HTMLResponse:
        """Presupuesto en HTML listo para imprimir o guardar como PDF."""
        try:
            datos = servicios.datos_presupuesto_imprimible(motor_app(request), presupuesto_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return HTMLResponse(_html_presupuesto(datos))

    @app.post("/api/presupuestos/{presupuesto_id}/aceptar")
    def aceptar_presupuesto(
        presupuesto_id: int, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.aceptar_presupuesto(motor_app(request), presupuesto_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/presupuestos/{presupuesto_id}/facturar", status_code=201)
    def facturar_presupuesto(
        presupuesto_id: int, request: Request, _usuario: str = Depends(autenticar)
    ) -> dict:
        try:
            return servicios.facturar_presupuesto(motor_app(request), presupuesto_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/facturas")
    def listar_facturas(request: Request, _usuario: str = Depends(autenticar)) -> list[dict]:
        return servicios.listar_facturas(motor_app(request))

    @app.post("/api/facturas/{factura_id}/cobros", status_code=201)
    def registrar_cobro(
        factura_id: int,
        entrada: CobroEntrada,
        request: Request,
        _usuario: str = Depends(autenticar),
    ) -> dict:
        try:
            return servicios.registrar_cobro(
                motor_app(request), factura_id, entrada.importe, entrada.metodo
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/exportar/facturas.csv")
    def exportar_facturas(
        request: Request, _usuario: str = Depends(autenticar)
    ) -> PlainTextResponse:
        """Exportación CSV de facturas (abre en Excel/LibreOffice)."""
        salida = io.StringIO()
        escritor = csv.writer(salida)
        escritor.writerow(
            [
                "numero",
                "cliente_id",
                "base",
                "cuota_iva",
                "total",
                "cobrado",
                "pendiente",
                "estado",
                "fecha",
            ]
        )
        for f in servicios.listar_facturas(motor_app(request)):
            escritor.writerow(
                [
                    f["numero"],
                    f["cliente_id"],
                    f["base"],
                    f["cuota_iva"],
                    f["total"],
                    f["cobrado"],
                    f["pendiente"],
                    f["estado"],
                    f["fecha"],
                ]
            )
        return PlainTextResponse(
            salida.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=facturas.csv"},
        )

    return app


app = crear_app()
