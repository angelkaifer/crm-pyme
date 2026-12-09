"""Pruebas de asesor, seguimientos y presupuesto imprimible.

Los datos de demo siembran seguimientos relativos a hoy (mañana, +3 y +5
días; uno vencido hace 2 días), así que estas pruebas no dependen de la
fecha en que se ejecuten.
"""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from crm_pymes import servicios
from crm_pymes.api import crear_app
from crm_pymes.infra_db import crear_motor, crear_tablas

AUTH = ("admin", "admin1234")
HOY = date.today()


def cliente_prueba():
    motor = crear_motor("sqlite:///:memory:")
    return TestClient(crear_app(motor))


def test_filtro_leads_por_asesor():
    c = cliente_prueba()
    carmen = c.get("/api/leads", params={"asesor": "Carmen López"}, auth=AUTH).json()
    assert [lead["nombre"] for lead in carmen] == ["Ana Torres", "Luis Ruiz", "Marta Gil"]
    diego = c.get("/api/leads", params={"asesor": "Diego Martín"}, auth=AUTH).json()
    assert [lead["nombre"] for lead in diego] == ["Pedro Sánchez"]
    assert c.get("/api/leads", params={"asesor": "Nadie"}, auth=AUTH).json() == []
    # Combinado con el filtro por estado: solo los nuevos de Carmen (ninguno).
    nuevos_carmen = c.get(
        "/api/leads", params={"asesor": "Carmen López", "estado": "nuevo"}, auth=AUTH
    ).json()
    assert nuevos_carmen == []


def test_seguimientos_proximos_ordenados_y_vencidos():
    c = cliente_prueba()
    datos = c.get("/api/seguimientos", params={"dias": 7}, auth=AUTH).json()
    proximos = datos["proximos"]
    assert [lead["nombre"] for lead in proximos] == ["Luis Ruiz", "Marta Gil", "Pedro Sánchez"]
    fechas = [lead["proximo_seguimiento"] for lead in proximos]
    assert fechas == sorted(fechas)  # el más urgente primero
    assert fechas[0] == (HOY + timedelta(days=1)).isoformat()
    assert proximos[0]["asesor"] == "Carmen López"
    assert proximos[2]["asesor"] == "Diego Martín"
    vencidos = datos["vencidos"]
    assert [lead["nombre"] for lead in vencidos] == ["Jorge Díaz"]
    assert vencidos[0]["proximo_seguimiento"] == (HOY - timedelta(days=2)).isoformat()
    assert vencidos[0]["asesor"] is None  # sin asesor, pero aparece igual


def test_seguimientos_dias_limita_el_horizonte():
    c = cliente_prueba()
    datos = c.get("/api/seguimientos", params={"dias": 2}, auth=AUTH).json()
    assert [lead["nombre"] for lead in datos["proximos"]] == ["Luis Ruiz"]
    assert c.get("/api/seguimientos", params={"dias": 0}, auth=AUTH).json()["proximos"] == []


def test_seguimientos_vencidos_excluye_leads_cerrados():
    motor = crear_motor("sqlite:///:memory:")
    crear_tablas(motor)
    ayer = HOY - timedelta(days=1)
    servicios.crear_lead(
        motor,
        {
            "nombre": "Ganado viejo",
            "email": "ganado@example.es",
            "estado": "ganado",
            "proximo_seguimiento": ayer,
        },
    )
    servicios.crear_lead(
        motor,
        {
            "nombre": "Perdido viejo",
            "email": "perdido@example.es",
            "estado": "perdido",
            "proximo_seguimiento": ayer,
        },
    )
    servicios.crear_lead(
        motor,
        {
            "nombre": "Abierto vencido",
            "email": "abierto@example.es",
            "estado": "nuevo",
            "proximo_seguimiento": ayer,
        },
    )
    assert [lead["nombre"] for lead in servicios.seguimientos_vencidos(motor)] == [
        "Abierto vencido"
    ]
    assert servicios.seguimientos_proximos(motor, dias=7) == []


def test_imprimir_presupuesto_html_con_totales():
    c = cliente_prueba()
    respuesta = c.get("/api/presupuestos/1/imprimir", auth=AUTH)
    assert respuesta.status_code == 200
    assert "text/html" in respuesta.headers["content-type"]
    html = respuesta.text
    assert "Mi Pyme" in html  # empresa
    assert "Cafetería La Plaza" in html  # cliente
    assert "Diseño de carta y menú" in html
    assert "Impresión de 200 cartas" in html
    assert "580.00 €" in html  # base
    assert "121.80 €" in html  # cuota IVA
    assert "701.80 €" in html  # total
    assert "window.print()" in html  # botón imprimir / guardar como PDF
    # Salida cómoda si se pulsa Imprimir por error: botón Volver visible en
    # pantalla (oculto al imprimir) que cierra la pestaña o vuelve a la app.
    assert "Volver a la cartera" in html
    assert "window.close()" in html
    assert c.get("/api/presupuestos/999/imprimir", auth=AUTH).status_code == 404


def test_lead_sin_asesor_ni_seguimiento_no_rompe_listados():
    c = cliente_prueba()
    creado = c.post(
        "/api/leads",
        auth=AUTH,
        json={"nombre": "Sin asignar", "email": "sin@example.es"},
    )
    assert creado.status_code == 201
    assert creado.json()["asesor"] is None
    assert creado.json()["proximo_seguimiento"] is None
    leads = c.get("/api/leads", auth=AUTH).json()
    assert len(leads) == 7
    sin_asignar = [lead for lead in leads if lead["nombre"] == "Sin asignar"][0]
    assert sin_asignar["asesor"] is None and sin_asignar["proximo_seguimiento"] is None
    # Los seguimientos siguen funcionando y no incluyen al lead sin fecha.
    datos = c.get("/api/seguimientos", auth=AUTH).json()
    nombres = [lead["nombre"] for lead in datos["proximos"] + datos["vencidos"]]
    assert "Sin asignar" not in nombres
