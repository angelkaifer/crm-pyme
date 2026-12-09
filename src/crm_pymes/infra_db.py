"""Persistencia con SQLAlchemy Core 2.0: tablas y creación de la base de datos.

La capa de persistencia traduce filas a objetos de dominio y viceversa;
el dominio nunca importa SQLAlchemy.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import (
    Column,
    Date,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
    insert,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

metadata = MetaData()

clientes = Table(
    "clientes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(200), nullable=False),
    Column("email", String(200), nullable=False, unique=True),
    Column("telefono", String(30)),
    Column("nif", String(20)),
)

leads = Table(
    "leads",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(200), nullable=False),
    Column("email", String(200), nullable=False),
    Column("estado", String(20), nullable=False, default="nuevo"),
    Column("origen", String(100)),
    Column("importe_estimado", Numeric(12, 2), nullable=False, default=Decimal("0")),
    Column("cliente_id", Integer, ForeignKey("clientes.id")),
    Column("asesor", String(100)),
    Column("proximo_seguimiento", Date),
)

presupuestos = Table(
    "presupuestos",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("cliente_id", Integer, ForeignKey("clientes.id"), nullable=False),
    Column("estado", String(20), nullable=False, default="borrador"),
    Column("fecha", Date, nullable=False, default=date.today),
)

lineas_presupuesto = Table(
    "lineas_presupuesto",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("presupuesto_id", Integer, ForeignKey("presupuestos.id"), nullable=False),
    Column("concepto", String(300), nullable=False),
    Column("cantidad", Integer, nullable=False),
    Column("precio_sin_iva", Numeric(12, 2), nullable=False),
    Column("tipo_iva", Numeric(5, 2), nullable=False),
)

facturas = Table(
    "facturas",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("numero", String(20), nullable=False, unique=True),
    Column("cliente_id", Integer, ForeignKey("clientes.id"), nullable=False),
    Column("presupuesto_id", Integer, ForeignKey("presupuestos.id")),
    Column("base", Numeric(12, 2), nullable=False),
    Column("cuota_iva", Numeric(12, 2), nullable=False),
    Column("cobrado", Numeric(12, 2), nullable=False, default=Decimal("0")),
    Column("estado", String(20), nullable=False, default="pendiente"),
    Column("fecha", Date, nullable=False, default=date.today),
)

cobros = Table(
    "cobros",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("factura_id", Integer, ForeignKey("facturas.id"), nullable=False),
    Column("importe", Numeric(12, 2), nullable=False),
    Column("fecha", Date, nullable=False, default=date.today),
    Column("metodo", String(50)),
)


def crear_motor(database_url: str) -> Engine:
    """Crea el motor SQLAlchemy para la URL indicada (SQLite o Postgres).

    Con SQLite en memoria se usa una única conexión compartida (StaticPool),
    para que todas las consultas vean la misma base de datos.
    """
    if ":memory:" in database_url:
        return create_engine(
            database_url,
            future=True,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    return create_engine(database_url, future=True)


def crear_tablas(motor: Engine) -> None:
    """Crea las tablas si no existen. No borra datos."""
    metadata.create_all(motor)


def sembrar_demo(motor: Engine) -> dict[str, int]:
    """Inserta datos ficticios de demostración si la base de datos está vacía.

    Devuelve el número de filas insertadas por tabla. Es idempotente:
    si ya hay clientes, no inserta nada.
    """
    with motor.begin() as conn:
        if conn.execute(select(clientes.c.id).limit(1)).first():
            return {"clientes": 0, "leads": 0, "presupuestos": 0, "facturas": 0}
        hoy = date.today()
        conn.execute(
            insert(clientes),
            [
                {
                    "nombre": "Cafetería La Plaza",
                    "email": "hola@cafelaplaza.es",
                    "telefono": "954111222",
                    "nif": "B41000001",
                },
                {
                    "nombre": "Taller Hermanos Ruiz",
                    "email": "taller@hermanosruiz.es",
                    "telefono": "954333444",
                    "nif": "B41000002",
                },
                {
                    "nombre": "Floristería Azahar",
                    "email": "pedidos@azaharflor.es",
                    "telefono": "954555666",
                    "nif": "B41000003",
                },
                {
                    "nombre": "Clínica Dental Sonrisa",
                    "email": "recepcion@sonrisadental.es",
                    "telefono": "954777888",
                    "nif": "B41000004",
                },
                {
                    "nombre": "Librería El Faro",
                    "email": "contacto@libreriaelfaro.es",
                    "telefono": "954999000",
                    "nif": "B41000005",
                },
            ],
        )
        filas = conn.execute(select(clientes.c.id).order_by(clientes.c.id)).scalars().all()
        c1, c2, c3, c4, c5 = filas
        conn.execute(
            insert(leads),
            [
                {
                    "nombre": "Ana Torres",
                    "email": "ana@cafeterialaplaza.es",
                    "estado": "ganado",
                    "origen": "web",
                    "importe_estimado": Decimal("1200.00"),
                    "cliente_id": c1,
                    "asesor": "Carmen López",
                    "proximo_seguimiento": None,
                },
                {
                    "nombre": "Luis Ruiz",
                    "email": "luis@tallerhermanosruiz.es",
                    "estado": "propuesta",
                    "origen": "referido",
                    "importe_estimado": Decimal("3500.00"),
                    "cliente_id": c2,
                    "asesor": "Carmen López",
                    "proximo_seguimiento": hoy + timedelta(days=1),
                },
                {
                    "nombre": "Marta Gil",
                    "email": "marta@azaharflor.es",
                    "estado": "contactado",
                    "origen": "feria",
                    "importe_estimado": Decimal("800.00"),
                    "cliente_id": c3,
                    "asesor": "Carmen López",
                    "proximo_seguimiento": hoy + timedelta(days=3),
                },
                {
                    "nombre": "Pedro Sánchez",
                    "email": "pedro@sonrisadental.es",
                    "estado": "nuevo",
                    "origen": "web",
                    "importe_estimado": Decimal("2400.00"),
                    "cliente_id": c4,
                    "asesor": "Diego Martín",
                    "proximo_seguimiento": hoy + timedelta(days=5),
                },
                {
                    "nombre": "Lucía Moreno",
                    "email": "lucia@libreriaelfaro.es",
                    "estado": "perdido",
                    "origen": "llamada",
                    "importe_estimado": Decimal("600.00"),
                    "cliente_id": c5,
                    "asesor": None,
                    "proximo_seguimiento": None,
                },
                {
                    "nombre": "Jorge Díaz",
                    "email": "jorge@cafeterialaplaza.es",
                    "estado": "nuevo",
                    "origen": "web",
                    "importe_estimado": Decimal("950.00"),
                    "cliente_id": c1,
                    "asesor": None,
                    # Seguimiento vencido (ayer) y lead aún abierto: debe aparecer
                    # en los seguimientos vencidos aunque no tenga asesor.
                    "proximo_seguimiento": hoy - timedelta(days=2),
                },
            ],
        )
        p1 = conn.execute(
            insert(presupuestos).values(cliente_id=c1, estado="aceptado", fecha=hoy)
        ).inserted_primary_key[0]
        p2 = conn.execute(
            insert(presupuestos).values(cliente_id=c2, estado="enviado", fecha=hoy)
        ).inserted_primary_key[0]
        p3 = conn.execute(
            insert(presupuestos).values(cliente_id=c4, estado="borrador", fecha=hoy)
        ).inserted_primary_key[0]
        conn.execute(
            insert(lineas_presupuesto),
            [
                {
                    "presupuesto_id": p1,
                    "concepto": "Diseño de carta y menú",
                    "cantidad": 1,
                    "precio_sin_iva": Decimal("400.00"),
                    "tipo_iva": Decimal("21"),
                },
                {
                    "presupuesto_id": p1,
                    "concepto": "Impresión de 200 cartas",
                    "cantidad": 1,
                    "precio_sin_iva": Decimal("180.00"),
                    "tipo_iva": Decimal("21"),
                },
                {
                    "presupuesto_id": p2,
                    "concepto": "Reparación de maquinaria",
                    "cantidad": 3,
                    "precio_sin_iva": Decimal("250.00"),
                    "tipo_iva": Decimal("21"),
                },
                {
                    "presupuesto_id": p3,
                    "concepto": "Campaña en redes sociales",
                    "cantidad": 1,
                    "precio_sin_iva": Decimal("600.00"),
                    "tipo_iva": Decimal("21"),
                },
            ],
        )
        anyo = hoy.year
        conn.execute(
            insert(facturas),
            [
                {
                    "numero": f"{anyo}-0001",
                    "cliente_id": c1,
                    "presupuesto_id": p1,
                    "base": Decimal("580.00"),
                    "cuota_iva": Decimal("121.80"),
                    "cobrado": Decimal("701.80"),
                    "estado": "pagada",
                    "fecha": hoy,
                },
                {
                    "numero": f"{anyo}-0002",
                    "cliente_id": c2,
                    "presupuesto_id": None,
                    "base": Decimal("500.00"),
                    "cuota_iva": Decimal("105.00"),
                    "cobrado": Decimal("200.00"),
                    "estado": "parcial",
                    "fecha": hoy,
                },
            ],
        )
        return {"clientes": 5, "leads": 6, "presupuestos": 3, "facturas": 2}
