"""Casos de uso: orquestan dominio y persistencia, sin lógica de transporte."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Engine

from .config import ajustes
from .dominio import (
    Cliente,
    Factura,
    Lead,
    LineaPresupuesto,
    Presupuesto,
    conversion_leads,
    redondear,
    siguiente_numero_factura,
)
from .infra_db import (
    clientes,
    cobros,
    facturas,
    leads,
    lineas_presupuesto,
    presupuestos,
)


def _decimal(valor: object) -> Decimal:
    return Decimal(str(valor)) if valor is not None else Decimal("0")


def listar_clientes(motor: Engine, busqueda: str | None = None) -> list[dict]:
    """Lista clientes, opcionalmente filtrados por nombre o email (búsqueda parcial)."""
    consulta = select(clientes).order_by(clientes.c.nombre)
    if busqueda:
        patron = f"%{busqueda}%"
        consulta = consulta.where(clientes.c.nombre.ilike(patron) | clientes.c.email.ilike(patron))
    with motor.connect() as conn:
        filas = conn.execute(consulta).mappings().all()
    return [dict(fila) for fila in filas]


def crear_cliente(motor: Engine, datos: dict) -> dict:
    """Crea un cliente tras validar el dominio; el email debe ser único."""
    cliente = Cliente(
        nombre=datos["nombre"],
        email=datos["email"],
        telefono=datos.get("telefono"),
        nif=datos.get("nif"),
    )
    with motor.begin() as conn:
        existe = conn.execute(
            select(clientes.c.id).where(clientes.c.email == cliente.email)
        ).first()
        if existe:
            raise ValueError(f"Ya existe un cliente con el email {cliente.email}")
        nuevo_id = conn.execute(
            insert(clientes).values(
                nombre=cliente.nombre,
                email=cliente.email,
                telefono=cliente.telefono,
                nif=cliente.nif,
            )
        ).inserted_primary_key[0]
    return {**datos, "id": nuevo_id, "email": cliente.email, "nombre": cliente.nombre}


def _lead_a_dict(fila: dict) -> dict:
    """Normaliza una fila de leads: importes como texto, fecha como ISO o None.

    Un lead sin asesor ni fecha de seguimiento se representa con ``None``,
    nunca rompe los listados.
    """
    fecha = fila.get("proximo_seguimiento")
    return {
        "id": fila["id"],
        "nombre": fila["nombre"],
        "email": fila["email"],
        "estado": fila["estado"],
        "origen": fila.get("origen"),
        "importe_estimado": str(_decimal(fila.get("importe_estimado"))),
        "cliente_id": fila.get("cliente_id"),
        "asesor": fila.get("asesor"),
        "proximo_seguimiento": fecha.isoformat() if fecha is not None else None,
    }


def listar_leads(motor: Engine, estado: str | None = None, asesor: str | None = None) -> list[dict]:
    """Lista leads, opcionalmente filtrados por estado y/o asesor.

    El filtro por asesor es la vista propia de cada comercial; sin filtro
    se ve la cartera completa (vista del gerente).
    """
    consulta = select(leads).order_by(leads.c.id)
    if estado:
        consulta = consulta.where(leads.c.estado == estado)
    if asesor:
        consulta = consulta.where(leads.c.asesor == asesor)
    with motor.connect() as conn:
        return [_lead_a_dict(dict(f)) for f in conn.execute(consulta).mappings().all()]


def seguimientos_proximos(motor: Engine, dias: int = 7, hoy: date | None = None) -> list[dict]:
    """Leads abiertos con próximo seguimiento dentro de los próximos N días.

    Ordenados por fecha de seguimiento (el más urgente primero). Solo
    cuentan los leads abiertos: un lead ganado o perdido no necesita
    seguimiento aunque tenga fecha.
    """
    hoy = hoy or date.today()
    limite = hoy + timedelta(days=dias)
    consulta = (
        select(leads)
        .where(
            leads.c.proximo_seguimiento.is_not(None),
            leads.c.proximo_seguimiento >= hoy,
            leads.c.proximo_seguimiento <= limite,
            ~leads.c.estado.in_(["ganado", "perdido"]),
        )
        .order_by(leads.c.proximo_seguimiento, leads.c.id)
    )
    with motor.connect() as conn:
        return [_lead_a_dict(dict(f)) for f in conn.execute(consulta).mappings().all()]


def seguimientos_vencidos(motor: Engine, hoy: date | None = None) -> list[dict]:
    """Leads abiertos cuya fecha de seguimiento ya pasó (los más antiguos primero)."""
    hoy = hoy or date.today()
    consulta = (
        select(leads)
        .where(
            leads.c.proximo_seguimiento.is_not(None),
            leads.c.proximo_seguimiento < hoy,
            ~leads.c.estado.in_(["ganado", "perdido"]),
        )
        .order_by(leads.c.proximo_seguimiento, leads.c.id)
    )
    with motor.connect() as conn:
        return [_lead_a_dict(dict(f)) for f in conn.execute(consulta).mappings().all()]


def crear_lead(motor: Engine, datos: dict) -> dict:
    lead = Lead(
        nombre=datos["nombre"],
        email=datos["email"],
        estado=datos.get("estado", "nuevo"),
        origen=datos.get("origen"),
        importe_estimado=Decimal(str(datos.get("importe_estimado", "0"))),
        cliente_id=datos.get("cliente_id"),
        asesor=datos.get("asesor"),
        proximo_seguimiento=datos.get("proximo_seguimiento"),
    )
    with motor.begin() as conn:
        nuevo_id = conn.execute(
            insert(leads).values(
                nombre=lead.nombre,
                email=lead.email,
                estado=lead.estado,
                origen=lead.origen,
                importe_estimado=lead.importe_estimado,
                cliente_id=lead.cliente_id,
                asesor=lead.asesor,
                proximo_seguimiento=lead.proximo_seguimiento,
            )
        ).inserted_primary_key[0]
    return {
        "id": nuevo_id,
        "nombre": lead.nombre,
        "email": lead.email,
        "estado": lead.estado,
        "origen": lead.origen,
        "importe_estimado": str(lead.importe_estimado),
        "cliente_id": lead.cliente_id,
        "asesor": lead.asesor,
        "proximo_seguimiento": (
            lead.proximo_seguimiento.isoformat() if lead.proximo_seguimiento else None
        ),
    }


def cambiar_estado_lead(motor: Engine, lead_id: int, nuevo_estado: str) -> dict:
    """Cambia el estado de un lead respetando las transiciones del dominio."""
    with motor.begin() as conn:
        fila = conn.execute(select(leads).where(leads.c.id == lead_id)).mappings().first()
        if fila is None:
            raise LookupError(f"No existe el lead {lead_id}")
        lead = Lead(
            nombre=fila["nombre"],
            email=fila["email"],
            estado=fila["estado"],
            origen=fila["origen"],
            importe_estimado=_decimal(fila["importe_estimado"]),
            cliente_id=fila["cliente_id"],
            asesor=fila["asesor"],
            proximo_seguimiento=fila["proximo_seguimiento"],
            id=fila["id"],
        )
        lead.cambiar_estado(nuevo_estado)
        conn.execute(update(leads).where(leads.c.id == lead_id).values(estado=lead.estado))
    return {"id": lead_id, "estado": lead.estado}


def _lineas_de(motor: Engine, presupuesto_id: int) -> list[LineaPresupuesto]:
    with motor.connect() as conn:
        filas = (
            conn.execute(
                select(lineas_presupuesto).where(
                    lineas_presupuesto.c.presupuesto_id == presupuesto_id
                )
            )
            .mappings()
            .all()
        )
    return [
        LineaPresupuesto(
            concepto=f["concepto"],
            cantidad=f["cantidad"],
            precio_sin_iva=_decimal(f["precio_sin_iva"]),
            tipo_iva=_decimal(f["tipo_iva"]),
        )
        for f in filas
    ]


def listar_presupuestos(motor: Engine) -> list[dict]:
    with motor.connect() as conn:
        filas = conn.execute(select(presupuestos).order_by(presupuestos.c.id)).mappings().all()
    resultado = []
    for fila in filas:
        lineas = _lineas_de(motor, fila["id"])
        ppto = Presupuesto(
            cliente_id=fila["cliente_id"],
            lineas=lineas,
            estado=fila["estado"],
            fecha=fila["fecha"],
            id=fila["id"],
        )
        resultado.append(
            {
                "id": ppto.id,
                "cliente_id": ppto.cliente_id,
                "estado": ppto.estado,
                "fecha": str(ppto.fecha),
                "base": str(ppto.base),
                "cuota_iva": str(ppto.cuota_iva),
                "total": str(ppto.total),
                "lineas": [
                    {
                        "concepto": linea.concepto,
                        "cantidad": linea.cantidad,
                        "precio_sin_iva": str(linea.precio_sin_iva),
                        "tipo_iva": str(linea.tipo_iva),
                        "total": str(linea.total),
                    }
                    for linea in lineas
                ],
            }
        )
    return resultado


def crear_presupuesto(motor: Engine, datos: dict) -> dict:
    lineas = [
        LineaPresupuesto(
            concepto=entrada["concepto"],
            cantidad=int(entrada["cantidad"]),
            precio_sin_iva=Decimal(str(entrada["precio_sin_iva"])),
            tipo_iva=Decimal(str(entrada["tipo_iva"])),
        )
        for entrada in datos.get("lineas", [])
    ]
    ppto = Presupuesto(
        cliente_id=int(datos["cliente_id"]), lineas=lineas, estado=datos.get("estado", "borrador")
    )
    with motor.begin() as conn:
        nuevo_id = conn.execute(
            insert(presupuestos).values(
                cliente_id=ppto.cliente_id, estado=ppto.estado, fecha=ppto.fecha
            )
        ).inserted_primary_key[0]
        conn.execute(
            insert(lineas_presupuesto),
            [
                {
                    "presupuesto_id": nuevo_id,
                    "concepto": linea.concepto,
                    "cantidad": linea.cantidad,
                    "precio_sin_iva": linea.precio_sin_iva,
                    "tipo_iva": linea.tipo_iva,
                }
                for linea in lineas
            ],
        )
    return {
        "id": nuevo_id,
        "cliente_id": ppto.cliente_id,
        "estado": ppto.estado,
        "base": str(ppto.base),
        "cuota_iva": str(ppto.cuota_iva),
        "total": str(ppto.total),
    }


def aceptar_presupuesto(motor: Engine, presupuesto_id: int) -> dict:
    with motor.begin() as conn:
        fila = (
            conn.execute(select(presupuestos).where(presupuestos.c.id == presupuesto_id))
            .mappings()
            .first()
        )
        if fila is None:
            raise LookupError(f"No existe el presupuesto {presupuesto_id}")
        lineas_filas = (
            conn.execute(
                select(lineas_presupuesto).where(
                    lineas_presupuesto.c.presupuesto_id == presupuesto_id
                )
            )
            .mappings()
            .all()
        )
        lineas = [
            LineaPresupuesto(
                concepto=f["concepto"],
                cantidad=f["cantidad"],
                precio_sin_iva=_decimal(f["precio_sin_iva"]),
                tipo_iva=_decimal(f["tipo_iva"]),
            )
            for f in lineas_filas
        ]
        ppto = Presupuesto(
            cliente_id=fila["cliente_id"],
            lineas=lineas,
            estado=fila["estado"],
            fecha=fila["fecha"],
            id=fila["id"],
        )
        ppto.aceptar()
        conn.execute(
            update(presupuestos)
            .where(presupuestos.c.id == presupuesto_id)
            .values(estado="aceptado")
        )
    return {"id": presupuesto_id, "estado": "aceptado"}


def datos_presupuesto_imprimible(motor: Engine, presupuesto_id: int) -> dict:
    """Datos completos de un presupuesto para su versión imprimible (HTML/PDF).

    Incluye los datos de la empresa (desde la configuración), del cliente
    y de cada línea con sus importes, más base, IVA y total del presupuesto.
    """
    with motor.connect() as conn:
        fila = (
            conn.execute(select(presupuestos).where(presupuestos.c.id == presupuesto_id))
            .mappings()
            .first()
        )
        if fila is None:
            raise LookupError(f"No existe el presupuesto {presupuesto_id}")
        cliente_fila = (
            conn.execute(select(clientes).where(clientes.c.id == fila["cliente_id"]))
            .mappings()
            .first()
        )
    lineas = _lineas_de(motor, presupuesto_id)
    ppto = Presupuesto(
        cliente_id=fila["cliente_id"],
        lineas=lineas,
        estado=fila["estado"],
        fecha=fila["fecha"],
        id=fila["id"],
    )
    return {
        "id": ppto.id,
        "fecha": str(ppto.fecha),
        "estado": ppto.estado,
        "empresa": ajustes.nombre_empresa,
        "cliente": (
            {
                "nombre": cliente_fila["nombre"],
                "email": cliente_fila["email"],
                "telefono": cliente_fila["telefono"],
                "nif": cliente_fila["nif"],
            }
            if cliente_fila is not None
            else None
        ),
        "lineas": [
            {
                "concepto": linea.concepto,
                "cantidad": linea.cantidad,
                "precio_sin_iva": str(linea.precio_sin_iva),
                "tipo_iva": str(linea.tipo_iva),
                "base": str(linea.base),
                "cuota_iva": str(linea.cuota_iva),
                "total": str(linea.total),
            }
            for linea in lineas
        ],
        "base": str(ppto.base),
        "cuota_iva": str(ppto.cuota_iva),
        "total": str(ppto.total),
    }


def facturar_presupuesto(motor: Engine, presupuesto_id: int) -> dict:
    """Convierte un presupuesto aceptado en factura numerada secuencialmente."""
    with motor.begin() as conn:
        fila = (
            conn.execute(select(presupuestos).where(presupuestos.c.id == presupuesto_id))
            .mappings()
            .first()
        )
        if fila is None:
            raise LookupError(f"No existe el presupuesto {presupuesto_id}")
        # Las líneas se leen dentro de la misma transacción.
        lineas_filas = (
            conn.execute(
                select(lineas_presupuesto).where(
                    lineas_presupuesto.c.presupuesto_id == presupuesto_id
                )
            )
            .mappings()
            .all()
        )
        lineas = [
            LineaPresupuesto(
                concepto=f["concepto"],
                cantidad=f["cantidad"],
                precio_sin_iva=_decimal(f["precio_sin_iva"]),
                tipo_iva=_decimal(f["tipo_iva"]),
            )
            for f in lineas_filas
        ]
        ppto = Presupuesto(
            cliente_id=fila["cliente_id"],
            lineas=lineas,
            estado=fila["estado"],
            fecha=fila["fecha"],
            id=fila["id"],
        )
        ultimo = conn.execute(
            select(facturas.c.numero).order_by(facturas.c.id.desc()).limit(1)
        ).scalar()
        numero = siguiente_numero_factura(ultimo)
        factura = Factura.desde_presupuesto(ppto, numero)
        nuevo_id = conn.execute(
            insert(facturas).values(
                numero=factura.numero,
                cliente_id=factura.cliente_id,
                presupuesto_id=presupuesto_id,
                base=factura.base,
                cuota_iva=factura.cuota_iva,
                cobrado=Decimal("0"),
                estado="pendiente",
                fecha=factura.fecha,
            )
        ).inserted_primary_key[0]
        conn.execute(
            update(presupuestos)
            .where(presupuestos.c.id == presupuesto_id)
            .values(estado="aceptado")
        )
    return {
        "id": nuevo_id,
        "numero": numero,
        "cliente_id": factura.cliente_id,
        "base": str(factura.base),
        "cuota_iva": str(factura.cuota_iva),
        "total": str(factura.total),
        "estado": "pendiente",
        "pendiente": str(factura.total),
    }


def listar_facturas(motor: Engine) -> list[dict]:
    with motor.connect() as conn:
        filas = conn.execute(select(facturas).order_by(facturas.c.id)).mappings().all()
    resultado = []
    for f in filas:
        factura = Factura(
            numero=f["numero"],
            cliente_id=f["cliente_id"],
            base=_decimal(f["base"]),
            cuota_iva=_decimal(f["cuota_iva"]),
            fecha=f["fecha"],
            estado=f["estado"],
            cobrado=_decimal(f["cobrado"]),
            presupuesto_id=f["presupuesto_id"],
            id=f["id"],
        )
        resultado.append(
            {
                "id": factura.id,
                "numero": factura.numero,
                "cliente_id": factura.cliente_id,
                "base": str(factura.base),
                "cuota_iva": str(factura.cuota_iva),
                "total": str(factura.total),
                "cobrado": str(factura.cobrado),
                "pendiente": str(factura.pendiente),
                "estado": factura.estado,
                "fecha": str(factura.fecha),
            }
        )
    return resultado


def registrar_cobro(
    motor: Engine, factura_id: int, importe: Decimal, metodo: str | None = None
) -> dict:
    with motor.begin() as conn:
        fila = conn.execute(select(facturas).where(facturas.c.id == factura_id)).mappings().first()
        if fila is None:
            raise LookupError(f"No existe la factura {factura_id}")
        factura = Factura(
            numero=fila["numero"],
            cliente_id=fila["cliente_id"],
            base=_decimal(fila["base"]),
            cuota_iva=_decimal(fila["cuota_iva"]),
            fecha=fila["fecha"],
            estado=fila["estado"],
            cobrado=_decimal(fila["cobrado"]),
            id=fila["id"],
        )
        factura.registrar_cobro(importe)
        conn.execute(
            insert(cobros).values(
                factura_id=factura_id, importe=redondear(importe), fecha=date.today(), metodo=metodo
            )
        )
        conn.execute(
            update(facturas)
            .where(facturas.c.id == factura_id)
            .values(cobrado=factura.cobrado, estado=factura.estado)
        )
    return {
        "factura_id": factura_id,
        "cobrado": str(factura.cobrado),
        "pendiente": str(factura.pendiente),
        "estado": factura.estado,
    }


def panel(motor: Engine) -> dict:
    """Totales del panel: ventas del mes, pendiente de cobro y conversión de leads."""
    hoy = date.today()
    with motor.connect() as conn:
        # El filtro por mes se hace en Python: funciona igual en SQLite y Postgres.
        filas_facturas = (
            conn.execute(
                select(facturas.c.fecha, facturas.c.base, facturas.c.cuota_iva, facturas.c.cobrado)
            )
            .mappings()
            .all()
        )
        ventas_mes = sum(
            (
                Decimal(str(f["base"])) + Decimal(str(f["cuota_iva"]))
                for f in filas_facturas
                if f["fecha"].year == hoy.year and f["fecha"].month == hoy.month
            ),
            Decimal("0"),
        )
        pendiente = sum(
            (
                Decimal(str(f["base"])) + Decimal(str(f["cuota_iva"])) - Decimal(str(f["cobrado"]))
                for f in filas_facturas
            ),
            Decimal("0"),
        )
        total_facturas = len(filas_facturas)
        filas_leads = conn.execute(select(leads.c.estado)).scalars().all()
        total_clientes = conn.execute(select(func.count()).select_from(clientes)).scalar()
    objetos = [Lead(nombre="x", email="a@b.es", estado=e) for e in filas_leads]
    return {
        "ventas_mes": str(redondear(Decimal(str(ventas_mes)))),
        "pendiente_cobro": str(redondear(Decimal(str(pendiente)))),
        "num_facturas": int(total_facturas),
        "num_clientes": int(total_clientes),
        "num_leads": len(filas_leads),
        "conversion_leads_pct": str(conversion_leads(objetos)),
        "mes": hoy.strftime("%Y-%m"),
    }
