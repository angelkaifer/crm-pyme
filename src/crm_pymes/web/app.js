// Frontend sin build: fetch contra la propia API, con autenticación básica.
let credenciales = sessionStorage.getItem("crm_auth") || "";

function cabeceras() {
  return { Authorization: "Basic " + credenciales, "Content-Type": "application/json" };
}

async function pedir(ruta) {
  const respuesta = await fetch(ruta, { headers: cabeceras() });
  if (!respuesta.ok) throw new Error(await respuesta.text());
  return respuesta.json();
}

function euros(valor) {
  return Number(valor).toFixed(2) + " €";
}

async function cargarTodo() {
  const panel = await pedir("/api/panel");
  document.getElementById("panel").innerHTML = [
    ["Ventas del mes", euros(panel.ventas_mes)],
    ["Pendiente de cobro", euros(panel.pendiente_cobro)],
    ["Facturas", panel.num_facturas],
    ["Clientes", panel.num_clientes],
    ["Leads", panel.num_leads],
    ["Conversión de leads", panel.conversion_leads_pct + " %"],
  ].map(([etiqueta, valor]) => `<div><span>${etiqueta}</span><strong>${valor}</strong></div>`).join("");

  const busqueda = document.getElementById("buscar-cliente").value;
  const clientes = await pedir("/api/clientes" + (busqueda ? "?busqueda=" + encodeURIComponent(busqueda) : ""));
  document.getElementById("lista-clientes").innerHTML =
    clientes.map((c) => `<li>${c.nombre} — ${c.email}${c.telefono ? " · " + c.telefono : ""}</li>`).join("");

  const estado = document.getElementById("filtro-lead").value;
  const leads = await pedir("/api/leads" + (estado ? "?estado=" + estado : ""));
  document.getElementById("lista-leads").innerHTML =
    leads.map((l) => `<li>${l.nombre} — ${l.estado} — ${euros(l.importe_estimado)} estimado</li>`).join("");

  const presupuestos = await pedir("/api/presupuestos");
  document.getElementById("lista-presupuestos").innerHTML =
    presupuestos.map((p) => `<li>#${p.id} cliente ${p.cliente_id} — ${p.estado} — total ${euros(p.total)}</li>`).join("");

  const facturas = await pedir("/api/facturas");
  document.getElementById("lista-facturas").innerHTML =
    facturas.map((f) => `<li>${f.numero} — total ${euros(f.total)} — pendiente ${euros(f.pendiente)} — ${f.estado}</li>`).join("");
}

document.getElementById("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = new FormData(evento.target);
  credenciales = btoa(datos.get("usuario") + ":" + datos.get("clave"));
  try {
    await pedir("/api/panel");
    sessionStorage.setItem("crm_auth", credenciales);
    document.getElementById("login").hidden = true;
    document.getElementById("app").hidden = false;
    document.getElementById("error-login").hidden = true;
    await cargarTodo();
  } catch {
    document.getElementById("error-login").hidden = false;
  }
});

document.getElementById("buscar-cliente").addEventListener("input", () => cargarTodo().catch(() => {}));
document.getElementById("filtro-lead").addEventListener("change", () => cargarTodo().catch(() => {}));

document.getElementById("form-cliente").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(evento.target));
  const respuesta = await fetch("/api/clientes", {
    method: "POST", headers: cabeceras(), body: JSON.stringify(datos),
  });
  document.getElementById("mensaje").textContent =
    respuesta.ok ? "Cliente guardado." : "Error: " + (await respuesta.text());
  if (respuesta.ok) { evento.target.reset(); await cargarTodo(); }
});

document.getElementById("form-cobro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(evento.target));
  const respuesta = await fetch(`/api/facturas/${datos.factura_id}/cobros`, {
    method: "POST", headers: cabeceras(),
    body: JSON.stringify({ importe: datos.importe, metodo: datos.metodo || null }),
  });
  document.getElementById("mensaje").textContent =
    respuesta.ok ? "Cobro registrado." : "Error: " + (await respuesta.text());
  if (respuesta.ok) { evento.target.reset(); await cargarTodo(); }
});

// Si ya hay sesión guardada, entrar directamente.
if (credenciales) {
  pedir("/api/panel").then(() => {
    document.getElementById("login").hidden = true;
    document.getElementById("app").hidden = false;
    return cargarTodo();
  }).catch(() => sessionStorage.removeItem("crm_auth"));
}
