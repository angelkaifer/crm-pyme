"""Pruebas de la API con SQLite en memoria y datos de demo sembrados."""

from fastapi.testclient import TestClient

from crm_pymes.api import crear_app
from crm_pymes.infra_db import crear_motor

AUTH = ("admin", "admin1234")


def cliente_prueba():
    motor = crear_motor("sqlite:///:memory:")
    return TestClient(crear_app(motor))


def test_salud_sin_autenticacion():
    assert cliente_prueba().get("/salud").json()["estado"] == "ok"


def test_panel_requiere_autenticacion():
    assert cliente_prueba().get("/api/panel").status_code == 401


def test_panel_con_datos_de_demo():
    respuesta = cliente_prueba().get("/api/panel", auth=AUTH)
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["num_clientes"] == 5
    assert datos["num_leads"] == 6
    assert datos["num_facturas"] == 2
    # 1 de 6 leads ganado -> 16,67 %; ventas del mes = 701,80 + 605,00.
    assert datos["conversion_leads_pct"] == "16.67"
    assert datos["ventas_mes"] == "1306.80"
    assert datos["pendiente_cobro"] == "405.00"


def test_crear_y_buscar_cliente():
    c = cliente_prueba()
    creado = c.post(
        "/api/clientes",
        auth=AUTH,
        json={"nombre": "Panadería San José", "email": "hola@pansanjose.es"},
    )
    assert creado.status_code == 201
    buscado = c.get("/api/clientes", params={"busqueda": "Panadería"}, auth=AUTH).json()
    assert len(buscado) == 1 and buscado[0]["email"] == "hola@pansanjose.es"


def test_crear_cliente_email_duplicado():
    c = cliente_prueba()
    respuesta = c.post(
        "/api/clientes", auth=AUTH, json={"nombre": "Otro", "email": "hola@cafelaplaza.es"}
    )
    assert respuesta.status_code == 400


def test_lead_filtro_y_transicion_invalida():
    c = cliente_prueba()
    nuevos = c.get("/api/leads", params={"estado": "nuevo"}, auth=AUTH).json()
    assert len(nuevos) == 2
    lead_id = nuevos[0]["id"]
    assert c.patch(f"/api/leads/{lead_id}", auth=AUTH, json={"estado": "ganado"}).status_code == 400
    assert (
        c.patch(f"/api/leads/{lead_id}", auth=AUTH, json={"estado": "contactado"}).json()["estado"]
        == "contactado"
    )


def test_flujo_presupuesto_factura_cobro():
    c = cliente_prueba()
    ppto = c.post(
        "/api/presupuestos",
        auth=AUTH,
        json={
            "cliente_id": 1,
            "lineas": [
                {
                    "concepto": "Servicio",
                    "cantidad": 2,
                    "precio_sin_iva": "100.00",
                    "tipo_iva": "21",
                }
            ],
        },
    ).json()
    assert ppto["total"] == "242.00"
    assert c.post(f"/api/presupuestos/{ppto['id']}/aceptar", auth=AUTH).status_code == 200
    factura = c.post(f"/api/presupuestos/{ppto['id']}/facturar", auth=AUTH).json()
    assert factura["numero"].endswith("-0003")  # la demo ya trae 2 facturas
    assert factura["total"] == "242.00"
    cobro = c.post(
        f"/api/facturas/{factura['id']}/cobros",
        auth=AUTH,
        json={"importe": "242.00", "metodo": "transferencia"},
    ).json()
    assert cobro["estado"] == "pagada" and cobro["pendiente"] == "0.00"
    # Un cobro extra ya no cabe: la factura está pagada.
    assert (
        c.post(
            f"/api/facturas/{factura['id']}/cobros", auth=AUTH, json={"importe": "1.00"}
        ).status_code
        == 400
    )


def test_presupuesto_sin_lineas_da_400():
    c = cliente_prueba()
    respuesta = c.post("/api/presupuestos", auth=AUTH, json={"cliente_id": 1, "lineas": []})
    assert respuesta.status_code == 422  # validación de Pydantic (min_length=1)


def test_exportar_csv_facturas():
    c = cliente_prueba()
    respuesta = c.get("/api/exportar/facturas.csv", auth=AUTH)
    assert respuesta.status_code == 200
    assert "numero,cliente_id,base" in respuesta.text
    assert "-0001" in respuesta.text


def test_web_principal_sirve_html():
    respuesta = cliente_prueba().get("/")
    assert respuesta.status_code == 200
    assert "CRM Pyme" in respuesta.text


def test_web_incluye_formularios_y_secciones():
    """La interfaz permite probar todo lo principal sin salir de ella."""
    html = cliente_prueba().get("/").text
    # Formularios: cliente, lead, presupuesto (con líneas) y cobro.
    for identificador in (
        "form-cliente",
        "form-lead",
        "filtro-asesor",
        "form-presupuesto",
        "lineas-presupuesto",
        "boton-linea",
        "form-cobro",
    ):
        assert identificador in html
    # Listados y acciones: panel, seguimientos, presupuestos, facturas, CSV.
    for identificador in (
        "panel",
        "lista-seguimientos-vencidos",
        "lista-seguimientos-proximos",
        "dias-seguimiento",
        "lista-presupuestos",
        "lista-facturas",
        "boton-csv",
    ):
        assert identificador in html
    # app.js referencia los endpoints de acciones (aceptar, facturar, imprimir).
    js = cliente_prueba().get("/app.js").text
    for fragmento in ("/aceptar", "/facturar", "/imprimir", "/api/seguimientos", "/api/leads"):
        assert fragmento in js


def test_web_rediseno_cartera_comercial():
    """Rediseño 2026-12-09: identidad propia de oficina comercial.

    Marcador, llamadas de hoy, embudo de ventas, tarjetas de pipeline,
    total estimado del presupuesto en vivo y botón de salida.
    """
    html = cliente_prueba().get("/").text
    for identificador in (
        "Cartera comercial",
        "lista-llamadas-hoy",
        "embudo",
        "lista-leads",
        "total-presupuesto",
        "boton-salir",
    ):
        assert identificador in html
    css = cliente_prueba().get("/estilos.css").text
    assert "#e4572e" in css  # naranja de cierre, acento propio del proyecto
    assert "oficina comercial" in css
    js = cliente_prueba().get("/app.js").text
    for fragmento in ("tarjeta-lead", "pintarEmbudo", "actualizarTotalPresupuesto", "barra-cobro"):
        assert fragmento in js
