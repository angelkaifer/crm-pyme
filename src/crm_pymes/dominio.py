"""Dominio puro del CRM: sin imports de FastAPI ni de SQLAlchemy.

Reglas de negocio:
- Todos los importes son ``Decimal`` y se redondean a céntimos (HALF_UP).
- Tipos de IVA admitidos en España: 0, 4, 10 y 21 %.
- Un presupuesto necesita al menos una línea; sus totales son la suma de líneas.
- Una factura se numera de forma secuencial (``AAAA-NNNN``) y no admite
  cobros por encima del importe pendiente.
- Un lead solo avanza por las transiciones permitidas en ``TRANSICIONES_LEAD``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .validaciones import (
    validar_decimal,
    validar_email,
    validar_en,
    validar_entero,
    validar_opcional_fecha,
    validar_opcional_texto,
    validar_texto,
)

CENTIMOS = Decimal("0.01")
TIPOS_IVA = (Decimal("0"), Decimal("4"), Decimal("10"), Decimal("21"))
ESTADOS_LEAD = frozenset({"nuevo", "contactado", "propuesta", "ganado", "perdido"})
TRANSICIONES_LEAD: dict[str, frozenset[str]] = {
    "nuevo": frozenset({"contactado", "perdido"}),
    "contactado": frozenset({"propuesta", "perdido"}),
    "propuesta": frozenset({"ganado", "perdido"}),
    "ganado": frozenset(),
    "perdido": frozenset({"nuevo"}),  # reabrir un lead perdido
}
ESTADOS_PRESUPUESTO = frozenset({"borrador", "enviado", "aceptado", "rechazado", "caducado"})
ESTADOS_FACTURA = frozenset({"pendiente", "parcial", "pagada", "vencida"})


def redondear(valor: Decimal) -> Decimal:
    """Redondea un importe a céntimos con HALF_UP (criterio contable habitual)."""
    return Decimal(valor).quantize(CENTIMOS, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineaPresupuesto:
    """Una línea de presupuesto: concepto, cantidad, precio sin IVA y tipo de IVA."""

    concepto: str
    cantidad: int
    precio_sin_iva: Decimal
    tipo_iva: Decimal

    def __post_init__(self) -> None:
        concepto = validar_texto(self.concepto, "concepto")
        cantidad = validar_entero(self.cantidad, "cantidad", minimo=1)
        precio = validar_decimal(self.precio_sin_iva, "precio_sin_iva", minimo=Decimal("0"))
        tipo = validar_decimal(self.tipo_iva, "tipo_iva")
        if tipo not in TIPOS_IVA:
            raise ValueError(f"tipo_iva debe ser uno de {list(TIPOS_IVA)}, no {tipo}")
        object.__setattr__(self, "concepto", concepto)
        object.__setattr__(self, "cantidad", cantidad)
        object.__setattr__(self, "precio_sin_iva", redondear(precio))
        object.__setattr__(self, "tipo_iva", tipo)

    @property
    def base(self) -> Decimal:
        return redondear(Decimal(self.cantidad) * self.precio_sin_iva)

    @property
    def cuota_iva(self) -> Decimal:
        return redondear(self.base * self.tipo_iva / Decimal("100"))

    @property
    def total(self) -> Decimal:
        return self.base + self.cuota_iva


@dataclass
class Cliente:
    """Cliente de la pyme. El email es único; el NIF es opcional."""

    nombre: str
    email: str
    telefono: str | None = None
    nif: str | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        self.nombre = validar_texto(self.nombre, "nombre")
        self.email = validar_email(self.email)
        self.telefono = validar_opcional_texto(self.telefono, "telefono")
        self.nif = validar_opcional_texto(self.nif, "nif")


@dataclass
class Lead:
    """Oportunidad comercial con estado y transiciones controladas.

    ``asesor`` es la persona que lleva la oportunidad (vista propia frente
    a vista global del gerente) y ``proximo_seguimiento`` la fecha en que
    hay que volver a contactar al cliente. Ambos son opcionales: un lead
    recién entrado puede no tener ni asesor ni seguimiento asignado.
    """

    nombre: str
    email: str
    estado: str = "nuevo"
    origen: str | None = None
    importe_estimado: Decimal = Decimal("0")
    cliente_id: int | None = None
    asesor: str | None = None
    proximo_seguimiento: date | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        self.nombre = validar_texto(self.nombre, "nombre")
        self.email = validar_email(self.email)
        self.estado = validar_en(self.estado, "estado", ESTADOS_LEAD)
        self.origen = validar_opcional_texto(self.origen, "origen")
        self.importe_estimado = redondear(
            validar_decimal(self.importe_estimado, "importe_estimado", minimo=Decimal("0"))
        )
        self.asesor = validar_opcional_texto(self.asesor, "asesor")
        self.proximo_seguimiento = validar_opcional_fecha(
            self.proximo_seguimiento, "proximo_seguimiento"
        )

    @property
    def abierto(self) -> bool:
        """True mientras el lead no está cerrado (ganado o perdido)."""
        return self.estado not in {"ganado", "perdido"}

    @property
    def seguimiento_vencido(self) -> bool:
        """True si el seguimiento pasó y el lead sigue abierto."""
        return (
            self.abierto
            and self.proximo_seguimiento is not None
            and self.proximo_seguimiento < date.today()
        )

    def cambiar_estado(self, nuevo: str) -> None:
        """Avanza el lead solo si la transición está permitida."""
        nuevo = validar_en(nuevo, "estado", ESTADOS_LEAD)
        if nuevo != self.estado and nuevo not in TRANSICIONES_LEAD[self.estado]:
            raise ValueError(f"No se puede pasar un lead de {self.estado!r} a {nuevo!r}")
        self.estado = nuevo


@dataclass
class Presupuesto:
    """Presupuesto con líneas. Los totales se derivan siempre de las líneas."""

    cliente_id: int
    lineas: list[LineaPresupuesto]
    estado: str = "borrador"
    fecha: date = field(default_factory=date.today)
    id: int | None = None

    def __post_init__(self) -> None:
        self.cliente_id = validar_entero(self.cliente_id, "cliente_id", minimo=1)
        if not isinstance(self.lineas, list) or not self.lineas:
            raise ValueError("Un presupuesto necesita al menos una línea")
        if any(not isinstance(linea, LineaPresupuesto) for linea in self.lineas):
            raise TypeError("Todas las líneas deben ser LineaPresupuesto")
        self.lineas = list(self.lineas)  # copia: no se expone la lista mutable recibida
        self.estado = validar_en(self.estado, "estado", ESTADOS_PRESUPUESTO)

    @property
    def base(self) -> Decimal:
        return redondear(sum((linea.base for linea in self.lineas), Decimal("0")))

    @property
    def cuota_iva(self) -> Decimal:
        return redondear(sum((linea.cuota_iva for linea in self.lineas), Decimal("0")))

    @property
    def total(self) -> Decimal:
        return self.base + self.cuota_iva

    def aceptar(self) -> None:
        if self.estado not in {"borrador", "enviado"}:
            raise ValueError(f"No se puede aceptar un presupuesto en estado {self.estado!r}")
        self.estado = "aceptado"

    def rechazar(self) -> None:
        if self.estado not in {"borrador", "enviado"}:
            raise ValueError(f"No se puede rechazar un presupuesto en estado {self.estado!r}")
        self.estado = "rechazado"


@dataclass
class Factura:
    """Factura numerada derivada de un presupuesto aceptado."""

    numero: str
    cliente_id: int
    base: Decimal
    cuota_iva: Decimal
    fecha: date = field(default_factory=date.today)
    estado: str = "pendiente"
    cobrado: Decimal = Decimal("0")
    presupuesto_id: int | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        self.numero = validar_texto(self.numero, "numero")
        self.cliente_id = validar_entero(self.cliente_id, "cliente_id", minimo=1)
        self.base = redondear(validar_decimal(self.base, "base", minimo=Decimal("0")))
        self.cuota_iva = redondear(
            validar_decimal(self.cuota_iva, "cuota_iva", minimo=Decimal("0"))
        )
        self.cobrado = redondear(validar_decimal(self.cobrado, "cobrado", minimo=Decimal("0")))
        self.estado = validar_en(self.estado, "estado", ESTADOS_FACTURA)
        if self.cobrado > self.total:
            raise ValueError("Lo cobrado no puede superar el total de la factura")

    @classmethod
    def desde_presupuesto(cls, presupuesto: Presupuesto, numero: str) -> Factura:
        """Crea la factura de un presupuesto aceptado, con sus mismos totales."""
        if presupuesto.estado != "aceptado":
            raise ValueError("Solo se puede facturar un presupuesto aceptado")
        return cls(
            numero=numero,
            cliente_id=presupuesto.cliente_id,
            base=presupuesto.base,
            cuota_iva=presupuesto.cuota_iva,
            presupuesto_id=presupuesto.id,
        )

    @property
    def total(self) -> Decimal:
        return self.base + self.cuota_iva

    @property
    def pendiente(self) -> Decimal:
        return redondear(self.total - self.cobrado)

    def registrar_cobro(self, importe: Decimal) -> None:
        """Registra un cobro y actualiza el estado; nunca por encima del pendiente."""
        importe = redondear(validar_decimal(importe, "importe", minimo=Decimal("0.01")))
        if importe > self.pendiente:
            raise ValueError(f"El cobro ({importe} €) supera el pendiente ({self.pendiente} €)")
        self.cobrado = redondear(self.cobrado + importe)
        self.estado = "pagada" if self.pendiente == Decimal("0") else "parcial"


def siguiente_numero_factura(ultimo_numero: str | None, anyo: int | None = None) -> str:
    """Siguiente número de factura ``AAAA-NNNN`` a partir del último emitido."""
    anyo = anyo or date.today().year
    if not ultimo_numero:
        return f"{anyo}-0001"
    try:
        anyo_ultimo, secuencia = ultimo_numero.split("-")
        numero = int(secuencia) + 1 if int(anyo_ultimo) == anyo else 1
    except (ValueError, AttributeError):
        numero = 1
    return f"{anyo}-{numero:04d}"


def conversion_leads(leads: list[Lead]) -> Decimal:
    """Porcentaje de leads ganados sobre el total (0 si no hay leads)."""
    if not leads:
        return Decimal("0")
    ganados = sum(1 for lead in leads if lead.estado == "ganado")
    return redondear(Decimal(ganados) * Decimal("100") / Decimal(len(leads)))
