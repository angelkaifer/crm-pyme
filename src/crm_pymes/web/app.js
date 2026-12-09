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

function esc(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function euros(valor) {
  return Number(valor).toFixed(2) + " €";
}

function mensaje(texto, esError = false) {
  const p = document.getElementById("mensaje");
  p.textContent = texto;
  p.classList.toggle("error", esError);
}

// Transiciones permitidas (espejo de TRANSICIONES_LEAD en dominio.py).
const TRANSICIONES_LEAD = {
  nuevo: ["contactado", "perdido"],
  contactado: ["propuesta", "perdido"],
  propuesta: ["ganado", "perdido"],
  ganado: [],
  perdido: ["nuevo"],
};

function rellenarSelect(select, opciones, seleccionado, primeraOpcion) {
  select.innerHTML = "";
  if (primeraOpcion !== undefined) {
    const opcion = document.createElement("option");
    opcion.value = "";
    opcion.textContent = primeraOpcion;
    select.appendChild(opcion);
  }
  for (const valor of opciones) {
    const opcion = document.createElement("option");
    opcion.value = valor;
    opcion.textContent = valor;
    select.appendChild(opcion);
  }
  if (seleccionado !== undefined && seleccionado !== null) select.value = seleccionado;
}

async function cargarPanel() {
  const panel = await pedir("/api/panel");
  document.getElementById("panel").innerHTML = [
    ["Ventas del mes", euros(panel.ventas_mes)],
    ["Pendiente de cobro", euros(panel.pendiente_cobro)],
    ["Facturas", panel.num_facturas],
    ["Clientes", panel.num_clientes],
    ["Leads", panel.num_leads],
    ["Conversión de leads", panel.conversion_leads_pct + " %"],
  ].map(([etiqueta, valor]) => `<div><span>${esc(etiqueta)}</span><strong>${esc(valor)}</strong></div>`).join("");
}

async function cargarClientes() {
  const busqueda = document.getElementById("buscar-cliente").value;
  const clientes = await pedir("/api/clientes" + (busqueda ? "?busqueda=" + encodeURIComponent(busqueda) : ""));
  document.getElementById("lista-clientes").innerHTML =
    clientes.map((c) => `<li>${esc(c.nombre)} — ${esc(c.email)}${c.telefono ? " · " + esc(c.telefono) : ""}${c.nif ? " · NIF " + esc(c.nif) : ""}</li>`).join("");
  const opciones = clientes.map((c) => ({ valor: String(c.id), texto: `${c.nombre} (${c.email})` }));
  for (const id of ["lead-cliente", "presupuesto-cliente"]) {
    const select = document.getElementById(id);
    const previo = select.value;
    select.innerHTML = "";
    if (id === "lead-cliente") {
      const sinCliente = document.createElement("option");
      sinCliente.value = "";
      sinCliente.textContent = "Sin cliente";
      select.appendChild(sinCliente);
    }
    for (const { valor, texto } of opciones) {
      const opcion = document.createElement("option");
      opcion.value = valor;
      opcion.textContent = texto;
      select.appendChild(opcion);
    }
    select.value = previo;
  }
}

async function cargarLeads() {
  const estado = document.getElementById("filtro-lead").value;
  const asesor = document.getElementById("filtro-asesor").value;
  const parametros = new URLSearchParams();
  if (estado) parametros.set("estado", estado);
  if (asesor) parametros.set("asesor", asesor);
  const consulta = parametros.toString();
  const leads = await pedir("/api/leads" + (consulta ? "?" + consulta : ""));
  // Asesores disponibles (de todos los leads, sin filtrar por asesor).
  const todos = await pedir("/api/leads");
  const asesores = [...new Set(todos.map((l) => l.asesor).filter(Boolean))].sort();
  rellenarSelect(document.getElementById("filtro-asesor"), asesores, asesor, "Todos");
  document.getElementById("lista-leads").innerHTML = leads.map((l) => {
    const siguientes = TRANSICIONES_LEAD[l.estado] || [];
    const selector = siguientes.length
      ? `<select data-lead-estado="${l.id}">`
        + siguientes.map((e) => `<option>${e}</option>`).join("")
        + `</select> <button type="button" data-cambiar-lead="${l.id}">Cambiar estado</button>`
      : "";
    return `<li>${esc(l.nombre)} — ${esc(l.estado)} — ${euros(l.importe_estimado)} estimado`
      + `${l.asesor ? " · asesor: " + esc(l.asesor) : ""}`
      + `${l.proximo_seguimiento ? " · seguimiento: " + esc(l.proximo_seguimiento) : ""}`
      + ` ${selector}</li>`;
  }).join("");
}

function textoSeguimiento(l) {
  return `${l.nombre} — seguimiento ${l.proximo_seguimiento}`
    + `${l.asesor ? " · asesor: " + l.asesor : ""} · estado ${l.estado}`;
}

async function cargarSeguimientos() {
  const dias = document.getElementById("dias-seguimiento").value || "7";
  const datos = await pedir("/api/seguimientos?dias=" + encodeURIComponent(dias));
  const pintar = (lista) => lista.map((l) => `<li>${esc(textoSeguimiento(l))}</li>`).join("")
    || "<li>Ninguno.</li>";
  document.getElementById("lista-seguimientos-vencidos").innerHTML = pintar(datos.vencidos);
  document.getElementById("lista-seguimientos-proximos").innerHTML = pintar(datos.proximos);
}

async function cargarPresupuestos() {
  const presupuestos = await pedir("/api/presupuestos");
  document.getElementById("lista-presupuestos").innerHTML =
    presupuestos.map((p) => `<li>#${p.id} cliente ${p.cliente_id} — ${esc(p.estado)} — total ${euros(p.total)}`
      + ` <button type="button" data-imprimir="${p.id}">Imprimir</button>`
      + (p.estado === "borrador" || p.estado === "enviado"
        ? ` <button type="button" data-aceptar="${p.id}">Aceptar</button>` : "")
      + (p.estado === "aceptado"
        ? ` <button type="button" data-facturar="${p.id}">Facturar</button>` : "")
      + "</li>").join("");
}

async function cargarFacturas() {
  const facturas = await pedir("/api/facturas");
  document.getElementById("lista-facturas").innerHTML =
    facturas.map((f) => `<li>${esc(f.numero)} — total ${euros(f.total)} — pendiente ${euros(f.pendiente)} — ${esc(f.estado)}`
      + (f.estado !== "pagada"
        ? ` <button type="button" data-cobrar="${f.id}">Cobrar</button>` : "")
      + "</li>").join("");
}

async function cargarTodo() {
  await cargarPanel();
  await cargarClientes();
  await cargarLeads();
  await cargarSeguimientos();
  await cargarPresupuestos();
  await cargarFacturas();
}

function entrar() {
  document.getElementById("login").hidden = true;
  document.getElementById("app").hidden = false;
  document.getElementById("error-login").hidden = true;
  return cargarTodo();
}

document.getElementById("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = new FormData(evento.target);
  credenciales = btoa(datos.get("usuario") + ":" + datos.get("clave"));
  try {
    await pedir("/api/panel");
    sessionStorage.setItem("crm_auth", credenciales);
    await entrar();
  } catch {
    document.getElementById("error-login").hidden = false;
  }
});

document.getElementById("buscar-cliente").addEventListener("input", () => cargarClientes().catch(() => {}));
document.getElementById("filtro-lead").addEventListener("change", () => cargarLeads().catch(() => {}));
document.getElementById("filtro-asesor").addEventListener("change", () => cargarLeads().catch(() => {}));
document.getElementById("dias-seguimiento").addEventListener("change", () => cargarSeguimientos().catch(() => {}));

document.getElementById("form-cliente").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(evento.target));
  const respuesta = await fetch("/api/clientes", {
    method: "POST", headers: cabeceras(), body: JSON.stringify(datos),
  });
  mensaje(respuesta.ok ? "Cliente guardado." : "Error: " + (await respuesta.text()), !respuesta.ok);
  if (respuesta.ok) { evento.target.reset(); await cargarTodo(); }
});

document.getElementById("form-lead").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(evento.target));
  const cuerpo = {
    nombre: datos.nombre,
    email: datos.email,
    estado: datos.estado,
    origen: datos.origen || null,
    importe_estimado: datos.importe_estimado || "0",
    cliente_id: datos.cliente_id ? Number(datos.cliente_id) : null,
    asesor: datos.asesor || null,
    proximo_seguimiento: datos.proximo_seguimiento || null,
  };
  const respuesta = await fetch("/api/leads", {
    method: "POST", headers: cabeceras(), body: JSON.stringify(cuerpo),
  });
  mensaje(respuesta.ok ? "Lead guardado." : "Error: " + (await respuesta.text()), !respuesta.ok);
  if (respuesta.ok) { evento.target.reset(); await cargarTodo(); }
});

// Acciones por lead / presupuesto / factura (delegación en la sección principal).
document.getElementById("app").addEventListener("click", async (evento) => {
  const boton = evento.target.closest("button[data-cambiar-lead], button[data-imprimir], button[data-aceptar], button[data-facturar], button[data-cobrar]");
  if (!boton) return;
  try {
    if (boton.dataset.cambiarLead) {
      const leadId = boton.dataset.cambiarLead;
      const nuevoEstado = document.querySelector(`[data-lead-estado="${leadId}"]`).value;
      const respuesta = await fetch(`/api/leads/${leadId}`, {
        method: "PATCH", headers: cabeceras(), body: JSON.stringify({ estado: nuevoEstado }),
      });
      if (!respuesta.ok) throw new Error(await respuesta.text());
      mensaje(`Lead ${leadId} ahora en estado ${nuevoEstado}.`);
      await cargarLeads();
      await cargarSeguimientos();
      await cargarPanel();
    } else if (boton.dataset.imprimir) {
      const respuesta = await fetch(`/api/presupuestos/${boton.dataset.imprimir}/imprimir`, {
        headers: cabeceras(),
      });
      if (!respuesta.ok) throw new Error(await respuesta.text());
      const ventana = window.open("", "_blank");
      ventana.document.write(await respuesta.text());
      ventana.document.close();
    } else if (boton.dataset.aceptar) {
      const respuesta = await fetch(`/api/presupuestos/${boton.dataset.aceptar}/aceptar`, {
        method: "POST", headers: cabeceras(),
      });
      if (!respuesta.ok) throw new Error(await respuesta.text());
      mensaje("Presupuesto aceptado.");
      await cargarPresupuestos();
    } else if (boton.dataset.facturar) {
      const respuesta = await fetch(`/api/presupuestos/${boton.dataset.facturar}/facturar`, {
        method: "POST", headers: cabeceras(),
      });
      if (!respuesta.ok) throw new Error(await respuesta.text());
      const factura = await respuesta.json();
      mensaje(`Factura ${factura.numero} creada.`);
      await cargarTodo();
    } else if (boton.dataset.cobrar) {
      document.querySelector('#form-cobro input[name="factura_id"]').value = boton.dataset.cobrar;
      document.getElementById("form-cobro").scrollIntoView();
    }
  } catch (error) {
    mensaje("Error: " + error.message, true);
  }
});

// Líneas del nuevo presupuesto (dinámicas, sin límite).
function nuevaLinea() {
  const fila = document.createElement("div");
  fila.className = "linea-presupuesto";
  fila.innerHTML = `<label>Concepto <input name="concepto" required></label>
    <label>Cantidad <input name="cantidad" type="number" min="1" value="1" required></label>
    <label>Precio sin IVA (€) <input name="precio_sin_iva" type="number" step="0.01" min="0" value="0" required></label>
    <label>IVA
      <select name="tipo_iva">
        <option value="0">0 %</option><option value="4">4 %</option>
        <option value="10">10 %</option><option value="21" selected>21 %</option>
      </select>
    </label>
    <button type="button" class="quitar-linea">Quitar línea</button>`;
  fila.querySelector(".quitar-linea").addEventListener("click", () => fila.remove());
  return fila;
}

document.getElementById("boton-linea").addEventListener("click", () => {
  document.getElementById("lineas-presupuesto").appendChild(nuevaLinea());
});
document.getElementById("lineas-presupuesto").appendChild(nuevaLinea());

document.getElementById("form-presupuesto").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = new FormData(evento.target);
  const lineas = [...document.querySelectorAll("#lineas-presupuesto .linea-presupuesto")].map((fila) => ({
    concepto: fila.querySelector('[name="concepto"]').value,
    cantidad: Number(fila.querySelector('[name="cantidad"]').value),
    precio_sin_iva: fila.querySelector('[name="precio_sin_iva"]').value,
    tipo_iva: fila.querySelector('[name="tipo_iva"]').value,
  }));
  const cuerpo = { cliente_id: Number(datos.get("cliente_id")), lineas };
  const respuesta = await fetch("/api/presupuestos", {
    method: "POST", headers: cabeceras(), body: JSON.stringify(cuerpo),
  });
  mensaje(respuesta.ok ? "Presupuesto guardado." : "Error: " + (await respuesta.text()), !respuesta.ok);
  if (respuesta.ok) {
    document.getElementById("lineas-presupuesto").innerHTML = "";
    document.getElementById("lineas-presupuesto").appendChild(nuevaLinea());
    await cargarPresupuestos();
    await cargarPanel();
  }
});

document.getElementById("form-cobro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(evento.target));
  const respuesta = await fetch(`/api/facturas/${datos.factura_id}/cobros`, {
    method: "POST", headers: cabeceras(),
    body: JSON.stringify({ importe: datos.importe, metodo: datos.metodo || null }),
  });
  mensaje(respuesta.ok ? "Cobro registrado." : "Error: " + (await respuesta.text()), !respuesta.ok);
  if (respuesta.ok) { evento.target.reset(); await cargarTodo(); }
});

// Descarga CSV con la sesión actual (un enlace directo pediría las
// credenciales de nuevo, porque la autenticación va en la cabecera).
document.getElementById("boton-csv").addEventListener("click", async () => {
  const respuesta = await fetch("/api/exportar/facturas.csv", { headers: cabeceras() });
  if (!respuesta.ok) { mensaje("Error: " + (await respuesta.text()), true); return; }
  const enlace = document.createElement("a");
  enlace.href = URL.createObjectURL(await respuesta.blob());
  enlace.download = "facturas.csv";
  enlace.click();
  URL.revokeObjectURL(enlace.href);
});

// Si ya hay sesión guardada, entrar directamente.
if (credenciales) {
  pedir("/api/panel").then(() => entrar()).catch(() => sessionStorage.removeItem("crm_auth"));
}
