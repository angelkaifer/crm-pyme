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
  p.hidden = false;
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

const ESTADOS_LEAD = ["nuevo", "contactado", "propuesta", "ganado", "perdido"];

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
  const cifras = [
    ["Ventas del mes", euros(panel.ventas_mes), true],
    ["Pendiente de cobro", euros(panel.pendiente_cobro), false],
    ["Facturas", panel.num_facturas, false],
    ["Clientes", panel.num_clientes, false],
    ["Leads", panel.num_leads, false],
    ["Conversión de leads", panel.conversion_leads_pct + " %", false],
  ];
  document.getElementById("panel").innerHTML = cifras.map(
    ([etiqueta, valor, destacada]) => `<div class="cifra${destacada ? " destacada" : ""}">`
      + `<span>${esc(etiqueta)}</span><strong>${esc(valor)}</strong></div>`,
  ).join("");
}

async function cargarClientes() {
  const busqueda = document.getElementById("buscar-cliente").value;
  const clientes = await pedir("/api/clientes" + (busqueda ? "?busqueda=" + encodeURIComponent(busqueda) : ""));
  document.getElementById("lista-clientes").innerHTML = clientes.length
    ? clientes.map((c) => `<li><span class="nombre">${esc(c.nombre)}</span>`
      + `<span class="detalle"> ${esc(c.email)}${c.telefono ? " · " + esc(c.telefono) : ""}`
      + `${c.nif ? " · NIF " + esc(c.nif) : ""}</span></li>`).join("")
    : "<li class=\"vacio\">Ningún cliente con esa búsqueda. Crea uno nuevo con el formulario de abajo.</li>";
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

function tarjetaLead(l) {
  const siguientes = TRANSICIONES_LEAD[l.estado] || [];
  const selector = siguientes.length
    ? `<select data-lead-estado="${l.id}" aria-label="Cambiar estado de ${esc(l.nombre)}">`
      + siguientes.map((e) => `<option>${e}</option>`).join("")
      + `</select> <button type="button" class="pequeno" data-cambiar-lead="${l.id}">Cambiar estado</button>`
    : "";
  const hoy = new Date().toISOString().slice(0, 10);
  const vencido = l.proximo_seguimiento && l.proximo_seguimiento < hoy
    && l.estado !== "ganado" && l.estado !== "perdido";
  return `<article class="tarjeta-lead estado-${esc(l.estado)}">`
    + `<span class="nombre">${esc(l.nombre)}</span> `
    + `<span class="insignia ${esc(l.estado)}">${esc(l.estado)}</span>`
    + `<p class="importe">${euros(l.importe_estimado)} estimado</p>`
    + `<p class="meta">${l.asesor ? "Asesor: " + esc(l.asesor) : "Sin asesor asignado"}`
    + `${l.origen ? " · Origen: " + esc(l.origen) : ""}</p>`
    + (l.proximo_seguimiento
      ? `<p class="meta${vencido ? " vencido" : ""}">${vencido ? "Seguimiento vencido: " : "Llamar el "}${esc(l.proximo_seguimiento)}</p>`
      : `<p class="meta">Sin seguimiento programado</p>`)
    + `<div class="acciones">${selector}</div></article>`;
}

function pintarEmbudo(todos) {
  const conteo = Object.fromEntries(ESTADOS_LEAD.map((e) => [e, 0]));
  for (const l of todos) if (l.estado in conteo) conteo[l.estado] += 1;
  const total = todos.length || 1;
  document.getElementById("embudo").innerHTML = ESTADOS_LEAD.map((e) => {
    const ancho = (conteo[e] / total) * 100;
    return ancho > 0 ? `<span class="tramo ${e}" style="width:${ancho}%" title="${e}: ${conteo[e]}"></span>` : "";
  }).join("");
  document.getElementById("embudo-leyenda").innerHTML = ESTADOS_LEAD.map((e) =>
    `<li><span class="muestra ${e}"></span>${e} <b>${conteo[e]}</b></li>`).join("");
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
  rellenarSelect(document.getElementById("filtro-asesor"), asesores, asesor, "Todos los asesores");
  pintarEmbudo(todos);
  document.getElementById("lista-leads").innerHTML = leads.length
    ? leads.map(tarjetaLead).join("")
    : "<p class=\"vacio\">Ningún lead con esos filtros. Crea uno nuevo con el formulario de abajo.</p>";
}

function textoSeguimiento(l) {
  return `${l.nombre} — seguimiento ${l.proximo_seguimiento}`
    + `${l.asesor ? " · asesor: " + l.asesor : ""} · estado ${l.estado}`;
}

async function cargarSeguimientos() {
  const dias = document.getElementById("dias-seguimiento").value || "7";
  const datos = await pedir("/api/seguimientos?dias=" + encodeURIComponent(dias));
  const pintar = (lista, clase) => lista.length
    ? lista.map((l) => `<li class="${clase}"><span class="nombre">Llamar a ${esc(l.nombre)}</span>`
      + `<span class="fecha">${esc(l.proximo_seguimiento)}</span>`
      + `<span>${l.asesor ? "Asesor: " + esc(l.asesor) : "Sin asesor"} · ${esc(l.estado)}</span></li>`).join("")
    : "<li class=\"vacio\">Ninguno.</li>";
  document.getElementById("lista-seguimientos-vencidos").innerHTML = pintar(datos.vencidos, "vencida");
  document.getElementById("lista-seguimientos-proximos").innerHTML = pintar(datos.proximos, "proxima");
  document.getElementById("lista-llamadas-hoy").innerHTML =
    pintar(datos.vencidos, "vencida") + pintar(datos.proximos, "proxima");
}

async function cargarPresupuestos() {
  const presupuestos = await pedir("/api/presupuestos");
  document.getElementById("lista-presupuestos").innerHTML = presupuestos.length
    ? presupuestos.map((p) => `<article class="tarjeta-presupuesto">`
      + `<span class="insignia ${esc(p.estado)}">${esc(p.estado)}</span> `
      + `<strong>Presupuesto nº ${p.id}</strong>`
      + `<p class="total">${euros(p.total)}</p>`
      + `<p class="meta">Cliente ${p.cliente_id}</p>`
      + `<div class="acciones">`
      + `<button type="button" class="pequeno secundario" data-imprimir="${p.id}">Imprimir</button>`
      + (p.estado === "borrador" || p.estado === "enviado"
        ? ` <button type="button" class="pequeno" data-aceptar="${p.id}">Aceptar</button>` : "")
      + (p.estado === "aceptado"
        ? ` <button type="button" class="pequeno" data-facturar="${p.id}">Facturar</button>` : "")
      + "</div></article>").join("")
    : "<p class=\"vacio\">Aún no hay presupuestos. Crea el primero con el formulario de abajo.</p>";
}

async function cargarFacturas() {
  const facturas = await pedir("/api/facturas");
  document.getElementById("lista-facturas").innerHTML = facturas.length
    ? facturas.map((f) => {
      const porcentaje = f.total > 0 ? Math.min(100, Math.round((f.cobrado / f.total) * 100)) : 0;
      return `<tr><td class="numero">${esc(f.numero)}</td>`
        + `<td class="dinero">${euros(f.total)}</td>`
        + `<td class="dinero">${euros(f.cobrado)}</td>`
        + `<td class="dinero">${euros(f.pendiente)}</td>`
        + `<td><span class="insignia ${esc(f.estado)}">${esc(f.estado)}</span>`
        + `<div class="barra-cobro" role="img" aria-label="Cobrado ${porcentaje} %"><span style="width:${porcentaje}%"></span></div></td>`
        + `<td>${f.estado !== "pagada"
          ? ` <button type="button" class="pequeno" data-cobrar="${f.id}">Cobrar</button>` : ""}</td></tr>`;
    }).join("")
    : "<tr><td colspan=\"6\" class=\"vacio\">Aún no hay facturas. Factura un presupuesto aceptado y aparecerá aquí.</td></tr>";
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
  document.getElementById("boton-salir").hidden = false;
  document.getElementById("error-login").hidden = true;
  return cargarTodo();
}

document.getElementById("boton-salir").addEventListener("click", () => {
  sessionStorage.removeItem("crm_auth");
  credenciales = "";
  window.location.reload();
});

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
      if (!ventana) {
        mensaje("El navegador bloqueó la ventana de impresión. Permite las ventanas emergentes para esta página y vuelve a pulsar Imprimir.");
        return;
      }
      ventana.document.write(await respuesta.text());
      ventana.document.close();
      ventana.focus();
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
  fila.innerHTML = `<label>Concepto <input name="concepto" placeholder="Diseño web" required></label>
    <label>Cantidad <input name="cantidad" type="number" min="1" value="1" required></label>
    <label>Precio sin IVA (€) <input name="precio_sin_iva" type="number" step="0.01" min="0" value="0" required></label>
    <label>IVA
      <select name="tipo_iva">
        <option value="0">0 %</option><option value="4">4 %</option>
        <option value="10">10 %</option><option value="21" selected>21 %</option>
      </select>
    </label>
    <button type="button" class="quitar-linea secundario pequeno">Quitar línea</button>`;
  fila.querySelector(".quitar-linea").addEventListener("click", () => {
    fila.remove();
    actualizarTotalPresupuesto();
  });
  return fila;
}

function actualizarTotalPresupuesto() {
  let total = 0;
  for (const fila of document.querySelectorAll("#lineas-presupuesto .linea-presupuesto")) {
    const cantidad = Number(fila.querySelector('[name="cantidad"]').value) || 0;
    const precio = Number(fila.querySelector('[name="precio_sin_iva"]').value) || 0;
    const iva = Number(fila.querySelector('[name="tipo_iva"]').value) || 0;
    total += cantidad * precio * (1 + iva / 100);
  }
  document.getElementById("total-presupuesto").textContent = euros(total);
}

document.getElementById("boton-linea").addEventListener("click", () => {
  document.getElementById("lineas-presupuesto").appendChild(nuevaLinea());
  actualizarTotalPresupuesto();
});
document.getElementById("lineas-presupuesto").addEventListener("input", actualizarTotalPresupuesto);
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
    actualizarTotalPresupuesto();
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
