"""Pruebas del dominio: IVA, redondeo, estados de lead y facturación."""

from decimal import Decimal

import pytest

from crm_pymes.dominio import (
    Cliente,
    Factura,
    Lead,
    LineaPresupuesto,
    Presupuesto,
    conversion_leads,
    redondear,
    siguiente_numero_factura,
)


def test_linea_iva_21():
    linea = LineaPresupuesto("Servicio", 2, Decimal("100.00"), Decimal("21"))
    assert linea.base == Decimal("200.00")
    assert linea.cuota_iva == Decimal("42.00")
    assert linea.total == Decimal("242.00")


def test_linea_redondeo_half_up():
    # 1 x 0,335 € al 10 %: base 0,34 € (HALF_UP), IVA 0,03 €, total 0,37 €.
    linea = LineaPresupuesto("Ajuste", 1, Decimal("0.335"), Decimal("10"))
    assert linea.base == Decimal("0.34")
    assert linea.total == Decimal("0.37")


def test_linea_iva_no_permitido():
    with pytest.raises(ValueError):
        LineaPresupuesto("Servicio", 1, Decimal("10"), Decimal("18"))


def test_presupuesto_suma_lineas_con_distintos_iva():
    ppto = Presupuesto(
        cliente_id=1,
        lineas=[
            LineaPresupuesto("Libro", 1, Decimal("100.00"), Decimal("4")),
            LineaPresupuesto("Comida", 2, Decimal("50.00"), Decimal("10")),
        ],
    )
    assert ppto.base == Decimal("200.00")
    assert ppto.cuota_iva == Decimal("14.00")
    assert ppto.total == Decimal("214.00")


def test_presupuesto_sin_lineas_rechazado():
    with pytest.raises(ValueError):
        Presupuesto(cliente_id=1, lineas=[])


def test_presupuesto_aceptar_solo_desde_borrador_o_enviado():
    ppto = Presupuesto(
        cliente_id=1,
        estado="borrador",
        lineas=[LineaPresupuesto("X", 1, Decimal("10"), Decimal("21"))],
    )
    ppto.aceptar()
    assert ppto.estado == "aceptado"
    with pytest.raises(ValueError):
        ppto.aceptar()


def test_lead_transiciones_permitidas_y_prohibidas():
    lead = Lead("Ana", "ana@example.es")
    assert lead.estado == "nuevo"
    lead.cambiar_estado("contactado")
    lead.cambiar_estado("propuesta")
    lead.cambiar_estado("ganado")
    with pytest.raises(ValueError):
        lead.cambiar_estado("nuevo")


def test_lead_no_puede_saltar_de_nuevo_a_ganado():
    with pytest.raises(ValueError):
        Lead("Ana", "ana@example.es").cambiar_estado("ganado")


def test_cliente_email_invalido():
    with pytest.raises(ValueError):
        Cliente("Ana", "no-es-un-email")


def test_factura_desde_presupuesto_y_cobros():
    ppto = Presupuesto(
        cliente_id=1,
        estado="aceptado",
        lineas=[LineaPresupuesto("X", 1, Decimal("100.00"), Decimal("21"))],
    )
    factura = Factura.desde_presupuesto(ppto, "2026-0001")
    assert factura.total == Decimal("121.00")
    assert factura.pendiente == Decimal("121.00")
    factura.registrar_cobro(Decimal("50.00"))
    assert factura.estado == "parcial"
    assert factura.pendiente == Decimal("71.00")
    factura.registrar_cobro(Decimal("71.00"))
    assert factura.estado == "pagada"


def test_factura_cobro_por_encima_del_pendiente():
    factura = Factura(
        numero="2026-0001", cliente_id=1, base=Decimal("100"), cuota_iva=Decimal("21")
    )
    with pytest.raises(ValueError):
        factura.registrar_cobro(Decimal("121.01"))


def test_factura_solo_desde_presupuesto_aceptado():
    ppto = Presupuesto(
        cliente_id=1,
        estado="borrador",
        lineas=[LineaPresupuesto("X", 1, Decimal("10"), Decimal("21"))],
    )
    with pytest.raises(ValueError):
        Factura.desde_presupuesto(ppto, "2026-0001")


def test_siguiente_numero_factura():
    assert siguiente_numero_factura(None, 2026) == "2026-0001"
    assert siguiente_numero_factura("2026-0009", 2026) == "2026-0010"
    assert siguiente_numero_factura("2025-0042", 2026) == "2026-0001"


def test_conversion_leads():
    leads = [
        Lead("A", "a@b.es", estado="ganado"),
        Lead("B", "b@b.es", estado="nuevo"),
        Lead("C", "c@b.es", estado="perdido"),
        Lead("D", "d@b.es", estado="ganado"),
    ]
    assert conversion_leads(leads) == Decimal("50.00")
    assert conversion_leads([]) == Decimal("0")


def test_redondear():
    assert redondear(Decimal("1.005")) == Decimal("1.01")
    assert redondear(Decimal("1.004")) == Decimal("1.00")
