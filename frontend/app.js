// ====================== Helpers de API ======================
// Desde el celular: si el servidor pide el PIN (cookie vencida o PIN cambiado), a la pantalla del PIN
function siPidePin(res) {
  if (res.status === 401) { location.href = "/pin.html"; throw new Error("Hay que ingresar el PIN"); }
}
async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  siPidePin(res);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  return res.json();
}
const apiGet = (p) => api("GET", p);

// GET que además devuelve el total sin paginar (header X-Total-Count)
async function apiGetConTotal(path) {
  const res = await fetch(path);
  siPidePin(res);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  const total = +(res.headers.get("X-Total-Count") || 0);
  return { items: await res.json(), total };
}

async function apiUpload(path, formData) {
  const res = await fetch(path, { method: "POST", body: formData });
  siPidePin(res);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}

const money = (n) => "$" + Number(n || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
// Montos de venta: el negocio no usa centavos, se muestran en pesos enteros
const pesos = (n) => "$" + Math.round(Number(n || 0)).toLocaleString("es-AR");
// Igual, pero un negativo se ve "−$2.800" (y no "$-2.800")
const pesosSigno = (n) => (Math.round(Number(n || 0)) < 0 ? "−" + pesos(-n) : pesos(n));
// Deja solo dígitos en un campo de monto (son de texto a propósito: sin flechas,
// sin cambios con la ruedita del mouse ni con las teclas arriba/abajo).
function limpiarEntero(input) {
  const limpio = input.value.replace(/\D/g, "");
  if (limpio !== input.value) {
    // Si tipearon coma o punto, avisamos: lo que sigan escribiendo NO son centavos
    if (/[.,]/.test(input.value)) toast("Los montos van sin centavos: escribí solo los pesos", true);
    input.value = limpio;
  }
  return +limpio || 0;
}
const CAMPO_ENTERO = `type="text" inputmode="numeric" autocomplete="off"`;
const fechaCorta = (s) => new Date(s).toLocaleString("es-AR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const horaCorta = (s) => new Date(s).toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit", hour12: false });
// Fecha y hora para tablas: "17/11/2026 18:01". Cada parte nunca se corta, pero en una
// pantalla angosta la hora puede pasar al renglón de abajo.
const fechaHoraHTML = (s) => { const d = new Date(s); return `<span class="nw">${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()}</span> <span class="nw">${pad2(d.getHours())}:${pad2(d.getMinutes())}</span>`; };
// Días como texto AAAA-MM-DD en la fecha LOCAL de la PC (no UTC)
const pad2 = (n) => String(n).padStart(2, "0");
const isoLocal = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const hoyISO = () => isoLocal(new Date());
const deISO = (s) => { const [a, m, d] = s.split("-").map(Number); return new Date(a, m - 1, d); };
const sumarDias = (s, n) => { const d = deISO(s); d.setDate(d.getDate() + n); return isoLocal(d); };
const esDiaISO = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s || "") && isoLocal(deISO(s)) === s;
const DIAS_ES = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
// "martes 17 de noviembre de 2026" (con mayúscula: "Martes 17 de ...")
const fechaLargaES = (s) => { const d = deISO(s); return `${DIAS_ES[d.getDay()]} ${d.getDate()} de ${MESES_ES[d.getMonth()]} de ${d.getFullYear()}`; };
const fechaTitulo = (s) => { const t = fechaLargaES(s); return t[0].toUpperCase() + t.slice(1); };
// "lun 17/11"
const diaCorto = (s) => { const d = deISO(s); return `${DIAS_ES[d.getDay()].slice(0, 3)} ${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}`; };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ====================== Guardar sin cargas dobles ======================
// Mientras guarda, el botón queda deshabilitado y dice "Guardando..." (un segundo toque
// o un Enter repetido no hace nada). Si falla, vuelve a estar como antes para reintentar.
async function guardando(boton, fn) {
  if (boton && boton.dataset.guardando) return undefined;
  const antes = boton ? { html: boton.innerHTML, disabled: boton.disabled } : null;
  if (boton) { boton.dataset.guardando = "1"; boton.disabled = true; boton.innerHTML = `<span class="spin"></span> Guardando...`; }
  try { return await fn(); }
  finally {
    if (boton) { delete boton.dataset.guardando; boton.disabled = antes.disabled; boton.innerHTML = antes.html; }
  }
}
// Clave única de cada envío: si la misma venta / cobro / movimiento llega dos veces
// (doble toque, reintento con mala señal), el servidor la registra una sola vez.
// crypto.randomUUID solo existe en https o en esta PC: en el celular (http) se arma otra.
function nuevaClave() {
  try { if (crypto.randomUUID) return crypto.randomUUID(); } catch (e) {}
  const r = new Uint32Array(4);
  try { crypto.getRandomValues(r); } catch (e) { r.forEach((_, i) => { r[i] = Math.random() * 2 ** 32; }); }
  return Date.now().toString(36) + "-" + [...r].map((n) => n.toString(36)).join("-");
}
// ====================== Enter y Esc en todos los formularios ======================
// UNA sola función para toda la app (no hay que conectar nada formulario por formulario):
// - Enter en un campo = tocar el botón principal de su formulario (Guardar / Confirmar /
//   Cobrar...). Formulario = la ventana abierta, o el bloque marcado con `data-form` en una
//   pantalla. Botón principal = el marcado `data-principal` o, en las ventanas, el botón de
//   acción (verde o amarillo) visible que no sea de borrar.
// - Si falta un dato obligatorio (etiqueta con *, `required` o `data-requerido`), no guarda:
//   lleva el foco a ese campo.
// - En un texto de varias líneas, Shift+Enter agrega una línea.
// - Enter nunca toca un botón de borrar. Esc cierra la ventana sin guardar.
// - Anda con el Enter del teclado del celular (en un textarea a veces no llega como tecla
//   "Enter" sino como un salto de línea: se ataja igual).
// Lo que maneja su propio Enter (elegir de una lista, el editor de una celda) lo frena antes.
const visibleYActivo = (el) => !!el && el.offsetParent !== null && !el.disabled && !el.classList.contains("hidden");
const esBotonBorrar = (b) => b.classList.contains("red") || b.dataset.del != null || /🗑|borrar|eliminar/i.test(b.textContent);
const modalAbierto = () => !document.getElementById("modal-overlay").classList.contains("hidden");
function formularioDe(el) {
  return el.closest("[data-form]") || (el.closest("#modal-body") && modalAbierto() ? document.getElementById("modal-body") : null);
}
function botonPrincipal(form) {
  const marcados = [...form.querySelectorAll("[data-principal]")].filter(visibleYActivo);
  if (marcados.length) return marcados[marcados.length - 1];
  if (form.id !== "modal-body") return null;      // en las pantallas, solo el marcado
  const cands = [...form.querySelectorAll("button.btn.accent, button.btn.green")]
    .filter((b) => visibleYActivo(b) && !esBotonBorrar(b) && !b.closest("table") && !b.closest("[data-form]"));
  const abajo = cands.filter((b) => b.closest(".modal-acciones"));
  return (abajo.length ? abajo : cands).pop() || null;
}
function etiquetaDe(el) {
  const f = el.closest(".field") || el.parentElement?.closest("div");
  const lab = f?.querySelector("label");
  return lab ? lab.textContent.replace(/\*|\(.*?\)/g, "").replace(/\s*\$\s*$/, "").trim() : "";
}
function esObligatorio(el) {
  if (el.required || el.dataset.requerido != null) return true;
  const f = el.closest(".field");
  const lab = f?.querySelector("label");
  return !!lab && /\*\s*$/.test(lab.textContent.trim()) &&
    f.querySelectorAll("input:not([type=hidden]):not([type=checkbox]), select, textarea").length === 1;
}
function campoQueFalta(form) {
  for (const el of form.querySelectorAll("input, select, textarea")) {
    if (el.offsetParent === null || el.disabled || el.type === "hidden" || el.type === "checkbox") continue;
    if (el._falta) { const f = el._falta(); if (f) return f; continue; }
    if (esObligatorio(el) && !String(el.value ?? "").trim()) return el;
  }
  return null;
}
// Enter en `el`: hace lo del botón principal de su formulario. true si había a qué.
function enterEnFormulario(el) {
  const form = formularioDe(el);
  const btn = form && botonPrincipal(form);
  if (!btn) return false;
  const falta = campoQueFalta(form);
  if (falta) {
    const nombre = etiquetaDe(falta);
    toast(nombre ? `Falta completar: ${nombre}` : "Falta completar un dato", true);
    falta.focus();
    return true;
  }
  btn.click();
  return true;
}
let shiftEnter = false;   // el último Enter fue con Shift (su salto de línea se deja pasar)
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (!e.defaultPrevented && modalAbierto()) { e.preventDefault(); document.getElementById("modal-close").click(); }
    return;
  }
  if (e.key !== "Enter" || e.isComposing || e.defaultPrevented) return;
  const el = e.target;
  if (el.tagName === "BUTTON") { if (esBotonBorrar(el)) e.preventDefault(); return; }   // Enter nunca borra
  if (!el.matches?.("input, select, textarea") || el.matches("[data-sin-enter], input[type=search], input[type=file]")) return;
  if (el.tagName === "TEXTAREA" && e.shiftKey) { shiftEnter = true; return; }               // nueva línea
  if (enterEnFormulario(el)) e.preventDefault();
});
document.addEventListener("beforeinput", (e) => {          // Enter del celular en un textarea
  if (e.target.tagName !== "TEXTAREA" || (e.inputType !== "insertLineBreak" && e.inputType !== "insertParagraph")) return;
  if (shiftEnter) { shiftEnter = false; return; }
  if (e.target.matches("[data-sin-enter]")) return;
  if (enterEnFormulario(e.target)) e.preventDefault();
});
// En el celular, la tecla Enter dice "Listo" en los campos de un formulario
document.addEventListener("focusin", (e) => {
  const el = e.target;
  if (el.matches?.("input, textarea") && !el.hasAttribute("enterkeyhint") && formularioDe(el)) el.setAttribute("enterkeyhint", "done");
});
// Fecha (y hora opcional) de algo que pasó otro día: por defecto hoy; nunca futuro.
// Cuenta en la caja, el resumen y las métricas de ESE día (lo cargado guarda aparte cuándo).
function camposFechaHoraHTML(prefix, { dia = hoyISO(), hora = "", etiqueta = "Fecha" } = {}) {
  return `<div class="inline fecha-hora" style="align-items:flex-end">
    <div class="field" style="flex:0 0 170px"><label>${etiqueta}</label>
      <input type="date" id="${prefix}-fecha" value="${dia}" max="${hoyISO()}" /></div>
    <div class="field" style="flex:0 0 130px"><label>Hora <span class="muted">(opcional)</span></label>
      <input type="time" id="${prefix}-hora" value="${hora}" /></div>
  </div>`;
}
const horaActual = () => { const d = new Date(); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`; };
// {fecha, hora} para la API (nada si es hoy sin hora: el servidor usa "ahora"). Error si es futuro.
function leerFechaHora(prefix) {
  const f = document.getElementById(`${prefix}-fecha`).value || hoyISO();
  const h = document.getElementById(`${prefix}-hora`).value || "";
  if (!esDiaISO(f)) throw new Error("La fecha no es válida");
  if (f > hoyISO()) throw new Error("No se puede registrar en una fecha futura");
  if (h && f === hoyISO() && h > horaActual()) throw new Error("Esa hora todavía no pasó");
  const r = {};
  if (f !== hoyISO() || h) r.fecha = f;
  if (h) r.hora = h;
  return r;
}
// "cargado el 19/11/2026 10:32" si se cargó otro día que el que pasó
const cargadoEl = (fecha, registrada) => (registrada && fechaDia(registrada) !== fechaDia(fecha)
  ? `cargado el ${fechaDia(registrada)} ${horaCorta(registrada)}` : "");
// Toast de "guardado": si ese día ya tenía la caja cerrada, lo avisa (el cierre quedó desactualizado)
function avisarGuardado(msg, r) {
  if (r && r.aviso_cierre) toast(`${msg} · ⚠ ${r.aviso_cierre}`, true, { texto: "Entendido", fn: () => {}, ms: 10000 });
  else toast(msg);
}

// "¿$150.000? Es bastante más que un gasto normal. ¿Está bien el monto?" (movimientos de caja)
function montoRaroConfirmado(monto, umbral, que = "lo normal") {
  if (!umbral || monto <= umbral) return true;
  return confirm(`¿${pesos(monto)}? Es bastante más que ${que}. ¿Está bien el monto?`);
}

// ====================== UI: toast y modal ======================
// accion (opcional): { texto: "Deshacer", fn, ms } agrega un botón y el aviso dura más
let toastTimer = null;
function toast(msg, error = false, accion = null) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  if (accion) {
    const b = document.createElement("button");
    b.className = "toast-accion";
    b.textContent = accion.texto;
    b.onclick = () => { clearTimeout(toastTimer); t.classList.add("hidden"); accion.fn(); };
    t.append(" ", b);
  }
  t.className = "toast" + (error ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), accion ? (accion.ms || 6000) : 3200);
}

function openModal(title, html, opts = {}) {
  document.querySelector("#modal-overlay .modal").classList.toggle("wide", !!opts.ancho);
  document.getElementById("modal-title").textContent = title;
  const body = document.getElementById("modal-body");
  body.innerHTML = html;
  marcarAccionesModal(body);
  body.scrollTop = 0;
  document.getElementById("modal-overlay").classList.remove("hidden");
}
// La última fila de botones del modal (Confirmar, Cobrar, Guardar...) queda fija abajo
// en el celular, para no tener que scrollear (ver .modal-acciones en styles.css)
function marcarAccionesModal(body) {
  const filas = [...body.children].filter((el) => el.querySelector("button.btn") && !el.querySelector("input, select, textarea, table"));
  if (filas.length) filas[filas.length - 1].classList.add("modal-acciones");
}
function closeModal() {
  document.getElementById("modal-overlay").classList.add("hidden");
}
document.getElementById("modal-close").onclick = closeModal;
document.getElementById("modal-overlay").onclick = (e) => {
  if (e.target.id === "modal-overlay") closeModal();
};

const content = document.getElementById("content");

// ====================== Navegación ======================
const views = {};
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.onclick = () => {
    if (btn.dataset.view === "ventas") ventasDia = null;   // "Inicio" siempre vuelve a hoy
    navegar(btn.dataset.view);
  };
});
// La vista (y algún dato, como el día de Ventas) queda en la URL: #ventas?dia=2026-11-15.
// Así sobrevive a recargar la página (también en el celular).
function leerHash() {
  const [vista, q] = location.hash.replace(/^#/, "").split("?");
  return { vista, params: new URLSearchParams(q || "") };
}
function ponerHash(vista, params = null) {
  const q = params && [...params.keys()].length ? "?" + params.toString() : "";
  history.replaceState(null, "", "#" + vista + q);
}
let ventasDia = null;        // día que se está viendo en Ventas (null = hoy)
let metricasPeriodo = "7";   // período elegido en Métricas
// En el celular, lo de todos los días va en la barra de abajo; el resto, en "☰ Más"
const VISTAS_DIARIAS = ["ventas", "preciosVenta", "faltantes", "productos", "deudas"];
const esTactil = window.matchMedia("(pointer: coarse)").matches;
function abrirMenuMas(abrir) { document.body.classList.toggle("menu-abierto", abrir); }
document.getElementById("btn-mas").onclick = () => abrirMenuMas(!document.body.classList.contains("menu-abierto"));
document.getElementById("menu-fondo").onclick = () => abrirMenuMas(false);
function navegar(view) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.getElementById("btn-mas").classList.toggle("active", !VISTAS_DIARIAS.includes(view));
  abrirMenuMas(false);
  content.scrollTop = 0;
  if (views[view]) ponerHash(view);   // cada vista puede agregar sus datos (ver Ventas y Métricas)
  document.body.dataset.vista = view;   // el Inicio lleva fondo con salpicaduras (styles.css)
  (views[view] || (() => { content.innerHTML = "Vista no encontrada"; }))();
}

// Tablas de listas (.tabla-tarjetas): en el celular se ven como tarjetas apiladas. Cada
// celda lleva el título de su columna en data-label (lo muestra el CSS con ::before).
// Además, en TODAS las tablas: las celdas cortas (fechas, horas, montos, cantidades, una
// sola etiqueta de estado) se marcan .nw para que no se corten en dos líneas; el resto
// del texto sí puede ocupar varias líneas (ver styles.css: "Tablas sin scroll").
const CELDA_CORTA = /^[\s$\-−+\d.,:%/()#—]*(a\.\s?m\.|p\.\s?m\.)?\s*$/i;
function marcarCeldasCortas(raiz) {
  raiz.querySelectorAll("td:not(.nw):not(.texto-libre):not(.codigo)").forEach((td) => {
    if (td.querySelector("input, select, textarea, button, table, .nw")) return;
    const texto = td.textContent.trim();
    const soloEtiqueta = td.children.length === 1 && td.firstElementChild.classList.contains("badge") && texto === td.firstElementChild.textContent.trim();
    if ((texto && texto.length <= 26 && CELDA_CORTA.test(texto)) || soloEtiqueta) td.classList.add("nw");
    // una "palabra" larguísima (nombre de archivo, código pegado) se puede cortar en cualquier lado
    else if (/\S{16,}/.test(texto)) td.classList.add("palabra-larga");
  });
}
function etiquetarTablas(raiz) {
  marcarCeldasCortas(raiz);
  raiz.querySelectorAll("table.tabla-tarjetas").forEach((t) => {
    const titulos = [...t.querySelectorAll("thead tr:last-child th")].map((th) => th.textContent.trim());
    t.querySelectorAll("tbody tr").forEach((tr) => {
      [...tr.children].forEach((td, i) => { if (!td.hasAttribute("data-label")) td.setAttribute("data-label", titulos[i] || ""); });
    });
  });
}
for (const raiz of [content, document.getElementById("modal-body")]) {
  new MutationObserver(() => etiquetarTablas(raiz)).observe(raiz, { childList: true, subtree: true });
}

// ====================== Caches ======================
let cacheProveedores = [];
let cacheClientes = [];
async function recargarCaches() {
  [cacheProveedores, cacheClientes] = await Promise.all([
    apiGet("/api/proveedores"), apiGet("/api/clientes"),
  ]);
}

// ============================================================
//  HELPERS COMPARTIDOS: buscador de productos, carrito (pedidos) y bloque de pago
// ============================================================
const val = (id) => document.getElementById(id).value.trim();

// Buscador de productos con autocompletar. queryExtra ej: "&proveedor_id=3"
function bindBuscadorProducto(input, box, queryExtra, onPick, opcionesBuscador = {}) {
  let timer;
  input.oninput = () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) { box.classList.add("hidden"); return; }
    timer = setTimeout(async () => {
      const extraQ = typeof queryExtra === "function" ? queryExtra() : (queryExtra || "");
      const prods = await apiGet(`/api/productos?limit=12&q=${encodeURIComponent(q)}${extraQ}`);
      if (!prods.length) { box.innerHTML = `<div class="muted">Sin resultados</div>`; box.classList.remove("hidden"); return; }
      box.innerHTML = prods.map((p) => {
        const data = encodeURIComponent(JSON.stringify({ id: p.id, nombre: p.nombre, precio: p.precio, descuento: p.descuento, codigo: p.codigo, proveedor: p.proveedor?.nombre }));
        const extra = (p.descuento ? ` · -${p.descuento}%` : "") + (opcionesBuscador.conProveedor && p.proveedor ? ` · ${esc(p.proveedor.nombre)}` : "");
        return `<div data-json="${data}">${esc(p.nombre)} <span class="muted">— ${money(p.precio)}${extra}</span></div>`;
      }).join("");
      box.classList.remove("hidden");
      box.querySelectorAll("div[data-json]").forEach((d) => {
        d.onclick = () => { onPick(JSON.parse(decodeURIComponent(d.dataset.json))); input.value = ""; box.classList.add("hidden"); input.focus(); };
      });
    }, 200);
  };
  input.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !input.value.trim()) return;
    e.preventDefault();
    box.querySelector("div[data-json]")?.click();
  });
}
// Cierra los desplegables de búsqueda al hacer clic afuera (una sola vez)
document.addEventListener("click", (e) => {
  if (!e.target.closest(".autocomplete")) document.querySelectorAll(".search-results").forEach((b) => b.classList.add("hidden"));
});

// Carrito de líneas editables (se usa al armar un pedido a un proveedor).
function crearCarrito(tbody, vacioEl, opts = {}) {
  const items = [];
  const subLinea = (i) => i.cantidad * i.precio_unitario * (1 - (i.descuento || 0) / 100);
  const subtotal = () => items.reduce((s, i) => s + subLinea(i), 0);
  function pintar() {
    if (!items.length) {
      tbody.innerHTML = "";
      if (vacioEl) vacioEl.classList.remove("hidden");
      return;
    }
    if (vacioEl) vacioEl.classList.add("hidden");
    tbody.innerHTML = items.map((i, idx) => `
      <tr>
        <td>${esc(i.nombre)}</td>
        <td><input type="number" inputmode="decimal" step="0.01" min="0" value="${i.precio_unitario}" class="c-precio" data-idx="${idx}" /></td>
        <td><input type="number" inputmode="numeric" min="1" value="${i.cantidad}" class="c-cant" data-idx="${idx}" /></td>
        ${opts.lineaDescuento ? `<td><input type="number" inputmode="decimal" min="0" max="100" value="${i.descuento || 0}" class="c-desc" data-idx="${idx}" /></td>` : ""}
        <td class="right">${money(subLinea(i))}</td>
        <td><button class="icon-btn" data-del="${idx}">🗑</button></td>
      </tr>`).join("");
    tbody.querySelectorAll(".c-cant").forEach((inp) => inp.onchange = () => { items[+inp.dataset.idx].cantidad = Math.max(1, +inp.value || 1); cambio(); });
    tbody.querySelectorAll(".c-precio").forEach((inp) => inp.onchange = () => { items[+inp.dataset.idx].precio_unitario = Math.max(0, +inp.value || 0); cambio(); });
    tbody.querySelectorAll(".c-desc").forEach((inp) => inp.onchange = () => { items[+inp.dataset.idx].descuento = Math.min(100, Math.max(0, +inp.value || 0)); cambio(); });
    tbody.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { items.splice(+b.dataset.del, 1); cambio(); });
  }
  function cambio() { pintar(); if (opts.onChange) opts.onChange(); }
  return {
    items, subtotal, render: cambio,
    cargar(arr) { items.length = 0; arr.forEach((a) => items.push(a)); cambio(); },
    payload() { return items.map((i) => ({ producto_id: i.producto_id, cantidad: i.cantidad, precio_unitario: i.precio_unitario, descuento: i.descuento || 0 })); },
  };
}

// Editor de líneas de deudas y facturas. Cada línea es un producto de una lista
// (autocompleta nombre y precio, que siguen siendo editables) o texto libre.
// opts: { codigo: muestra la columna Código, descuento: muestra Desc.%, onChange,
//         agregarConTeclado: Enter/Tab en la última celda de la última línea agrega otra,
//         bloqueada(item): esa línea se muestra fija (no se edita, no se borra ni se manda
//           en payload; p. ej. un producto ya cobrado de una deuda),
//         acciones(item, idx): HTML extra en la última celda (al lado del 🗑),
//         alPintar(tbody, items): para enganchar los botones de `acciones` }
// Facturas no usa bloqueada/acciones: para ellas el editor queda igual.
// "Lunes 17/11"
const diaYFecha = (iso) => { const d = deISO(iso); const n = DIAS_ES[d.getDay()]; return `${n[0].toUpperCase()}${n.slice(1)} ${d.getDate()}/${d.getMonth() + 1}`; };

// opts.fecha: cada línea con su día (deudas; nunca futuro). opts.fechaPorDefecto(): el de las
// líneas nuevas (hoy si no). opts.agruparPorFecha: las líneas por día con el subtotal de cada uno.
function crearEditorLineas(tbody, vacioEl, opts = {}) {
  const items = [];
  const fechaNueva = () => (opts.fechaPorDefecto ? opts.fechaPorDefecto() : hoyISO()) || hoyISO();
  const subLinea = (i) => (i.cantidad || 0) * (i.precio_unitario || 0) * (1 - (i.descuento || 0) / 100);
  const subtotal = () => items.reduce((s, i) => s + subLinea(i), 0);
  const cambio = () => { if (opts.onChange) opts.onChange(); };
  const fija = (i) => !!(opts.bloqueada && opts.bloqueada(i));
  const acciones = (i, idx) => (opts.acciones ? opts.acciones(i, idx) : "");
  const filaFija = (i, idx) => `
      <tr class="fila-bloqueada">
        <td><span class="tachado">${esc(i.descripcion || "")}</span></td>
        ${opts.fecha ? `<td class="tachado nw">${i.fecha ? fechaDia(i.fecha + "T12:00") : "—"}</td>` : ""}
        ${opts.codigo ? `<td class="tachado">${esc(i.codigo || "—")}</td>` : ""}
        <td class="tachado">${money(i.precio_unitario || 0)}</td>
        <td class="tachado">${i.cantidad}</td>
        ${opts.descuento ? `<td class="tachado">${i.descuento || 0}%</td>` : ""}
        <td class="right tachado">${money(subLinea(i))}</td>
        <td class="acciones-linea">${acciones(i, idx)}</td>
      </tr>`;
  const nCols = 5 + (opts.fecha ? 1 : 0) + (opts.codigo ? 1 : 0) + (opts.descuento ? 1 : 0);
  const subDelDia = (f) => items.filter((x) => (x.fecha || "") === f).reduce((t, x) => t + subLinea(x), 0);
  const filaGrupo = (f) => `<tr class="grupo-fecha"><td colspan="${nCols}" data-label="">
      <strong>${f ? diaYFecha(f) : "Sin fecha"}</strong> <span class="grupo-sub" data-fecha="${f}">${money(subDelDia(f))}</span></td></tr>`;
  function pintar() {
    if (vacioEl) vacioEl.classList.toggle("hidden", items.length > 0);
    // agrupadas por día (de la más vieja a la más nueva), con el subtotal de cada día
    const orden = items.map((_, k) => k);
    if (opts.agruparPorFecha) orden.sort((a, b) => (items[a].fecha || "").localeCompare(items[b].fecha || "") || a - b);
    let grupo = null;
    tbody.innerHTML = orden.map((idx) => {
      const i = items[idx];
      let cab = "";
      if (opts.agruparPorFecha && (i.fecha || "") !== grupo) { grupo = i.fecha || ""; cab = filaGrupo(grupo); }
      return cab + (fija(i) ? filaFija(i, idx) : `
      <tr>
        <td><input class="l-desc" data-idx="${idx}" value="${esc(i.descripcion || "")}" placeholder="Qué es (texto libre)" />
          ${i.producto_id ? `<div class="muted" style="font-size:.74rem; margin-top:2px">de la lista${!opts.codigo && i.codigo ? " · cód. " + esc(i.codigo) : ""}</div>` : ""}</td>
        ${opts.fecha ? `<td class="col-fecha"><input type="date" class="l-fecha" data-idx="${idx}" value="${i.fecha || ""}" max="${hoyISO()}" title="El día que se lo llevó" /></td>` : ""}
        ${opts.codigo ? `<td><input class="l-cod" data-idx="${idx}" value="${esc(i.codigo || "")}" placeholder="—" /></td>` : ""}
        <td><input type="number" inputmode="decimal" step="0.01" min="0" class="l-precio" data-idx="${idx}" value="${i.precio_unitario}" /></td>
        <td><input type="number" inputmode="numeric" step="1" min="1" class="l-cant" data-idx="${idx}" value="${i.cantidad}" /></td>
        ${opts.descuento ? `<td><input type="number" inputmode="decimal" step="0.5" min="0" max="100" class="l-dto" data-idx="${idx}" value="${i.descuento || 0}" /></td>` : ""}
        <td class="right l-sub" data-idx="${idx}">${money(subLinea(i))}</td>
        <td class="acciones-linea">${acciones(i, idx)}<button class="icon-btn" data-del="${idx}" title="Quitar">🗑</button></td>
      </tr>`);
    }).join("");
    const enLinea = (cls, fn) => tbody.querySelectorAll(cls).forEach((inp) => inp.oninput = () => {
      const i = items[+inp.dataset.idx];
      fn(i, inp);
      tbody.querySelector(`.l-sub[data-idx="${inp.dataset.idx}"]`).textContent = money(subLinea(i));
      const gs = tbody.querySelector(`.grupo-sub[data-fecha="${i.fecha || ""}"]`);
      if (gs) gs.textContent = money(subDelDia(i.fecha || ""));
      cambio();
    });
    // cambiar el día de una línea (nunca futuro): se reagrupa
    tbody.querySelectorAll(".l-fecha").forEach((inp) => inp.onchange = () => {
      const i = items[+inp.dataset.idx];
      let f = inp.value || fechaNueva();
      if (f > hoyISO()) { toast("La fecha no puede ser futura", true); f = hoyISO(); }
      i.fecha = f;
      pintar(); cambio();
    });
    enLinea(".l-desc", (i, inp) => { i.descripcion = inp.value; });
    enLinea(".l-cod", (i, inp) => { i.codigo = inp.value; });
    enLinea(".l-precio", (i, inp) => { i.precio_unitario = Math.max(0, +inp.value || 0); });
    enLinea(".l-cant", (i, inp) => { i.cantidad = Math.max(1, Math.round(+inp.value || 1)); });
    enLinea(".l-dto", (i, inp) => { i.descuento = Math.min(100, Math.max(0, +inp.value || 0)); });
    tbody.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { items.splice(+b.dataset.del, 1); pintar(); cambio(); });
    if (opts.agregarConTeclado) {
      const editables = tbody.querySelectorAll("tr:not(.fila-bloqueada)");
      const ins = editables.length ? editables[editables.length - 1].querySelectorAll("input") : [];
      if (ins.length) ins[ins.length - 1].addEventListener("keydown", (e) => {
        if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); agregarLibre(); }   // (Enter guarda el formulario)
      });
    }
    if (opts.alPintar) opts.alPintar(tbody, items);
  }
  function agregarLibre() {
    items.push({ producto_id: null, descripcion: "", codigo: "", precio_unitario: 0, cantidad: 1, descuento: 0,
      ...(opts.fecha ? { fecha: fechaNueva() } : {}) });
    pintar(); cambio();
    tbody.querySelector(`.l-desc[data-idx="${items.length - 1}"]`)?.focus();
  }
  return {
    items, subtotal, subLinea,
    cargar(arr) { items.length = 0; arr.forEach((a) => items.push({ ...a })); pintar(); cambio(); },
    // Agrega un producto elegido en el buscador (o suma 1 si ya estaba)
    agregarProducto(p) {
      const ex = items.find((i) => i.producto_id && i.producto_id === p.id);
      if (ex) ex.cantidad += 1;
      else items.push({ producto_id: p.id, descripcion: p.nombre, codigo: p.codigo || "", precio_unitario: p.precio || 0, cantidad: 1, descuento: opts.descuento ? (p.descuento || 0) : 0,
        ...(opts.fecha ? { fecha: fechaNueva() } : {}) });
      pintar(); cambio();
    },
    agregarLibre,
    // Líneas que no son nada (sin descripción y sin precio): no se mandan
    sacarVacias() {
      for (let k = items.length - 1; k >= 0; k--) {
        if (!fija(items[k]) && !(items[k].descripcion || "").trim() && !items[k].precio_unitario) items.splice(k, 1);
      }
      pintar();
    },
    // Devuelve el mensaje de error si falta algo, o null
    validar() {
      const mala = items.findIndex((i) => !fija(i) && !(i.descripcion || "").trim());
      return mala >= 0 ? `La línea ${mala + 1} no dice qué es` : null;
    },
    // Las líneas fijas no se mandan (el servidor las conserva tal cual)
    payload() {
      return items.filter((i) => !fija(i)).map((i) => ({
        producto_id: i.producto_id || null, descripcion: (i.descripcion || "").trim() || null,
        cantidad: i.cantidad, precio_unitario: i.precio_unitario, descuento: i.descuento || 0,
        ...(opts.codigo ? { codigo: (i.codigo || "").trim() || null } : {}),
        ...(opts.fecha ? { fecha: i.fecha || fechaNueva() } : {}),
      }));
    },
  };
}
// Líneas guardadas (de la API) -> líneas del editor
// (id, pagado, venta_id y fecha_cobro solo importan en deudas: cobro por producto)
const lineasDeApi = (productos) => productos.map((i) => ({
  id: i.id, producto_id: i.producto_id, descripcion: i.descripcion || i.producto?.nombre || "", codigo: i.producto?.codigo || "",
  precio_unitario: i.precio_unitario, cantidad: i.cantidad, descuento: i.descuento || 0,
  pagado: !!i.pagado, venta_id: i.venta_id || null, fecha_cobro: i.fecha_cobro || null, fecha: i.fecha || null,
}));
// Líneas que no son productos: el importe sin detalle y la corrección del saldo
const LINEA_SIN_DETALLE = "Sin detalle";
const esLineaSuelta = (i) => i.descripcion === LINEA_SIN_DETALLE || i.descripcion === "Ajuste de saldo";
const nombreLinea = (i) => i.descripcion || i.producto?.nombre || "?";

// Lee un monto escrito a mano: "1500", "1.500", "1500,50", "1.500,50", "1500.5"
function numeroDe(texto) {
  let t = String(texto ?? "").replace(/[\s$]/g, "");
  if (!t) return 0;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
  const n = Number(t);
  return Number.isFinite(n) && n > 0 ? n : 0;
}
const CAMPO_DECIMAL = `type="text" inputmode="decimal" autocomplete="off"`;

// ---- Formas de pago ----
// Los clientes pagan en efectivo, transferencia, débito o tarjeta de crédito (o mixto:
// dos o más). A los proveedores se les paga solo en efectivo o transferencia.
const FORMAS_CLIENTES = ["efectivo", "transferencia", "debito", "credito"];
const FORMAS_PROVEEDORES = ["efectivo", "transferencia"];
const FORMA = {
  efectivo: { nombre: "Efectivo", abrev: "Efectivo", corto: "ef.", campo: "monto_efectivo", clase: "green", id: "ef" },
  transferencia: { nombre: "Transferencia", abrev: "Transf.", corto: "tr.", campo: "monto_transferencia", clase: "blue", id: "tr" },
  debito: { nombre: "Débito", abrev: "Débito", corto: "déb.", campo: "monto_debito", clase: "violet", id: "deb" },
  credito: { nombre: "Tarjeta de crédito", abrev: "Crédito", corto: "créd.", campo: "monto_credito", clase: "pink", id: "cre" },
};
const badgePago = (tipo) => (tipo === "mixto"
  ? `<span class="badge amber">Mixto</span>`
  : `<span class="badge ${FORMA[tipo]?.clase || "amber"}">${FORMA[tipo]
    ? `<span class="largo">${FORMA[tipo].nombre}</span><span class="corto">${FORMA[tipo].abrev}</span>` : esc(tipo)}</span>`);
// Partes de un pago mixto mayores a 0: "$5.000 ef. + $3.000 déb."
const detalleMixto = (o, fmt = pesos) => FORMAS_CLIENTES
  .filter((f) => (o[FORMA[f].campo] || 0) > 0).map((f) => `${fmt(o[FORMA[f].campo])} ${FORMA[f].corto}`).join(" + ");
// Insignia de la forma de pago y, si es mixto, el detalle debajo
const pagoHTML = (o, tipo, fmt = pesos) => badgePago(tipo) + (tipo === "mixto"
  ? `<div class="muted" style="font-size:.78rem; margin-top:3px">${detalleMixto(o, fmt)}</div>` : "");
// {forma: importe} de una venta o pago guardado
const partesDe = (o) => Object.fromEntries(FORMAS_CLIENTES.map((f) => [f, o[FORMA[f].campo] || 0]));

// Bloque de pago: una forma o Mixto. prefix = id único. Va junto con el campo del
// monto (que está en cada formulario).
// opts.enteros: pesos sin centavos (ventas); si no, acepta centavos (cobros y pagos).
// opts.formas: qué formas se ofrecen (clientes: las 4; proveedores: efectivo y transferencia).
function bloquePagoHTML(prefix, { enteros = true, formas = FORMAS_CLIENTES } = {}) {
  const campo = enteros ? CAMPO_ENTERO : CAMPO_DECIMAL;
  return `
    <div class="inline" style="align-items:flex-end; margin-top:12px">
      <div style="flex:0 0 auto"><label>Pago</label><select id="${prefix}-modo" style="width:200px">
        ${formas.map((f) => `<option value="${f}">${FORMA[f].nombre}</option>`).join("")}
        <option value="mixto">Mixto (${formas.length > 2 ? "dos o más formas" : "efec.+transf."})</option></select></div>
    </div>
    <div id="${prefix}-mixto" class="partes-pago hidden">
      ${formas.map((f) => `<div><label>${FORMA[f].nombre} $</label><input id="${prefix}-${FORMA[f].id}" ${campo} placeholder="0" />
        <a href="#" class="usar-resto hidden" data-forma="${f}">usar el resto</a></div>`).join("")}
    </div>
    <div id="${prefix}-falta" class="falta-cobrar hidden"></div>`;
}

// Conecta el bloque de pago con el campo del monto y devuelve un controlador.
// - Una sola forma: el monto se escribe como siempre.
// - Mixto: el monto NO se edita: es la suma de los importes de cada forma, al instante.
//   Los importes se escriben libremente (uno no cambia a los otros).
// - Al pasar a Mixto, lo que había en el monto queda en Efectivo. Al volver a una sola
//   forma el total se conserva (y si había de varias, avisa).
// - opts.fijo: monto que no se escribe (cobrar el total de una deuda o un producto).
//   En Mixto los importes tienen que sumar ese monto: se muestra cuánto falta y un
//   "usar el resto" en cada importe.
function wireBloquePago(prefix, montoInput, { enteros = true, formas = FORMAS_CLIENTES, onChange, fijo = null } = {}) {
  const modo = document.getElementById(prefix + "-modo");
  const caja = document.getElementById(prefix + "-mixto");
  const faltaEl = document.getElementById(prefix + "-falta");
  const inputs = Object.fromEntries(formas.map((f) => [f, document.getElementById(`${prefix}-${FORMA[f].id}`)]));
  let montoFijo = fijo;
  const leer = (inp) => (enteros ? limpiarEntero(inp) : numeroDe(inp.value));
  const mostrar = (n) => {
    if (!n) return "";
    if (enteros) return String(Math.round(n));
    const r = Math.round(n * 100) / 100;
    return Number.isInteger(r) ? String(r) : r.toFixed(2).replace(".", ",");
  };
  const fmt = enteros ? pesos : money;
  const esMixto = () => modo.value === "mixto";
  const suma = () => formas.reduce((t, f) => t + leer(inputs[f]), 0);
  const conImporte = () => formas.filter((f) => leer(inputs[f]) > 0);
  const getMonto = () => (esMixto() ? suma() : (montoFijo ?? leer(montoInput)));
  // para el Enter compartido: si falta el monto, el campo a completar (el monto o el primer importe)
  montoInput.dataset.requerido = "";
  montoInput._falta = () => (getMonto() > 0 ? null : esMixto() ? inputs[formas[0]] : montoInput);
  const falta = () => (montoFijo == null ? 0 : Math.round((montoFijo - suma()) * 100) / 100);
  const pintarFalta = () => {
    const ver = montoFijo != null && esMixto();
    faltaEl.classList.toggle("hidden", !ver);
    caja.querySelectorAll(".usar-resto").forEach((a) => a.classList.toggle("hidden", !ver || falta() <= 0));
    if (!ver) return;
    const f = falta();
    faltaEl.className = "falta-cobrar " + (Math.abs(f) < 0.005 ? "ok" : "mal");
    faltaEl.textContent = Math.abs(f) < 0.005 ? `✓ Los importes suman el total (${fmt(montoFijo)})`
      : f > 0 ? `Falta cobrar ${fmt(f)} de ${fmt(montoFijo)}` : `Se pasa por ${fmt(-f)}: el total es ${fmt(montoFijo)}`;
  };
  const avisar = () => { pintarFalta(); if (onChange) onChange(getMonto()); };
  montoInput.addEventListener("input", () => { if (!esMixto() && montoFijo == null) avisar(); });   // escribir el monto también avisa
  const aplicarModo = () => {
    caja.classList.toggle("hidden", !esMixto());
    const bloqueado = esMixto() || montoFijo != null;
    montoInput.readOnly = bloqueado;
    montoInput.classList.toggle("monto-suma", bloqueado);
    if (montoFijo != null) montoInput.value = mostrar(montoFijo);
    montoInput.title = montoFijo != null ? "Se cobra este monto" : esMixto() ? "En pago mixto el monto es la suma de las formas de pago" : "";
  };
  let anterior = modo.value;
  modo.onchange = () => {
    if (esMixto() && anterior !== "mixto") {
      const total = montoFijo ?? leer(montoInput);
      // si lo que había en los importes ya suma el monto, se recupera; si no, todo a efectivo
      if (Math.abs(suma() - total) > 0.005 || !total) {
        formas.forEach((f) => { inputs[f].value = ""; });
        inputs[formas[0]].value = mostrar(total);
      }
      if (montoFijo == null) montoInput.value = mostrar(suma());
    } else if (!esMixto() && anterior === "mixto" && montoFijo == null) {
      const varias = conImporte().length > 1;
      montoInput.value = mostrar(suma());
      if (varias) toast(`El monto queda en ${fmt(suma())}, todo en ${FORMA[modo.value].nombre.toLowerCase()}`);
    }
    anterior = modo.value;
    aplicarModo(); avisar();
    (esMixto() ? inputs[formas[0]] : montoInput).focus();
  };
  formas.forEach((f) => {
    inputs[f].oninput = () => { if (montoFijo == null) montoInput.value = mostrar(suma()); avisar(); };
  });
  caja.querySelectorAll(".usar-resto").forEach((a) => a.onclick = (e) => {
    e.preventDefault();
    const inp = inputs[a.dataset.forma];
    inp.value = mostrar(leer(inp) + falta());
    avisar(); inp.focus();
  });
  aplicarModo(); pintarFalta();
  return {
    getMonto, esMixto, falta,
    // ¿Se puede confirmar? (en Mixto con monto fijo, los importes tienen que sumarlo)
    coincide: () => montoFijo == null || !esMixto() || Math.abs(falta()) < 0.005,
    // payload para la API. campoTipo: "tipo_pago" (ventas, cobros) o "tipo" (pagos a proveedores)
    payload(campoTipo = "tipo_pago") {
      if (esMixto()) {
        const body = { monto: montoFijo ?? suma() };
        formas.forEach((f) => { body[FORMA[f].campo] = leer(inputs[f]); });
        return body;
      }
      return { monto: getMonto(), [campoTipo]: modo.value };
    },
    // partes = {efectivo, transferencia, debito, credito} (para cargar una venta guardada)
    setPago(tipo, monto, partes = {}) {
      modo.value = tipo === "mixto" ? "mixto" : (formas.includes(tipo) ? tipo : formas[0]);
      anterior = modo.value;
      formas.forEach((f) => { inputs[f].value = tipo === "mixto" ? mostrar(partes[f] || 0) : ""; });
      if (montoFijo == null) montoInput.value = tipo === "mixto" ? mostrar(suma()) : mostrar(monto);
      aplicarModo(); avisar();
    },
    // Fija el monto (cobrar el total) o lo libera (null: se escribe / es la suma)
    setFijo(valor) {
      montoFijo = valor;
      if (valor == null) montoInput.value = esMixto() ? mostrar(suma()) : "";
      aplicarModo(); avisar();
    },
    reset() { this.setPago(formas[0], 0); },
  };
}
const opcionesProveedores = (seleccionado, vacio = "—") =>
  `<option value="">${vacio}</option>` +
  cacheProveedores.map((p) => `<option value="${p.id}" ${seleccionado == p.id ? "selected" : ""}>${esc(p.nombre)}</option>`).join("");
// Selector escribiendo (proveedores en Faltantes, cliente en Nueva deuda): se tipea parte
// del nombre (sin importar mayúsculas ni acentos), se navega con ↑ ↓ y se elige con Enter
// o clic.
// - Varios (max > 1): cada elegido queda como etiqueta con ✕; Backspace con el campo vacío
//   quita el último.
// - Uno solo (unico: true): lo elegido queda escrito en el campo; si se sigue escribiendo,
//   deja de estar elegido. `onTexto(texto)` avisa cada cambio del texto.
// `buscar(q, ids)` devuelve las opciones [{id, nombre, valor?, html?, clase?}] (valor: lo
// que queda escrito al elegirla, en modo único). `nombreDe(id)` para las etiquetas.
function crearSelectorBuscador(cont, { max = 1, unico = false, elegidos = [], onChange, onTexto, buscar, nombreDe,
  placeholder = "Escribí para buscar...", lleno = (n) => `Ya elegiste ${n}`, ninguno = "Ninguno con ese nombre." } = {}) {
  if (unico) max = 1;
  let ids = [...new Set(elegidos)].slice(0, max);
  let resaltado = 0;
  cont.classList.add("selector-prov", "autocomplete");
  if (unico) cont.classList.add("selector-unico");
  cont.innerHTML = `<div class="sp-caja"><span class="sp-chips"></span><input class="sp-input" autocomplete="off" autocapitalize="words" spellcheck="false" /></div>
    <div class="search-results sp-lista hidden"></div>`;
  const caja = cont.querySelector(".sp-caja");
  const chips = cont.querySelector(".sp-chips");
  const input = cont.querySelector(".sp-input");
  const lista = cont.querySelector(".sp-lista");
  const avisarLleno = () => toast(lleno(max), true);
  const opciones = () => buscar(input.value.trim(), ids);
  function pintarChips() {
    if (unico) { input.placeholder = placeholder; return; }
    chips.innerHTML = ids.map((id) => `<span class="sp-chip">${esc(nombreDe(id))}<button type="button" data-quitar="${id}" title="Quitar">✕</button></span>`).join("");
    chips.querySelectorAll("[data-quitar]").forEach((b) => b.onclick = (e) => { e.stopPropagation(); quitar(+b.dataset.quitar); input.focus(); });
    input.placeholder = ids.length >= max ? `Máximo ${max}` : (ids.length ? "Agregar otro..." : placeholder);
  }
  function pintarLista() {
    const ops = opciones();
    if (!unico && ids.length >= max) { lista.innerHTML = `<div class="muted">${esc(lleno(max))} (quitá uno para cambiarlo).</div>`; lista.classList.remove("hidden"); return; }
    if (!ops.length) {
      if (unico && !input.value.trim()) { cerrar(); return; }
      lista.innerHTML = `<div class="muted">${esc(ninguno)}</div>`; lista.classList.remove("hidden"); return;
    }
    resaltado = Math.max(0, Math.min(resaltado, ops.length - 1));
    lista.innerHTML = ops.slice(0, 50).map((p, i) =>
      `<div data-i="${i}" class="${[i === resaltado ? "activo" : "", p.clase || ""].join(" ").trim()}">${p.html || esc(p.nombre)}</div>`).join("");
    lista.querySelectorAll("[data-i]").forEach((d) => d.onmousedown = (e) => { e.preventDefault(); elegir(ops[+d.dataset.i]); });
    lista.classList.remove("hidden");
    lista.querySelector(".activo")?.scrollIntoView({ block: "nearest" });
  }
  const cerrar = () => lista.classList.add("hidden");
  function elegir(op) {
    if (!op) return true;
    if (unico) {
      ids = [op.id];
      input.value = op.valor ?? op.nombre;
      resaltado = 0;
      cerrar();
      if (onTexto) onTexto(input.value);
      if (onChange) onChange(ids.slice(), op);
      return true;
    }
    return agregar(op.id);
  }
  function agregar(id) {
    if (ids.includes(id)) return true;
    if (ids.length >= max) { avisarLleno(); return false; }
    ids.push(id);
    input.value = ""; resaltado = 0;
    pintarChips();
    if (document.activeElement === input) pintarLista(); else cerrar();
    if (onChange) onChange(ids.slice());
    return true;
  }
  function quitar(id) {
    ids = ids.filter((x) => x !== id);
    pintarChips();
    if (onChange) onChange(ids.slice());
  }
  caja.onclick = () => input.focus();
  // modo único: al volver al campo con uno ya elegido, queda seleccionado (escribir lo reemplaza)
  input.onfocus = () => { resaltado = 0; if (unico && ids.length) input.select(); pintarLista(); };
  input.onblur = () => setTimeout(cerrar, 120);
  input.oninput = () => {
    resaltado = 0;
    // en modo único, escribir de nuevo "suelta" lo elegido
    if (unico && ids.length) { ids = []; if (onChange) onChange([]); }
    if (onTexto) onTexto(input.value);
    pintarLista();
  };
  input.onkeydown = (e) => {
    const abierta = !lista.classList.contains("hidden");
    const ops = opciones();
    if (e.key === "ArrowDown") { e.preventDefault(); if (!abierta) { pintarLista(); return; } resaltado = Math.min(resaltado + 1, ops.length - 1); pintarLista(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); resaltado = Math.max(resaltado - 1, 0); pintarLista(); }
    else if (e.key === "Enter") {
      if (!abierta || !input.value.trim()) return;   // vacío: Enter es del formulario
      e.preventDefault();
      if (!unico && ids.length >= max) { avisarLleno(); return; }
      elegir(ops[Math.min(resaltado, ops.length - 1)]);
    } else if (e.key === "Escape") { if (abierta) { e.stopPropagation(); cerrar(); } }
    else if (!unico && e.key === "Backspace" && !input.value && ids.length) { quitar(ids[ids.length - 1]); pintarLista(); }
  };
  pintarChips();
  return {
    ids: () => ids.slice(), agregar, quitar, elegir,
    texto: () => input.value.trim(),
    set(nuevos) { ids = [...new Set(nuevos)].slice(0, max); input.value = unico && ids.length ? nombreDe(ids[0]) : ""; pintarChips(); if (onChange) onChange(ids.slice()); },
    limpiar() { ids = []; input.value = ""; cerrar(); pintarChips(); if (onTexto) onTexto(""); if (onChange) onChange([]); },
    focus: () => input.focus(),
    input,
  };
}
// Proveedores (Faltantes): varios, como etiquetas.
// Uso: const sel = crearSelectorProveedores(div, { max: 3, elegidos: [ids], onChange });
//      sel.ids(), sel.agregar(id) (false si ya está lleno), sel.quitar(id), sel.set([ids])
function crearSelectorProveedores(cont, { max = 3, elegidos = [], onChange, placeholder = "Escribí para buscar un proveedor..." } = {}) {
  return crearSelectorBuscador(cont, {
    max, elegidos, onChange, placeholder,
    nombreDe: (id) => cacheProveedores.find((p) => p.id === id)?.nombre || "?",
    lleno: (n) => `Ya elegiste ${n} proveedores`, ninguno: "Ningún proveedor con ese nombre.",
    buscar: (q, ids) => {
      const nq = normTexto(q);
      return cacheProveedores.filter((p) => !ids.includes(p.id) && (!nq || normTexto(p.nombre).includes(nq)));
    },
  });
}

// Un proveedor (una sola selección), escribiendo: para filtrar (con «Todos») o para elegir
// a quién se le paga. `id()`: el elegido (null = todos / ninguno). Si lo escrito no es
// ningún proveedor, al salir del campo vuelve a lo que estaba elegido.
// Uso: crearFiltroProveedor(div, { elegido: id|null, todos: true, onChange: (id) => ... })
function crearFiltroProveedor(cont, { elegido = null, todos = true, onChange, placeholder } = {}) {
  const TODOS = "__todos";
  let actual = elegido;
  const nombre = (id) => cacheProveedores.find((p) => p.id === id)?.nombre || "";
  const cambiar = (id) => { if (id === actual) return; actual = id; if (onChange) onChange(actual); };
  const sel = crearSelectorBuscador(cont, {
    unico: true, ninguno: "Ningún proveedor con ese nombre.",
    placeholder: placeholder || (todos ? "Todos los proveedores" : "Escribí para buscar un proveedor..."),
    nombreDe: (id) => (id === TODOS ? "" : nombre(id)),
    buscar: (q) => {
      let nq = normTexto(q.trim());
      if (actual != null && nq === normTexto(nombre(actual))) nq = "";   // con el elegido escrito: todos, para cambiarlo
      const provs = cacheProveedores.filter((p) => !nq || normTexto(p.nombre).includes(nq))
        .map((p) => ({ id: p.id, nombre: p.nombre, clase: p.id === actual ? "op-elegido" : "" }));
      return todos && !nq ? [{ id: TODOS, nombre: "Todos los proveedores", valor: "", clase: "op-todos" }, ...provs] : provs;
    },
    onChange: (ids) => { if (ids.length) cambiar(ids[0] === TODOS ? null : ids[0]); },
  });
  if (actual != null) { sel.input.value = nombre(actual); }
  // al salir del campo: lo escrito tiene que ser un proveedor (o vacío = todos)
  sel.input.addEventListener("blur", () => setTimeout(() => {
    const t = normTexto(sel.input.value.trim());
    if (!t) { if (todos) cambiar(null); else sel.input.value = actual != null ? nombre(actual) : ""; return; }
    const igual = cacheProveedores.find((p) => normTexto(p.nombre) === t);
    if (igual) { sel.input.value = igual.nombre; cambiar(igual.id); }
    else sel.input.value = actual != null ? nombre(actual) : "";
  }, 160));
  return {
    id: () => actual,
    set(id) { actual = id; sel.input.value = id != null ? nombre(id) : ""; },
    focus: () => sel.focus(),
    input: sel.input,
  };
}

// Paginado (Facturas, Faltantes): "‹ Anterior · Página N de M · Siguiente ›" y el total
function paginadorHTML(r, uno, varios) {
  return `<div class="paginador"><span class="muted">${plural(r.total, uno, varios)}</span>
    <span class="pag-nav"><button class="btn ghost sm" data-pag="${r.pagina - 1}" ${r.pagina <= 1 ? "disabled" : ""}>‹ Anterior</button>
    <span class="pag-n">Página ${r.pagina} de ${r.paginas}</span>
    <button class="btn ghost sm" data-pag="${r.pagina + 1}" ${r.pagina >= r.paginas ? "disabled" : ""}>Siguiente ›</button></span></div>`;
}
function conectarPaginador(cont, irA) {
  cont.querySelectorAll("[data-pag]").forEach((b) => b.onclick = () => { irA(+b.dataset.pag); });
}

// ---- Cliente con buscador (Nueva deuda) ----
// Para comparar nombres: sin acentos, minúsculas, espacios colapsados.
const normNombre = (s) => normTexto(s).replace(/\s+/g, " ").trim();
function distanciaTexto(a, b) {   // Levenshtein (cantidad de letras a cambiar)
  if (Math.abs(a.length - b.length) > 3) return 99;
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++)
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length];
}
// "Parecido" (para no crear duplicados): igual sin acentos, las mismas palabras en otro
// orden, o casi igual (1 letra distinta en nombres cortos, 2 en los largos).
function nombreParecido(a, b) {
  const x = normNombre(a), y = normNombre(b);
  if (!x || !y) return false;
  if (x === y) return true;
  const ordenar = (t) => t.split(" ").sort().join(" ");
  if (ordenar(x) === ordenar(y)) return true;
  const tolerancia = Math.min(x.length, y.length) >= 9 ? 2 : (Math.min(x.length, y.length) >= 4 ? 1 : 0);
  return tolerancia > 0 && distanciaTexto(x, y) <= tolerancia;
}
const CLIENTE_NUEVO = "__nuevo";
// Opciones para lo escrito: primero el que es igual, después los de nombre parecido
// (para no crear "Juan Perez" si ya está "Juan Pérez"), después los que contienen lo
// escrito y, al final, "+ Cliente nuevo: «...»" (si no hay uno con ese mismo nombre).
function opcionesClienteBuscador(q) {
  const nq = normNombre(q);
  if (!nq) return cacheClientes.map((c) => ({ id: c.id, nombre: c.nombre }));
  const palabras = nq.split(" ");
  const iguales = [], parecidos = [], contienen = [];
  for (const c of cacheClientes) {
    const n = normNombre(c.nombre);
    if (n === nq) iguales.push(c);
    else if (nombreParecido(c.nombre, q)) parecidos.push(c);
    else if (palabras.every((p) => n.includes(p))) contienen.push(c);
  }
  // los que empiezan con lo escrito, antes
  contienen.sort((a, b) => (normNombre(b.nombre).startsWith(nq) ? 1 : 0) - (normNombre(a.nombre).startsWith(nq) ? 1 : 0));
  const ops = [
    ...iguales.map((c) => ({ id: c.id, nombre: c.nombre })),
    ...parecidos.map((c) => ({ id: c.id, nombre: c.nombre, clase: "op-parecido",
      html: `${esc(c.nombre)} <span class="muted">· nombre parecido: ¿es este?</span>` })),
    ...contienen.map((c) => ({ id: c.id, nombre: c.nombre })),
  ];
  if (!iguales.length) {
    const limpio = q.replace(/\s+/g, " ").trim();
    ops.push({ id: CLIENTE_NUEVO, nombre: limpio, valor: limpio, clase: "op-nuevo",
      html: `+ Cliente nuevo: «${esc(limpio)}»` });
  }
  return ops;
}
// Selector de cliente de una sola selección. `cliente()` dice qué hay elegido:
//   {id, nombre} (uno que existe: elegido de la lista o escrito igual), {nuevo: nombre}
//   (lo escrito no es ningún cliente) o null (vacío).
// `alCambiar(cliente)` avisa cada cambio.
function crearSelectorCliente(cont, { alCambiar, placeholder = "Escribí el nombre del cliente..." } = {}) {
  const resolver = () => {
    const texto = sel.texto();
    if (!texto) return null;
    const id = sel.ids()[0];
    const elegido = id != null && id !== CLIENTE_NUEVO ? cacheClientes.find((c) => c.id === id) : null;
    if (elegido && normNombre(elegido.nombre) === normNombre(texto)) return { id: elegido.id, nombre: elegido.nombre };
    const igual = cacheClientes.find((c) => normNombre(c.nombre) === normNombre(texto));
    if (igual) return { id: igual.id, nombre: igual.nombre };
    return { nuevo: texto.replace(/\s+/g, " ").trim() };
  };
  let ultimo;
  const avisar = () => {
    const c = resolver();
    const clave = JSON.stringify(c);
    if (clave === ultimo) return;
    ultimo = clave;
    if (alCambiar) alCambiar(c);
  };
  const sel = crearSelectorBuscador(cont, {
    unico: true, placeholder, ninguno: "Escribí el nombre para crear el cliente.",
    nombreDe: (id) => cacheClientes.find((c) => c.id === id)?.nombre || "",
    buscar: (q) => opcionesClienteBuscador(q),
    onTexto: () => setTimeout(avisar), onChange: () => setTimeout(avisar),
  });
  return {
    cliente: resolver,
    parecidos: (nombre) => cacheClientes.filter((c) => normNombre(c.nombre) !== normNombre(nombre) && nombreParecido(c.nombre, nombre)),
    elegir: (c) => sel.elegir({ id: c.id, nombre: c.nombre }),
    limpiar: () => sel.limpiar(),
    focus: () => sel.focus(),
    input: sel.input,
  };
}
const opcionesClientes = (seleccionado) =>
  `<option value="">— Sin cliente —</option>` +
  cacheClientes.map((c) => `<option value="${c.id}" ${seleccionado == c.id ? "selected" : ""}>${esc(c.nombre)}</option>`).join("");

// ============================================================
//  VISTA: VENTAS (HOME)
//  Una venta es: qué se llevó (texto libre) + monto + forma de pago.
// ============================================================
views.ventas = async function () {
  await recargarCaches();
  const hoy = hoyISO();
  if (ventasDia && (!esDiaISO(ventasDia) || ventasDia >= hoy)) ventasDia = null;   // nunca el futuro
  const dia = ventasDia || hoy;
  const esHoy = dia === hoy;
  ponerHash("ventas", esHoy ? null : new URLSearchParams({ dia }));
  content.innerHTML = `
    <div class="dia-cabecera">
      <h2 class="view-title dia-titulo">🛒 ${fechaTitulo(dia)}${esHoy ? ` <span class="badge green etiqueta-hoy">Hoy</span>` : ""}</h2>
      <div class="dia-nav">
        <button class="btn ghost sm" id="dia-ant" title="Ver el día anterior">← Día anterior</button>
        <button class="btn ghost sm" id="dia-sig" title="Ver el día siguiente" ${esHoy ? "disabled" : ""}>Día siguiente →</button>
        ${esHoy ? "" : `<button class="btn accent sm" id="dia-hoy">Hoy</button>`}
        <input type="date" id="dia-fecha" value="${dia}" max="${hoy}" title="Ir a una fecha" aria-label="Ir a una fecha" />
      </div>
    </div>
    <div class="card avisos-card" id="avisos"><h3>📌 Avisos del día</h3></div>
    <div class="row">
      <div class="col" style="flex:1.3">
        <div class="card card-venta" data-form>
          <h3>Nueva venta</h3>
          ${esHoy ? "" : `<div class="aviso-dia">📅 Estás cargando una venta en el <strong>${fechaLargaES(dia)}</strong>: va a quedar con esa fecha</div>`}
          <div class="field venta-desc-campo">
            <label>¿Qué se llevó? <span class="muted">(opcional: se puede completar después)</span></label>
            <textarea id="venta-desc" rows="3" placeholder="Ej: 2 abrazaderas 12-22, 1 cinta aisladora, 3 m de cable 2,5..."></textarea>
          </div>
          <div class="inline venta-monto-fila" style="align-items:flex-end">
            <div style="flex:0 0 auto"><label>Monto $</label>
              <input id="venta-monto" class="input-monto" ${CAMPO_ENTERO} placeholder="0" style="width:190px" /></div>
            <div style="flex:0 0 auto"><label>Cliente (opcional)</label>
              <select id="venta-cliente" style="width:220px">${opcionesClientes()}</select></div>
          </div>
          <div class="venta-pago">${bloquePagoHTML("venta")}</div>
          <div class="venta-botones" style="margin-top:14px; text-align:right">
            <span class="muted solo-pc ayuda-enter">Enter confirma · Shift+Enter nueva línea</span>
            <button class="btn ghost" id="btn-limpiar">Limpiar</button>
            <button class="btn accent" id="btn-confirmar" data-principal>Confirmar venta ✓</button>
          </div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <div class="resumen-cabecera">
            <h3>${esHoy ? "Resumen de hoy" : "Resumen del día"}</h3>
            <button class="btn ghost sm" id="btn-detalle-dia">Ver más detalle</button>
          </div>
          <div class="stat-grid" id="resumen-hoy"></div>
          <div id="resumen-sin-detalle"></div>
        </div>
        <div class="card caja-card" id="caja-card">
          <div class="resumen-cabecera">
            <h3>💵 Caja</h3>
            <div class="caja-botones">
              <button class="btn sm" id="btn-movimiento">± Movimiento de caja</button>
              <button class="btn sm ghost" id="btn-cerrar-caja">🔒 Cerrar caja</button>
            </div>
          </div>
          <div id="caja-fondo"></div>
          <div id="caja-cierre"></div>
          <div id="caja-movs"></div>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>Ventas del día</h3>
      <table class="tabla-ventas">
        <thead><tr><th class="col-hora">Hora</th><th>Detalle</th><th class="col-pago">Pago</th><th class="right">Monto</th><th class="col-acc"></th></tr></thead>
        <tbody id="ventas-hoy"></tbody>
      </table>
    </div>
  `;
  const desc = document.getElementById("venta-desc");
  const monto = document.getElementById("venta-monto");
  const pago = wireBloquePago("venta", monto, { enteros: true });
  monto.oninput = () => { if (!monto.readOnly) limpiarEntero(monto); };

  // La clave de esta venta: se mantiene si hay que reintentar y se renueva al registrarla
  let clave = nuevaClave();
  const limpiar = () => {
    desc.value = "";
    document.getElementById("venta-cliente").value = "";
    pago.reset();
    clave = nuevaClave();
    monto.focus();
  };
  const btnConfirmar = document.getElementById("btn-confirmar");
  const confirmar = () => guardando(btnConfirmar, async () => {
    const total = pago.getMonto();
    if (!total) {
      toast(pago.esMixto() ? "Escribí cuánto va por cada forma de pago" : "Ingresá el monto de la venta", true);
      (pago.esMixto() ? document.getElementById("venta-ef") : monto).focus();
      return;
    }
    // (sin preguntar por montos altos: la venta se guarda directo)
    try {
      const v = await api("POST", "/api/ventas", {
        descripcion: desc.value.trim() || null,
        cliente_id: document.getElementById("venta-cliente").value || null,
        ...pago.payload("tipo_pago"),
        ...(esHoy ? {} : { fecha: dia }),   // venta olvidada de un día anterior
        clave,
      });
      const enDia = esHoy ? "" : ` en el ${fechaLargaES(dia)}`;
      const okVenta = desc.value.trim() ? `Venta de ${pesos(v.monto)} registrada${enDia} ✓` : `Venta de ${pesos(v.monto)} registrada${enDia} ✓ (sin detalle)`;
      // (sin "Deshacer": la venta se corrige o se borra desde la lista del día)
      if (v.aviso_cierre) toast(`${okVenta} · ⚠ ${v.aviso_cierre}`, true, { texto: "Entendido", fn: () => {}, ms: 10000 });
      else toast(okVenta);
      limpiar();
      await refrescarVentasHoy();
    } catch (e) { toast(e.message, true); }
  });
  document.getElementById("btn-limpiar").onclick = limpiar;
  btnConfirmar.onclick = confirmar;
  // Enter (en el detalle, el monto o los importes del mixto) = «Confirmar venta»: lo hace el
  // Enter compartido (si falta el monto, lleva ahí; Shift+Enter: nueva línea en el detalle).

  // Cambiar de día
  const irA = (d) => {
    if (!esDiaISO(d)) return;
    if (d > hoy) d = hoy;
    ventasDia = d === hoy ? null : d;
    views.ventas();
  };
  document.getElementById("dia-ant").onclick = () => irA(sumarDias(dia, -1));
  document.getElementById("dia-sig").onclick = () => irA(sumarDias(dia, 1));
  const btnHoy = document.getElementById("dia-hoy");
  if (btnHoy) btnHoy.onclick = () => irA(hoy);
  document.getElementById("dia-fecha").onchange = (e) => irA(e.target.value);

  document.getElementById("btn-detalle-dia").onclick = () => abrirDetalleDia(dia);
  document.getElementById("btn-movimiento").onclick = () => abrirMovimiento(dia);
  document.getElementById("btn-cerrar-caja").onclick = () => abrirCierre(dia);

  if (!esTactil) monto.focus();
  await Promise.all([refrescarVentasHoy(), pintarAvisos()]);
};


// ============================================================
//  DETALLE DEL DÍA ("Ver más detalle" en el resumen)
// ============================================================
async function abrirDetalleDia(dia) {
  openModal(`Detalle del ${fechaLargaES(dia)}`, `<div class="empty">Cargando...</div>`, { ancho: true });
  let d;
  try { d = await apiGet(`/api/metricas/dia/detalle?dia=${dia}`); }
  catch (e) { closeModal(); toast(e.message, true); return; }
  const c = d.comparacion;
  const nada = !d.ventas.cantidad && !d.cobros.cantidad;
  const pctComp = (v, ref) => variacionHTML(v, { hay_datos: ref.hay_datos, vs: "" });
  const sem = c.semana_anterior;
  const p4 = c.promedio_4_semanas;
  const diaSem = d.dia_semana;
  document.getElementById("modal-body").innerHTML = `
    ${nada ? `<p class="muted">No hubo ventas este día.</p>` : ""}
    <div class="stat-grid">
      <div class="stat"><div class="label">Promedio por cliente</div><div class="value">${d.ticket != null ? pesos(d.ticket) : "—"}</div>
        <div class="sub">${d.ventas.cantidad} cliente(s) · sin cobros de deudas</div></div>
      <div class="stat"><div class="label">Ventas</div><div class="value">${pesos(d.ventas.total)}</div>
        <div class="sub">${d.ventas.cantidad} venta(s)</div></div>
      <div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Cobros de deudas</div><div class="value">${pesos(d.cobros.total)}</div>
        <div class="sub">${d.cobros.cantidad} cobro(s)</div></div>
    </div>

    <h3 class="detalle-titulo">Resultado de caja</h3>
    <div class="cuenta-caja">
      <span>Ventas y cobros <strong>${pesos(d.caja.entro)}</strong></span>
      ${d.caja.ingresos ? `<span>+ ingresos varios <strong>${pesos(d.caja.ingresos)}</strong></span>` : ""}
      <span>− pagado a proveedores <strong>${pesos(d.caja.pagado)}</strong></span>
      <span>− gastos <strong>${pesos(d.caja.gastos)}</strong></span>
      <span>= <strong class="${signoClase(d.caja.resultado)}">${conSigno(d.caja.resultado)}</strong></span>
    </div>
    <p class="aclaracion">Lo que entró (ventas, cobros de deudas e ingresos varios) menos lo pagado a proveedores y los gastos del negocio.
      Los <strong>retiros</strong> (plata que sacás vos) y los <strong>cambios de dinero</strong> (entra lo mismo que sale) no lo cambian:
      solo mueven plata entre el cajón y la cuenta. <strong>No es la ganancia real</strong>: el sistema no sabe cuánto costó lo que se vendió.</p>

    <h3 class="detalle-titulo">Efectivo y transferencias del día</h3>
    <div class="desglose">${desgloseHTML(d.desglose.efectivo, "Efectivo en caja", "lo que tiene que haber en el cajón")}
      ${desgloseHTML(d.desglose.transferencia, "Transferencias", "neto del día en la cuenta")}</div>

    <h3 class="detalle-titulo">Formas de pago</h3>
    ${d.caja.entro ? barrasHTML(d.formas.map((f) => ({
      etiqueta: FORMA[f.forma].nombre.replace("Tarjeta de crédito", "Crédito"), valor: f.total, clase: `forma-${FORMA[f.forma].clase}`,
      texto: `${Number(f.porcentaje).toLocaleString("es-AR", { maximumFractionDigits: 1 })}% <span class="muted">${pesos(f.total)}</span>`,
    }))) : `<p class="muted">Sin ventas.</p>`}

    <h3 class="detalle-titulo">Comparación</h3>
    <div class="comparacion">
      <div><div class="label">vs. el ${diaSem} anterior (${diaCorto(sem.fecha).slice(4)})</div>
        ${sem.hay_datos ? `<div>Ventas ${pesos(sem.ventas)} → ${pctComp(sem.variacion.ventas, sem)}</div>
          <div>Promedio por cliente ${sem.ticket != null ? pesos(sem.ticket) : "—"} → ${pctComp(sem.variacion.ticket, sem)}</div>`
        : `<div class="muted">sin datos para comparar (no hubo ventas ese día)</div>`}</div>
      <div><div class="label">vs. el promedio de los ${diaSem}${diaSem.endsWith("s") ? "" : "s"} de las últimas 4 semanas</div>
        ${p4.hay_datos ? `<div>Ventas ${pesos(p4.ventas)} → ${pctComp(p4.variacion.ventas, p4)}</div>
          <div>Promedio por cliente ${p4.ticket != null ? pesos(p4.ticket) : "—"} → ${pctComp(p4.variacion.ticket, p4)}</div>
          <div class="aclaracion" style="margin-top:2px">${p4.semanas} de ${p4.de} semanas con ventas ese día</div>`
        : `<div class="muted">sin datos para comparar (no hubo ventas esos días)</div>`}</div>
    </div>

    <div class="stat-grid" style="margin-top:16px">
      <div class="stat" style="border-left-color:var(--green)"><div class="label">Venta más grande</div>
        <div class="value">${d.venta_mayor ? pesos(d.venta_mayor.monto) : "—"}</div>
        <div class="sub">${d.venta_mayor ? `a las ${d.venta_mayor.hora} · ${d.venta_mayor.descripcion ? esc(d.venta_mayor.descripcion) : "sin detalle"}` : "sin ventas"}</div></div>
      <div class="stat"><div class="label">Hora con más movimiento</div>
        <div class="value">${d.hora_pico ? `${pad2(d.hora_pico.hora)} a ${pad2(d.hora_pico.hora + 1)} h` : "—"}</div>
        <div class="sub">${d.hora_pico ? `${d.hora_pico.cantidad} venta(s) · ${pesos(d.hora_pico.total)}` : "sin ventas"}</div></div>
      <div class="stat" style="border-left-color:${d.sin_detalle.cantidad ? "var(--accent)" : "var(--green)"}"><div class="label">Ventas sin detalle</div>
        <div class="value">${d.sin_detalle.cantidad}</div>
        <div class="sub">${d.sin_detalle.cantidad ? `${pesos(d.sin_detalle.total)} · para completar` : "ninguna pendiente ✓"}</div></div>
    </div>
    <div style="text-align:right; margin-top:14px"><button class="btn ghost" id="detalle-cerrar">Cerrar</button></div>`;
  marcarAccionesModal(document.getElementById("modal-body"));
  document.getElementById("detalle-cerrar").onclick = closeModal;
}

// Tabla de conceptos (fondo, ventas, gastos...) con su total. Los que dan $0 van atenuados.
function desgloseHTML(dg, titulo, sub) {
  return `<table class="tabla-desglose"><thead><tr><th colspan="2">${titulo} <span class="muted">· ${sub}</span></th></tr></thead>
    <tbody>${dg.conceptos.map((c) => `<tr class="${c.monto ? "" : "cero"}"><td>${esc(c.concepto)}</td>
      <td class="right nw">${c.monto < 0 ? "−" + pesos(-c.monto) : (c.monto ? "+" : "") + pesos(c.monto)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td>Total</td><td class="right nw"><strong>${dg.total < 0 ? "−" + pesos(-dg.total) : pesos(dg.total)}</strong></td></tr></tfoot></table>`;
}

// ============================================================
//  CAJA: movimientos que no son ventas, efectivo en caja y cierre
// ============================================================
const TIPOS_MOV = {
  fondo: { nombre: "Fondo inicial", icono: "💰", ayuda: "El efectivo con el que abrís la caja." },
  ingreso: { nombre: "Ingreso", icono: "➕", ayuda: "Plata que entra y no es una venta (un reintegro, un préstamo que te devuelven...)." },
  gasto: { nombre: "Gasto", icono: "🧾", ayuda: "Gastos del negocio: luz, flete, limpieza, sueldos, impuestos... Restan del resultado." },
  retiro: { nombre: "Retiro", icono: "👛", ayuda: "Plata que sacás vos de la caja. No es un gasto del negocio: no cambia el resultado." },
  cambio: { nombre: "Cambio de dinero", icono: "🔁", ayuda: "Efectivo por transferencia (o al revés). No cambia el resultado: entra lo mismo que sale." },
};
const SENTIDOS_CAMBIO = { entra_efectivo: "Me dio efectivo, le transferí", sale_efectivo: "Me transfirió, le di efectivo" };
const umbralesMov = {};

function detalleMovimiento(m) {
  const partes = [];
  if (m.tipo === "gasto" && m.categoria) partes.push(esc(m.categoria.nombre));
  if (m.tipo === "cambio") partes.push(SENTIDOS_CAMBIO[m.forma] || m.forma);
  else if (m.tipo !== "fondo") partes.push(m.forma === "transferencia" ? "transferencia" : "efectivo");
  if (m.nota) partes.push(`<span class="muted">${esc(m.nota)}</span>`);
  return partes.join(" · ");
}
// + / − según lo que le pasa al cajón (efectivo) o a la cuenta (transferencia)
function montoMovimiento(m) {
  const sale = m.tipo === "gasto" || m.tipo === "retiro";
  if (m.tipo === "cambio") return `<span class="nw">${pesos(m.monto)}</span>`;
  return `<span class="nw ${sale ? "neg" : "pos"}">${sale ? "−" : "+"}${pesos(m.monto)}</span>`;
}

async function pintarCaja(dia) {
  const [d, movs] = await Promise.all([apiGet(`/api/caja/dia?dia=${dia}`), apiGet(`/api/caja/movimientos?dia=${dia}`)]);
  const cajaFondo = document.getElementById("caja-fondo");
  if (!cajaFondo) return;
  const hoy = hoyISO();
  // "¿Abrís con $X de fondo?" (solo hoy, si no se cargó el fondo y no se descartó)
  const fs = d.fondo_sugerido;
  const claveNo = fs ? `fondo-no-${fs.cierre_id}-${dia}` : "";
  if (dia === hoy && fs && !localStorage.getItem(claveNo)) {
    cajaFondo.innerHTML = `<div class="fondo-banner">
      <div>¿Abrís con <strong>${pesos(fs.monto)}</strong> de fondo? <span class="muted">Es lo que quedó en la caja al cerrar el ${fechaLargaES(fs.del_dia).replace(/ de \d{4}$/, "")}.</span></div>
      <div class="fondo-botones"><button class="btn accent sm" id="fondo-si">Sí, abrir con ${pesos(fs.monto)}</button>
        <button class="btn ghost sm" id="fondo-no">No</button></div></div>`;
    const clave = nuevaClave();
    const si = document.getElementById("fondo-si");
    si.onclick = () => guardando(si, async () => {
      try {
        await api("POST", "/api/caja/movimientos", { tipo: "fondo", forma: "efectivo", monto: fs.monto, nota: "lo que quedó del cierre anterior", clave });
        toast(`Fondo inicial de ${pesos(fs.monto)} cargado ✓`);
        await refrescarVentasHoy();
      } catch (e) { toast(e.message, true); }
    });
    document.getElementById("fondo-no").onclick = () => { localStorage.setItem(claveNo, "1"); cajaFondo.innerHTML = ""; };
  } else cajaFondo.innerHTML = "";
  const ci = d.cierre;
  document.getElementById("caja-cierre").innerHTML = ci ? `<div class="cierre-linea">🔒 Caja cerrada a las ${horaCorta(ci.creado)} ·
      contado ${pesos(ci.contado)} · <span class="${ci.diferencia > 0 ? "pos" : ci.diferencia < 0 ? "neg" : "pos"}">${difCierreTexto(ci.diferencia)}</span>
      ${ci.queda ? ` · quedaron ${pesos(ci.queda)}` : ""}
      ${ci.desactualizado ? ` · <span class="badge amber" title="Después de cerrar se cargó o cambió algo de este día">desactualizado: volvé a cerrar</span>` : ""}</div>` : "";
  document.getElementById("btn-cerrar-caja").innerHTML = ci ? "🔒 Volver a cerrar" : "🔒 Cerrar caja";
  const cont = document.getElementById("caja-movs");
  cont.innerHTML = movs.length ? `<table class="tabla-movs"><tbody>${movs.map((m) => `
      <tr title="${esc(cargadoEl(m.fecha, m.registrada_en))}"><td class="nw col-hora">${horaCorta(m.fecha)}</td>
        <td><strong>${TIPOS_MOV[m.tipo].icono} ${TIPOS_MOV[m.tipo].nombre}</strong> <span class="mov-detalle">${detalleMovimiento(m)}</span></td>
        <td class="right">${montoMovimiento(m)}</td>
        <td class="right acciones-tabla"><button class="icon-btn" data-edit-mov="${m.id}" title="Editar">✎</button>
          <button class="icon-btn" data-del-mov="${m.id}" title="Eliminar">🗑</button></td></tr>`).join("")}</tbody></table>`
    : `<p class="muted caja-vacia">Sin movimientos de caja ${dia === hoy ? "hoy" : "este día"} (fondo, gastos, retiros, cambios...).</p>`;
  cont.querySelectorAll("[data-edit-mov]").forEach((b) => b.onclick = () => abrirMovimiento(dia, movs.find((m) => m.id == b.dataset.editMov)));
  cont.querySelectorAll("[data-del-mov]").forEach((b) => b.onclick = async () => {
    const m = movs.find((x) => x.id == b.dataset.delMov);
    if (!confirm(`¿Eliminar este movimiento de caja?\n\n${TIPOS_MOV[m.tipo].nombre} de ${pesos(m.monto)}${m.nota ? ` (${m.nota})` : ""}`)) return;
    try { avisarGuardado("Movimiento eliminado", await api("DELETE", `/api/caja/movimientos/${m.id}`)); await refrescarVentasHoy(); }
    catch (e) { toast(e.message, true); }
  });
  return d;
}
const difCierreTexto = (d) => (Math.abs(d) < 0.5 ? "justo ✓" : d > 0 ? `sobrante ${pesos(d)}` : `faltante ${pesos(-d)}`);

// Formulario rápido de movimiento: tipo (botones grandes), monto, forma o sentido, categoría y nota
async function abrirMovimiento(dia, mov = null, estado = null) {
  let cats;
  try { cats = await apiGet("/api/caja/categorias"); } catch (e) { toast(e.message, true); return; }
  if (mov?.categoria && !cats.some((c) => c.id === mov.categoria_id)) cats.push(mov.categoria);   // una desactivada
  const st = estado || {
    tipo: mov?.tipo || null, monto: mov ? String(Math.round(mov.monto)) : "", nota: mov?.nota || "",
    forma: mov?.tipo === "cambio" ? "efectivo" : (mov?.forma || "efectivo"),
    sentido: mov?.tipo === "cambio" ? mov.forma : null, categoria_id: mov?.categoria_id || null, clave: nuevaClave(),
  };
  const hoy = hoyISO();
  openModal(mov ? "Editar movimiento de caja" : "Movimiento de caja", `
    ${dia !== hoy && !mov ? `<div class="aviso-dia">📅 Va a quedar en el <strong>${fechaLargaES(dia)}</strong></div>` : ""}
    <div class="mov-tipos">${Object.entries(TIPOS_MOV).map(([k, t]) => `
      <button class="mov-tipo ${st.tipo === k ? "activo" : ""}" data-tipo="${k}"><span class="mov-icono">${t.icono}</span>${t.nombre}</button>`).join("")}</div>
    <div id="mov-campos" class="${st.tipo ? "" : "hidden"}">
      <div class="aclaracion mov-ayuda" id="mov-ayuda"></div>
      <div class="field"><label>Monto $</label><input id="mov-monto" class="input-monto" ${CAMPO_ENTERO} placeholder="0" value="${esc(st.monto)}" style="width:190px" /></div>
      <div class="field" id="mov-forma-campo"><label>¿Cómo?</label><div class="mov-opciones">
        <button class="mov-op" data-forma="efectivo">💵 Efectivo</button><button class="mov-op" data-forma="transferencia">🏦 Transferencia</button></div></div>
      <div class="field" id="mov-sentido-campo"><label>¿Qué pasó?</label><div class="mov-opciones">
        ${Object.entries(SENTIDOS_CAMBIO).map(([k, t]) => `<button class="mov-op" data-sentido="${k}">${t}</button>`).join("")}</div></div>
      <div class="field" id="mov-cat-campo"><label>Categoría del gasto</label><div class="mov-opciones">
        ${cats.map((c) => `<button class="mov-op" data-cat="${c.id}">${esc(c.nombre)}</button>`).join("")}</div>
        <a href="#" id="mov-editar-cats" class="link-chico">Editar categorías</a></div>
      <div class="field"><label>Nota <span class="muted">(opcional)</span></label><input id="mov-nota" maxlength="200" value="${esc(st.nota)}" placeholder="Ej: flete de Sanitarios Rio" autocomplete="off" /></div>
      ${camposFechaHoraHTML("mov", { dia: mov ? isoLocal(new Date(mov.fecha)) : dia, hora: mov ? horaCorta(mov.fecha) : "", etiqueta: "Fecha" })}
      <div style="text-align:right"><button class="btn accent" id="mov-guardar">${mov ? "Guardar cambios" : "Guardar"}</button></div>
    </div>`);
  const body = document.getElementById("modal-body");
  const monto = document.getElementById("mov-monto");
  const nota = document.getElementById("mov-nota");
  const leer = () => { st.monto = monto.value; st.nota = nota.value; };
  const pintar = () => {
    body.querySelectorAll("[data-tipo]").forEach((b) => b.classList.toggle("activo", b.dataset.tipo === st.tipo));
    body.querySelectorAll("[data-forma]").forEach((b) => b.classList.toggle("activo", b.dataset.forma === st.forma));
    body.querySelectorAll("[data-sentido]").forEach((b) => b.classList.toggle("activo", b.dataset.sentido === st.sentido));
    body.querySelectorAll("[data-cat]").forEach((b) => b.classList.toggle("activo", +b.dataset.cat === st.categoria_id));
    document.getElementById("mov-campos").classList.toggle("hidden", !st.tipo);
    if (!st.tipo) return;
    document.getElementById("mov-ayuda").textContent = TIPOS_MOV[st.tipo].ayuda;
    document.getElementById("mov-forma-campo").classList.toggle("hidden", st.tipo === "fondo" || st.tipo === "cambio");
    document.getElementById("mov-sentido-campo").classList.toggle("hidden", st.tipo !== "cambio");
    document.getElementById("mov-cat-campo").classList.toggle("hidden", st.tipo !== "gasto");
  };
  body.querySelectorAll("[data-tipo]").forEach((b) => b.onclick = () => { st.tipo = b.dataset.tipo; pintar(); if (!esTactil || !monto.value) monto.focus(); });
  body.querySelectorAll("[data-forma]").forEach((b) => b.onclick = () => { st.forma = b.dataset.forma; pintar(); });
  body.querySelectorAll("[data-sentido]").forEach((b) => b.onclick = () => { st.sentido = b.dataset.sentido; pintar(); });
  body.querySelectorAll("[data-cat]").forEach((b) => b.onclick = () => { st.categoria_id = +b.dataset.cat; pintar(); });
  monto.oninput = () => limpiarEntero(monto);
  document.getElementById("mov-editar-cats").onclick = (e) => { e.preventDefault(); leer(); gestionarCategorias(() => abrirMovimiento(dia, mov, st)); };
  pintar();
  const btn = document.getElementById("mov-guardar");
  const guardar = () => guardando(btn, async () => {
    leer();
    const m = +String(st.monto).replace(/\D/g, "") || 0;
    if (!st.tipo) { toast("Elegí el tipo de movimiento", true); return; }
    if (!m) { toast("Ingresá el monto", true); monto.focus(); return; }
    if (st.tipo === "cambio" && !st.sentido) { toast("Elegí qué pasó en el cambio", true); return; }
    if (st.tipo === "gasto" && !st.categoria_id) { toast("Elegí la categoría del gasto", true); return; }
    if (!(st.tipo in umbralesMov)) umbralesMov[st.tipo] = (await apiGet(`/api/caja/umbral?tipo=${st.tipo}`).catch(() => ({}))).umbral;
    const que = { fondo: "un fondo normal", ingreso: "un ingreso normal", gasto: "un gasto normal", retiro: "un retiro normal", cambio: "un cambio normal" }[st.tipo];
    if (!montoRaroConfirmado(m, umbralesMov[st.tipo], que)) { monto.focus(); return; }
    const datos = {
      tipo: st.tipo, monto: m, nota: st.nota.trim() || null,
      forma: st.tipo === "cambio" ? st.sentido : st.tipo === "fondo" ? "efectivo" : st.forma,
      categoria_id: st.tipo === "gasto" ? st.categoria_id : null,
    };
    try {
      const fh = leerFechaHora("mov");
      const r = mov ? await api("PUT", `/api/caja/movimientos/${mov.id}`, { ...datos, ...fh })
        : await api("POST", "/api/caja/movimientos", { ...datos, clave: st.clave, ...fh });
      closeModal();
      avisarGuardado(`${TIPOS_MOV[st.tipo].nombre} de ${pesos(m)} ${mov ? "actualizado" : "guardado"} ✓`, r);
      await refrescarVentasHoy();
    } catch (e) { toast(e.message, true); }
  });
  btn.onclick = guardar;
  if (st.tipo && !esTactil) monto.focus();
}

// Categorías de gastos: agregar, renombrar y quitar (si ya se usó, solo se oculta)
async function gestionarCategorias(volver) {
  const cats = await apiGet("/api/caja/categorias?todas=true");
  openModal("Categorías de gastos", `
    <div class="lista-cats">${cats.map((c) => `<div class="cat-fila ${c.activa ? "" : "inactiva"}">
      <span>${esc(c.nombre)}${c.activa ? "" : ` <span class="muted">(oculta)</span>`}</span>
      <span class="lista-aviso-botones">${c.activa
        ? `<button class="btn ghost sm" data-ren="${c.id}">✎</button><button class="btn ghost sm" data-quitar="${c.id}">🗑</button>`
        : `<button class="btn ghost sm" data-activar="${c.id}">Volver a usar</button>`}</span></div>`).join("")}</div>
    <div class="aviso-nuevo" style="margin-top:12px"><input id="cat-nueva" maxlength="60" placeholder="Nueva categoría" autocomplete="off" />
      <button class="btn accent" id="cat-agregar" data-principal>+ Agregar</button></div>
    <div style="text-align:right; margin-top:12px"><button class="btn ghost" id="cat-volver">← Volver</button></div>`);
  const body = document.getElementById("modal-body");
  const recargar = () => gestionarCategorias(volver);
  const hacer = async (fn) => { try { await fn(); recargar(); } catch (e) { toast(e.message, true); } };
  document.getElementById("cat-agregar").onclick = () => hacer(async () => {
    const n = val("cat-nueva"); if (!n) throw new Error("Escribí el nombre");
    await api("POST", "/api/caja/categorias", { nombre: n });
  });
  body.querySelectorAll("[data-ren]").forEach((b) => b.onclick = async () => {
    const c = cats.find((x) => x.id == b.dataset.ren);
    const n = await pedirTexto("Renombrar categoría", c.nombre, { etiqueta: "Nombre" });
    if (n != null) hacer(() => api("PUT", `/api/caja/categorias/${c.id}`, { nombre: n }));
    else recargar();
  });
  body.querySelectorAll("[data-quitar]").forEach((b) => b.onclick = () => {
    const c = cats.find((x) => x.id == b.dataset.quitar);
    if (!confirm(`¿Quitar la categoría «${c.nombre}»?\n\nSi ya se usó en algún gasto, solo se oculta (los gastos viejos la conservan).`)) return;
    hacer(() => api("DELETE", `/api/caja/categorias/${c.id}`));
  });
  body.querySelectorAll("[data-activar]").forEach((b) => b.onclick = () => hacer(() => api("PUT", `/api/caja/categorias/${b.dataset.activar}`, { activa: true })));
  document.getElementById("cat-volver").onclick = volver;
}

// Cerrar caja: esperado (lo calcula el sistema), contado, diferencia y lo que queda para mañana
async function abrirCierre(dia) {
  let d;
  try { d = await apiGet(`/api/caja/dia?dia=${dia}`); } catch (e) { toast(e.message, true); return; }
  const esperado = d.efectivo_en_caja;
  const ci = d.cierre;
  openModal(`Cerrar caja · ${fechaLargaES(dia)}`, `
    <div class="cierre-esperado"><div class="label">Efectivo que tendría que haber</div>
      <div class="value">${pesosSigno(esperado)}</div><a href="#" id="ci-ver" class="link-chico">ver la cuenta</a></div>
    <div id="ci-cuenta" class="hidden">${desgloseHTML(d.desglose.efectivo, "Efectivo en caja", "cómo se llega a ese número")}</div>
    ${ci ? `<div class="aviso-dia">Ya cerraste este día a las ${horaCorta(ci.creado)} (contado ${pesos(ci.contado)}, ${difCierreTexto(ci.diferencia)}).
      ${ci.desactualizado ? "<strong>Después se cargó o cambió algo de este día: ese cierre quedó desactualizado.</strong> " : ""}Si volvés a cerrar, vale este último y el anterior queda en el historial.</div>` : ""}
    <div class="field"><label>¿Cuánto efectivo contaste? *</label>
      <input id="ci-contado" class="input-monto" ${CAMPO_ENTERO} placeholder="0" style="width:190px" /></div>
    <div id="ci-dif" class="cierre-dif hidden"></div>
    <div class="field"><label>¿Cuánto queda en la caja para mañana?</label>
      <input id="ci-queda" class="input-monto" ${CAMPO_ENTERO} placeholder="0" style="width:190px" />
      <div class="aclaracion">Mañana se te propone como fondo inicial. Lo demás es lo que te llevás.</div></div>
    <div class="field"><label>Nota <span class="muted">(opcional)</span></label><input id="ci-nota" maxlength="200" autocomplete="off" /></div>
    <div style="text-align:right"><button class="btn accent" id="ci-guardar">Guardar cierre</button></div>`);
  const contado = document.getElementById("ci-contado");
  const queda = document.getElementById("ci-queda");
  const difEl = document.getElementById("ci-dif");
  document.getElementById("ci-ver").onclick = (e) => { e.preventDefault(); document.getElementById("ci-cuenta").classList.toggle("hidden"); };
  const revisar = () => {
    const c = limpiarEntero(contado);
    const hay = contado.value !== "";
    difEl.classList.toggle("hidden", !hay);
    if (!hay) return;
    const dif = c - esperado;
    difEl.className = "cierre-dif " + (dif < -0.5 ? "neg" : "pos");
    difEl.innerHTML = Math.abs(dif) < 0.5 ? "✓ Justo: coincide con lo esperado"
      : dif > 0 ? `Sobrante: <strong>${pesos(dif)}</strong> más de lo esperado` : `Faltante: <strong>${pesos(-dif)}</strong> menos de lo esperado`;
  };
  contado.oninput = revisar;
  queda.oninput = () => limpiarEntero(queda);
  const btn = document.getElementById("ci-guardar");
  const guardar = () => guardando(btn, async () => {
    if (contado.value === "") { toast("Escribí cuánto efectivo contaste", true); contado.focus(); return; }
    const c = +contado.value, q = +queda.value || 0;
    if (q > c && !confirm(`Lo que queda (${pesos(q)}) es más de lo que contaste (${pesos(c)}). ¿Guardar igual?`)) return;
    try {
      const r = await api("POST", "/api/caja/cierres", { dia, contado: c, queda: q, nota: val("ci-nota") || null });
      closeModal();
      toast(`Caja cerrada ✓ · ${difCierreTexto(r.diferencia)}`, r.diferencia < -0.5);
      await refrescarVentasHoy();
    } catch (e) { toast(e.message, true); }
  });
  btn.onclick = guardar;
  if (!esTactil) contado.focus();
}

// ============================================================
//  AVISOS DEL DÍA ("post-its" arriba del Inicio)
// ============================================================
let avisosExpandidos = false;
const AVISOS_EN_CELULAR = 3;
// "desde el lunes 16" (si fue esta semana) o "desde el 3/11"
function desdeAviso(fecha) {
  const dias = Math.round((deISO(hoyISO()) - deISO(fecha)) / 86400000);
  const d = deISO(fecha);
  return dias <= 6 ? `desde el ${DIAS_ES[d.getDay()]} ${d.getDate()}` : `desde el ${d.getDate()}/${d.getMonth() + 1}`;
}
function postitHTML(a, hoy) {
  return `<div class="postit" data-aviso="${a.id}">
    <div class="postit-texto">${esc(a.texto)}</div>
    ${a.fecha_para < hoy ? `<div class="postit-desde">${desdeAviso(a.fecha_para)}</div>` : ""}
    <div class="postit-botones">
      <button class="postit-btn" data-hecho="${a.id}" title="Marcar como hecho">✓</button>
      <button class="postit-btn" data-editar-aviso="${a.id}" title="Editar">✎</button>
      <button class="postit-btn" data-borrar-aviso="${a.id}" title="Borrar">🗑</button>
    </div></div>`;
}
async function pintarAvisos() {
  const caja = document.getElementById("avisos");
  if (!caja) return;
  const hoy = hoyISO();
  const [pend, prog] = await Promise.all([apiGet("/api/avisos?ver=hoy"), apiGet("/api/avisos?ver=programados")]);
  if (!document.getElementById("avisos")) return;   // se cambió de pantalla
  const enCelular = window.matchMedia("(max-width: 768px)").matches;
  const visibles = enCelular && !avisosExpandidos && pend.length > AVISOS_EN_CELULAR ? pend.slice(0, AVISOS_EN_CELULAR) : pend;
  caja.classList.toggle("vacia", !pend.length);
  caja.innerHTML = `
    <div class="avisos-cabecera"><h3>📌 Avisos del día</h3>${pend.length ? "" : `<span class="muted avisos-vacio">Sin avisos para hoy</span>`}</div>
    ${pend.length ? `<div class="postits">${visibles.map((a) => postitHTML(a, hoy)).join("")}</div>` : ""}
    ${visibles.length < pend.length ? `<button class="btn ghost sm avisos-ver-todos" id="av-todos">Ver los ${pend.length} avisos</button>` : ""}
    <div class="aviso-nuevo" data-form>
      <input id="av-texto" maxlength="300" placeholder="Anotá algo para no olvidarte… (Enter guarda)" autocomplete="off" />
      <select id="av-cuando" aria-label="Para cuándo">
        <option value="manana">Para mañana</option><option value="hoy">Para hoy</option><option value="otro">Otro día</option></select>
      <input type="date" id="av-fecha" class="hidden" min="${hoy}" value="${sumarDias(hoy, 1)}" aria-label="Fecha del aviso" />
      <button class="btn accent" id="av-crear" data-principal>+ Aviso</button>
    </div>
    <div class="avisos-links">
      ${prog.length ? `<a href="#" id="av-prog">${prog.length === 1 ? "1 aviso programado" : `${prog.length} avisos programados`} para próximos días</a>` : ""}
      <a href="#" id="av-hechos">Ver hechos</a>
    </div>`;
  const texto = document.getElementById("av-texto");
  const cuando = document.getElementById("av-cuando");
  const fecha = document.getElementById("av-fecha");
  cuando.onchange = () => { fecha.classList.toggle("hidden", cuando.value !== "otro"); if (cuando.value === "otro") fecha.focus(); };
  const crear = async () => {
    const t = texto.value.trim();
    if (!t) { toast("Escribí el aviso", true); texto.focus(); return; }
    const f = cuando.value === "hoy" ? hoy : cuando.value === "manana" ? sumarDias(hoy, 1) : fecha.value;
    if (!esDiaISO(f) || f < hoy) { toast("Elegí un día de hoy en adelante", true); return; }
    try {
      await api("POST", "/api/avisos", { texto: t, fecha_para: f });
      toast(f === hoy ? "Aviso para hoy ✓" : f === sumarDias(hoy, 1) ? "Aviso para mañana ✓" : `Aviso para el ${fechaLargaES(f)} ✓`);
      await pintarAvisos();
      document.getElementById("av-texto")?.focus();
    } catch (e) { toast(e.message, true); }
  };
  document.getElementById("av-crear").onclick = crear;
  const todos = document.getElementById("av-todos");
  if (todos) todos.onclick = () => { avisosExpandidos = true; pintarAvisos(); };
  const linkProg = document.getElementById("av-prog");
  if (linkProg) linkProg.onclick = (e) => { e.preventDefault(); listaAvisos("programados"); };
  document.getElementById("av-hechos").onclick = (e) => { e.preventDefault(); listaAvisos("hechos"); };
  caja.querySelectorAll("[data-hecho]").forEach((b) => b.onclick = () => marcarAvisoHecho(+b.dataset.hecho, b.closest(".postit")));
  caja.querySelectorAll("[data-editar-aviso]").forEach((b) => b.onclick = () => editarAviso(pend.find((a) => a.id == b.dataset.editarAviso)));
  caja.querySelectorAll("[data-borrar-aviso]").forEach((b) => b.onclick = () => borrarAviso(pend.find((a) => a.id == b.dataset.borrarAviso)));
}
async function marcarAvisoHecho(id, tarjeta) {
  try { await api("PUT", `/api/avisos/${id}`, { hecho: true }); }
  catch (e) { toast(e.message, true); return; }
  if (tarjeta) { tarjeta.classList.add("saliendo"); await new Promise((r) => setTimeout(r, 260)); }
  await pintarAvisos();
  toast("Aviso hecho ✓", false, { texto: "Deshacer", fn: async () => {
    try { await api("PUT", `/api/avisos/${id}`, { hecho: false }); await pintarAvisos(); }
    catch (e) { toast(e.message, true); }
  } });
}
async function borrarAviso(a, alTerminar = null) {
  if (!a || !confirm(`¿Borrar el aviso?\n\n«${a.texto}»`)) return;
  try { await api("DELETE", `/api/avisos/${a.id}`); toast("Aviso borrado"); await pintarAvisos(); if (alTerminar) alTerminar(); }
  catch (e) { toast(e.message, true); }
}
function editarAviso(a, alTerminar = null) {
  if (!a) return;
  const hoy = hoyISO();
  openModal("Editar aviso", `
    <div class="field"><label>Aviso</label><textarea id="ea-texto" rows="3" maxlength="300">${esc(a.texto)}</textarea></div>
    <div class="field"><label>Para el día</label><input type="date" id="ea-fecha" value="${a.fecha_para}" min="${a.fecha_para < hoy ? a.fecha_para : hoy}" style="width:200px" />
      ${a.fecha_para < hoy ? `<div class="aclaracion">Está ${desdeAviso(a.fecha_para)}: se puede pasar a hoy o a otro día.</div>` : ""}</div>
    <div style="text-align:right"><button class="btn accent" id="ea-guardar">Guardar</button></div>`);
  const t = document.getElementById("ea-texto");
  t.focus();
  document.getElementById("ea-guardar").onclick = async () => {
    const f = document.getElementById("ea-fecha").value;
    try {
      await api("PUT", `/api/avisos/${a.id}`, { texto: t.value, ...(f && f !== a.fecha_para ? { fecha_para: f } : {}) });
      closeModal(); toast("Aviso guardado ✓"); await pintarAvisos(); if (alTerminar) alTerminar();
    } catch (e) { toast(e.message, true); }
  };
}
// Lista de avisos programados (para editarlos) o hechos en los últimos 30 días
async function listaAvisos(cual) {
  const lista = await apiGet(`/api/avisos?ver=${cual}`);
  const titulo = cual === "programados" ? "Avisos programados para próximos días" : "Avisos hechos (últimos 30 días)";
  const volver = () => listaAvisos(cual);
  openModal(titulo, lista.length ? `<div class="lista-avisos">${lista.map((a) => `
      <div class="lista-aviso">
        <div class="lista-aviso-texto">${esc(a.texto)}</div>
        <div class="lista-aviso-pie">
          <span class="muted">${cual === "programados" ? `para el ${fechaLargaES(a.fecha_para)}` : `hecho el ${fechaCorta(a.hecho_en)} · era para el ${diaCorto(a.fecha_para)}`}</span>
          <span class="lista-aviso-botones">${cual === "programados"
            ? `<button class="btn ghost sm" data-la-editar="${a.id}">✎ Editar</button><button class="btn ghost sm" data-la-borrar="${a.id}">🗑</button>`
            : `<button class="btn ghost sm" data-la-pendiente="${a.id}">↩ Volver a pendiente</button>`}</span>
        </div></div>`).join("")}</div>`
    : `<p class="muted">${cual === "programados" ? "No hay avisos para próximos días." : "No hay avisos hechos en los últimos 30 días."}</p>`);
  const body = document.getElementById("modal-body");
  body.querySelectorAll("[data-la-editar]").forEach((b) => b.onclick = () => editarAviso(lista.find((a) => a.id == b.dataset.laEditar), volver));
  body.querySelectorAll("[data-la-borrar]").forEach((b) => b.onclick = () => borrarAviso(lista.find((a) => a.id == b.dataset.laBorrar), volver));
  body.querySelectorAll("[data-la-pendiente]").forEach((b) => b.onclick = async () => {
    try { await api("PUT", `/api/avisos/${b.dataset.laPendiente}`, { hecho: false }); toast("El aviso volvió a pendiente"); await pintarAvisos(); volver(); }
    catch (e) { toast(e.message, true); }
  });
}

// Resumen y ventas del día que se está viendo en Ventas (hoy si no se eligió otro)
async function refrescarVentasHoy() {
  const dia = ventasDia || hoyISO();
  const [ventas, ganancia] = await Promise.all([
    apiGet(`/api/ventas?dia=${dia}`), apiGet(`/api/metricas/dia?dia=${dia}`), pintarCaja(dia),
  ]);
  if (!document.getElementById("resumen-hoy")) return;  // se cambió de pantalla mientras cargaba
  // Solo lo justo: total, cantidad, formas de pago, proveedores y caja. El resto, en "Ver más detalle".
  document.getElementById("resumen-hoy").innerHTML = `
    <div class="stat"><div class="label">Total del día</div><div class="value">${pesos(ganancia.total)}</div></div>
    <div class="stat"><div class="label">Ventas</div><div class="value">${ganancia.clientes}</div></div>
    <div class="stat"><div class="label">Efectivo</div><div class="value">${pesos(ganancia.efectivo)}</div></div>
    <div class="stat"><div class="label">Transferencia</div><div class="value">${pesos(ganancia.transferencia)}</div></div>
    <div class="stat"><div class="label">Débito</div><div class="value">${pesos(ganancia.debito)}</div></div>
    <div class="stat"><div class="label">Crédito</div><div class="value">${pesos(ganancia.credito)}</div></div>
    <div class="stat" style="border-left-color:var(--red)"><div class="label">${ganancia.es_hoy ? "Pagado hoy a proveedores" : "Pagado a proveedores"}</div>
      <div class="value">${pesos(ganancia.pagos_proveedores.total)}</div>
      <div class="sub">${pesos(ganancia.pagos_proveedores.efectivo)} ef. · ${pesos(ganancia.pagos_proveedores.transferencia)} tr.</div></div>
    <div class="stat" style="border-left-color:var(--green)"><div class="label">Efectivo en caja</div>
      <div class="value ${ganancia.efectivo_en_caja < 0 ? "neg" : ""}">${pesosSigno(ganancia.efectivo_en_caja)}</div>
      <div class="sub">${ganancia.movimientos.fondo ? `fondo ${pesos(ganancia.movimientos.fondo)} + lo que entró − lo que salió` : "sin fondo inicial · lo que entró − lo que salió"}</div></div>
  `;
  const sinDetalle = ventas.filter((v) => !(v.descripcion || "").trim()).length;
  document.getElementById("resumen-sin-detalle").innerHTML = sinDetalle
    ? `<p class="sin-detalle-chico">✎ ${sinDetalle === 1 ? "1 venta sin detalle" : `${sinDetalle} ventas sin detalle`} (completalas abajo)</p>` : "";
  const tbody = document.getElementById("ventas-hoy");
  if (!ventas.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty">${ganancia.es_hoy ? "Todavía no hay ventas hoy." : "No hay ventas este día."}</td></tr>`;
    return;
  }
  tbody.innerHTML = ventas.map((v) => `
    <tr class="${(v.descripcion || "").trim() ? "" : "venta-sin-detalle"}">
      <td class="nw">${horaCorta(v.fecha)}</td>
      <td class="texto-libre">${(v.descripcion || "").trim() ? esc(v.descripcion)
        : `<span class="badge amber">sin detalle</span> <button class="btn sm ghost" data-completar="${v.id}" title="Escribir qué se llevó">✎ Completar</button>`}${v.cliente ? ` <span class="muted">· ${esc(v.cliente.nombre)}</span>` : ""}</td>
      <td>${pagoHTML(v, v.tipo_pago)}</td>
      <td class="right">${pesos(v.monto)}</td>
      <td class="right acciones-tabla">
        <button class="icon-btn" data-edit-venta="${v.id}" title="Editar">✎</button>
        <button class="icon-btn" data-del-venta="${v.id}" title="Eliminar">🗑</button>
      </td>
    </tr>`).join("");
  tbody.querySelectorAll("[data-edit-venta]").forEach((b) => {
    b.onclick = () => abrirEditorVenta(ventas.find((v) => v.id == b.dataset.editVenta));
  });
  // Completar el detalle en la misma fila: Enter guarda, Esc cancela
  tbody.querySelectorAll("[data-completar]").forEach((b) => {
    b.onclick = () => {
      const v = ventas.find((x) => x.id == b.dataset.completar);
      const td = b.closest("td");
      td.innerHTML = `<input class="completar-detalle" placeholder="¿Qué se llevó? (Enter guarda, Esc cancela)" autocomplete="off" />`;
      const inp = td.querySelector("input");
      inp.focus();
      inp.onkeydown = async (e) => {
        if (e.key === "Escape") { refrescarVentasHoy(); return; }
        if (e.key !== "Enter" || !inp.value.trim()) return;
        const pagoV = v.tipo_pago === "mixto"
          ? Object.fromEntries(FORMAS_CLIENTES.map((f) => [FORMA[f].campo, v[FORMA[f].campo] || 0]))
          : { monto: v.monto, tipo_pago: v.tipo_pago };
        try {
          await api("PUT", `/api/ventas/${v.id}`, { descripcion: inp.value.trim(), cliente_id: v.cliente_id, ...pagoV });
          toast("Detalle guardado ✓"); refrescarVentasHoy();
        } catch (err) { toast(err.message, true); }
      };
    };
  });
  tbody.querySelectorAll("[data-del-venta]").forEach((b) => {
    b.onclick = async () => {
      const v = ventas.find((x) => x.id == b.dataset.delVenta);
      const deDeuda = v && v.deshace_cobro;
      if (!confirm(deDeuda
        ? `¿Eliminar esta venta?\n\nEs el cobro de una deuda (${money(v.monto)}): al borrarla, ese cobro se deshace y la deuda vuelve a deber ese monto (si era un producto, vuelve a quedar pendiente).`
        : "¿Eliminar esta venta?")) return;
      try {
        const r = await api("DELETE", `/api/ventas/${b.dataset.delVenta}`);
        avisarGuardado(deDeuda ? "Venta eliminada · el cobro se deshizo en la deuda" : "Venta eliminada", r);
        await refrescarVentasHoy();
      }
      catch (e) { toast(e.message, true); }
    };
  });
}

// Corregir una venta (devolución, cambio, descuento): texto, monto y pago.
function abrirEditorVenta(venta) {
  openModal("Editar venta", `
    <div class="field"><label>¿Qué se llevó? <span class="muted">(opcional)</span></label>
      <textarea id="edit-desc" rows="3">${esc(venta.descripcion || "")}</textarea></div>
    <div class="inline" style="align-items:flex-end">
      <div style="flex:0 0 auto"><label>Monto $</label>
        <input id="edit-monto" class="input-monto" ${CAMPO_ENTERO} value="${Math.round(venta.monto)}" style="width:170px" /></div>
      <div><label>Cliente</label><select id="edit-cliente">${opcionesClientes(venta.cliente_id)}</select></div>
    </div>
    ${bloquePagoHTML("edit")}
    <div style="margin-top:14px; text-align:right"><span class="muted solo-pc ayuda-enter">Enter guarda · Shift+Enter nueva línea</span>
      <button class="btn accent" id="edit-guardar" data-principal>Guardar cambios</button></div>
  `);
  const monto = document.getElementById("edit-monto");
  const pago = wireBloquePago("edit", monto, { enteros: true });
  monto.oninput = () => { if (!monto.readOnly) limpiarEntero(monto); };
  pago.setPago(venta.tipo_pago, venta.monto, partesDe(venta));
  if (!esTactil) document.getElementById("edit-desc").focus();
  const btnGuardar = document.getElementById("edit-guardar");
  const guardar = () => guardando(btnGuardar, async () => {
    if (!pago.getMonto()) { toast(pago.esMixto() ? "Escribí cuánto va por cada forma de pago" : "Ingresá el monto", true); return; }
    try {
      const r = await api("PUT", `/api/ventas/${venta.id}`, {
        descripcion: val("edit-desc") || null,
        cliente_id: document.getElementById("edit-cliente").value || null,
        ...pago.payload("tipo_pago"),
      });
      closeModal(); avisarGuardado("Venta actualizada", r); await refrescarVentasHoy();
    } catch (e) { toast(e.message, true); }
  });
  btnGuardar.onclick = guardar;
  // Enter guarda (Enter compartido; Shift+Enter: nueva línea en el detalle)
}

// ============================================================
//  VISTA: PRODUCTOS (todas las listas de proveedores)
// ============================================================
views.productos = async function () {
  await recargarCaches();
  content.innerHTML = `
    <h2 class="view-title">📦 Productos de proveedores</h2>
    <div class="card">
      <div class="inline">
        <div style="flex:2"><label>Buscar</label><input id="f-q" placeholder="nombre o marca... (palabras en cualquier orden)" autocomplete="off" /></div>
        <div><label>Proveedor</label><select id="f-prov">${opcionesProveedores("", "Todos")}</select></div>
        <div style="flex:0 0 190px"><label>Ordenar</label><select id="f-orden">
          <option value="nombre">Por nombre</option>
          <option value="precio">Precio: más barato primero</option>
          <option value="-precio">Precio: más caro primero</option></select></div>
        <div><label>Categoría <span class="muted">(del proveedor)</span></label><select id="f-cat" disabled>
          <option value="">Elegí un proveedor</option></select></div>
        <div style="flex:0 0 auto"><label>&nbsp;</label><button class="btn accent" id="btn-nuevo-prod">+ Nuevo</button></div>
      </div>
    </div>
    <div class="card">
      <div class="table-scroll">
      <table class="tabla-tarjetas">
        <thead><tr><th>Nombre</th><th>Marca</th><th>Proveedor</th><th class="right">Precio</th><th>Categoría</th><th></th><th>Código</th></tr></thead>
        <tbody id="prod-body"></tbody>
      </table>
      </div>
      <div class="inline" style="margin-top:14px; align-items:center">
        <div class="muted" id="prod-info" style="flex:1"></div>
        <button class="btn ghost sm" id="prod-prev" style="flex:0 0 auto">← Anterior</button>
        <button class="btn ghost sm" id="prod-next" style="flex:0 0 auto">Siguiente →</button>
      </div>
    </div>
  `;
  const PAGE_SIZE = 100;
  let pagina = 0;
  let pedido = 0; // para descartar respuestas viejas si se tipea rápido
  const fQ = document.getElementById("f-q");
  const fProv = document.getElementById("f-prov");
  const fCat = document.getElementById("f-cat");
  const fOrden = document.getElementById("f-orden");

  const cargar = async () => {
    const params = new URLSearchParams();
    if (fQ.value.trim()) params.set("q", fQ.value.trim());
    if (fProv.value) params.set("proveedor_id", fProv.value);
    if (fCat.value) params.set("categoria_id", fCat.value);
    if (fOrden.value !== "nombre") params.set("orden", fOrden.value);
    params.set("limit", PAGE_SIZE);
    params.set("offset", pagina * PAGE_SIZE);

    const miPedido = ++pedido;
    const { items: prods, total } = await apiGetConTotal("/api/productos?" + params.toString());
    if (miPedido !== pedido) return;
    const body = document.getElementById("prod-body");
    if (!body) return;
    if (!prods.length) {
      body.innerHTML = `<tr><td colspan="7" class="empty">Sin productos. Cargá la lista de un proveedor en "Importar listas".</td></tr>`;
    } else {
      body.innerHTML = prods.map((p) => `
        <tr>
          <td>${esc(p.nombre)}</td><td>${esc(p.marca || "")}</td>
          <td>${esc(p.proveedor?.nombre || "—")}</td>
          <td class="right">${precioConUnidad(p.precio, p.unidad)}${p.descuento ? ` <span class="badge green">-${p.descuento}%</span>` : ""}</td>
          <td>${esc(p.categoria?.nombre || "")}</td>
          <td class="right">
            <button class="btn sm ghost" data-edit="${p.id}">✎</button>
            <button class="btn sm red" data-del="${p.id}">🗑</button>
          </td>
          <td class="muted">${esc(p.codigo || "—")}</td>
        </tr>`).join("");
      body.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => formProducto(prods.find((x) => x.id == b.dataset.edit)));
      body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
        if (!confirm("¿Eliminar producto de la lista?")) return;
        await api("DELETE", `/api/productos/${b.dataset.del}`); toast("Eliminado"); cargar();
      });
    }

    const totalPaginas = Math.max(1, Math.ceil(total / PAGE_SIZE));
    const desde = total ? pagina * PAGE_SIZE + 1 : 0;
    const hasta = Math.min((pagina + 1) * PAGE_SIZE, total);
    document.getElementById("prod-info").textContent =
      `Mostrando ${desde}–${hasta} de ${total} · Página ${pagina + 1} de ${totalPaginas}`;
    document.getElementById("prod-prev").disabled = pagina <= 0;
    document.getElementById("prod-next").disabled = pagina >= totalPaginas - 1;
  };

  const recargarDesdeCero = () => { pagina = 0; cargar(); };
  let timer;
  fQ.oninput = () => { clearTimeout(timer); timer = setTimeout(recargarDesdeCero, 200); };
  // Las categorías son de cada proveedor: se eligen después de elegir el proveedor
  fProv.onchange = async () => {
    fCat.innerHTML = `<option value="">${fProv.value ? "Cargando..." : "Elegí un proveedor"}</option>`;
    fCat.disabled = true;
    recargarDesdeCero();
    if (!fProv.value) return;
    const cats = await apiGet(`/api/categorias?proveedor_id=${fProv.value}`);
    fCat.innerHTML = cats.length
      ? `<option value="">Todas (${cats.length})</option>` + cats.map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`).join("")
      : `<option value="">Sin categorías</option>`;
    fCat.disabled = !cats.length;
  };
  fOrden.onchange = recargarDesdeCero;
  fCat.onchange = recargarDesdeCero;
  document.getElementById("prod-prev").onclick = () => { if (pagina > 0) { pagina--; cargar(); } };
  document.getElementById("prod-next").onclick = () => { pagina++; cargar(); };
  document.getElementById("btn-nuevo-prod").onclick = () => formProducto();
  cargar();
};

function formProducto(p = null) {
  const esEdit = !!p;
  openModal(esEdit ? "Editar producto" : "Nuevo producto", `
    <div class="field"><label>Nombre *</label><input id="p-nombre" value="${esc(p?.nombre || "")}" /></div>
    <div class="inline">
      <div class="field"><label>Marca</label><input id="p-marca" value="${esc(p?.marca || "")}" /></div>
      <div class="field"><label>Código</label><input id="p-codigo" value="${esc(p?.codigo || "")}" /></div>
    </div>
    <div class="inline">
      <div class="field"><label>Proveedor *</label><select id="p-prov">${opcionesProveedores(p?.proveedor_id, "— Elegí —")}</select></div>
      <div class="field"><label>Categoría <span class="muted">(del proveedor)</span></label><select id="p-cat"><option value="">—</option></select></div>
    </div>
    <div class="inline">
      <div class="field"><label>Precio de lista</label><input id="p-precio" type="number" inputmode="decimal" step="0.01" value="${p?.precio || 0}" /></div>
      <div class="field"><label>Descuento %</label><input id="p-desc" type="number" inputmode="decimal" min="0" max="100" step="0.1" value="${p?.descuento || 0}" /></div>
    </div>
    <div style="text-align:right"><button class="btn accent" id="p-guardar">Guardar</button></div>
  `);
  // Categorías del proveedor elegido (cada proveedor tiene las suyas)
  const selProv = document.getElementById("p-prov");
  const selCat = document.getElementById("p-cat");
  const cargarCategorias = async () => {
    const elegida = selCat.value || (p?.proveedor_id == selProv.value ? p?.categoria_id : "");
    if (!selProv.value) { selCat.innerHTML = `<option value="">Elegí el proveedor</option>`; selCat.disabled = true; return; }
    const cats = await apiGet(`/api/categorias?proveedor_id=${selProv.value}`);
    selCat.innerHTML = `<option value="">${cats.length ? "—" : "Sin categorías"}</option>` +
      cats.map((c) => `<option value="${c.id}" ${elegida == c.id ? "selected" : ""}>${esc(c.nombre)}</option>`).join("");
    selCat.disabled = !cats.length;
  };
  selProv.onchange = () => { selCat.value = ""; cargarCategorias(); };
  cargarCategorias();
  document.getElementById("p-guardar").onclick = async () => {
    const body = {
      nombre: val("p-nombre"), marca: val("p-marca") || null, codigo: val("p-codigo") || null,
      proveedor_id: val("p-prov") || null, categoria_id: val("p-cat") || null,
      precio: +val("p-precio") || 0, descuento: +val("p-desc") || 0,
    };
    if (!body.nombre) { toast("El nombre es obligatorio", true); return; }
    if (!body.proveedor_id) { toast("Elegí de qué proveedor es", true); return; }
    try {
      if (esEdit) await api("PUT", `/api/productos/${p.id}`, body);
      else await api("POST", "/api/productos", body);
      closeModal(); toast("Guardado"); navegar("productos");
    } catch (e) { toast(e.message, true); }
  };
}

// ============================================================
//  VISTA: PROVEEDORES
// ============================================================
// Formatos de lista (parsers) disponibles y el que le toca a cada proveedor
let cacheFormatos = [];
let cacheFormatoDe = {};
async function recargarFormatos() {
  [cacheFormatos, cacheFormatoDe] = await Promise.all([
    apiGet("/api/importacion/formatos"), apiGet("/api/importacion/formatos-de-proveedores"),
  ]);
}
const nombreFormato = (clave) => (cacheFormatos.find((f) => f.clave === clave) || {}).nombre || clave;
// "Bulones Sur · Excel (.xlsx) · hojas por rubro con «Precio de lista»"
const esperaHTML = (f) => `<strong>${esc(f.nombre)}</strong> · ${esc(f.espera || "")}`;

views.proveedores = async function () {
  const [provs] = await Promise.all([apiGet("/api/proveedores"), recargarFormatos()]);
  content.innerHTML = `
    <h2 class="view-title">🏭 Proveedores</h2>
    <div class="card"><div style="text-align:right"><button class="btn accent" id="btn-nuevo">+ Nuevo proveedor</button></div></div>
    <div class="card"><table>
      <thead><tr><th>Nombre</th><th>Contacto</th><th data-corto="Formato">Formato de lista</th><th></th></tr></thead>
      <tbody>${provs.length ? provs.map((p) => {
        const f = cacheFormatoDe[p.id];
        const formato = f ? esc(f.nombre) : `<span class="badge amber">sin formato</span>`;
        return `
        <tr><td>${esc(p.nombre)}</td><td>${esc(p.contacto || "")}</td><td>${formato}</td>
        <td class="right"><button class="btn sm ghost" data-edit="${p.id}">✎</button>
        <button class="btn sm red" data-del="${p.id}">🗑</button></td></tr>`;
      }).join("") : `<tr><td colspan="4" class="empty">Sin proveedores.</td></tr>`}</tbody>
    </table></div>
  `;
  document.getElementById("btn-nuevo").onclick = () => formProveedor();
  content.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => formProveedor(provs.find((x) => x.id == b.dataset.edit)));
  content.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
    if (!confirm("¿Eliminar proveedor? Se borrarán sus productos de lista.")) return;
    await api("DELETE", `/api/proveedores/${b.dataset.del}`); toast("Eliminado"); navegar("proveedores");
  });
};
function formProveedor(p = null) {
  openModal(p ? "Editar proveedor" : "Nuevo proveedor", `
    <div class="field"><label>Nombre *</label><input id="pr-nombre" value="${esc(p?.nombre || "")}" /></div>
    <div class="field"><label>Contacto</label><input id="pr-contacto" value="${esc(p?.contacto || "")}" /></div>
    <div class="field"><label>Formato de lista</label><select id="pr-formato">
      <option value="">— sin formato (no se le puede importar lista) —</option>
      ${cacheFormatos.map((f) => `<option value="${f.clave}" ${p?.formato_lista === f.clave ? "selected" : ""}>${esc(f.nombre)}</option>`).join("")}
    </select><div class="muted" id="pr-espera" style="font-size:.82rem; margin-top:4px"></div></div>
    <div style="text-align:right"><button class="btn accent" id="pr-guardar">Guardar</button></div>
  `);
  const selF = document.getElementById("pr-formato");
  const espera = () => {
    const f = cacheFormatos.find((x) => x.clave === selF.value);
    document.getElementById("pr-espera").innerHTML = f
      ? `Archivo que se espera: ${esc(f.espera)}. Si llega otro archivo, se rechaza.`
      : "Cada proveedor tiene un único formato de lista. Sin formato, no se le puede importar la lista.";
  };
  selF.onchange = espera;
  espera();
  document.getElementById("pr-guardar").onclick = async () => {
    const body = { nombre: val("pr-nombre"), contacto: val("pr-contacto"), formato_lista: val("pr-formato") || null };
    if (!body.nombre) { toast("Nombre obligatorio", true); return; }
    try {
      if (p) await api("PUT", `/api/proveedores/${p.id}`, body);
      else await api("POST", "/api/proveedores", body);
      closeModal(); toast("Guardado"); navegar("proveedores");
    } catch (e) { toast(e.message, true); }
  };
}

// ============================================================
//  VISTA: IMPORTAR LISTAS
// ============================================================
// Lee una respuesta NDJSON (una línea JSON por mensaje). Llama a onMsg con cada
// mensaje y devuelve el último que traiga "done". Corta con error si llega {"error"}.
async function leerNDJSON(url, formData, onMsg) {
  const res = await fetch(url, { method: "POST", body: formData });
  if (!res.ok || !res.body) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg || "No se pudo iniciar");
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "", final = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n")) >= 0) {
      const linea = buf.slice(0, idx).trim(); buf = buf.slice(idx + 1);
      if (!linea) continue;
      const msg = JSON.parse(linea);
      if (msg.error) throw new Error(msg.error);
      onMsg(msg);
      if (msg.done) final = msg;
    }
  }
  return final;
}

// Precio con la unidad a la que corresponde ("$ 4.153,62 / ciento")
const precioConUnidad = (precio, unidad) =>
  money(precio) + (unidad && unidad !== "unidad" ? ` <span class="muted">/ ${esc(unidad)}</span>` : "");

views.importar = async function () {
  await Promise.all([recargarCaches(), recargarFormatos()]);
  content.innerHTML = `
    <h2 class="view-title">📥 Importar lista de proveedor</h2>
    <div class="card">
      <p class="muted">Cada proveedor tiene <strong>un único formato de lista</strong> (se elige en su ficha) y solo se acepta
        ese archivo. Primero se <strong>previsualiza</strong>: ahí ves los productos y las filas dudosas para revisar. Si el
        proveedor ya tenía lista, al importar se guarda un <strong>informe con lo que cambió</strong> (y se puede deshacer).</p>
      <div class="inline">
        <div><label>Proveedor *</label><select id="imp-prov"><option value="">— Elegí —</option>
          ${cacheProveedores.map((p) => `<option value="${p.id}">${esc(p.nombre)}${cacheFormatoDe[p.id] ? "" : " (sin formato)"}</option>`).join("")}</select></div>
        <div><label>Archivo</label><input id="imp-file" type="file" accept=".xlsx,.xls,.pdf" /></div>
        <div style="flex:0 0 auto"><label>&nbsp;</label><button class="btn" id="imp-prev">Previsualizar</button></div>
      </div>
      <div id="imp-espera" class="imp-espera hidden"></div>
      <div id="imp-prev-progreso" class="hidden" style="margin-top:14px">
        <div class="progress"><div class="progress-bar" id="imp-prev-bar"></div></div>
        <div class="muted" id="imp-prev-txt" style="margin-top:6px"></div>
      </div>
    </div>
    <div class="card" id="imp-prev-card" hidden>
      <h3 style="margin-bottom:6px">Vista previa</h3>
      <div class="muted" id="imp-resumen" style="margin-bottom:12px"></div>
      <div class="tabs" id="imp-tabs">
        <button class="tab active" data-tab="validas">Para importar <span class="muted" id="imp-n-validas"></span></button>
        <button class="tab" data-tab="dudosas">Para revisar <span class="muted" id="imp-n-dudosas"></span></button>
      </div>
      <div class="table-scroll" style="max-height:380px; overflow-y:auto; margin-top:10px"><table class="tabla-densa">
        <thead id="imp-thead"></thead><tbody id="imp-body"></tbody></table></div>
      <div class="muted" id="imp-nota" style="margin-top:8px"></div>
      <div id="imp-coinc-alerta" class="imp-coinc-alerta hidden"></div>
      <label id="imp-incluir-caja" style="display:flex; gap:8px; align-items:center; color:var(--text); margin-top:12px">
        <input type="checkbox" id="imp-incluir" style="width:auto" />
        <span>Importar también las filas para revisar <span class="muted">(las que tienen nombre; quedan con el precio que traen, aunque sea $0)</span></span>
      </label>
      <div id="imp-progreso" class="hidden" style="margin-top:16px">
        <div class="progress"><div class="progress-bar" id="imp-bar"></div></div>
        <div class="muted" id="imp-progreso-txt" style="margin-top:6px"></div>
      </div>
      <div id="imp-informe" class="hidden" style="margin-top:16px"></div>
      <div style="text-align:right; margin-top:14px"><button class="btn accent" id="imp-confirmar">Importar ✓</button></div>
    </div>
  `;
  const fileInput = document.getElementById("imp-file");
  const selProv = document.getElementById("imp-prov");
  const tarjeta = document.getElementById("imp-prev-card");
  const btnPrev = document.getElementById("imp-prev");
  let previa = null;
  let pestana = "validas";
  const ACEPTA = { pdf: ".pdf", xlsx: ".xlsx,.xlsm", xls: ".xls" };

  // Qué archivo se espera para el proveedor elegido (o que primero hay que elegir su formato)
  const pintarEspera = () => {
    const caja = document.getElementById("imp-espera");
    const prov = cacheProveedores.find((p) => p.id == selProv.value);
    const f = prov ? cacheFormatoDe[prov.id] : null;
    caja.classList.toggle("hidden", !prov);
    caja.classList.toggle("sin-formato", !!prov && !f);
    btnPrev.disabled = !!prov && !f;
    fileInput.accept = f ? ACEPTA[f.tipo] : ".xlsx,.xls,.pdf";
    if (!prov) return;
    caja.innerHTML = f
      ? `<span class="imp-espera-icono">${f.tipo === "pdf" ? "📄" : "📊"}</span><div><div class="imp-espera-titulo">Archivo que se espera</div>
           <div>${esc(prov.nombre)} · ${esc(f.espera)}</div>
           <div class="muted" style="font-size:.82rem">Si el archivo no es esta lista, se rechaza sin guardar nada.</div></div>`
      : `<span class="imp-espera-icono">⚠️</span><div><div class="imp-espera-titulo">Primero elegí el formato de lista de ${esc(prov.nombre)} en su ficha</div>
           <button class="btn sm" id="imp-ir-ficha" style="margin-top:6px">Abrir la ficha de ${esc(prov.nombre)}</button></div>`;
    const ir = document.getElementById("imp-ir-ficha");
    if (ir) ir.onclick = async () => {
      formProveedor(await apiGet(`/api/proveedores/${prov.id}`).catch(() => prov));
      // al guardar la ficha se va a Proveedores; desde ahí se vuelve a Importar
    };
  };
  pintarEspera();
  // Si cambia algo, la vista previa deja de valer
  const invalidar = () => { previa = null; tarjeta.hidden = true; };
  selProv.onchange = () => { pintarEspera(); invalidar(); };
  fileInput.onchange = invalidar;

  const datosFormulario = () => {
    const fd = new FormData();
    fd.append("archivo", fileInput.files[0]);
    if (selProv.value) fd.append("proveedor_id", selProv.value);
    return fd;
  };

  const pintarTabla = () => {
    document.querySelectorAll("#imp-tabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === pestana));
    const thead = document.getElementById("imp-thead");
    const body = document.getElementById("imp-body");
    const nota = document.getElementById("imp-nota");
    if (pestana === "validas") {
      thead.innerHTML = `<tr><th data-corto="Cód.">Código</th><th>Nombre</th><th>Marca</th><th data-corto="Cat.">Categoría</th><th class="right">Precio</th><th>Origen</th></tr>`;
      body.innerHTML = previa.productos.length ? previa.productos.map((p) => `
        <tr><td class="muted codigo">${esc(p.codigo || "")}</td><td>${esc(p.nombre)}</td><td>${esc(p.marca || "")}</td>
        <td>${esc(p.categoria || "")}${p.subcategoria ? ` <span class="muted">› ${esc(p.subcategoria)}</span>` : ""}</td>
        <td class="right">${precioConUnidad(p.precio, p.unidad)}</td><td class="muted">${esc(p.origen || "")}</td></tr>`).join("")
        : `<tr><td colspan="6" class="empty">No se detectó ningún producto.</td></tr>`;
      nota.textContent = previa.cantidad > previa.productos.length
        ? `Mostrando los primeros ${previa.productos.length} de ${previa.cantidad}.` : "";
    } else {
      thead.innerHTML = `<tr><th>Origen</th><th data-corto="Cód.">Código</th><th>Nombre</th><th class="right">Precio</th><th>Motivo</th></tr>`;
      body.innerHTML = previa.dudosas.length ? previa.dudosas.map((p) => `
        <tr><td class="muted">${esc(p.origen || "")}</td><td class="codigo">${esc(p.codigo || "")}</td><td>${esc(p.nombre || "—")}</td>
        <td class="right">${precioConUnidad(p.precio, p.unidad)}</td><td><span class="badge amber">${esc(p.motivo)}</span></td></tr>`).join("")
        : `<tr><td colspan="5" class="empty">No hay filas para revisar 👍</td></tr>`;
      nota.textContent = previa.dudosas_cantidad > previa.dudosas.length
        ? `Mostrando ${previa.dudosas.length} de ${previa.dudosas_cantidad}.` : "";
    }
  };
  document.querySelectorAll("#imp-tabs .tab").forEach((b) => b.onclick = () => { pestana = b.dataset.tab; pintarTabla(); });

  // --- Previsualizar (con progreso de lectura) ---
  btnPrev.onclick = async () => {
    if (!selProv.value) { toast("Elegí el proveedor", true); return; }
    if (!cacheFormatoDe[selProv.value]) { toast("Primero elegí el formato de lista del proveedor en su ficha", true); return; }
    if (!fileInput.files.length) { toast("Elegí un archivo", true); return; }
    const textoOriginal = btnPrev.innerHTML;
    btnPrev.disabled = true;
    btnPrev.innerHTML = `<span class="spin"></span> Leyendo...`;
    const caja = document.getElementById("imp-prev-progreso");
    const bar = document.getElementById("imp-prev-bar");
    const txt = document.getElementById("imp-prev-txt");
    caja.classList.remove("hidden"); bar.parentElement.classList.remove("hidden");
    bar.classList.remove("done"); bar.style.width = "3%"; txt.textContent = "Leyendo el archivo...";
    invalidar();
    try {
      const final = await leerNDJSON("/api/importacion/previsualizar-stream", datosFormulario(), (msg) => {
        if (msg.fase === "leyendo") {
          if (msg.total) bar.style.width = Math.max(3, msg.progreso) + "%";
          txt.textContent = msg.mensaje || "Leyendo...";
        }
      });
      previa = final.resultado;
      caja.classList.add("hidden");
      const r = previa;
      document.getElementById("imp-resumen").innerHTML =
        `Formato: <strong>${esc(r.formato.nombre)}</strong> · ${r.leidas} filas leídas · ` +
        `<strong>${r.cantidad}</strong> para importar · <strong>${r.dudosas_cantidad}</strong> para revisar` +
        (r.duplicados ? ` · ${r.duplicados} repetidas exactas (se usa una sola)` : "");
      document.getElementById("imp-n-validas").textContent = r.cantidad;
      document.getElementById("imp-n-dudosas").textContent = r.dudosas_cantidad;
      document.getElementById("imp-incluir").checked = false;
      document.getElementById("imp-incluir-caja").hidden = !r.dudosas_cantidad;
      // Coincidencia con la lista actual: si es muy baja, aviso grande y confirmación explícita
      const co = r.coincidencia;
      const alerta = document.getElementById("imp-coinc-alerta");
      const nombreProv = esc(cacheProveedores.find((p) => p.id == selProv.value)?.nombre || "");
      if (co && co.hay_lista) {
        document.getElementById("imp-resumen").innerHTML += ` · coincide con la lista actual: <strong>${co.porcentaje.toLocaleString("es-AR")}%</strong>`;
      }
      alerta.classList.toggle("hidden", !(co && co.baja));
      alerta.innerHTML = co && co.baja ? `
        <div class="imp-coinc-titulo">⚠️ Este archivo coincide muy poco con la lista actual de ${nombreProv}</div>
        <div>Solo <strong>${co.porcentaje.toLocaleString("es-AR")}%</strong> de los productos del archivo (${co.coinciden} de ${co.total})
          ya estaban en su lista de ${co.existentes}. Lo normal al actualizar es que coincida casi todo.
          ¿No será la lista de otro proveedor?</div>
        <label class="imp-coinc-check"><input type="checkbox" id="imp-coinc-ok" />
          <span>Revisé el archivo y confirmo que <strong>es la lista de ${nombreProv}</strong></span></label>` : "";
      document.getElementById("imp-progreso").classList.add("hidden");
      document.getElementById("imp-informe").classList.add("hidden");
      pestana = "validas";
      pintarTabla();
      tarjeta.hidden = false;
    } catch (e) {
      toast(e.message, true);
      bar.parentElement.classList.add("hidden");   // la barra no queda a medias: solo el mensaje
      txt.textContent = "Error: " + e.message;
    } finally { btnPrev.disabled = false; btnPrev.innerHTML = textoOriginal; }
  };

  // --- Importar (con barra de progreso vía streaming) ---
  const btnConf = document.getElementById("imp-confirmar");
  btnConf.onclick = async () => {
    if (!selProv.value) { toast("Elegí un proveedor", true); return; }
    if (!fileInput.files.length || !previa) { toast("Primero previsualizá la lista", true); return; }
    const okCoinc = document.getElementById("imp-coinc-ok");
    if (previa.coincidencia?.baja && !okCoinc?.checked) {
      toast("El archivo coincide muy poco con la lista actual: confirmá que es la lista de este proveedor", true);
      okCoinc?.focus(); return;
    }
    if (btnConf.dataset.guardando) return;

    const prog = document.getElementById("imp-progreso");
    const bar = document.getElementById("imp-bar");
    const txt = document.getElementById("imp-progreso-txt");
    const cajaInforme = document.getElementById("imp-informe");
    cajaInforme.classList.add("hidden");
    prog.classList.remove("hidden");
    bar.style.width = "3%"; bar.classList.remove("done");
    txt.textContent = "Leyendo el archivo...";
    const textoBtn = btnConf.innerHTML;
    btnConf.dataset.guardando = "1"; btnConf.disabled = true;
    btnConf.innerHTML = `<span class="spin"></span> Guardando...`;

    const fd = datosFormulario();
    fd.append("incluir_dudosas", document.getElementById("imp-incluir").checked ? "true" : "false");
    fd.append("confirmar_coincidencia", okCoinc?.checked ? "true" : "false");
    let importado = false;
    try {
      const final = await leerNDJSON("/api/importacion/importar-stream", fd, (msg) => {
        if (msg.fase === "leyendo") {
          txt.textContent = msg.mensaje || "Leyendo...";
        } else if (msg.fase === "importando") {
          bar.style.width = Math.max(3, msg.progreso) + "%";
          txt.textContent = `Importando ${msg.procesados}/${msg.total} (${msg.progreso}%) · ${msg.creados} nuevos, ${msg.actualizados} actualizados`;
        }
      });
      if (final) {
        bar.style.width = "100%"; bar.classList.add("done");
        const inf = final.informe;
        const afuera = final.omitidas ? ` · ${final.omitidas} filas para revisar quedaron afuera` : "";
        if (!inf) {
          txt.textContent = "No se detectó ningún producto en el archivo: no se modificó nada." + afuera;
          toast("El archivo no tiene productos para importar", true);
        } else {
          txt.textContent = `Listo ✓ ${final.total} productos procesados${afuera}`;
          toast("Importación completa ✓");
          importado = true;
          cajaInforme.innerHTML = inf.primera_carga
            ? `<div class="stat" style="border-left-color:var(--accent-2)">
                 <div class="label">Primera carga de este proveedor</div>
                 <div class="value">${inf.nuevos} productos</div>
                 <div class="muted" style="margin-top:6px">La próxima vez que cargues su lista vas a ver acá qué cambió.</div>
               </div>`
            : `<h3 style="margin-bottom:10px">Qué cambió respecto de la lista anterior</h3>
               <div class="stat-grid">
                 <div class="stat" style="border-left-color:var(--red)"><div class="label">Aumentos · prom. ${fmtVariacion(inf.aumento_promedio)}</div><div class="value">${inf.aumentos}</div></div>
                 <div class="stat" style="border-left-color:var(--green)"><div class="label">Bajas · prom. ${fmtVariacion(inf.baja_promedio)}</div><div class="value">${inf.bajas}</div></div>
                 <div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Productos nuevos</div><div class="value">${inf.nuevos}</div></div>
                 <div class="stat"><div class="label">Ya no figuran</div><div class="value">${inf.no_figuran}</div></div>
                 <div class="stat" style="border-left-color:var(--border)"><div class="label">Sin cambios</div><div class="value">${inf.sin_cambios}</div></div>
               </div>
               <div style="margin-top:12px"><button class="btn" id="imp-ver-informe">Ver informe completo →</button>
                 <span class="muted" style="margin-left:8px">Queda guardado en "Informes de listas".</span></div>`;
          cajaInforme.insertAdjacentHTML("beforeend", `<div class="deshacer-imp">
              <button class="btn red sm" id="imp-deshacer">↩ Deshacer esta importación</button>
              <span class="muted">Borra los productos nuevos y vuelve los precios a como estaban.</span></div>`);
          cajaInforme.classList.remove("hidden");
          const btnVer = document.getElementById("imp-ver-informe");
          if (btnVer) btnVer.onclick = () => verInforme(inf.id);
          document.getElementById("imp-deshacer").onclick = (e) => deshacerImportacion(inf.id, e.currentTarget, () => {
            cajaInforme.innerHTML = `<div class="stat" style="border-left-color:var(--border)"><div class="label">Importación deshecha</div>
              <div class="muted" style="margin-top:4px">La lista de este proveedor quedó como estaba antes.</div></div>`;
          });
        }
      }
    } catch (e) {
      toast(e.message, true);
      txt.textContent = "Error: " + e.message;
    } finally {
      delete btnConf.dataset.guardando;
      btnConf.innerHTML = textoBtn;
      // ya importada: el mismo archivo no se vuelve a importar sin previsualizar de nuevo
      btnConf.disabled = importado;
    }
  };
};

// "Deshacer esta importación" (con confirmación). Solo la última de cada proveedor.
async function deshacerImportacion(id, boton, alTerminar) {
  if (!confirm("¿Deshacer esta importación?\n\nSe borran los productos que agregó y los que modificó vuelven a sus precios y datos anteriores. " +
    "Los productos nuevos que ya se usaron en un pedido, factura o deuda no se borran.")) return;
  await guardando(boton, async () => {
    try {
      const r = await api("POST", `/api/informes/${id}/deshacer`);
      const partes = [`${r.borrados} producto(s) borrado(s)`, `${r.restaurados} restaurado(s)`];
      if (r.conservados) {
        alert(`Importación deshecha: ${partes.join(", ")}.\n\n${r.conservados} producto(s) nuevo(s) se conservaron porque ya se usaron ` +
          `en un pedido, factura o deuda:\n• ${r.conservados_nombres.join("\n• ")}${r.conservados > r.conservados_nombres.length ? "\n…" : ""}`);
      }
      toast(`Importación deshecha ✓ (${partes.join(", ")})`);
      if (alTerminar) alTerminar(r);
    } catch (e) { toast(e.message, true); }
  });
}

// ============================================================
//  VISTA: CLIENTES
// ============================================================
let clientesOrden = { campo: "nombre", desc: false };
views.clientes = async function () {
  const { umbral_dias: umbral, clientes } = await apiGet("/api/clientes/resumen");
  content.innerHTML = `
    <h2 class="view-title">👥 Clientes</h2>
    <div class="card"><div class="inline" style="align-items:center">
      <div class="muted" style="font-size:.85rem">Tocá un cliente para ver cuánto debe y cuánto tarda en pagar.
        <span class="badge amber">tarda</span> = tarda más de ${umbral} días en promedio o tiene una deuda abierta de más de ${umbral} días.</div>
      <div style="text-align:right; flex:0 0 auto"><button class="btn accent" id="btn-nuevo">+ Nuevo cliente</button></div></div></div>
    <div class="card"><table class="tabla-clientes">
      <thead><tr>
        <th class="ordenable" data-orden="nombre">Nombre</th><th class="solo-pc">Contacto</th>
        <th class="right ordenable" data-orden="debe">Debe</th>
        <th class="right ordenable" data-orden="tarda_promedio" data-corto="Tarda (prom.)">Tarda en pagar (promedio)</th><th></th></tr></thead>
      <tbody id="cli-body"></tbody>
    </table></div>
  `;
  const pintar = () => {
    const { campo, desc } = clientesOrden;
    const valor = (c) => (campo === "nombre" ? normTexto(c.nombre) : c[campo]);
    const orden = [...clientes].sort((a, b) => {
      const va = valor(a), vb = valor(b);
      if (va == null && vb == null) return normTexto(a.nombre) < normTexto(b.nombre) ? -1 : 1;
      if (va == null) return 1;      // sin dato: siempre al final
      if (vb == null) return -1;
      return (va < vb ? -1 : va > vb ? 1 : 0) * (desc ? -1 : 1);
    });
    content.querySelectorAll("th[data-orden]").forEach((th) => {
      th.classList.toggle("activo", th.dataset.orden === campo);
      th.dataset.flecha = th.dataset.orden === campo ? (desc ? "▼" : "▲") : "";
    });
    document.getElementById("cli-body").innerHTML = orden.length ? orden.map((c) => `
      <tr class="clicable" data-ver="${c.id}" title="Ver el detalle">
        <td>${esc(c.nombre)}${c.alerta ? ` <span class="badge amber" title="Tarda más de ${umbral} días en pagar o tiene una deuda abierta de más de ${umbral} días">tarda</span>` : ""}
          ${c.contacto ? `<div class="muted solo-celu" style="font-size:.8rem">${esc(c.contacto)}</div>` : ""}</td>
        <td class="solo-pc">${esc(c.contacto || "")}</td>
        <td class="right">${c.debe ? `<strong>${pesos(c.debe)}</strong>` : `<span class="muted">—</span>`}</td>
        <td class="right">${c.tarda_promedio != null ? diasPromedio(c.tarda_promedio) : `<span class="muted">sin datos</span>`}</td>
        <td class="right acciones-tabla"><button class="btn sm ghost" data-edit="${c.id}">✎</button>
          <button class="btn sm red" data-del="${c.id}">🗑</button></td></tr>`).join("")
      : `<tr><td colspan="5" class="empty">Sin clientes.</td></tr>`;
    content.querySelectorAll("[data-ver]").forEach((tr) => tr.onclick = (e) => { if (!e.target.closest("button")) verCliente(+tr.dataset.ver); });
    content.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => formCliente(clientes.find((x) => x.id == b.dataset.edit)));
    content.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      if (!confirm("¿Eliminar cliente?")) return;
      await api("DELETE", `/api/clientes/${b.dataset.del}`); toast("Eliminado"); navegar("clientes");
    });
  };
  content.querySelectorAll("th[data-orden]").forEach((th) => th.onclick = () => {
    const campo = th.dataset.orden;
    // la primera vez: nombre A-Z; debe y tarda, de mayor a menor (lo que más interesa)
    clientesOrden = clientesOrden.campo === campo ? { campo, desc: !clientesOrden.desc } : { campo, desc: campo !== "nombre" };
    pintar();
  });
  document.getElementById("btn-nuevo").onclick = () => formCliente();
  pintar();
};
// "12 días" / "4,5 días" / "el mismo día"
const diasPromedio = (n) => (n === 0 ? "el mismo día" : `${Number(n).toLocaleString("es-AR", { maximumFractionDigits: 1 })} ${n === 1 ? "día" : "días"}`);

// Detalle de un cliente: lo que debe hoy, cuánto tarda en pagar, totales e historial
async function verCliente(id) {
  let c;
  try { c = await apiGet(`/api/clientes/${id}/detalle`); } catch (e) { toast(e.message, true); return; }
  const t = c.tarda, tot = c.totales;
  content.innerHTML = `
    <h2 class="view-title"><button class="btn ghost sm" id="cli-volver">← Clientes</button>
      ${esc(c.nombre)}${c.alerta ? ` <span class="badge amber" style="vertical-align:middle">tarda en pagar</span>` : ""}</h2>
    ${c.contacto ? `<p class="muted" style="margin-top:-6px">${esc(c.contacto)}</p>` : ""}
    <div class="card">
      <h3>Lo que debe hoy</h3>
      <div class="stat-grid">
        <div class="stat" style="border-left-color:${c.debe ? "var(--red)" : "var(--green)"}"><div class="label">Saldo pendiente</div>
          <div class="value">${pesos(c.debe)}</div><div class="sub">${c.abiertas ? `${c.abiertas} deuda(s) abierta(s)` : "no debe nada"}</div></div>
        <div class="stat" style="border-left-color:${c.deuda_mas_vieja_dias > c.umbral_dias ? "var(--red)" : "var(--border)"}"><div class="label">La más vieja</div>
          <div class="value">${c.deuda_mas_vieja_dias == null ? "—" : c.deuda_mas_vieja_dias === 0 ? "de hoy" : diasTexto(c.deuda_mas_vieja_dias)}</div>
          <div class="sub">${c.deuda_mas_vieja_dias == null ? "sin deudas abiertas" : "desde que la anotaste"}</div></div>
      </div>
    </div>
    ${c.por_trabajo.some((g) => g.trabajo) ? `<div class="card">
      <h3>Por trabajo <span class="muted" style="font-weight:normal; font-size:.85rem">(a nombre de)</span></h3>
      <table class="tabla-trabajos">
        <thead><tr><th>Trabajo</th><th class="right">Debe</th><th class="center" data-corto="Abiertas">Deudas abiertas</th><th></th></tr></thead>
        <tbody>${c.por_trabajo.map((g, i) => `<tr>
          <td>${g.trabajo ? esc(g.trabajo) : `<span class="muted">Sin trabajo</span>`}</td>
          <td class="right">${g.debe ? `<strong>${pesos(g.debe)}</strong>` : `<span class="muted">—</span>`}</td>
          <td class="center">${g.abiertas || "—"}</td>
          <td class="right acciones-tabla">${g.debe > 0 ? `<button class="btn sm green" data-cobrar-trabajo="${i}">Cobrar todo</button>` : ""}</td></tr>`).join("")}</tbody>
      </table>
      <p class="aclaracion">«Cobrar todo» registra una sola venta y la reparte entre las deudas de ese trabajo, de la más vieja a la más nueva.</p>
    </div>` : ""}
    <div class="card">
      <h3>Cuánto tarda en pagar</h3>
      ${t.saldadas ? `<div class="stat-grid">
        <div class="stat"><div class="label">Promedio</div><div class="value">${diasPromedio(t.promedio)}</div>
          <div class="sub">${t.saldadas} deuda(s) saldada(s)</div></div>
        <div class="stat"><div class="label">Lo que más tardó</div><div class="value">${diasTexto(t.maximo)}</div></div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">En una semana</div><div class="value">${t.en_semana}</div></div>
        <div class="stat" style="border-left-color:var(--accent)"><div class="label">En un mes</div><div class="value">${t.en_mes}</div>
          <div class="sub">de 8 a 30 días</div></div>
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Más de un mes</div><div class="value">${t.mas_de_mes}</div></div>
      </div>
      ${t.pocos_datos ? `<p class="aclaracion">⚠ Hay pocos datos (una sola deuda saldada): tomalo con pinzas.</p>` : ""}`
      : `<p class="muted">Todavía no tiene deudas saldadas con fecha: no hay datos para saber cuánto tarda.</p>`}
      ${t.sin_dato ? `<p class="aclaracion">${t.sin_dato} deuda(s) pagada(s) sin fecha de pago (de antes de que se guardara): no cuentan.</p>` : ""}
    </div>
    <div class="card">
      <h3>Totales</h3>
      <div class="stat-grid">
        <div class="stat"><div class="label">Se le fió en total</div><div class="value">${pesos(tot.fiado)}</div><div class="sub">${tot.deudas} deuda(s)</div></div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">Pagó</div><div class="value">${pesos(tot.pagado)}</div>
          <div class="sub">${tot.cobros} cobro(s)</div></div>
        <div class="stat"><div class="label">Pagó en partes</div><div class="value">${tot.pagos_en_partes}</div><div class="sub">deuda(s) con 2 cobros o más</div></div>
        ${c.compras.cantidad ? `<div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Compras a su nombre</div>
          <div class="value">${pesos(c.compras.total)}</div><div class="sub">${c.compras.cantidad} venta(s) · última ${fechaDia(c.compras.ultima)}</div></div>` : ""}
      </div>
    </div>
    <div class="card">
      <h3>Historial de deudas</h3>
      <table class="tabla-historial tabla-densa">
        <thead><tr><th>Fecha</th><th class="right">Total</th><th class="center">Estado</th><th>Tardó</th></tr></thead>
        <tbody>${c.historial.length ? c.historial.map((d) => `
          <tr class="clicable" data-deuda="${d.id}" title="Ver la deuda">
            <td class="nw">${fechaDia(d.fecha)}${d.trabajo ? `<div class="historial-trabajo">${esc(d.trabajo)}</div>` : ""}${d.anterior_al_sistema ? ` <span class="badge" title="Anterior al sistema (del cuaderno)">cuaderno</span>` : ""}${d.nota ? `<div class="muted nota-corta">${esc(d.nota)}</div>` : ""}</td>
            <td class="right">${pesos(d.total)}${d.estado === "pendiente" && d.saldo ? `<div class="muted">debe ${pesos(d.saldo)}</div>` : ""}</td>
            <td class="center"><span class="badge ${d.estado === "pagada" ? "green" : "red"}">${d.estado}</span></td>
            <td>${d.estado === "pagada"
              ? (d.dias_para_saldar == null ? `<span class="muted">sin dato</span>` : `<span title="Saldada el ${fechaDia(d.fecha_saldada)}">${diasTexto(d.dias_para_saldar)}</span>`)
              : `<span class="${d.dias_abierta > c.umbral_dias ? "badge red" : "muted"}">${d.dias_abierta === 0 ? "de hoy" : `hace ${diasTexto(d.dias_abierta)}`}</span>`}
              ${d.cobros > 1 ? ` <span class="muted">· ${d.cobros} cobros</span>` : ""}</td></tr>`).join("")
          : `<tr><td colspan="4" class="empty">No tiene deudas.</td></tr>`}</tbody>
      </table>
    </div>`;
  document.getElementById("cli-volver").onclick = () => navegar("clientes");
  content.querySelectorAll("[data-deuda]").forEach((tr) => tr.onclick = () => abrirDeuda(+tr.dataset.deuda));
  content.querySelectorAll("[data-cobrar-trabajo]").forEach((b) => b.onclick = () => {
    const g = c.por_trabajo[+b.dataset.cobrarTrabajo];
    formCobrarDeuda({ monto: g.debe, cliente: { nombre: c.nombre } }, () => verCliente(id), null,
      { cliente_id: id, nombre: g.trabajo, abiertas: g.abiertas });
  });
}
function formCliente(c = null) {
  openModal(c ? "Editar cliente" : "Nuevo cliente", `
    <div class="field"><label>Nombre *</label><input id="c-nombre" value="${esc(c?.nombre || "")}" /></div>
    <div class="field"><label>Contacto</label><input id="c-contacto" value="${esc(c?.contacto || "")}" /></div>
    <div style="text-align:right"><button class="btn accent" id="c-guardar">Guardar</button></div>
  `);
  document.getElementById("c-guardar").onclick = async () => {
    const body = { nombre: val("c-nombre"), contacto: val("c-contacto") };
    if (!body.nombre) { toast("Nombre obligatorio", true); return; }
    if (c) await api("PUT", `/api/clientes/${c.id}`, body);
    else await api("POST", "/api/clientes", body);
    closeModal(); toast("Guardado"); navegar("clientes");
  };
}

// ============================================================
//  VISTA: DEUDAS
//  Saldo = total - cobrado. Agregar o quitar productos mueve el total;
//  lo ya cobrado no se toca.
// ============================================================
// "el mismo día" / "1 día" / "12 días"
const diasTexto = (n) => (n === 0 ? "el mismo día" : n === 1 ? "1 día" : `${n} días`);
const fechaDia = (s) => { const d = new Date(s); return `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()}`; };
// Cuánto tardó en pagarse (pagada) o hace cuánto que se debe (pendiente)
function tiempoDeudaHTML(d, umbral) {
  if (d.estado) {
    if (d.dias_para_saldar == null) return `<span class="muted">sin dato</span>`;
    const txt = d.dias_para_saldar === 0 ? "Saldada el mismo día" : `Saldada en ${diasTexto(d.dias_para_saldar)}`;
    return `<span class="muted" title="Saldada el ${fechaDia(d.fecha_saldada)}">${txt}</span>`;
  }
  if (d.dias_abierta == null) return "";
  const vieja = d.dias_abierta > umbral;
  return `<span class="${vieja ? "badge red" : "muted"}" title="${vieja ? `Más de ${umbral} días` : ""}">${d.dias_abierta === 0 ? "Hoy" : `Hace ${diasTexto(d.dias_abierta)}`}</span>`;
}

const deudasFiltro = { q: "", cliente: "", trabajo: "" };   // trabajo: "" = todos, "__sin" = sin trabajo
views.deudas = async function () {
  await recargarCaches();
  const resumenCli = await apiGet("/api/clientes/resumen");
  const umbral = resumenCli.umbral_dias;
  if (deudasFiltro.cliente && !cacheClientes.some((x) => x.id == deudasFiltro.cliente)) deudasFiltro.cliente = "";
  content.innerHTML = `
    <h2 class="view-title">💳 Deudas de clientes</h2>
    <div class="card"><div class="inline" style="align-items:flex-end">
      <div class="field" style="flex:2.5"><label for="df-q">Buscar</label>
        <input type="search" id="df-q" placeholder="Buscar cliente..." value="${esc(deudasFiltro.q)}" autocomplete="off" spellcheck="false"
          title="Por nombre del cliente o trabajo / a nombre de (sin importar mayúsculas ni acentos)" /></div>
      <div class="field" style="flex:2"><label>Cliente</label><select id="df-cli"><option value="">Todos</option>
        ${cacheClientes.map((x) => `<option value="${x.id}" ${deudasFiltro.cliente == x.id ? "selected" : ""}>${esc(x.nombre)}</option>`).join("")}</select></div>
      <div class="field" style="flex:2"><label>Trabajo / a nombre de</label><select id="df-trab"></select></div>
      <div class="field" style="flex:0 0 auto; text-align:right"><button class="btn accent" id="btn-nueva">+ Nueva deuda</button></div>
    </div>
    <div class="muted" id="df-total"></div></div>
    <div class="card"><table class="tabla-tarjetas">
      <thead><tr><th>Cliente</th><th>Nota</th><th>Fecha</th><th class="center">Productos</th><th class="right">Total</th>
        <th class="right">Cobrado</th><th class="right">Saldo</th><th class="center">Estado</th><th></th></tr></thead>
      <tbody id="df-body"></tbody>
    </table></div>
  `;
  const selCli = document.getElementById("df-cli");
  const selTrab = document.getElementById("df-trab");
  const inpQ = document.getElementById("df-q");
  let pedido = 0;   // si se escribe rápido, solo vale la respuesta de lo último escrito
  const cargarTrabajos = async () => {
    const ts = await apiGet("/api/deudas/trabajos" + (selCli.value ? `?cliente_id=${selCli.value}` : ""));
    // sin cliente: cada nombre una vez (el mismo trabajo puede ser de varios clientes)
    const vistos = new Set();
    const lista = ts.filter((t) => { const k = normTexto(t.trabajo); if (vistos.has(k)) return false; vistos.add(k); return true; });
    selTrab.innerHTML = `<option value="">Todos los trabajos</option>` +
      lista.map((t) => `<option value="${esc(t.trabajo)}">${esc(t.trabajo)}${selCli.value && t.debe ? ` · debe ${pesos(t.debe)}` : ""}</option>`).join("") +
      `<option value="__sin">Sin trabajo</option>`;
    selTrab.value = [...selTrab.options].some((o) => o.value === deudasFiltro.trabajo) ? deudasFiltro.trabajo : "";
  };
  const cargar = async () => {
    const q = new URLSearchParams();
    if (selCli.value) q.set("cliente_id", selCli.value);
    if (selTrab.value === "__sin") q.set("sin_trabajo", "true");
    else if (selTrab.value) q.set("trabajo", selTrab.value);
    const busca = inpQ.value.trim();
    if (busca) q.set("q", busca);
    const este = ++pedido;
    const deudas = await apiGet("/api/deudas?" + q);
    const body = document.getElementById("df-body");
    if (!body || este !== pedido) return;
    const filtrado = selCli.value || selTrab.value || busca;
    const pendiente = deudas.filter((d) => !d.estado).reduce((s, d) => s + d.monto, 0);
    document.getElementById("df-total").innerHTML = (filtrado ? "Saldo pendiente de lo filtrado" : "Saldo pendiente de todos los clientes") +
      `: <strong>${money(pendiente)}</strong>` + (busca ? ` <span class="muted">· ${plural(deudas.length, "deuda", "deudas")}</span>` : "");
    body.innerHTML = deudas.length ? deudas.map((d) => `
        <tr class="clicable" data-ver="${d.id}" title="Ver el detalle">
        <td>${esc(d.cliente?.nombre || "?")}${d.trabajo ? ` <span class="muted">· ${esc(d.trabajo)}</span>` : ""}</td>
        <td class="nota-corta" title="${esc(d.nota || "")}">${d.nota ? esc(d.nota) : `<span class="muted">—</span>`}</td>
        <td><span class="nw">${fechaDia(d.fecha)}</span><div class="deuda-tiempo">${tiempoDeudaHTML(d, umbral)}</div></td>
        <td class="center">${d.productos.filter((x) => !esLineaSuelta(x)).length || "—"}</td>
        <td class="right">${money(d.total)}</td><td class="right">${money(d.cobrado)}</td>
        <td class="right"><strong>${money(d.monto)}</strong></td>
        <td class="center"><span class="badge ${d.estado ? "green" : "red"}">${d.estado ? "pagada" : "pendiente"}</span></td>
        <td class="right acciones-tabla">${d.estado || d.monto <= 0 ? "" : `<button class="btn sm green" data-pagar="${d.id}">Cobrar</button>`}
        <button class="btn sm red" data-del="${d.id}">🗑</button></td></tr>`).join("")
      : `<tr><td colspan="9" class="empty">${busca ? `Ninguna deuda de «${esc(busca)}»${selCli.value || selTrab.value ? " con ese filtro" : ""}.`
        : selCli.value || selTrab.value ? "No hay deudas con ese filtro." : "Sin deudas."}</td></tr>`;
    body.querySelectorAll("[data-ver]").forEach((tr) => tr.onclick = (e) => {
      if (e.target.closest("button")) return;
      abrirDeuda(+tr.dataset.ver);
    });
    body.querySelectorAll("[data-pagar]").forEach((b) => b.onclick = () =>
      formCobrarDeuda(deudas.find((d) => d.id == b.dataset.pagar), () => navegar("deudas")));
    body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      if (!confirm("¿Eliminar deuda?")) return;
      await api("DELETE", `/api/deudas/${b.dataset.del}`); toast("Eliminada"); cargar();
    });
  };
  selCli.onchange = async () => { deudasFiltro.cliente = selCli.value; deudasFiltro.trabajo = ""; await cargarTrabajos(); cargar(); };
  selTrab.onchange = () => { deudasFiltro.trabajo = selTrab.value; cargar(); };
  let espera;
  inpQ.oninput = () => { deudasFiltro.q = inpQ.value; clearTimeout(espera); espera = setTimeout(cargar, 180); };
  inpQ.onkeydown = (e) => { if (e.key === "Escape" && inpQ.value) { e.preventDefault(); inpQ.value = ""; inpQ.oninput(); } };
  document.getElementById("btn-nueva").onclick = () => formDeuda();
  await cargarTrabajos();
  await cargar();
};

// Detalle de una deuda: qué se llevó el cliente (agregar, editar y quitar líneas)
async function abrirDeuda(id) {
  const d = await apiGet(`/api/deudas/${id}`);
  const valorOriginal = d.productos.reduce((s, i) => s + i.cantidad * i.precio_unitario * (1 - (i.descuento || 0) / 100), 0);
  const sinDetalle = Math.round(d.productos.filter((i) => i.descripcion === LINEA_SIN_DETALLE)
    .reduce((s, i) => s + i.cantidad * i.precio_unitario, 0) * 100) / 100;
  const dias = new Set(d.productos.map((i) => i.fecha).filter(Boolean)).size;
  const deProductos = d.productos.filter((i) => !esLineaSuelta(i));   // sin contar el importe sin detalle
  const cobradas = deProductos.filter((i) => i.pagado).length;
  content.innerHTML = `
    <h2 class="view-title"><button class="btn ghost sm" id="dd-volver">← Deudas</button>
      Deuda de ${esc(d.cliente?.nombre || "?")}${d.trabajo ? ` <span class="muted">· ${esc(d.trabajo)}</span>` : ""}
      <span class="badge ${d.estado ? "green" : "red"}" style="vertical-align:middle">${d.estado ? "pagada" : "pendiente"}</span>
      ${d.anterior_al_sistema ? `<span class="badge" style="vertical-align:middle" title="Cargada desde el cuaderno con el saldo de ese momento: lo que pagó antes no está en las ventas">anterior al sistema</span>` : ""}</h2>
    <div class="card">
      <div class="stat-grid">
        <div class="stat"><div class="label">Total adeudado</div><div class="value">${money(d.total)}</div>
          ${Math.abs(sinDetalle) >= 0.01 ? `<div class="sub">incluye ${money(sinDetalle)} cargados sin detalle</div>` : ""}</div>
        <div class="stat"><div class="label">Cobrado</div><div class="value">${money(d.cobrado)}</div>
          ${deProductos.length ? `<div class="sub">${cobradas} de ${deProductos.length} productos cobrados</div>` : ""}</div>
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Saldo</div><div class="value">${money(d.monto)}</div></div>
        <div class="stat"><div class="label">Desde</div><div class="value" style="font-size:1.1rem">${fechaDia(d.fecha)}</div>
          ${dias > 1 ? `<div class="sub">lo más viejo · se fue armando en ${dias} días</div>` : ""}
          ${d.estado ? "" : `<div class="sub">${d.dias_abierta === 0 ? "de hoy" : `hace ${diasTexto(d.dias_abierta)}`}</div>`}</div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">Saldada</div>
          <div class="value" style="font-size:1.1rem">${d.estado ? (d.fecha_saldada ? fechaDia(d.fecha_saldada) : "sin dato") : "—"}</div>
          <div class="sub">${d.estado && d.dias_para_saldar != null ? `tardó ${diasTexto(d.dias_para_saldar)}` : d.estado ? "no se sabe cuándo" : "todavía pendiente"}</div></div>
      </div>
      ${d.cobros.length ? `<div class="cobros-deuda"><strong>Cobros:</strong> ${d.cobros.map((c) =>
        `<span class="cobro-chip" title="${esc(cargadoEl(c.fecha, c.registrada_en))}">${fechaDia(c.fecha)} ${horaCorta(c.fecha)} · ${money(c.monto)}${c.compartido ? ` <span class="muted">(parte del cobro de un trabajo)</span>` : ""}${c.tipo_pago ? ` <span class="muted">${esc(FORMA[c.tipo_pago]?.nombre || c.tipo_pago)}</span>` : ""}</span>`).join("")}</div>`
        : `<div class="cobros-deuda muted">Sin cobros todavía.</div>`}
      <div class="inline" style="margin-top:12px; align-items:flex-end" data-form>
        <div class="field" style="flex:2; margin:0"><label>Trabajo / a nombre de</label>
          <input id="dd-trabajo" value="${esc(d.trabajo || "")}" list="dd-trabajos" placeholder="Ej: Juancito, obra calle 5" maxlength="60" autocomplete="off" />
          <datalist id="dd-trabajos"></datalist></div>
        <div class="field" style="flex:2; margin:0"><label>Nota</label>
          <input id="dd-nota" value="${esc(d.nota || "")}" placeholder="Ej: paga el viernes" maxlength="120" autocomplete="off" /></div>
        <div style="flex:0 0 auto"><button class="btn ghost" id="dd-nota-guardar" data-principal>Guardar nota</button></div>
        <div style="text-align:right; flex:1">${d.monto > 0 ? `<button class="btn green" id="dd-cobrar">Cobrar</button>` : ""}</div>
      </div>
    </div>
    <div class="card" data-form>
      <h3>Lo que se llevó</h3>
      <div class="table-scroll"><table class="tabla-tarjetas tabla-lineas">
        <thead><tr><th>Descripción</th><th class="col-fecha">Fecha</th><th class="col-precio">Precio</th><th class="col-cant">Cant.</th><th class="right col-sub">Subtotal</th><th class="right col-cobro">Cobro</th></tr></thead>
        <tbody id="dd-lineas"></tbody>
      </table></div>
      <div id="dd-vacio" class="empty">Sin productos cargados.</div>
      <div style="margin-top:8px"><button class="btn ghost sm" id="dd-libre">+ Línea</button>
        <span class="muted" style="font-size:.82rem; margin-left:8px">Cada línea tiene el día que se la llevó (hoy, o cambialo a un día anterior).
        La deuda es del día de su línea más vieja. Los productos cobrados quedan fijos (para cambiarlos, primero «Deshacer cobro»).</span></div>
      <div class="inline" style="margin-top:12px; align-items:center">
        <div class="muted" id="dd-efecto"></div>
        <div style="text-align:right; flex:0 0 auto"><button class="btn accent" id="dd-guardar" data-principal disabled>Guardar productos</button></div>
      </div>
    </div>
  `;
  let sucio = false;
  const efecto = document.getElementById("dd-efecto");
  const btnGuardar = document.getElementById("dd-guardar");
  const actualizar = () => {
    const nuevoTotal = d.total - valorOriginal + ed.subtotal();
    const nuevoSaldo = Math.max(0, nuevoTotal - d.cobrado);
    efecto.innerHTML = `Productos: <strong>${money(ed.subtotal())}</strong>` +
      (sucio ? ` · al guardar, el saldo pasa de ${money(d.monto)} a <strong>${money(nuevoSaldo)}</strong>` +
        (nuevoTotal < d.cobrado - 0.005 ? ` <span class="badge amber">quedaría menos de lo ya cobrado</span>` : "") : "");
    btnGuardar.disabled = !sucio;
  };
  const ed = crearEditorLineas(document.getElementById("dd-lineas"), document.getElementById("dd-vacio"), {
    onChange: () => { sucio = true; actualizar(); }, agregarConTeclado: true, fecha: true, agruparPorFecha: true,
    bloqueada: (i) => i.pagado,
    acciones: (i, idx) => i.pagado
      ? `<span class="badge green" title="Cobrado el ${fechaCorta(i.fecha_cobro)}">Cobrado${i.fecha_cobro ? " " + fechaCorta(i.fecha_cobro) : ""}</span>
         <button class="btn ghost sm" data-deshacer="${idx}">Deshacer cobro</button>`
      : (i.id && d.monto > 0 ? `<button class="btn green sm" data-cobrar-linea="${idx}">Cobrar</button>` : ""),
    alPintar: (tbody, items) => {
      tbody.querySelectorAll("[data-cobrar-linea]").forEach((b) => b.onclick = () => {
        const i = items[+b.dataset.cobrarLinea];
        if (sucio) { toast("Guardá primero los cambios en los productos", true); return; }
        const sub = Math.round(ed.subLinea(i) * 100) / 100;
        if (sub <= 0) { toast("Ese producto no tiene precio: no hay nada que cobrar", true); return; }
        if (sub > d.monto + 0.01) {
          toast(`El producto (${money(sub)}) supera el saldo de la deuda (${money(d.monto)}): cobrá el saldo con «Cobrar»`, true);
          return;
        }
        formCobrarDeuda(d, () => abrirDeuda(id), { id: i.id, descripcion: i.descripcion, subtotal: sub });
      });
      tbody.querySelectorAll("[data-deshacer]").forEach((b) => b.onclick = async () => {
        const i = items[+b.dataset.deshacer];
        if (sucio) { toast("Guardá primero los cambios en los productos", true); return; }
        if (!confirm(`¿Deshacer el cobro de "${i.descripcion}" (${money(ed.subLinea(i))})?\n\n` +
          `Se borra la venta "Deuda + ${d.cliente?.nombre || "cliente"}" de ese cobro, se resta de lo cobrado ` +
          `y el producto vuelve a quedar pendiente.`)) return;
        try {
          const r = await api("POST", `/api/deudas/${id}/productos/${i.id}/deshacer`);
          toast(`Cobro deshecho · saldo ${money(r.monto)}`);
          abrirDeuda(id);
        } catch (e) { toast(e.message, true); }
      });
    },
  });
  ed.cargar(lineasDeApi(d.productos));
  sucio = false; actualizar();

  document.getElementById("dd-libre").onclick = () => ed.agregarLibre();
  const guardarNota = async () => {
    // (Enter en «Trabajo» también guarda: si cambió, se guarda como al salir del campo)
    if (inpTrab.value.trim() !== (d.trabajo || "")) { await inpTrab.onchange(); return; }
    try {
      await api("PUT", `/api/deudas/${id}`, { nota: val("dd-nota") });
      d.nota = val("dd-nota") || null; toast("Nota guardada");
    } catch (e) { toast(e.message, true); }
  };
  document.getElementById("dd-nota-guardar").onclick = guardarNota;
  // Trabajo / a nombre de: con los que ya usó el cliente (se guarda al cambiarlo)
  const inpTrab = document.getElementById("dd-trabajo");
  apiGet(`/api/deudas/trabajos?cliente_id=${d.cliente_id}`).then((ts) => {
    const dl = document.getElementById("dd-trabajos");
    if (dl) dl.innerHTML = ts.map((t) => `<option value="${esc(t.trabajo)}"></option>`).join("");
  }).catch(() => {});
  inpTrab.onchange = async () => {
    try {
      const r = await api("PUT", `/api/deudas/${id}`, { trabajo: inpTrab.value });
      toast(r.trabajo ? `Trabajo: ${r.trabajo} ✓` : "Sin trabajo ✓");
      abrirDeuda(id);
    } catch (e) { toast(e.message, true); }
  };
  document.getElementById("dd-volver").onclick = () => {
    if (sucio && !confirm("Hay cambios sin guardar en los productos. ¿Salir igual?")) return;
    navegar("deudas");
  };
  btnGuardar.onclick = async () => {
    ed.sacarVacias();
    const error = ed.validar();
    if (error) { toast(error, true); return; }
    try {
      const r = await api("PUT", `/api/deudas/${id}/productos`, { items: ed.payload() });
      toast(`Productos guardados · saldo ${money(r.monto)}`);
      abrirDeuda(id);
    } catch (e) { toast(e.message, true); }
  };
  const cobrar = document.getElementById("dd-cobrar");
  if (cobrar) cobrar.onclick = () => {
    if (sucio) { toast("Guardá primero los cambios en los productos", true); return; }
    formCobrarDeuda(d, () => abrirDeuda(id));
  };
}

// Cobro de deuda: genera una venta "Deuda + cliente" (efectivo, transferencia, débito,
// tarjeta de crédito o mixto).
// - Sin `linea`: "Cobrar el total" (el saldo, por defecto: no hay que escribir nada) u
//   "Otro monto" (cobro parcial). Con el total y Mixto, los importes tienen que sumarlo.
// - Con `linea` ({id, descripcion, subtotal}): cobra ese producto por su subtotal
//   (descuento incluido) y la línea queda marcada como cobrada.
// - Con `trabajo` ({cliente_id, nombre, abiertas}): cobra lo pendiente de ese trabajo de una vez,
//   en UNA venta repartida entre sus deudas (de la más vieja a la más nueva).
function formCobrarDeuda(deuda, alTerminar, linea = null, trabajo = null) {
  const saldo = deuda.monto;
  const cliente = deuda.cliente?.nombre || "";
  const totalFijo = linea ? linea.subtotal : saldo;
  const nombreTrabajo = trabajo ? (trabajo.nombre ? `«${trabajo.nombre}»` : "lo que no tiene trabajo") : "";
  openModal(linea ? "Cobrar producto de " + cliente : trabajo ? `Cobrar ${nombreTrabajo} de ${cliente}` : "Cobrar deuda de " + cliente, `
    ${linea
      ? `<p>Producto: <strong>${esc(linea.descripcion)}</strong> · <strong>${money(linea.subtotal)}</strong>
         <span class="muted">(descuento incluido). Saldo de la deuda: ${money(saldo)}.</span></p>`
      : `<p>${trabajo ? `Pendiente de ${esc(nombreTrabajo)}: <strong>${money(saldo)}</strong>
           <span class="muted">en ${plural(trabajo.abiertas, "deuda", "deudas")}: se reparte de la más vieja a la más nueva.</span>`
           : `Saldo actual: <strong>${money(saldo)}</strong>`}</p>
         <div style="margin-bottom:8px">
           <label class="pv-radio"><input type="radio" name="cob-cual" value="total" checked /> Cobrar el total (${money(saldo)})</label>
           <label class="pv-radio"><input type="radio" name="cob-cual" value="otro" /> Otro monto</label></div>`}
    <div class="field hidden" id="cob-campo-monto"><label>Monto a cobrar *</label>
      <input id="cob-monto" ${CAMPO_DECIMAL} style="width:190px" /></div>
    ${bloquePagoHTML("cob", { enteros: false })}
    <div id="cob-error" class="error-linea hidden"></div>
    ${camposFechaHoraHTML("cob", { etiqueta: "Fecha del cobro" })}
    <p class="muted" style="font-size:.82rem">Se registra como una venta con detalle "Deuda + ${esc(cliente)}${trabajo && trabajo.nombre ? ` (${esc(trabajo.nombre)})` : ""}"
      y cuenta en la caja del día del cobro.</p>
    <div style="text-align:right; margin-top:8px"><button class="btn accent" id="cob-guardar" data-principal>Cobrar</button></div>
  `);
  const errorEl = document.getElementById("cob-error");
  const btn = document.getElementById("cob-guardar");
  const campoMonto = document.getElementById("cob-campo-monto");
  const montoCob = document.getElementById("cob-monto");
  const esOtro = () => !linea && document.querySelector('input[name="cob-cual"]:checked')?.value === "otro";
  // Devuelve el problema (o null) y lo muestra; el botón se habilita solo si está todo bien
  const revisar = () => {
    const m = pago.getMonto();
    const pasa = m > saldo + 0.01;
    // (si no suman, ya lo dice "Falta cobrar…" arriba: acá no se repite)
    const error = pasa ? `El cobro (${money(m)}) supera el saldo de la deuda (${money(saldo)}).`
      : !pago.coincide() ? "Los importes tienen que sumar el total para poder cobrar." : null;
    errorEl.textContent = pasa ? error : "";
    errorEl.classList.toggle("hidden", !pasa);
    btn.disabled = !!error || !m;
    const aCobrar = esOtro() ? m : totalFijo;   // con el total fijo, el botón dice el total
    btn.textContent = aCobrar ? `Cobrar ${money(aCobrar)}` : "Cobrar";
    return error;
  };
  const pago = wireBloquePago("cob", montoCob, { enteros: false, onChange: revisar, fijo: totalFijo });
  montoCob.oninput = revisar;
  const elegir = () => {
    const otro = esOtro();
    campoMonto.classList.toggle("hidden", !otro);
    pago.setFijo(otro ? null : totalFijo);
    if (otro && !pago.esMixto()) montoCob.focus();
    revisar();
  };
  document.querySelectorAll('input[name="cob-cual"]').forEach((r) => r.onchange = elegir);
  const clave = nuevaClave();   // el mismo cobro enviado dos veces se registra una sola vez
  const cobrar = () => guardando(btn, async () => {
    const monto = pago.getMonto();
    if (!monto) { toast(pago.esMixto() ? "Escribí cuánto va por cada forma de pago" : "Ingresá un monto", true); return; }
    const error = revisar();
    if (error) { toast(error, true); return; }
    try {
      const fh = leerFechaHora("cob");
      if (linea) {
        const r = await api("POST", `/api/deudas/${deuda.id}/productos/${linea.id}/cobrar`, { ...pago.payload("tipo_pago"), clave, ...fh });
        closeModal(); avisarGuardado(`Cobrado "${linea.descripcion}" ✓`, r);
      } else if (trabajo) {
        const r = await api("POST", "/api/deudas/cobrar-trabajo", {
          ...pago.payload("tipo_pago"), cliente_id: trabajo.cliente_id, trabajo: trabajo.nombre || "", clave, ...fh });
        closeModal(); avisarGuardado(`Cobro de ${trabajo.nombre ? `«${trabajo.nombre}»` : "lo sin trabajo"} registrado ✓ (${money(r.monto)})`, r);
      } else {
        const r = await api("POST", `/api/deudas/${deuda.id}/pagar`, { ...pago.payload("tipo_pago"), clave, ...fh });
        closeModal(); avisarGuardado("Cobro registrado ✓", r);
      }
      (alTerminar || (() => navegar("deudas")))();
    } catch (e) { toast(e.message, true); }
  }).finally(() => { if (btn.isConnected) revisar(); });
  btn.onclick = cobrar;
  revisar();
  document.getElementById("cob-modo").focus();
}

// Nueva deuda: cliente (con buscador; si es uno nuevo se crea junto con la deuda), nota,
// lo que se llevó (líneas de texto libre: descripción, precio y cantidad) y, si hace falta,
// un monto sin detalle.
function formDeuda() {
  openModal("Nueva deuda", `
    <div class="inline" style="align-items:flex-end">
      <div class="field" style="flex:2"><label>Cliente *</label><div id="d-cli"></div></div>
      <div class="field" style="flex:2"><label>Nota (opcional)</label><input id="d-nota" placeholder="Ej: paga el viernes" maxlength="120" autocomplete="off" /></div>
      <div class="field" style="flex:0 0 170px"><label id="d-fecha-label">Fecha de la deuda</label>
        <input type="date" id="d-fecha" value="${hoyISO()}" max="${hoyISO()}" title="El día que se la llevó (si la anotás después)" /></div>
    </div>
    <div class="inline" style="align-items:flex-end">
      <div class="field" style="flex:2"><label>Trabajo / a nombre de <span class="muted">(opcional)</span></label>
        <input id="d-trabajo" list="d-trabajos" placeholder="Ej: Juancito, obra calle 5" maxlength="60" autocomplete="off" />
        <datalist id="d-trabajos"></datalist></div>
      <div class="field" style="flex:2"><label class="check-linea" title="Deudas del cuaderno, de antes de usar el programa">
        <input type="checkbox" id="d-vieja" /> <span>Deuda anterior al sistema <span class="muted">(del cuaderno)</span></span></label>
        <div class="aclaracion hidden" id="d-vieja-ayuda">Con su fecha original y el <strong>saldo que debe hoy</strong>.
          Lo que pagó antes no se carga como venta.</div></div>
    </div>
    <div id="d-nuevo" class="cliente-nuevo hidden">
      <div class="cn-titulo">🆕 <span id="d-nuevo-txt"></span></div>
      <div id="d-parecidos" class="cn-parecidos hidden"></div>
      <div class="field" style="margin:6px 0 0"><label>Contacto <span class="muted">(opcional)</span></label>
        <input id="d-cli-contacto" placeholder="Teléfono, dirección..." maxlength="120" autocomplete="off" /></div>
    </div>
    <label>Lo que se llevó</label>
    <div class="table-scroll"><table class="tabla-tarjetas tabla-lineas">
      <thead><tr><th>Descripción</th><th class="col-fecha">Fecha</th><th class="col-precio">Precio</th><th class="col-cant">Cant.</th><th class="right col-sub">Subtotal</th><th class="col-acc"></th></tr></thead>
      <tbody id="d-lineas"></tbody>
    </table></div>
    <div id="d-vacio" class="empty hidden">Sin líneas.</div>
    <div style="margin-top:8px"><button class="btn ghost sm" id="d-linea">+ Línea</button>
      <span class="muted" style="font-size:.82rem; margin-left:8px">Tab en la última línea agrega otra · Enter guarda la deuda.</span></div>
    <div class="inline" style="margin-top:12px; align-items:flex-end">
      <div style="flex:0 0 auto"><label id="d-monto-label">Monto sin detalle (opcional)</label>
        <div class="aclaracion" style="margin:0 0 4px">va con la fecha de arriba</div>
        <input id="d-monto" ${CAMPO_DECIMAL} placeholder="0" style="width:190px" /></div>
      <div class="right" style="flex:1">
        <div class="muted" id="d-total-lineas">Productos: $0,00</div>
        <div class="muted">Total de la deuda</div><div class="cart-total" id="d-total">$0,00</div></div>
    </div>
    <div style="text-align:right; margin-top:12px"><span class="muted" id="d-cargadas" style="margin-right:10px"></span>
      <button class="btn ghost" id="d-guardar-otra" title="Guarda y deja el formulario listo para la siguiente">Guardar y cargar otra</button>
      <button class="btn accent" id="d-guardar" data-principal>Guardar deuda</button></div>
  `, { ancho: true });
  const panel = document.getElementById("d-nuevo");
  const montoSinDetalle = document.getElementById("d-monto");
  // Cliente con buscador: elegido de la lista o, si lo escrito no es ninguno, uno nuevo
  // (se crea al guardar la deuda, junto con ella)
  const selCli = crearSelectorCliente(document.getElementById("d-cli"), {
    alCambiar: (c) => { mostrarNuevo(c); cargarTrabajos(); },
  });
  const mostrarNuevo = (c) => {
    panel.classList.toggle("hidden", !c?.nuevo);
    if (!c?.nuevo) return;
    document.getElementById("d-nuevo-txt").innerHTML = `Cliente nuevo: <strong>${esc(c.nuevo)}</strong> <span class="muted">· se crea al guardar la deuda</span>`;
    const par = selCli.parecidos(c.nuevo);
    const cajaPar = document.getElementById("d-parecidos");
    cajaPar.classList.toggle("hidden", !par.length);
    cajaPar.innerHTML = par.length ? `⚠ Ya hay ${par.length === 1 ? "un cliente parecido" : "clientes parecidos"}: ` +
      par.slice(0, 3).map((p) => `<button type="button" class="btn ghost sm" data-usar="${p.id}">Usar «${esc(p.nombre)}»</button>`).join(" ") : "";
    cajaPar.querySelectorAll("[data-usar]").forEach((b) => b.onclick = () => {
      selCli.elegir(cacheClientes.find((x) => x.id === +b.dataset.usar));
      document.getElementById("d-nota").focus();
    });
  };
  const actualizar = () => {
    document.getElementById("d-total-lineas").textContent = `Productos: ${money(ed.subtotal())}`;
    document.getElementById("d-total").textContent = money(ed.subtotal() + numeroDe(montoSinDetalle.value));
  };
  // cada línea con su día: por defecto, la fecha de arriba (se puede cambiar en cada una)
  const fechaArriba = () => document.getElementById("d-fecha").value || hoyISO();
  const ed = crearEditorLineas(document.getElementById("d-lineas"), document.getElementById("d-vacio"),
    { onChange: actualizar, agregarConTeclado: true, fecha: true, fechaPorDefecto: fechaArriba });
  ed.cargar([{ producto_id: null, descripcion: "", precio_unitario: 0, cantidad: 1, descuento: 0, fecha: fechaArriba() }]);
  montoSinDetalle.oninput = actualizar;
  document.getElementById("d-linea").onclick = () => ed.agregarLibre();

  // Trabajos que ya usó el cliente (para no escribir "Juancito" de tres formas)
  const cargarTrabajos = async () => {
    const dl = document.getElementById("d-trabajos");
    const cli = selCli.cliente()?.id;
    dl.innerHTML = cli ? (await apiGet(`/api/deudas/trabajos?cliente_id=${cli}`).catch(() => []))
      .map((t) => `<option value="${esc(t.trabajo)}"></option>`).join("") : "";
  };
  // Deuda anterior al sistema: fecha original obligatoria y el monto es el saldo de hoy
  const chkVieja = document.getElementById("d-vieja");
  const inpFecha = document.getElementById("d-fecha");
  const modoVieja = () => {
    const v = chkVieja.checked;
    document.getElementById("d-vieja-ayuda").classList.toggle("hidden", !v);
    document.getElementById("d-fecha-label").textContent = v ? "Fecha original *" : "Fecha de la deuda";
    document.getElementById("d-monto-label").textContent = v ? "Saldo que debe hoy (sin detalle)" : "Monto sin detalle (opcional)";
    if (v && inpFecha.value === hoyISO()) inpFecha.value = "";
    if (!v && !inpFecha.value) inpFecha.value = hoyISO();
  };
  chkVieja.onchange = () => { modoVieja(); pasarFecha(); };
  // al cambiar la fecha de arriba, las líneas que tenían la anterior pasan a la nueva
  let fechaAnterior = inpFecha.value;
  const pasarFecha = () => {
    const nueva = inpFecha.value;
    if (nueva && nueva > hoyISO()) { toast("La deuda no puede tener una fecha futura", true); inpFecha.value = fechaAnterior; return; }
    ed.items.forEach((i) => { if (!i.fecha || i.fecha === fechaAnterior) i.fecha = nueva || hoyISO(); });
    fechaAnterior = nueva;
    ed.cargar(ed.items.map((i) => ({ ...i })));
  };
  inpFecha.onchange = pasarFecha;
  let cargadas = 0;
  const guardar = (otra) => guardando(document.getElementById(otra ? "d-guardar-otra" : "d-guardar"), async () => {
    const cli = selCli.cliente();
    if (!cli) { toast("Escribí el cliente (elegí uno de la lista o escribí el nombre de uno nuevo)", true); selCli.focus(); return; }
    ed.sacarVacias();
    const error = ed.validar();
    if (error) { toast(error, true); if (!ed.items.length) ed.agregarLibre(); return; }
    const monto = numeroDe(montoSinDetalle.value);
    const vieja = chkVieja.checked;
    if (!ed.items.length && !monto) {
      toast(vieja ? "Poné el saldo que debe hoy (o lo que se llevó)" : "Cargá lo que se llevó o un monto sin detalle", true);
      (vieja ? montoSinDetalle : null)?.focus(); if (!vieja) ed.agregarLibre(); return;
    }
    const fecha = inpFecha.value || (vieja ? "" : hoyISO());
    if (vieja && !fecha) { toast("Poné la fecha original de la deuda", true); inpFecha.focus(); return; }
    if (fecha > hoyISO()) { toast("La deuda no puede tener una fecha futura", true); return; }
    try {
      const quien = cli.nuevo ? { cliente_nombre: cli.nuevo, cliente_contacto: val("d-cli-contacto") || null } : { cliente_id: cli.id };
      const d = await api("POST", "/api/deudas", { ...quien, monto, nota: val("d-nota") || null, items: ed.payload(), fecha,
        trabajo: val("d-trabajo") || null, anterior_al_sistema: vieja });
      // el cliente nuevo ya existe: queda en la lista para las próximas
      const creado = cli.nuevo && d.cliente && !cacheClientes.some((x) => x.id === d.cliente.id);
      if (creado) cacheClientes.push(d.cliente);
      const msg = creado ? `Deuda registrada y cliente «${d.cliente.nombre}» creado` : "Deuda registrada";
      if (!otra) { closeModal(); toast(msg); navegar("deudas"); return; }
      // Guardar y cargar otra: queda listo para la siguiente (mismo tipo: del cuaderno o no)
      cargadas++;
      toast(`${msg} ✓ (${plural(cargadas, "cargada", "cargadas")})`);
      document.getElementById("d-cargadas").textContent = `${plural(cargadas, "deuda cargada", "deudas cargadas")}`;
      ["d-nota", "d-trabajo", "d-cli-contacto"].forEach((x) => { document.getElementById(x).value = ""; });
      montoSinDetalle.value = "";
      inpFecha.value = vieja ? "" : hoyISO();
      fechaAnterior = inpFecha.value;
      ed.cargar([{ producto_id: null, descripcion: "", precio_unitario: 0, cantidad: 1, descuento: 0, fecha: fechaArriba() }]);
      actualizar();
      selCli.limpiar(); cargarTrabajos();
      selCli.focus();
    } catch (e) { toast(e.message, true); }
  });
  document.getElementById("d-guardar").onclick = () => guardar(false);
  document.getElementById("d-guardar-otra").onclick = () => guardar(true);
  // al cerrar después de cargar varias, la lista se actualiza
  const cerrar = document.getElementById("modal-close");
  const cerrarAntes = cerrar.onclick;
  cerrar.onclick = () => { cerrar.onclick = cerrarAntes; closeModal(); if (cargadas) navegar("deudas"); };
  selCli.focus();
}

// ============================================================
//  VISTA: FACTURAS Y PAGOS
// ============================================================
const pagadoDe = (f) => f.pagado ?? 0;
const formaPagoHTML = (p) => pagoHTML(p, p.tipo, money);
const diaAR = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");

// A qué facturas se aplicaría / se aplicó un pago (lista corta)
function aplicaHTML(sim, facturaId = null) {
  if (!sim) return "";
  const filas = sim.aplicaciones.map((a) => `<li>${a.factura_id === facturaId ? "Esta factura" : `Factura #${a.factura_id} del ${diaAR(a.fecha_emision)}`}:
    <strong>${money(a.monto)}</strong> ${a.la_cubre ? `<span class="badge green">queda pagada</span>` : `<span class="muted">(le quedan ${money(a.saldo - a.monto)})</span>`}</li>`).join("");
  return `<div class="aplica-pago"><div class="muted">Cómo se aplica (de la más vieja a la más nueva):</div>
    <ul>${filas || `<li class="muted">No tiene facturas pendientes.</li>`}</ul>
    ${sim.a_favor > 0.005 ? `<div class="a-favor">Queda <strong>${money(sim.a_favor)}</strong> a favor del proveedor (se usa en las próximas facturas)</div>` : ""}</div>`;
}
// En un pago (historial): a qué facturas se aplicó y lo que quedó a favor
function aplicadoAHTML(p) {
  const partes = p.aplicaciones.map((a) => `#${a.factura_id} <span class="nw">${money(a.monto)}</span>`);
  if (p.sin_aplicar > 0.005) partes.push(`<span class="a-favor nw">a favor ${money(p.sin_aplicar)}</span>`);
  return partes.join(" · ") || `<span class="muted">—</span>`;
}

const factFiltro = { proveedor: null, pagina: 1 };
const DEUDA_PROV_VISIBLES = 10;
let deudaProvTodos = false;   // «Ver todos» en lo que se le debe a cada proveedor
views.facturas = async function () {
  await recargarCaches();
  if (factFiltro.proveedor != null && !cacheProveedores.some((p) => p.id === factFiltro.proveedor)) factFiltro.proveedor = null;
  content.innerHTML = `
    <h2 class="view-title">🧾 Facturas y pagos a proveedores</h2>
    <div class="card" id="fc-deuda"></div>
    <div class="card"><div class="inline filtros-facturas" style="align-items:flex-end">
      <div class="field" style="flex:2; margin:0"><label>Proveedor</label><div id="fc-prov"></div></div>
      <div style="flex:0 0 auto"><button class="btn green" id="btn-pagar-prov" title="Pago a cuenta: se aplica a sus facturas pendientes, de la más vieja a la más nueva">💸 Pagar a proveedor</button></div>
      <div style="flex:0 0 auto"><button class="btn accent" id="btn-nueva">+ Nueva factura</button></div>
    </div></div>
    <div class="card"><table class="tabla-tarjetas tabla-facturas">
      <thead><tr><th>Proveedor</th><th>Emisión</th><th class="center" title="Productos">Prod.</th><th class="right">Total</th>
        <th class="right">Pagado</th><th class="right">Saldo</th><th class="center">Estado</th><th></th></tr></thead>
      <tbody id="fc-body"><tr><td colspan="8" class="empty">Cargando…</td></tr></tbody>
    </table><div id="fc-pag"></div></div>
  `;
  const filtro = crearFiltroProveedor(document.getElementById("fc-prov"), {
    elegido: factFiltro.proveedor,
    onChange: (id) => { factFiltro.proveedor = id; factFiltro.pagina = 1; cargar(); },
  });
  document.getElementById("btn-nueva").onclick = () => formFactura(null, factFiltro.proveedor);
  document.getElementById("btn-pagar-prov").onclick = () => formPagoProveedor(factFiltro.proveedor);
  let pedido = 0;
  const cargar = async () => {
    const prov = factFiltro.proveedor;
    const q = new URLSearchParams({ pagina: factFiltro.pagina });
    if (prov != null) q.set("proveedor_id", prov);
    const este = ++pedido;
    const [r, deuda] = await Promise.all([
      apiGet("/api/facturas/listado?" + q),
      apiGet("/api/facturas/deuda-por-proveedor" + (prov != null ? `?proveedor_id=${prov}` : "")),
    ]);
    if (este !== pedido || !document.getElementById("fc-body")) return;
    factFiltro.pagina = r.pagina;
    pintarDeuda(deuda, prov);
    const body = document.getElementById("fc-body");
    body.innerHTML = r.facturas.length ? r.facturas.map((f) => {
      const cls = f.estado === "pagada" ? "green" : f.estado === "parcial" ? "amber" : "red";
      const pagos = f.aplicaciones.length;
      return `<tr class="clicable" data-ver="${f.id}" title="Ver / editar el detalle">
        <td>${esc(f.proveedor?.nombre || "?")}</td>
        <td class="nw">${diaAR(f.fecha_emision)}${f.fecha_vencimiento ? `<div class="muted chico">vence ${diaAR(f.fecha_vencimiento)}</div>` : ""}</td>
        <td class="center">${f.productos.length || "—"}</td>
        <td class="right">${money(f.total)}</td>
        <td class="right">${money(f.pagado)}${pagos ? `<div class="muted chico">${plural(pagos, "pago", "pagos")}</div>` : ""}</td>
        <td class="right"><strong>${money(f.saldo)}</strong></td>
        <td class="center"><span class="badge ${cls}">${f.estado}</span></td>
        <td class="right acciones-tabla">${f.estado === "pagada" ? "" : `<button class="btn sm green" data-pago="${f.id}">+ Pago</button>`}
        <button class="btn sm red" data-del="${f.id}">🗑</button></td></tr>`;
    }).join("") : `<tr><td colspan="8" class="empty">${prov != null ? "Este proveedor no tiene facturas." : "Sin facturas."}</td></tr>`;
    const pag = document.getElementById("fc-pag");
    pag.innerHTML = paginadorHTML(r, "factura", "facturas");
    conectarPaginador(pag, (n) => { factFiltro.pagina = n; cargar(); });
    body.querySelectorAll("[data-ver]").forEach((tr) => tr.onclick = (e) => {
      if (e.target.closest("button")) return;
      formFactura(r.facturas.find((f) => f.id == tr.dataset.ver));
    });
    body.querySelectorAll("[data-pago]").forEach((b) => b.onclick = () => formPago(r.facturas.find((f) => f.id == b.dataset.pago)));
    body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      const f = r.facturas.find((x) => x.id == b.dataset.del);
      if (!confirm(`¿Eliminar la factura #${f.id} de ${f.proveedor?.nombre || "?"} (${money(f.total)})?` +
        (f.pagado > 0 ? `\n\nLos pagos NO se borran: lo que tenía aplicado (${money(f.pagado)}) pasa a otras facturas pendientes del proveedor o queda a su favor.` : ""))) return;
      try { await api("DELETE", `/api/facturas/${f.id}`); toast("Factura eliminada"); cargar(); }
      catch (e) { toast(e.message, true); }
    });
  };
  // Lo que se le debe a cada proveedor: el total grande arriba y una tabla compacta, de mayor
  // a menor deuda (los 10 que más se deben y «Ver todos»). La barrita debajo del nombre es
  // la deuda comparada con la mayor: se ve de un vistazo a quién se le debe más.
  // Clic en el nombre = filtrar las facturas por ese proveedor.
  const pintarDeuda = (deuda, prov) => {
    const caja = document.getElementById("fc-deuda");
    const nombreProv = prov != null ? (cacheProveedores.find((p) => p.id === prov)?.nombre || "?") : "";
    const filas = deuda.proveedores;
    const maximo = Math.max(...filas.map((e) => e.saldo), 0.01);
    const visibles = deudaProvTodos || filas.length <= DEUDA_PROV_VISIBLES ? filas : filas.slice(0, DEUDA_PROV_VISIBLES);
    const conFavor = visibles.some((e) => e.saldo_a_favor > 0.005);   // la columna, solo si alguno de los que se ven tiene
    const cabecera = `<div class="deuda-total">
        <div class="label">${prov != null ? `Se le debe a ${esc(nombreProv)}` : "Se le debe a los proveedores"}</div>
        <div class="value">${money(deuda.total_general)}</div>
        <div class="muted">${prov != null ? "" : `${plural(filas.filter((e) => e.saldo > 0.005).length, "proveedor", "proveedores")} con deuda`}
          ${deuda.total_a_favor > 0.005 ? `<span class="a-favor">· a favor ${money(deuda.total_a_favor)}</span>` : ""}
          ${prov != null ? `<a href="#" id="fc-ver-todos-prov">ver todos los proveedores</a>` : ""}</div>
      </div>`;
    caja.innerHTML = cabecera + (filas.length ? `
      <table class="tabla-deuda-prov">
        <thead><tr><th>Proveedor</th><th class="center" title="Facturas pendientes">Fact. pend.</th>
          ${conFavor ? `<th class="right">A favor</th>` : ""}<th class="right">Debe</th><th></th></tr></thead>
        <tbody>${visibles.map((e) => `<tr class="${e.proveedor_id === prov ? "elegido" : ""}">
          <td class="dp-nombre"><button type="button" class="link-prov" data-filtrar="${e.proveedor_id}" title="Ver sus facturas">${esc(e.proveedor)}</button>
            <div class="dp-barra"><span style="width:${Math.max(2, Math.round(e.saldo / maximo * 100))}%"></span></div>
            <div class="solo-celu muted chico">${e.facturas_pendientes ? plural(e.facturas_pendientes, "factura", "facturas") : "sin facturas pendientes"}${e.saldo_a_favor > 0.005 ? ` · <span class="a-favor">a favor ${money(e.saldo_a_favor)}</span>` : ""}</div></td>
          <td class="center dp-fact">${e.facturas_pendientes || "—"}</td>
          ${conFavor ? `<td class="right dp-favor">${e.saldo_a_favor > 0.005 ? `<span class="a-favor nw">${money(e.saldo_a_favor)}</span>` : ""}</td>` : ""}
          <td class="right dp-debe"><strong class="nw">${money(e.saldo)}</strong></td>
          <td class="right dp-pagar"><button class="btn green sm" data-pagar-prov="${e.proveedor_id}">Pagar</button></td></tr>`).join("")}</tbody>
      </table>
      ${filas.length > DEUDA_PROV_VISIBLES ? `<div class="dp-mas"><button class="btn ghost sm" id="fc-dp-todos">${deudaProvTodos
        ? "Ver solo los 10 que más se deben" : `Ver todos (${filas.length})`}</button></div>` : ""}`
      : `<div class="empty">${prov != null ? `No le debés nada a ${esc(nombreProv)} 👍` : "No le debés nada a ningún proveedor 👍"}</div>`);
    caja.querySelectorAll("[data-pagar-prov]").forEach((b) => b.onclick = () => formPagoProveedor(+b.dataset.pagarProv));
    caja.querySelectorAll("[data-filtrar]").forEach((b) => b.onclick = () => {
      const id = +b.dataset.filtrar;
      factFiltro.proveedor = id; factFiltro.pagina = 1;
      filtro.set(id);
      cargar();
      document.getElementById("fc-prov").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    const todos = document.getElementById("fc-dp-todos");
    if (todos) todos.onclick = () => { deudaProvTodos = !deudaProvTodos; pintarDeuda(deuda, prov); };
    const sinFiltro = document.getElementById("fc-ver-todos-prov");
    if (sinFiltro) sinFiltro.onclick = (e) => { e.preventDefault(); factFiltro.proveedor = null; factFiltro.pagina = 1; filtro.set(null); cargar(); };
  };
  await cargar();
  if (!esTactil && factFiltro.proveedor == null) filtro.input.blur();
};

const ACCION_LISTA = {
  nuevo: ["green", "se agrega a la lista"],
  actualiza: ["amber", "se actualiza el precio"],
  sin_cambios: ["blue", "ya está, mismo precio"],
  sin_precio: ["red", "sin precio: no se agrega"],
};

// Nueva factura o ver/editar una existente: productos, descuentos y total.
// Antes de guardar se muestra qué productos se crean o actualizan en la lista del proveedor.
function formFactura(f = null, proveedorPorDefecto = null) {
  const hoy = new Date().toISOString().slice(0, 10);
  openModal(f ? `Factura #${f.id}` : "Nueva factura", `
    <div class="inline">
      <div class="field" style="flex:2"><label>Proveedor *</label><select id="fa-prov">${opcionesProveedores(f ? f.proveedor_id : proveedorPorDefecto, "— Elegí —")}</select></div>
      <div class="field"><label>Emisión</label><input id="fa-emision" type="date" value="${f?.fecha_emision || hoy}" /></div>
      <div class="field"><label>Vencimiento</label><input id="fa-vence" type="date" value="${f?.fecha_vencimiento || ""}" /></div>
    </div>
    <div class="inline" style="align-items:flex-end">
      <div class="field autocomplete" style="flex:3">
        <label>Agregar producto de la lista del proveedor</label>
        <input id="fa-buscar" placeholder="Elegí primero un proveedor..." autocomplete="off" disabled />
        <div id="fa-results" class="search-results hidden"></div>
      </div>
      <div class="field" style="flex:0 0 auto"><button class="btn ghost" id="fa-libre">+ Producto que no está en la lista</button></div>
    </div>
    <div class="table-scroll"><table class="tabla-tarjetas tabla-lineas">
      <thead><tr><th>Descripción</th><th class="col-cod">Código</th><th class="col-precio" data-corto="P. unit.">Precio unit.</th><th class="col-cant">Cant.</th><th class="col-dto">Desc.%</th><th class="right col-sub">Subtotal</th><th class="col-acc"></th></tr></thead>
      <tbody id="fa-lineas"></tbody>
    </table></div>
    <div id="fa-vacio" class="empty">Sin productos. Cargalos (los que no estén en la lista del proveedor se agregan solos al guardar)
      o, si no tenés el detalle, poné el total a mano.</div>
    <div class="inline" style="margin-top:10px; align-items:flex-end">
      <div id="fac-desc-box" style="flex:0 0 auto"><label>Descuento general <span class="muted">(sobre el subtotal)</span></label>
        <div class="desc-tipo-fila"><input id="fac-desc" type="number" inputmode="decimal" min="0" step="0.01"
          value="${f ? (f.descuento_valor ?? f.descuento ?? 0) : 0}" style="width:130px" />
          <select id="fac-desc-tipo" aria-label="Descuento en % o en $" style="width:72px">
            <option value="%" ${!f || f.descuento_tipo === "%" ? "selected" : ""}>%</option>
            <option value="$" ${f && f.descuento_tipo !== "%" ? "selected" : ""}>$</option></select></div>
        <div class="muted chico" id="fac-desc-pesos"></div></div>
      <div id="fa-manual-box" style="flex:0 0 auto"><label>Total a mano $</label><input id="fa-manual" type="number" inputmode="decimal" min="0" step="0.01" value="${f && !f.productos.length ? f.total : ""}" style="width:170px" /></div>
      <div class="right" style="flex:1"><div class="muted">Total</div><div class="cart-total" id="fa-total">$0,00</div></div>
    </div>
    ${f ? `<div class="card" style="margin-top:14px; padding:12px">
      <h3 style="margin-bottom:8px">Pagos aplicados · pagado ${money(f.pagado)} de ${money(f.total)} · saldo ${money(f.saldo)}</h3>
      ${f.aplicaciones.length ? `<table class="tabla-densa"><tbody>${f.aplicaciones.map((a) => `<tr>
        <td class="nw">${fechaDia(a.pago.fecha)} ${horaCorta(a.pago.fecha)}</td><td>${formaPagoHTML(a.pago)}</td>
        <td class="right"><strong>${money(a.monto)}</strong>${Math.abs(a.monto - a.pago.monto) > 0.005 ? ` <span class="muted">de un pago de ${money(a.pago.monto)}</span>` : ""}
          <div class="muted chico">${a.pago.factura_id == null ? "pago al proveedor" : a.pago.factura_id !== f.id ? `sobrante del pago a la factura #${a.pago.factura_id}` : "pago a esta factura"}</div></td>
        <td class="right acciones-tabla"><button class="icon-btn" data-edit-pago="${a.pago.id}" title="Editar o borrar el pago">✎</button></td></tr>`).join("")}</tbody></table>`
        : `<div class="muted">Sin pagos todavía.</div>`}
      <div class="muted" style="margin-top:6px">Si cambia el total, lo pagado se reacomoda: lo de más pasa a otras facturas del proveedor (o queda a favor) y si sube, lo cubre el saldo a favor (si hay).</div></div>` : ""}
    <div id="fa-previa" style="margin-top:14px"></div>
    <div style="text-align:right; margin-top:12px">
      <button class="btn accent" id="fa-revisar" data-principal>Revisar y guardar</button>
      <button class="btn green hidden" id="fa-confirmar" data-principal>Confirmar y guardar ✓</button>
    </div>
  `, { ancho: true });
  // pagos de la factura: ✎ para corregir el monto, la forma o el día (o borrarlo)
  document.querySelectorAll("#modal-body [data-edit-pago]").forEach((b) => b.onclick = () =>
    formEditarPago(f.aplicaciones.find((x) => x.pago.id == b.dataset.editPago).pago, () => navegar("facturas")));
  const provSel = document.getElementById("fa-prov");
  const buscar = document.getElementById("fa-buscar");
  const previa = document.getElementById("fa-previa");
  const btnRevisar = document.getElementById("fa-revisar");
  const btnConfirmar = document.getElementById("fa-confirmar");
  // Descuento general: en % (sobre el subtotal de las líneas, ya con el descuento de cada una)
  // o en $. Se guarda lo que se escribió y el importe en pesos que resulta.
  const descTipo = document.getElementById("fac-desc-tipo");
  const descValor = () => Math.max(0, numeroDe(document.getElementById("fac-desc").value));
  const r2 = (n) => Math.round(n * 100) / 100;
  const getDesc = () => (descTipo.value === "%" ? r2(ed.subtotal() * Math.min(100, descValor()) / 100) : descValor());
  const getTotal = () => ed.items.length ? Math.max(0, r2(ed.subtotal() - getDesc())) : Math.max(0, +document.getElementById("fa-manual").value || 0);
  // Cualquier cambio invalida la previsualización
  const invalidar = () => {
    previa.innerHTML = ""; btnConfirmar.classList.add("hidden"); btnRevisar.classList.remove("hidden");
    const conLineas = ed.items.length > 0;
    document.getElementById("fa-manual-box").classList.toggle("hidden", conLineas);
    document.getElementById("fac-desc-box").classList.toggle("hidden", !conLineas);   // sin líneas: el total a mano
    const v = descValor();
    document.getElementById("fac-desc-pesos").textContent = !conLineas || !v ? ""
      : descTipo.value === "%" ? `${String(v).replace(".", ",")}% = ${money(getDesc())}` + (v > 100 ? " (máximo 100%)" : "")
        : `${money(v)} sobre ${money(ed.subtotal())}`;
    document.getElementById("fa-total").textContent = money(getTotal());
  };
  const ed = crearEditorLineas(document.getElementById("fa-lineas"), document.getElementById("fa-vacio"),
    { codigo: true, descuento: true, onChange: () => invalidar() });
  ed.cargar(f ? lineasDeApi(f.productos) : []);
  const habilitarBuscador = () => {
    buscar.disabled = !provSel.value;
    buscar.placeholder = provSel.value ? "Buscar por nombre o marca..." : "Elegí primero un proveedor...";
  };
  habilitarBuscador();
  provSel.onchange = () => {
    // Las líneas de la lista del proveedor anterior pasan a ser texto (se buscan en la del nuevo)
    ed.cargar(ed.items.map((i) => ({ ...i, producto_id: null })));
    habilitarBuscador();
  };
  bindBuscadorProducto(buscar, document.getElementById("fa-results"), () => `&proveedor_id=${provSel.value}`, (p) => ed.agregarProducto(p));
  document.getElementById("fa-libre").onclick = () => ed.agregarLibre();
  ["fac-desc", "fa-manual", "fa-emision", "fa-vence"].forEach((id) => document.getElementById(id).oninput = invalidar);
  descTipo.onchange = invalidar;

  const cuerpo = () => {
    const body = {
      proveedor_id: +provSel.value, items: ed.payload(),
      descuento_tipo: descTipo.value, descuento_valor: descValor(), descuento: getDesc(),
      fecha_emision: val("fa-emision") || null, fecha_vencimiento: val("fa-vence") || null,
    };
    if (!ed.items.length) body.total = +document.getElementById("fa-manual").value || 0;
    return body;
  };
  const guardar = async () => {
    try {
      if (f) await api("PUT", `/api/facturas/${f.id}`, cuerpo());
      else await api("POST", "/api/facturas", cuerpo());
      closeModal(); toast(f ? "Factura actualizada" : "Factura creada"); navegar("facturas");
    } catch (e) { toast(e.message, true); }
  };
  btnRevisar.onclick = async () => {
    if (!provSel.value) { toast("Elegí un proveedor", true); return; }
    const error = ed.validar();
    if (error) { toast(error, true); return; }
    if (!ed.items.length) {
      if (!getTotal()) { toast("Cargá los productos o el total", true); return; }
      return guardar();   // sin detalle no hay nada que revisar en la lista
    }
    try {
      const r = await api("POST", "/api/facturas/previsualizar", cuerpo());
      const prov = cacheProveedores.find((p) => p.id == provSel.value);
      const cambios = r.lineas.filter((a) => a.accion !== "sin_cambios");
      previa.innerHTML = `
        <div class="card" style="padding:12px">
          <h3 style="margin-bottom:6px">Al guardar · total ${money(r.total)}${r.descuento ? ` <span class="muted">(${money(r.subtotal)} − ${r.descuento_tipo === "%" ? `${String(r.descuento_valor).replace(".", ",")}% = ` : ""}${money(r.descuento)} de descuento)</span>` : ""}</h3>
          <p class="muted" style="margin-top:0">En la lista de <strong>${esc(prov?.nombre || "")}</strong>:
            ${r.nuevos} producto(s) nuevo(s), ${r.actualizados} con precio actualizado,
            ${r.lineas.length - cambios.length} sin cambios.</p>
          ${cambios.length ? `<table class="tabla-densa"><thead><tr><th>Línea</th><th>Producto</th><th>Código</th><th></th><th class="right" data-corto="P. lista">Precio en la lista</th><th class="right" data-corto="P. nuevo">Precio nuevo</th></tr></thead>
            <tbody>${cambios.map((a) => `<tr><td>${a.linea}</td><td>${esc(a.descripcion)}</td><td class="codigo">${esc(a.codigo || "—")}</td>
              <td><span class="badge ${ACCION_LISTA[a.accion][0]}">${ACCION_LISTA[a.accion][1]}</span></td>
              <td class="right">${a.precio_anterior == null ? "—" : money(a.precio_anterior)}</td><td class="right">${money(a.precio_nuevo)}</td></tr>`).join("")}</tbody></table>`
            : `<div class="muted">No cambia nada en la lista.</div>`}
        </div>`;
      btnRevisar.classList.add("hidden");
      btnConfirmar.classList.remove("hidden");
    } catch (e) { toast(e.message, true); }
  };
  btnConfirmar.onclick = guardar;
  invalidar();
}

// Simulación del pago mientras se escribe (a qué facturas iría y lo que queda a favor)
function simuladorPago(caja, params, facturaId = null) {
  let timer, pedido = 0;
  return (monto) => {
    clearTimeout(timer);
    if (!(monto > 0) || !params()) { caja.innerHTML = ""; return; }
    timer = setTimeout(async () => {
      const este = ++pedido;
      try {
        const r = await apiGet(`/api/pagos/simular?monto=${monto}&${params()}`);
        if (este === pedido && caja.isConnected) caja.innerHTML = aplicaHTML(r, facturaId);
      } catch (e) { /* sin simulación */ }
    }, 250);
  };
}

// Pago a una factura: efectivo, transferencia o mixto (con centavos, como las facturas).
// Si es más que el saldo, cubre la factura y el sobrante sigue como un pago al proveedor.
function formPago(factura) {
  const saldo = Math.max(0, Math.round((factura.total - pagadoDe(factura)) * 100) / 100);
  const prov = cacheProveedores.find((p) => p.id === factura.proveedor_id);
  openModal("Registrar pago", `
    <p class="muted">${esc(prov?.nombre || "")} · factura #${factura.id} del ${diaAR(factura.fecha_emision)} · saldo <strong>${money(saldo)}</strong></p>
    <div class="field"><label>Monto *</label><input id="pg-monto" ${CAMPO_DECIMAL} value="${saldo ? String(saldo).replace(".", ",") : ""}" style="width:190px" /></div>
    ${bloquePagoHTML("pg", { enteros: false, formas: FORMAS_PROVEEDORES })}
    ${camposFechaHoraHTML("pg", { etiqueta: "Fecha del pago" })}
    <div id="pg-aplica"></div>
    <div style="text-align:right; margin-top:8px"><button class="btn accent" id="pg-guardar" data-principal>Registrar</button></div>
  `);
  const montoPg = document.getElementById("pg-monto");
  const simular = simuladorPago(document.getElementById("pg-aplica"), () => `factura_id=${factura.id}`, factura.id);
  // solo se muestra el reparto si sobra (si no, es «esta factura»)
  const alCambiar = (m) => { if (m > saldo + 0.005) simular(m); else { simular(0); } };
  const pago = wireBloquePago("pg", montoPg, { enteros: false, formas: FORMAS_PROVEEDORES, onChange: alCambiar });
  const btnPg = document.getElementById("pg-guardar");
  btnPg.onclick = () => guardando(btnPg, async () => {
    const m = pago.getMonto();
    if (m <= 0) { toast(pago.esMixto() ? "Escribí cuánto va por cada forma de pago" : "Monto obligatorio", true); return; }
    try {
      const r = await api("POST", "/api/pagos", { factura_id: factura.id, ...pago.payload("tipo"), ...leerFechaHora("pg") });
      const otras = r.aplicaciones.length - 1;
      const extra = otras > 0 ? ` · el sobrante se aplicó a ${otras === 1 ? "otra factura" : `otras ${otras} facturas`}` : "";
      closeModal();
      avisarGuardado(`Pago registrado${extra}${r.sin_aplicar > 0.005 ? ` · ${money(r.sin_aplicar)} a favor` : ""}`, r);
      navegar("facturas");
    } catch (e) { toast(e.message, true); }
  });
  alCambiar(pago.getMonto());
  montoPg.focus(); montoPg.select();
}

// Pagar a proveedor ("a cuenta", sin elegir factura): se aplica a sus facturas pendientes
// de la más vieja a la más nueva; lo que sobra queda a favor para las próximas.
function formPagoProveedor(proveedorId = null, alTerminar = null) {
  openModal("Pagar a proveedor", `
    <p class="muted" style="margin-top:0">Sin elegir factura: se aplica a sus facturas pendientes de la más vieja a la más nueva.
      Si sobra, queda <strong>a favor</strong> del proveedor para las próximas facturas.</p>
    <div class="field"><label>Proveedor *</label><div id="pp-prov"></div></div>
    <div id="pp-info" class="pp-info"></div>
    <div class="field"><label>Monto *</label><input id="pp-monto" ${CAMPO_DECIMAL} style="width:190px" /></div>
    ${bloquePagoHTML("pp", { enteros: false, formas: FORMAS_PROVEEDORES })}
    ${camposFechaHoraHTML("pp", { etiqueta: "Fecha del pago" })}
    <div id="pp-aplica"></div>
    <div style="text-align:right; margin-top:8px"><button class="btn accent" id="pp-guardar" data-principal>Registrar pago</button></div>
  `);
  const monto = document.getElementById("pp-monto");
  const info = document.getElementById("pp-info");
  let deudaProv = null;
  const selProv = crearFiltroProveedor(document.getElementById("pp-prov"), {
    elegido: proveedorId, todos: false,
    onChange: () => { cargarInfo(); simular(pago.getMonto()); },
  });
  const simular = simuladorPago(document.getElementById("pp-aplica"), () => (selProv.id() != null ? `proveedor_id=${selProv.id()}` : ""));
  const pago = wireBloquePago("pp", monto, { enteros: false, formas: FORMAS_PROVEEDORES, onChange: (m) => simular(m) });
  const cargarInfo = async () => {
    const id = selProv.id();
    if (id == null) { info.innerHTML = ""; return; }
    const r = await apiGet(`/api/facturas/deuda-por-proveedor?proveedor_id=${id}`);
    if (selProv.id() !== id) return;
    deudaProv = r.proveedores[0] || { saldo: 0, facturas_pendientes: 0, saldo_a_favor: 0 };
    info.innerHTML = deudaProv.saldo > 0
      ? `Le debés <strong>${money(deudaProv.saldo)}</strong> en ${plural(deudaProv.facturas_pendientes, "factura", "facturas")}
         <a href="#" id="pp-todo">pagar todo</a>`
      : `No le debés nada${deudaProv.saldo_a_favor > 0.005 ? ` · ya tiene <span class="a-favor">${money(deudaProv.saldo_a_favor)} a favor</span>` : ""}: lo que pagues queda a favor.`;
    const todo = document.getElementById("pp-todo");
    if (todo) todo.onclick = (e) => { e.preventDefault(); pago.setPago("efectivo", deudaProv.saldo); monto.value = String(deudaProv.saldo).replace(".", ","); simular(pago.getMonto()); monto.focus(); };
  };
  const btn = document.getElementById("pp-guardar");
  btn.onclick = () => guardando(btn, async () => {
    if (selProv.id() == null) { toast("Elegí el proveedor", true); selProv.focus(); return; }
    const m = pago.getMonto();
    if (m <= 0) { toast(pago.esMixto() ? "Escribí cuánto va por cada forma de pago" : "Monto obligatorio", true); monto.focus(); return; }
    try {
      const r = await api("POST", "/api/pagos", { proveedor_id: selProv.id(), ...pago.payload("tipo"), ...leerFechaHora("pp") });
      closeModal();
      const a = r.aplicaciones.length ? ` · aplicado a ${plural(r.aplicaciones.length, "factura", "facturas")}` : "";
      avisarGuardado(`Pago de ${money(r.monto)} registrado${a}${r.sin_aplicar > 0.005 ? ` · ${money(r.sin_aplicar)} a favor` : ""}`, r);
      (alTerminar || (() => navegar("facturas")))();
    } catch (e) { toast(e.message, true); }
  });
  cargarInfo();
  if (proveedorId != null) monto.focus(); else selProv.focus();
}

// ============================================================
//  VISTA: HISTORIAL DE PAGOS (los pagos cargados en Facturas y pagos)
// ============================================================
views.historialPagos = async function () {
  await recargarCaches();
  content.innerHTML = `
    <h2 class="view-title">💸 Historial de pagos a proveedores</h2>
    <div class="card"><div class="inline" style="align-items:flex-end">
      <div class="field" style="flex:2"><label>Proveedor</label><select id="hp-prov">${opcionesProveedores("", "Todos")}</select></div>
      <div class="field"><label>Desde</label><input id="hp-desde" type="date" /></div>
      <div class="field"><label>Hasta</label><input id="hp-hasta" type="date" /></div>
      <div class="field" style="flex:0 0 auto"><button class="btn ghost" id="hp-limpiar">Limpiar</button></div>
    </div></div>
    <div class="card"><div class="stat-grid" id="hp-totales"></div></div>
    <div class="card"><table class="tabla-tarjetas">
      <thead><tr><th>Fecha</th><th>Proveedor</th><th data-corto="Pago">Forma de pago</th><th>A qué</th><th>Aplicado a</th><th class="right">Monto</th><th></th></tr></thead>
      <tbody id="hp-filas"></tbody>
    </table></div>
  `;
  const cargar = async () => {
    const q = new URLSearchParams();
    if (val("hp-prov")) q.set("proveedor_id", val("hp-prov"));
    if (val("hp-desde")) q.set("desde", val("hp-desde"));
    if (val("hp-hasta")) q.set("hasta", val("hp-hasta"));
    const r = await apiGet("/api/pagos/historial?" + q);
    document.getElementById("hp-totales").innerHTML = `
      <div class="stat"><div class="label">Total pagado (filtro)</div><div class="value">${money(r.total)}</div><div class="sub">${r.cantidad} pago(s)</div></div>
      <div class="stat"><div class="label">Efectivo</div><div class="value">${money(r.efectivo)}</div></div>
      <div class="stat"><div class="label">Transferencia</div><div class="value">${money(r.transferencia)}</div></div>`;
    document.getElementById("hp-filas").innerHTML = r.pagos.length ? r.pagos.map((p) => `
      <tr><td>${fechaHoraHTML(p.fecha)}${cargadoEl(p.fecha, p.registrada_en) ? `<div class="muted" style="font-size:.75rem">${cargadoEl(p.fecha, p.registrada_en)}</div>` : ""}</td>
      <td>${esc(p.proveedor.nombre)}</td><td>${formaPagoHTML(p)}</td>
      <td>${p.factura ? `Factura #${p.factura.id} · ${diaAR(p.factura.fecha_emision)}` : `<span class="badge blue">Al proveedor</span>`}</td>
      <td class="aplicado-a">${aplicadoAHTML(p)}</td>
      <td class="right"><strong>${money(p.monto)}</strong></td>
      <td class="right acciones-tabla"><button class="icon-btn" data-edit-pago="${p.id}" title="Editar o borrar el pago">✎</button></td></tr>`).join("")
      : `<tr><td colspan="7" class="empty">No hay pagos con ese filtro.</td></tr>`;
    document.querySelectorAll("[data-edit-pago]").forEach((b) => b.onclick = () => formEditarPago(r.pagos.find((x) => x.id == b.dataset.editPago), cargar));
  };
  ["hp-prov", "hp-desde", "hp-hasta"].forEach((id) => document.getElementById(id).onchange = cargar);
  document.getElementById("hp-limpiar").onclick = () => {
    ["hp-prov", "hp-desde", "hp-hasta"].forEach((id) => { document.getElementById(id).value = ""; });
    cargar();
  };
  await cargar();
};

// Corregir un pago a proveedor: monto, forma y el día/hora en que se pagó; o borrarlo
function formEditarPago(p, alTerminar) {
  openModal("Editar pago", `
    <div class="field"><label>Monto *</label><input id="pe-monto" ${CAMPO_DECIMAL} value="${String(p.monto).replace(".", ",")}" style="width:190px" /></div>
    ${bloquePagoHTML("pe", { enteros: false, formas: FORMAS_PROVEEDORES })}
    ${camposFechaHoraHTML("pe", { dia: isoLocal(new Date(p.fecha)), hora: horaCorta(p.fecha), etiqueta: "Fecha del pago" })}
    ${p.registrada_en ? `<p class="aclaracion">Cargado el ${fechaDia(p.registrada_en)} ${horaCorta(p.registrada_en)}.</p>` : ""}
    <div style="text-align:right; margin-top:8px"><button class="btn ghost" id="pe-borrar">🗑 Borrar pago</button>
      <button class="btn accent" id="pe-guardar" data-principal>Guardar cambios</button></div>
    <p class="aclaracion">Al guardar, lo que este pago tenía aplicado se rehace con el monto nuevo (de la factura más vieja a la más nueva).</p>`);
  const monto = document.getElementById("pe-monto");
  const pago = wireBloquePago("pe", monto, { enteros: false, formas: FORMAS_PROVEEDORES });
  pago.setPago(p.tipo, p.monto, { efectivo: p.monto_efectivo || 0, transferencia: p.monto_transferencia || 0 });
  const btn = document.getElementById("pe-guardar");
  btn.onclick = () => guardando(btn, async () => {
    if (pago.getMonto() <= 0) { toast("Monto obligatorio", true); return; }
    try {
      const r = await api("PUT", `/api/pagos/${p.id}`, { ...pago.payload("tipo"), ...leerFechaHora("pe") });
      closeModal(); avisarGuardado("Pago actualizado ✓", r); alTerminar();
    } catch (e) { toast(e.message, true); }
  });
  document.getElementById("pe-borrar").onclick = async () => {
    if (!confirm(`¿Borrar este pago de ${money(p.monto)}?\n\nLas facturas a las que se aplicó vuelven a deber ese monto.`)) return;
    try { const r = await api("DELETE", `/api/pagos/${p.id}`); closeModal(); avisarGuardado("Pago borrado", r); alTerminar(); }
    catch (e) { toast(e.message, true); }
  };
}

// ============================================================
//  VISTA: PRECIOS DE VENTA (listas propias del negocio, al público)
//  Lista -> bloques (tablas) -> columnas (medidas) x filas (piezas).
//  Celda vacía = esa medida no existe ("—"). Precio 0 = "a definir".
//  Modo lectura por defecto; "✎ Editar" habilita los cambios (se guardan solos).
// ============================================================
const pvEstado = { listas: [], actualId: null, lista: null, edicion: false };
const precioVenta = (n) => `<span class="pv-signo">$&nbsp;</span>` + Number(n).toLocaleString("es-AR",
  Number.isInteger(Number(n)) ? { maximumFractionDigits: 0 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const precioParaEditar = (n) => (n == null ? "" : String(n).replace(".", ","));
const preciosDeFila = (f) => Object.values(f.celdas).filter((c) => c.precio != null).length;
const preciosDeBloque = (b) => b.filas.reduce((s, f) => s + preciosDeFila(f), 0);
const preciosDeColumna = (b, colId) => b.filas.filter((f) => f.celdas[colId]?.precio != null).length;
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// Pide un texto en el modal. Devuelve una promesa con el texto (o null si se cancela).
function pedirTexto(titulo, valor = "", { etiqueta = "", ayuda = "", vacioPermitido = false } = {}) {
  return new Promise((resolve) => {
    openModal(titulo, `
      <div class="field"><label>${esc(etiqueta)}</label><input id="pt-valor" value="${esc(valor)}" autocomplete="off" /></div>
      ${ayuda ? `<p class="muted" style="margin-top:0">${ayuda}</p>` : ""}
      <div style="text-align:right"><button class="btn ghost" id="pt-cancelar">Cancelar</button>
        <button class="btn accent" id="pt-ok">Guardar</button></div>`);
    const inp = document.getElementById("pt-valor");
    const ok = () => {
      const v = inp.value.trim();
      if (!v && !vacioPermitido) { toast("No puede quedar vacío", true); return; }
      closeModal(); resolve(v);
    };
    document.getElementById("pt-ok").onclick = ok;
    document.getElementById("pt-cancelar").onclick = () => { closeModal(); resolve(null); };
    inp.onkeydown = (e) => { if (e.key === "Escape") { e.preventDefault(); closeModal(); resolve(null); } };
    inp.focus(); inp.select();
  });
}

views.preciosVenta = async function () {
  pvEstado.edicion = false;
  content.innerHTML = `
    <div class="pv-tabs"><span class="pv-tabs-titulo">🏷️ Precios de venta</span><span id="pv-tabs" class="pv-tabs-lista"></span></div>
    <div id="pv-lista"></div>
  `;
  pvEstado.listas = await apiGet("/api/precios-venta");
  if (!pvEstado.listas.length) {
    pintarPestanasPV();
    document.getElementById("pv-lista").innerHTML = `<div class="card empty">Todavía no hay listas de precios de venta.
      Creá una con «+ Nueva lista» o cargalas con <code>python seed_precios_venta.py</code>.</div>`;
    return;
  }
  if (!pvEstado.listas.some((l) => l.id === pvEstado.actualId)) pvEstado.actualId = pvEstado.listas[0].id;
  pintarPestanasPV();
  await cargarListaPV(pvEstado.actualId);
};

function pintarPestanasPV() {
  const tabs = document.getElementById("pv-tabs");
  tabs.innerHTML = pvEstado.listas.map((l) =>
    `<button class="pv-tab ${l.id === pvEstado.actualId ? "activa" : ""}" data-lista="${l.id}">${esc(l.nombre)}</button>`).join("") +
    `<button class="pv-tab pv-tab-nueva" id="pv-nueva" title="Crear una lista nueva">+ Nueva lista</button>`;
  tabs.querySelectorAll("[data-lista]").forEach((b) => b.onclick = () => {
    pvEstado.actualId = +b.dataset.lista;
    pintarPestanasPV();
    cargarListaPV(pvEstado.actualId);
  });
  document.getElementById("pv-nueva").onclick = nuevaListaPV;
  // en el celular las pestañas se desplazan: que la elegida quede a la vista
  const activa = tabs.querySelector(".pv-tab.activa");
  if (activa) activa.scrollIntoView({ block: "nearest", inline: "nearest" });
}

// + Nueva lista: nombre obligatorio y sin repetir (sin importar mayúsculas); queda seleccionada
async function nuevaListaPV() {
  const nombre = await pedirTexto("Nueva lista de precios", "", { etiqueta: "Nombre de la lista",
    ayuda: "Ej: Termofusión, Cloacal... Se crea vacía: después le agregás los bloques." });
  if (nombre == null) return;
  if (pvEstado.listas.some((l) => normTexto(l.nombre) === normTexto(nombre))) { toast(`Ya hay una lista que se llama «${nombre}»`, true); return; }
  try {
    const lista = await api("POST", "/api/precios-venta", { nombre });
    pvEstado.listas = await apiGet("/api/precios-venta");
    pvEstado.actualId = lista.id;
    pvEstado.lista = lista;
    pintarPestanasPV();
    pintarListaPV();
    toast(`Lista «${lista.nombre}» creada ✓`);
  } catch (e) { toast(e.message, true); }
}
async function renombrarListaPV() {
  const L = pvEstado.lista;
  const nombre = await pedirTexto("Renombrar lista", L.nombre, { etiqueta: "Nombre de la lista" });
  if (nombre == null || nombre === L.nombre) { pintarListaPV(); return; }
  try {
    const lista = await api("PUT", `/api/precios-venta/${L.id}`, { nombre });
    pvEstado.listas.find((l) => l.id === L.id).nombre = lista.nombre;
    pintarPestanasPV();
    aplicarListaPV(lista, "Lista renombrada ✓");
  } catch (e) { toast(e.message, true); }
}
async function moverListaPV(direccion) {
  try {
    pvEstado.listas = await api("POST", `/api/precios-venta/${pvEstado.lista.id}/mover`, { direccion });
    pintarPestanasPV();
    pintarListaPV();
  } catch (e) { toast(e.message, true); }
}
// Borrar: confirmación fuerte (escribir el nombre), diciendo cuántos precios se pierden
async function borrarListaVaciaPV(L) {
  if (!confirm(`¿Borrar la lista «${L.nombre}»?\n\nEstá vacía (no tiene precios cargados). No se puede deshacer.`)) return;
  try {
    await api("DELETE", `/api/precios-venta/${L.id}?confirmar=${encodeURIComponent(L.nombre)}`);
    toast(`Lista «${L.nombre}» borrada`);
    pvEstado.actualId = null;
    pvEstado.edicion = false;
    views.preciosVenta();
  } catch (e) { toast(e.message, true); }
}
// Borrar: una lista vacía, con una confirmación común; una con precios, escribiendo su
// nombre (confirmación fuerte) y diciendo cuántos precios se pierden
function borrarListaPV() {
  const L = pvEstado.lista;
  const precios = L.bloques.reduce((s, b) => s + preciosDeBloque(b), 0);
  if (!precios) { borrarListaVaciaPV(L); return; }
  openModal("Borrar lista", `
    <p>Vas a borrar la lista <strong>${esc(L.nombre)}</strong> con
      <strong>${plural(L.bloques.length, "bloque", "bloques")}</strong> y <strong>${plural(precios, "precio", "precios")}</strong>.
      <span class="neg">No se puede deshacer.</span></p>
    <div class="field"><label>Para confirmar, escribí el nombre de la lista: <strong>${esc(L.nombre)}</strong></label>
      <input id="pvb-nombre" autocomplete="off" /></div>
    <div style="text-align:right"><button class="btn ghost" id="pvb-cancelar">Cancelar</button>
      <button class="btn red" id="pvb-borrar" disabled>Borrar la lista</button></div>`);
  const inp = document.getElementById("pvb-nombre");
  const btn = document.getElementById("pvb-borrar");
  inp.oninput = () => { btn.disabled = normTexto(inp.value.trim()) !== normTexto(L.nombre); };
  inp.focus();
  document.getElementById("pvb-cancelar").onclick = closeModal;
  const borrar = () => btn.disabled || guardando(btn, async () => {   // (el nombre escrito tiene que coincidir)
    try {
      const r = await api("DELETE", `/api/precios-venta/${L.id}?confirmar=${encodeURIComponent(inp.value.trim())}`);
      closeModal();
      toast(`Lista «${L.nombre}» borrada (${plural(r.precios_borrados, "precio", "precios")})`);
      pvEstado.actualId = null;
      pvEstado.edicion = false;
      views.preciosVenta();
    } catch (e) { toast(e.message, true); }
  });
  btn.onclick = borrar;
  inp.dataset.sinEnter = "";   // Enter nunca confirma un borrado: hay que tocar el botón
}

async function cargarListaPV(id) {
  pvEstado.lista = await apiGet(`/api/precios-venta/${id}`);
  pintarListaPV();
}

// Contenido de una celda de precio (lectura)
function celdaHTML(c) {
  if (!c || c.precio == null) return `<span class="pv-vacia">—</span>`;
  const nota = c.nota ? ` <span class="pv-nota-marca" title="${esc(c.nota)}">*</span>` : "";
  if (c.precio === 0) return `<span class="badge amber">a definir</span>${nota}`;
  return precioVenta(c.precio) + nota;
}

const normTexto = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function pintarListaPV() {
  const L = pvEstado.lista;
  const ed = pvEstado.edicion;
  const cont = document.getElementById("pv-lista");
  const tieneVarios = L.bloques.some((b) => normTexto(b.titulo) === "varios");

  const encabezado = `
    <div class="card pv-barra ${ed ? "editando" : ""}">
      <div class="pv-barra-fila">
        <div class="pv-actualizada"><span class="muted">${esc(L.nombre)} · Última actualización:</span>
          <strong id="pv-actualizada">${L.actualizada ? fechaLarga(L.actualizada) : "—"}</strong>
          <span id="pv-guardado" class="pv-guardado"></span></div>
        <div class="pv-barra-botones">
          ${ed ? (() => {
            const i = pvEstado.listas.findIndex((l) => l.id === L.id);
            return `<span class="pv-lista-acc">
              <button class="btn ghost sm" id="pv-lista-ren" title="Cambiarle el nombre a la lista">✎ Renombrar</button>
              <button class="btn ghost sm" id="pv-lista-izq" title="Mover la pestaña a la izquierda" ${i <= 0 ? "disabled" : ""}>←</button>
              <button class="btn ghost sm" id="pv-lista-der" title="Mover la pestaña a la derecha" ${i >= pvEstado.listas.length - 1 ? "disabled" : ""}>→</button></span>
              <button class="btn ghost sm" id="pv-nota-lista">📝 Nota de la lista</button>`;
          })() : ""}
          <button class="btn ghost sm" id="pv-lista-del" title="Borrar esta lista entera">🗑 Borrar lista</button>
          <button class="btn ${ed ? "green" : "accent"} pv-btn-editar" id="pv-editar">${ed ? "✓ Terminar edición" : "✎ Editar"}</button></div>
      </div>
      ${L.nota ? `<div class="muted" style="margin-top:8px">📝 ${esc(L.nota)}</div>` : ""}
      ${ed ? `<div class="pv-ayuda">Modo edición: clic en un precio para cambiarlo (Enter guarda y baja, Tab pasa a la siguiente, Esc cancela).
        Se aceptan 1700, 1.700 y 1700,50. Vacío = esa medida no existe; 0 = a definir.</div>` : ""}
    </div>`;

  let cuerpo;
  if (!L.bloques.length) {
    cuerpo = `<div class="card empty pv-vacia-lista">
      <p><strong>Todavía no hay lista cargada.</strong></p>
      <p class="muted">${L.clave_seed ? `Podés armarla a mano o, cuando llegue el Excel, cargarla con <code>python seed_precios_venta.py</code>.`
        : "Armala a mano: empezá por el primer bloque (una tabla con sus columnas) o por un bloque «Varios» con un solo precio por pieza."}</p>
      <button class="btn accent" data-accion="nuevo-bloque">+ Crear el primer bloque</button>
      <button class="btn ghost" data-accion="varios">+ Bloque "Varios"</button></div>`;
  } else {
    const bloques = L.bloques.map((b, bi) => {
      const filas = b.filas;
      const nCols = b.columnas.length;
      return `
      <div class="card pv-bloque">
        <div class="pv-bloque-titulo">
          <h3>${esc(b.titulo)}</h3>
          ${ed ? `<div class="pv-acciones">
            <button class="icon-btn" data-bloque-ren="${b.id}" title="Renombrar">✎</button>
            <button class="icon-btn" data-bloque-mover="${b.id}" data-dir="arriba" title="Subir" ${bi === 0 ? "disabled" : ""}>↑</button>
            <button class="icon-btn" data-bloque-mover="${b.id}" data-dir="abajo" title="Bajar" ${bi === L.bloques.length - 1 ? "disabled" : ""}>↓</button>
            <button class="icon-btn" data-bloque-del="${b.id}" title="Borrar bloque">🗑</button>
            <button class="btn sm ghost" data-col-nueva="${b.id}">+ Columna</button>
            <button class="btn sm accent" data-fila-nueva="${b.id}">+ Fila</button></div>` : ""}
        </div>
        <table class="pv-tabla">
          <thead>
            ${b.encabezado_columnas ? `<tr><th></th><th colspan="${nCols}" class="pv-enc">${esc(b.encabezado_columnas)}</th></tr>` : ""}
            <tr><th class="pv-col-nombre"></th>${b.columnas.map((c) => `
              <th class="right">${esc(c.titulo)}${ed ? `<span class="pv-col-acc">
                <button class="icon-btn" data-col-ren="${c.id}" title="Renombrar columna">✎</button>
                <button class="icon-btn" data-col-del="${c.id}" data-bloque="${b.id}" title="Borrar columna">🗑</button></span>` : ""}</th>`).join("")}</tr>
          </thead>
          <tbody>${filas.length ? filas.map((f) => {
            const fi = b.filas.indexOf(f);
            return `<tr data-fila="${f.id}">
              <td class="pv-col-nombre"><span class="pv-pieza">${esc(f.nombre)}</span>
                ${f.nota ? `<div class="pv-nota">${esc(f.nota)}</div>` : ""}
                ${ed ? `<span class="pv-acciones-fila">
                  <button class="icon-btn" data-fila-mover="${f.id}" data-dir="arriba" title="Subir" ${fi === 0 ? "disabled" : ""}>↑</button>
                  <button class="icon-btn" data-fila-mover="${f.id}" data-dir="abajo" title="Bajar" ${fi === b.filas.length - 1 ? "disabled" : ""}>↓</button>
                  <button class="icon-btn" data-fila-ren="${f.id}" title="Renombrar">✎</button>
                  <button class="icon-btn" data-fila-nota="${f.id}" title="Nota">📝</button>
                  <button class="icon-btn" data-fila-del="${f.id}" title="Borrar fila">🗑</button></span>` : ""}</td>
              ${b.columnas.map((c) => `<td class="right pv-precio ${ed ? "editable" : ""}" data-fila="${f.id}" data-col="${c.id}" data-bloque="${b.id}">${celdaHTML(f.celdas[c.id])}${ed ? `<button class="pv-nota-celda" title="Nota de esta celda">📝</button>` : ""}</td>`).join("")}
            </tr>`;
          }).join("") : `<tr><td colspan="${nCols + 1}" class="empty">Sin filas.${ed ? " Usá «+ Fila»." : ""}</td></tr>`}</tbody>
        </table>
      </div>`;
    }).join("");
    cuerpo = bloques;
    if (ed) cuerpo += `<div class="card" style="text-align:center">
      <button class="btn accent" data-accion="nuevo-bloque">+ Bloque nuevo</button>
      ${tieneVarios ? "" : `<button class="btn ghost" data-accion="varios">+ Bloque "Varios"</button>`}</div>`;
  }
  cont.innerHTML = encabezado + cuerpo;
  const barra = cont.querySelector(".pv-barra");
  content.style.setProperty("--pv-barra-alto", barra.offsetHeight + "px");
  bindListaPV();
  const on = (id, fn) => { const b = document.getElementById(id); if (b) b.onclick = fn; };
  on("pv-lista-ren", renombrarListaPV);
  on("pv-lista-izq", () => moverListaPV("izquierda"));
  on("pv-lista-der", () => moverListaPV("derecha"));
  on("pv-lista-del", borrarListaPV);
}

// Aplica la lista que devuelve la API después de un cambio de estructura
function aplicarListaPV(lista, aviso) {
  pvEstado.lista = lista;
  const resumen = pvEstado.listas.find((l) => l.id === lista.id);
  if (resumen) resumen.actualizada = lista.actualizada;
  pintarListaPV();
  if (aviso) toast(aviso);
}
const accionPV = async (fn, aviso) => {
  try { aplicarListaPV(await fn(), aviso); } catch (e) { toast(e.message, true); }
};

function marcarGuardadoPV(actualizada) {
  pvEstado.lista.actualizada = actualizada;
  document.getElementById("pv-actualizada").textContent = fechaLarga(actualizada);
  const g = document.getElementById("pv-guardado");
  g.textContent = "✓ guardado";
  g.classList.add("visible");
  clearTimeout(marcarGuardadoPV.timer);
  marcarGuardadoPV.timer = setTimeout(() => g.classList.remove("visible"), 1500);
}

function bindListaPV() {
  const L = pvEstado.lista;
  const cont = document.getElementById("pv-lista");
  const bloque = (id) => L.bloques.find((b) => b.id == id);
  const fila = (id) => L.bloques.flatMap((b) => b.filas).find((f) => f.id == id);
  const columna = (id) => L.bloques.flatMap((b) => b.columnas).find((c) => c.id == id);
  const on = (sel, fn) => cont.querySelectorAll(sel).forEach((el) => el.onclick = (e) => { e.stopPropagation(); fn(el); });

  document.getElementById("pv-editar").onclick = () => { pvEstado.edicion = !pvEstado.edicion; pintarListaPV(); };
  const notaLista = document.getElementById("pv-nota-lista");
  if (notaLista) notaLista.onclick = async () => {
    const v = await pedirTexto(`Nota de la lista ${L.nombre}`, L.nota || "", { etiqueta: "Nota (vacía = sin nota)", vacioPermitido: true });
    if (v !== null) accionPV(() => api("PUT", `/api/precios-venta/${L.id}`, { nota: v }), "Nota guardada");
  };

  // Lista vacía / pie: bloques nuevos
  on('[data-accion="nuevo-bloque"]', () => formBloquePV());
  on('[data-accion="varios"]', () => { pvEstado.edicion = true; accionPV(() => api("POST", `/api/precios-venta/${L.id}/varios`), 'Bloque "Varios" creado'); });
  if (!pvEstado.edicion) return;

  // Bloques
  on("[data-bloque-ren]", (el) => formBloquePV(bloque(el.dataset.bloqueRen)));
  on("[data-bloque-mover]", (el) => accionPV(() => api("POST", `/api/precios-venta/bloques/${el.dataset.bloqueMover}/mover`, { direccion: el.dataset.dir })));
  on("[data-bloque-del]", (el) => {
    const b = bloque(el.dataset.bloqueDel);
    const n = preciosDeBloque(b);
    if (!confirm(`¿Borrar el bloque «${b.titulo}» con sus ${plural(b.filas.length, "fila", "filas")}?\nSe pierden ${plural(n, "precio", "precios")}.`)) return;
    accionPV(() => api("DELETE", `/api/precios-venta/bloques/${b.id}`), `Bloque borrado (${plural(n, "precio", "precios")})`);
  });
  // Columnas
  on("[data-col-nueva]", async (el) => {
    const t = await pedirTexto("Columna nueva", "", { etiqueta: "Título de la columna", ayuda: "Ej: 160, 1 ½, 25 x 20, largo." });
    if (t) accionPV(() => api("POST", `/api/precios-venta/bloques/${el.dataset.colNueva}/columnas`, { titulo: t }), "Columna agregada");
  });
  on("[data-col-ren]", async (el) => {
    const c = columna(el.dataset.colRen);
    const t = await pedirTexto("Renombrar columna", c.titulo, { etiqueta: "Título de la columna" });
    if (t && t !== c.titulo) accionPV(() => api("PUT", `/api/precios-venta/columnas/${c.id}`, { titulo: t }), "Columna renombrada");
  });
  on("[data-col-del]", (el) => {
    const c = columna(el.dataset.colDel);
    const n = preciosDeColumna(bloque(el.dataset.bloque), c.id);
    if (!confirm(`¿Borrar la columna «${c.titulo}»?\nSe pierden ${plural(n, "precio", "precios")}.`)) return;
    accionPV(() => api("DELETE", `/api/precios-venta/columnas/${c.id}`), `Columna borrada (${plural(n, "precio", "precios")})`);
  });
  // Filas
  on("[data-fila-nueva]", async (el) => {
    const t = await pedirTexto("Fila nueva", "", { etiqueta: "Pieza", ayuda: "Ej: Codo HH, Portarreja 20x20." });
    if (t) accionPV(() => api("POST", `/api/precios-venta/bloques/${el.dataset.filaNueva}/filas`, { nombre: t }), "Fila agregada");
  });
  on("[data-fila-mover]", (el) => accionPV(() => api("POST", `/api/precios-venta/filas/${el.dataset.filaMover}/mover`, { direccion: el.dataset.dir })));
  on("[data-fila-ren]", async (el) => {
    const f = fila(el.dataset.filaRen);
    const t = await pedirTexto("Renombrar pieza", f.nombre, { etiqueta: "Pieza" });
    if (t && t !== f.nombre) accionPV(() => api("PUT", `/api/precios-venta/filas/${f.id}`, { nombre: t }), "Fila renombrada");
  });
  on("[data-fila-nota]", async (el) => {
    const f = fila(el.dataset.filaNota);
    const t = await pedirTexto(`Nota de «${f.nombre}»`, f.nota || "", { etiqueta: "Nota (vacía = sin nota)", vacioPermitido: true });
    if (t !== null) accionPV(() => api("PUT", `/api/precios-venta/filas/${f.id}`, { nota: t }), "Nota guardada");
  });
  on("[data-fila-del]", (el) => {
    const f = fila(el.dataset.filaDel);
    const n = preciosDeFila(f);
    if (!confirm(`¿Borrar la fila «${f.nombre}»?\nSe pierden ${plural(n, "precio", "precios")}.`)) return;
    accionPV(() => api("DELETE", `/api/precios-venta/filas/${f.id}`), `Fila borrada (${plural(n, "precio", "precios")})`);
  });
  // Celdas: precio (clic) y nota (📝)
  cont.querySelectorAll("td.pv-precio.editable").forEach((td) => {
    td.onclick = () => editarCeldaPV(td);
    td.querySelector(".pv-nota-celda").onclick = async (e) => {
      e.stopPropagation();
      const f = fila(td.dataset.fila);
      const c = f.celdas[td.dataset.col] || {};
      const t = await pedirTexto("Nota de la celda", c.nota || "", { etiqueta: `${f.nombre} · ${columna(td.dataset.col).titulo}`, vacioPermitido: true });
      if (t === null) return;
      guardarCeldaPV(td, c.precio ?? null, { nota: t });
    };
  });
}

// Guarda una celda y actualiza solo esa celda en pantalla. Devuelve true si salió bien.
async function guardarCeldaPV(td, precio, { nota } = {}) {
  const f = pvEstado.lista.bloques.flatMap((b) => b.filas).find((x) => x.id == td.dataset.fila);
  try {
    const body = { fila_id: +td.dataset.fila, columna_id: +td.dataset.col, precio };
    if (nota !== undefined) { body.nota = nota; body.cambiar_nota = true; }
    const r = await api("PUT", "/api/precios-venta/celdas", body);
    if (r.precio == null && !r.nota) delete f.celdas[td.dataset.col];
    else f.celdas[td.dataset.col] = { precio: r.precio, nota: r.nota };
    td.innerHTML = celdaHTML(f.celdas[td.dataset.col]) + `<button class="pv-nota-celda" title="Nota de esta celda">📝</button>`;
    bindListaPV();   // re-engancha los botones de la celda
    marcarGuardadoPV(r.actualizada);
    return true;
  } catch (e) { toast(e.message, true); return false; }
}

// Edición en el lugar: Enter guarda y baja, Tab/Shift+Tab pasan de celda, Esc cancela
function editarCeldaPV(td) {
  if (td.querySelector("input")) return;
  const f = pvEstado.lista.bloques.flatMap((b) => b.filas).find((x) => x.id == td.dataset.fila);
  const actual = f.celdas[td.dataset.col]?.precio ?? null;
  const antes = td.innerHTML;
  td.innerHTML = `<input class="pv-input" value="${esc(precioParaEditar(actual))}" inputmode="decimal" enterkeyhint="done" autocomplete="off" />`;
  const inp = td.querySelector("input");
  inp.focus(); inp.select();
  let listo = false;
  const celdasDelBloque = () => [...document.querySelectorAll(`td.pv-precio.editable[data-bloque="${td.dataset.bloque}"]`)];
  const terminar = async (mover) => {
    if (listo) return;
    listo = true;
    const texto = inp.value.trim();
    const cambio = texto !== precioParaEditar(actual);
    if (cambio) {
      if (!(await guardarCeldaPV(td, texto))) { listo = false; inp.focus(); return; }
    } else td.innerHTML = antes;
    if (!mover) { bindListaPV(); return; }
    // buscar la celda destino (las celdas se re-dibujan: buscarlas por fila/columna)
    const todas = celdasDelBloque();
    const i = todas.findIndex((x) => x.dataset.fila === td.dataset.fila && x.dataset.col === td.dataset.col);
    let destino = null;
    if (mover === "abajo") {
      const fila = td.closest("tr"), col = td.dataset.col;
      let tr = fila.nextElementSibling;
      while (tr && !tr.querySelector(`td[data-col="${col}"]`)) tr = tr.nextElementSibling;
      destino = tr ? tr.querySelector(`td[data-col="${col}"]`) : null;
    } else if (mover === "derecha") destino = todas[i + 1] || null;
    else if (mover === "izquierda") destino = todas[i - 1] || null;
    if (destino) editarCeldaPV(destino);
  };
  inp.onkeydown = (e) => {
    // En la PC, Enter guarda y pasa a la celda de abajo; en el celular, guarda y cierra el teclado
    if (e.key === "Enter") { e.preventDefault(); if (esTactil) { terminar(null); inp.blur(); } else terminar("abajo"); }
    else if (e.key === "Tab") { e.preventDefault(); terminar(e.shiftKey ? "izquierda" : "derecha"); }
    else if (e.key === "Escape") { listo = true; td.innerHTML = antes; bindListaPV(); }
  };
  inp.onblur = () => terminar(null);
  inp.onclick = (e) => e.stopPropagation();
}

// Bloque nuevo (tabla con columnas o simple de un solo precio) o renombrar uno existente
function formBloquePV(b = null) {
  const L = pvEstado.lista;
  openModal(b ? "Editar bloque" : "Bloque nuevo", `
    <div class="field"><label>Título *</label><input id="bq-titulo" value="${esc(b?.titulo || "")}" placeholder="Ej: Accesorios, Reducciones, Caños" /></div>
    <div class="field"><label>Encabezado de las columnas (opcional)</label>
      <input id="bq-enc" value="${esc(b?.encabezado_columnas || "")}" placeholder="Ej: Diámetro (mm), Pulgadas" /></div>
    ${b ? "" : `
    <div class="field"><label>Tipo</label>
      <label class="pv-radio"><input type="radio" name="bq-tipo" value="tabla" checked /> Tabla con columnas (medidas)</label>
      <label class="pv-radio"><input type="radio" name="bq-tipo" value="simple" /> Simple: un solo precio por pieza</label></div>
    <div class="field" id="bq-cols-box"><label>Columnas, separadas por coma</label>
      <input id="bq-cols" placeholder="Ej: 40, 50, 60, 100, 110" /></div>`}
    <div style="text-align:right"><button class="btn accent" id="bq-ok">${b ? "Guardar" : "Crear bloque"}</button></div>
  `);
  if (!b) document.querySelectorAll('[name="bq-tipo"]').forEach((r) => r.onchange = () =>
    document.getElementById("bq-cols-box").classList.toggle("hidden", r.value === "simple" && r.checked));
  document.getElementById("bq-titulo").focus();
  document.getElementById("bq-ok").onclick = async () => {
    const titulo = val("bq-titulo"), enc = val("bq-enc");
    if (!titulo) { toast("Poné un título", true); return; }
    if (b) {
      closeModal();
      return accionPV(() => api("PUT", `/api/precios-venta/bloques/${b.id}`, { titulo, encabezado_columnas: enc }), "Bloque guardado");
    }
    const simple = document.querySelector('[name="bq-tipo"]:checked').value === "simple";
    const columnas = simple ? [] : val("bq-cols").split(",").map((x) => x.trim()).filter(Boolean);
    if (!simple && !columnas.length) { toast("Poné al menos una columna (o elegí «Simple»)", true); return; }
    closeModal();
    pvEstado.edicion = true;
    accionPV(() => api("POST", `/api/precios-venta/${L.id}/bloques`, { titulo, encabezado_columnas: enc, columnas }), "Bloque creado");
  };
}

// ============================================================
//  VISTA: PEDIDOS
// ============================================================
views.pedidos = async function () {
  await recargarCaches();
  const pedidos = await apiGet("/api/pedidos");
  content.innerHTML = `
    <h2 class="view-title">📋 Pedidos a proveedores</h2>
    <div class="card"><div style="text-align:right"><button class="btn accent" id="btn-nuevo">+ Nuevo pedido</button></div></div>
    <div class="card"><table>
      <thead><tr><th>Proveedor</th><th>Fecha</th><th class="center">Items</th><th class="right">Total</th><th class="center">Estado</th><th></th></tr></thead>
      <tbody>${pedidos.length ? pedidos.map((p) => {
        const prov = cacheProveedores.find((x) => x.id === p.proveedor_id);
        return `<tr><td>${esc(prov?.nombre || "?")}</td><td>${p.fecha}</td><td class="center">${p.productos.length}</td>
        <td class="right">${money(p.total)}</td>
        <td class="center"><span class="badge ${p.estado === "recibido" ? "green" : "amber"}">${p.estado}</span></td>
        <td class="right">${p.productos.length ? `<button class="btn sm ghost" data-ver="${p.id}">Ver</button>` : ""}
        ${p.estado === "recibido" ? "" : `<button class="btn sm green" data-recibir="${p.id}">Recibido</button>`}
        <button class="btn sm red" data-del="${p.id}">🗑</button></td></tr>`;
      }).join("") : `<tr><td colspan="6" class="empty">Sin pedidos.</td></tr>`}</tbody>
    </table></div>
  `;
  document.getElementById("btn-nuevo").onclick = () => formPedido();
  content.querySelectorAll("[data-ver]").forEach((b) => b.onclick = () => verPedido(pedidos.find((p) => p.id == b.dataset.ver)));
  content.querySelectorAll("[data-recibir]").forEach((b) => b.onclick = async () => {
    await api("PUT", `/api/pedidos/${b.dataset.recibir}`, { estado: "recibido" }); toast("Pedido recibido"); navegar("pedidos");
  });
  content.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
    if (!confirm("¿Eliminar pedido?")) return;
    await api("DELETE", `/api/pedidos/${b.dataset.del}`); toast("Eliminado"); navegar("pedidos");
  });
};

function verPedido(p) {
  openModal("Pedido #" + p.id, `
    <table><thead><tr><th>Producto</th><th class="center">Cant.</th><th class="right">Precio</th><th class="center">Desc.</th><th class="right" data-corto="Subt.">Subtotal</th></tr></thead>
      <tbody>${p.productos.map((i) => {
        const sub = i.cantidad * i.precio_unitario * (1 - (i.descuento || 0) / 100);
        return `<tr><td>${esc(nombreLinea(i))}</td><td class="center">${i.cantidad}</td>
        <td class="right">${money(i.precio_unitario)}</td><td class="center">${i.descuento ? i.descuento + "%" : "—"}</td>
        <td class="right">${money(sub)}</td></tr>`;
      }).join("")}</tbody></table>
    <div class="right" style="margin-top:12px"><span class="muted">Total</span> <span class="cart-total">${money(p.total)}</span></div>
  `);
}

// Nuevo pedido: se eligen productos del proveedor con descuento por línea y total (puntos 1 y 2)
function formPedido() {
  openModal("Nuevo pedido", `
    <div class="field"><label>Proveedor *</label><select id="pe-prov"><option value="">— Elegí —</option>
      ${cacheProveedores.map((p) => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("")}</select></div>
    <div class="field autocomplete">
      <label>Agregar producto del proveedor</label>
      <input id="pe-buscar" placeholder="Elegí primero un proveedor..." autocomplete="off" disabled />
      <div id="pe-results" class="search-results hidden"></div>
    </div>
    <table class="tabla-tarjetas tabla-lineas">
      <thead><tr><th>Producto</th><th class="col-precio">Precio</th><th class="col-cant">Cant.</th><th class="col-dto">Desc.%</th><th class="right col-sub">Subtotal</th><th class="col-acc"></th></tr></thead>
      <tbody id="pe-carrito"></tbody>
    </table>
    <div id="pe-vacio" class="empty">Sin productos. Buscá arriba para agregar.</div>
    <div class="inline" style="margin-top:10px; align-items:center">
      <div style="flex:0 0 auto"><label>Descuento $ (sobre el total)</label><input id="pe-desc" type="number" inputmode="decimal" min="0" value="0" style="width:170px" /></div>
      <div class="right" style="flex:1"><div class="muted">Total</div><div class="cart-total" id="pe-total">$0,00</div></div>
    </div>
    <div style="text-align:right; margin-top:12px"><button class="btn accent" id="pe-guardar">Crear pedido</button></div>
  `);
  const getDesc = () => Math.max(0, +document.getElementById("pe-desc").value || 0);
  const getTotal = () => Math.max(0, cart.subtotal() - getDesc());
  const actualizar = () => { document.getElementById("pe-total").textContent = money(getTotal()); };
  const cart = crearCarrito(document.getElementById("pe-carrito"), document.getElementById("pe-vacio"), { lineaDescuento: true, onChange: actualizar });
  const provSel = document.getElementById("pe-prov");
  const buscar = document.getElementById("pe-buscar");
  provSel.onchange = () => {
    buscar.disabled = !provSel.value;
    buscar.placeholder = provSel.value ? "Buscar producto..." : "Elegí primero un proveedor...";
    cart.cargar([]);
  };
  bindBuscadorProducto(
    buscar, document.getElementById("pe-results"),
    () => `&proveedor_id=${provSel.value}`,
    (p) => {
      const ex = cart.items.find((i) => i.producto_id === p.id);
      if (ex) ex.cantidad += 1;
      else cart.items.push({ producto_id: p.id, nombre: p.nombre, precio_unitario: p.precio, cantidad: 1, descuento: p.descuento || 0 });
      cart.render();
    }
  );
  document.getElementById("pe-desc").oninput = actualizar;
  actualizar();
  document.getElementById("pe-guardar").onclick = async () => {
    if (!provSel.value) { toast("Elegí un proveedor", true); return; }
    if (!cart.items.length) { toast("Agregá al menos un producto", true); return; }
    try {
      await api("POST", "/api/pedidos", { proveedor_id: +provSel.value, descuento: getDesc(), items: cart.payload() });
      closeModal(); toast("Pedido creado"); navegar("pedidos");
    } catch (e) { toast(e.message, true); }
  };
}

// ============================================================
//  VISTA: MÉTRICAS (caja: vendido y pagado a proveedores)
// ============================================================
views.metricas = async function () {
  const PERIODOS = [["7", "7 días"], ["30", "30 días"], ["60", "60 días"], ["100", "100 días"], ["mes", "Este mes"], ["mes_pasado", "Mes pasado"]];
  if (!PERIODOS.some(([k]) => k === metricasPeriodo)) metricasPeriodo = "7";
  ponerHash("metricas", new URLSearchParams({ periodo: metricasPeriodo }));
  content.innerHTML = `
    <h2 class="view-title">📊 Métricas</h2>
    <div class="card periodo-card">
      <label>Período</label>
      <div class="periodo-botones">${PERIODOS.map(([k, t]) =>
        `<button class="tab ${k === metricasPeriodo ? "active" : ""}" data-periodo="${k}">${t}</button>`).join("")}</div>
    </div>
    <div id="met-analisis"><div class="card empty">Cargando...</div></div>
    <div id="met-general"></div>`;
  content.querySelectorAll("[data-periodo]").forEach((b) => b.onclick = () => { metricasPeriodo = b.dataset.periodo; views.metricas(); });
  const [a, r] = await Promise.all([apiGet(`/api/metricas/analisis?periodo=${metricasPeriodo}`), apiGet("/api/metricas/resumen")]);
  if (!document.getElementById("met-analisis")) return;   // se cambió de pantalla mientras cargaba
  document.getElementById("met-analisis").innerHTML = analisisHTML(a);
  document.getElementById("met-general").innerHTML = metricasGeneralHTML(r);
  pintarCierres(a).catch((e) => toast(e.message, true));
};

// Clase de color para un resultado o una variación (positivo verde, negativo rojo)
const signoClase = (n) => (n > 0 ? "pos" : n < 0 ? "neg" : "");
const conSigno = (n) => (n > 0 ? "+" : "") + pesos(n).replace("$-", "−$");
// "+12% vs. los 7 días anteriores" / "sin datos para comparar"
function variacionHTML(v, comp) {
  if (!comp.hay_datos || v == null) return `<span class="muted">sin datos para comparar</span>`;
  const n = Number(v).toLocaleString("es-AR", { maximumFractionDigits: 1 });
  return `<span class="${signoClase(v)}">${v > 0 ? "+" : ""}${n}%</span> <span class="muted">${esc(comp.vs)}</span>`;
}
// Barras horizontales simples (sin librerías): [{etiqueta, valor, texto, clase}]
function barrasHTML(filas) {
  const max = Math.max(0, ...filas.map((f) => f.valor || 0));
  return `<div class="barras">${filas.map((f) => `
    <div class="barra-etq">${f.etiqueta}</div>
    <div class="barra-pista"><div class="barra ${f.clase || ""}" style="width:${max && f.valor ? Math.max(1.5, f.valor / max * 100) : 0}%"></div></div>
    <div class="barra-valor">${f.texto}</div>`).join("")}</div>`;
}

function analisisHTML(a) {
  const t = a.totales;
  const c = a.comparacion;
  const nada = !t.hay_datos;
  const conIngresos = t.ingresos > 0;   // la columna de ingresos varios, solo si hubo
  const filaResultado = (f, fecha) => `<tr>
      <td class="${fecha.includes("<span") ? "" : "nw"}">${fecha}</td>
      <td class="right">${pesos(f.ventas)}</td><td class="right">${pesos(f.cobros)}</td>
      ${conIngresos ? `<td class="right">${pesos(f.ingresos)}</td>` : ""}
      <td class="right">${pesos(f.pagos)}</td><td class="right">${pesos(f.gastos)}</td>
      <td class="right ${signoClase(f.resultado)}"><strong>${conSigno(f.resultado)}</strong></td></tr>`;
  const encResultado = (primera) => `<thead><tr><th>${primera}</th><th class="right">Ventas</th>
      <th class="right" data-corto="Cobros">Cobros de deudas</th>
      ${conIngresos ? `<th class="right" data-corto="Ingr.">Ingresos varios</th>` : ""}
      <th class="right" data-corto="Pagos">Pagos a proveedores</th><th class="right">Gastos</th>
      <th class="right">Resultado</th></tr></thead>`;
  const semana = a.dias_semana.filter((d) => d.promedio != null);
  return `
    <div class="card">
      <h3>${esc(a.etiqueta)}</h3>
      ${nada ? `<p class="muted">No hay ventas ni pagos a proveedores en este período.</p>` : ""}
      <div class="stat-grid">
        <div class="stat"><div class="label">Total vendido</div><div class="value">${pesos(t.ventas)}</div>
          <div class="sub">${t.clientes} cliente(s) · sin cobros de deudas</div></div>
        <div class="stat"><div class="label">Promedio por cliente</div><div class="value">${t.ticket != null ? pesos(t.ticket) : "—"}</div>
          <div class="sub">ticket promedio</div></div>
        <div class="stat"><div class="label">Promedio por día</div><div class="value">${t.promedio_dia != null ? pesos(t.promedio_dia) : "—"}</div>
          <div class="sub">${t.dias_con_ventas} día(s) con ventas</div></div>
        <div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Cobros de deudas</div>
          <div class="value">${pesos(t.cobros)} <span class="value-n">(${t.cobros_cantidad})</span></div></div>
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Pagos a proveedores</div><div class="value">${pesos(t.pagos)}</div></div>
        <div class="stat" style="border-left-color:var(--naranja)"><div class="label">Gastos del negocio</div><div class="value">${pesos(t.gastos)}</div>
          <div class="sub">${conIngresos ? `ingresos varios ${pesos(t.ingresos)}` : "luz, flete, sueldos..."}</div></div>
        <div class="stat stat-resultado ${signoClase(t.resultado)}"><div class="label">Resultado de caja</div>
          <div class="value">${conSigno(t.resultado)}</div><div class="sub">ventas + cobros${conIngresos ? " + ingresos" : ""} − pagos − gastos</div></div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">Mejor día</div>
          <div class="value">${a.mejor_dia ? pesos(a.mejor_dia.ventas) : "—"}</div><div class="sub">${a.mejor_dia ? diaCorto(a.mejor_dia.fecha) : "sin ventas"}</div></div>
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Peor día</div>
          <div class="value">${a.peor_dia ? pesos(a.peor_dia.ventas) : "—"}</div><div class="sub">${a.peor_dia ? diaCorto(a.peor_dia.fecha) : "hace falta más de un día con ventas"}</div></div>
      </div>
      <p class="aclaracion">Resultado de caja = ventas (y cobros de deudas) + ingresos varios − pagos a proveedores − gastos del negocio.
        Los retiros y los cambios de dinero no lo cambian. <strong>No es la ganancia real</strong>: el sistema no sabe cuánto costó lo que se vendió.</p>
    </div>

    <div class="row">
      <div class="col">
        <div class="card">
          <h3>Gastos por categoría</h3>
          ${a.gastos.por_categoria.length ? barrasHTML(a.gastos.por_categoria.map((g) => ({
            etiqueta: esc(g.categoria), valor: g.total, clase: "gasto",
            texto: `${pesos(g.total)} <span class="muted">${a.gastos.total ? Math.round(g.total / a.gastos.total * 100) : 0}%</span>`,
          }))) + `<p class="aclaracion">Total: ${pesos(a.gastos.total)}</p>` : `<p class="muted">Sin gastos cargados en este período.</p>`}
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>Retiros</h3>
          <div class="stat-grid stat-grid-chica">
            <div class="stat"><div class="label">Retirado</div><div class="value">${pesos(a.retiros.total)}</div>
              <div class="sub">${pesos(a.retiros.efectivo)} ef. · ${pesos(a.retiros.transferencia)} tr.</div></div>
          </div>
          <p class="aclaracion">Plata que sacaste de la caja o de la cuenta. Va aparte: no es un gasto del negocio y no resta del resultado.</p>
        </div>
      </div>
    </div>

    <div class="card">
      <h3>Comparación con el período anterior</h3>
      <div class="comparacion">
        <div><div class="label">Ventas</div><div class="cmp-valor">${pesos(t.ventas)}</div>${variacionHTML(c.variacion.ventas, c)}</div>
        <div><div class="label">Promedio por cliente</div><div class="cmp-valor">${t.ticket != null ? pesos(t.ticket) : "—"}</div>${variacionHTML(c.variacion.ticket, c)}</div>
        <div><div class="label">Resultado de caja</div><div class="cmp-valor ${signoClase(t.resultado)}">${conSigno(t.resultado)}</div>${variacionHTML(c.variacion.resultado, c)}</div>
      </div>
      ${c.hay_datos ? `<p class="aclaracion">Período anterior (${diaCorto(c.desde)} al ${diaCorto(c.hasta)}): ventas ${pesos(c.anterior.ventas)},
        promedio por cliente ${c.anterior.ticket != null ? pesos(c.anterior.ticket) : "—"}, resultado ${conSigno(c.anterior.resultado)}.</p>` : ""}
    </div>

    <div class="row">
      <div class="col">
        <div class="card">
          <h3>Mejor día de la semana</h3>
          <p class="aclaracion" style="margin-top:0">Promedio de ventas de cada día de la semana (solo los días que hubo ventas).</p>
          ${semana.length ? barrasHTML(a.dias_semana.map((d) => ({
            etiqueta: d.nombre[0].toUpperCase() + d.nombre.slice(1, 3),
            valor: d.promedio || 0, clase: d.mejor ? "mejor" : d.peor ? "peor" : "",
            texto: d.promedio != null ? `${pesos(d.promedio)} <span class="muted">(${d.dias})</span>${d.mejor ? " 🏆" : ""}` : `<span class="muted">—</span>`,
          }))) : `<p class="muted">Sin ventas en este período.</p>`}
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>Horas pico</h3>
          <p class="aclaracion" style="margin-top:0">Promedio vendido en cada hora (por día con ventas) y cantidad de ventas promedio.</p>
          ${a.horas.length ? barrasHTML(a.horas.map((h) => ({
            etiqueta: `${pad2(h.hora)} h`, valor: h.promedio,
            clase: h.promedio && h.promedio === Math.max(...a.horas.map((x) => x.promedio)) ? "mejor" : "",
            texto: `${pesos(h.promedio)} <span class="muted">(${Number(h.cantidad_promedio).toLocaleString("es-AR", { maximumFractionDigits: 1 })})</span>`,
          }))) : `<p class="muted">Sin ventas en este período.</p>`}
        </div>
      </div>
    </div>

    <div class="card">
      <h3>Formas de pago</h3>
      <p class="aclaracion" style="margin-top:0">De todo lo que entró en el período (ventas y cobros de deudas): ${pesos(t.entradas)}.</p>
      ${t.entradas ? barrasHTML(a.formas.map((f) => ({
        etiqueta: FORMA[f.forma].nombre.replace("Tarjeta de crédito", "Crédito"), valor: f.total, clase: `forma-${FORMA[f.forma].clase}`,
        texto: `${pesos(f.total)} <span class="muted">${Number(f.porcentaje).toLocaleString("es-AR", { maximumFractionDigits: 1 })}%</span>`,
      }))) : `<p class="muted">Sin ventas en este período.</p>`}
    </div>

    <div class="card">
      <h3>Resultado de caja por día</h3>
      ${a.por_dia.length ? `<table class="tabla-resultado tabla-densa">${encResultado("Día")}<tbody>${a.por_dia.map((f) => filaResultado(f, diaCorto(f.fecha))).join("")}</tbody>
        <tfoot>${filaResultado(t, "Total")}</tfoot></table>
        <p class="aclaracion">Solo los días con algún movimiento.</p>` : `<p class="muted">Sin movimientos en este período.</p>`}
    </div>
    <div class="card">
      <h3>Resultado de caja por semana <span class="muted" style="font-weight:normal; font-size:.85rem">(lunes a domingo)</span></h3>
      ${a.por_semana.length ? `<table class="tabla-resultado tabla-densa">${encResultado("Semana")}<tbody>${a.por_semana.map((f) =>
        filaResultado(f, `<span class="nw">${diaCorto(f.desde).slice(4)} –</span> <span class="nw">${diaCorto(f.hasta).slice(4)}</span>${f.parcial ? ` <span class="muted" title="La semana no entra entera en el período: suma solo los días del período">*</span>` : ""}`)).join("")}</tbody>
        <tfoot>${filaResultado(t, "Total")}</tfoot></table>
        ${a.por_semana.some((f) => f.parcial) ? `<p class="aclaracion">* Semana que no entra entera en el período: suma solo los días del período.</p>` : ""}`
        : `<p class="muted">Sin movimientos en este período.</p>`}
    </div>
    <div class="card" id="met-cierres"><h3>Cierres de caja</h3><p class="muted">Cargando...</p></div>`;
}

// Historial de cierres del período (el vigente de cada día; los corregidos, marcados)
async function pintarCierres(a) {
  const [vig, todos] = await Promise.all([
    apiGet(`/api/caja/cierres?desde=${a.desde}&hasta=${a.hasta}`), apiGet(`/api/caja/cierres?desde=${a.desde}&hasta=${a.hasta}&todos=true`),
  ]);
  const el = document.getElementById("met-cierres");
  if (!el) return;
  const corregidos = (dia) => todos.filter((c) => c.dia === dia && !c.vigente).length;
  const sumaDif = vig.reduce((s, c) => s + c.diferencia, 0);
  el.innerHTML = `<h3>Cierres de caja</h3>${vig.length ? `
    <table class="tabla-cierres tabla-densa"><thead><tr><th>Día</th><th class="right" data-corto="Esper.">Esperado</th><th class="right" data-corto="Contado">Contado</th>
      <th class="right" data-corto="Dif.">Diferencia</th><th class="right">Quedó</th></tr></thead>
    <tbody>${vig.map((c) => `<tr><td class="nw">${diaCorto(c.dia)} <span class="muted">${horaCorta(c.creado)}</span>${corregidos(c.dia) ? ` <span class="badge" title="Se volvió a cerrar: vale el último">${corregidos(c.dia) + 1} cierres</span>` : ""}${c.desactualizado ? ` <span class="badge amber" title="Después de cerrar se cargó o cambió algo de este día">desactualizado</span>` : ""}</td>
      <td class="right">${pesosSigno(c.esperado)}</td><td class="right">${pesos(c.contado)}</td>
      <td class="right ${Math.abs(c.diferencia) < 0.5 ? "" : c.diferencia > 0 ? "pos" : "neg"}">${difCierreTexto(c.diferencia)}</td>
      <td class="right">${pesos(c.queda)}</td></tr>${c.nota ? `<tr class="cierre-nota"><td colspan="5" class="texto-libre muted">↳ ${esc(c.nota)}</td></tr>` : ""}`).join("")}</tbody></table>
    <p class="aclaracion">${vig.length} cierre(s) · diferencia acumulada:
      <span class="${Math.abs(sumaDif) < 0.5 ? "" : sumaDif > 0 ? "pos" : "neg"}">${difCierreTexto(sumaDif)}</span>.
      Si un día se cerró más de una vez, vale el último.</p>`
    : `<p class="muted">No hay cierres de caja en este período. Se hacen desde el Inicio con «🔒 Cerrar caja».</p>`}`;
}

// Lo que Métricas ya mostraba: hoy y los períodos fijos (ahora con períodos en columnas)
function metricasGeneralHTML(r) {
  const hoy = r.ganancia_hoy;
  const filas = [
    ["Clientes (ventas)", (p) => p.clientes, false],
    ["Total vendido", (p) => pesos(p.ventas_total), true],
    ["Promedio por cliente", (p) => (p.promedio_cliente != null ? pesos(p.promedio_cliente) : "—"), false],
    ["Cobros de deudas", (p) => pesos(p.cobros_total), false],
    ["Total que entró", (p) => pesos(p.total), true],
    ["Efectivo", (p) => pesos(p.efectivo), false],
    ["Transferencia", (p) => pesos(p.transferencia), false],
    ["Débito", (p) => pesos(p.debito), false],
    ["Crédito", (p) => pesos(p.credito), false],
    ["Pagado a proveedores", (p) => pesos(p.pagos_proveedores), false],
  ];
  return `
    <div class="card">
      <h3>Hoy</h3>
      <div class="stat-grid">
        <div class="stat"><div class="label">Total del día</div><div class="value">${pesos(hoy.total)}</div></div>
        <div class="stat"><div class="label">Ventas</div><div class="value">${hoy.clientes}</div><div class="sub">${pesos(hoy.ventas_total)}</div></div>
        <div class="stat"><div class="label">Promedio por cliente</div><div class="value">${hoy.promedio_cliente != null ? pesos(hoy.promedio_cliente) : "—"}</div></div>
        <div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Cobros de deudas</div>
          <div class="value">${pesos(hoy.cobros_total)} <span class="value-n">(${hoy.cobros_cantidad})</span></div></div>
        <div class="stat"><div class="label">Efectivo</div><div class="value">${pesos(hoy.efectivo)}</div></div>
        <div class="stat"><div class="label">Transferencia</div><div class="value">${pesos(hoy.transferencia)}</div></div>
        <div class="stat"><div class="label">Débito</div><div class="value">${pesos(hoy.debito)}</div></div>
        <div class="stat"><div class="label">Crédito</div><div class="value">${pesos(hoy.credito)}</div></div>
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Pagado a proveedores</div><div class="value">${pesos(hoy.pagos_proveedores.total)}</div>
          <div class="sub">${pesos(hoy.pagos_proveedores.efectivo)} ef. · ${pesos(hoy.pagos_proveedores.transferencia)} tr.</div></div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">Efectivo en caja</div><div class="value">${pesosSigno(hoy.efectivo_en_caja)}</div>
          <div class="sub">fondo + lo que entró − lo que salió</div></div>
      </div>
    </div>
    <div class="card">
      <h3>Por período</h3>
      <table class="tabla-periodos">
        <thead><tr><th></th>${r.periodos.map((p) => `<th class="right">${p.dias} días</th>`).join("")}</tr></thead>
        <tbody>${filas.map(([nombre, f, fuerte]) => `<tr><td>${nombre}</td>${r.periodos.map((p) =>
          `<td class="right">${fuerte ? `<strong>${f(p)}</strong>` : f(p)}</td>`).join("")}</tr>`).join("")}</tbody>
      </table>
    </div>`;
}

// ============================================================
//  VISTA: INFORMES DE LISTAS (qué cambió al recargar la lista de un proveedor)
// ============================================================
const fmtVariacion = (v) => v == null ? "—" : `${v > 0 ? "+" : ""}${Number(v).toLocaleString("es-AR", { maximumFractionDigits: 1 })}%`;
const fechaLarga = (s) => new Date(s).toLocaleString("es-AR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

views.informes = async function () {
  await recargarCaches();
  content.innerHTML = `
    <h2 class="view-title">📑 Informes de listas</h2>
    <div class="card">
      <p class="muted">Cada vez que cargás la lista de un proveedor se guarda acá un informe con lo que cambió respecto de la lista anterior:
        productos nuevos, aumentos, bajas de precio y los que dejaron de figurar. Las facturas que agregan productos
        o cambian precios en la lista del proveedor también dejan su informe ("Factura #…").</p>
      <div class="inline"><div style="flex:0 0 280px"><label>Proveedor</label><select id="inf-prov">${opcionesProveedores("", "Todos")}</select></div></div>
    </div>
    <div class="card"><div class="table-scroll"><table class="tabla-tarjetas">
      <thead><tr><th>Fecha</th><th>Proveedor</th><th>Archivo</th><th class="center">Nuevos</th><th class="center">Aumentos</th>
        <th class="center">Bajas</th><th class="center">Sin cambios</th><th class="center">No figuran</th><th></th></tr></thead>
      <tbody id="inf-body"></tbody>
    </table></div></div>
  `;
  const sel = document.getElementById("inf-prov");
  const cargar = async () => {
    const informes = await apiGet("/api/informes" + (sel.value ? `?proveedor_id=${sel.value}` : ""));
    const body = document.getElementById("inf-body");
    if (!informes.length) { body.innerHTML = `<tr><td colspan="9" class="empty">Todavía no hay informes. Se generan al importar una lista.</td></tr>`; return; }
    const num = (n, clase) => n ? `<span class="badge ${clase}">${n}</span>` : `<span class="muted">0</span>`;
    body.innerHTML = informes.map((i) => `
      <tr>
        <td>${fechaHoraHTML(i.fecha)}</td>
        <td>${esc(i.proveedor?.nombre || "?")}</td>
        <td class="muted">${esc(i.archivo || "")}${i.deshecho ? ` <span class="badge">deshecho</span>` : ""}${i.factura_id ? ` <button class="btn sm ghost" data-factura="${i.factura_id}">Ver factura</button>` : ""}</td>
        ${i.primera_carga
          ? `<td colspan="5" class="center"><span class="badge blue">primera carga</span> <span class="muted">${i.total_lista} productos</span></td>`
          : `<td class="center">${num(i.nuevos, "blue")}</td>
             <td class="center">${num(i.aumentos, "red")}${i.aumentos ? ` <span class="muted">${fmtVariacion(i.aumento_promedio)}</span>` : ""}</td>
             <td class="center">${num(i.bajas, "green")}${i.bajas ? ` <span class="muted">${fmtVariacion(i.baja_promedio)}</span>` : ""}</td>
             <td class="center muted">${i.sin_cambios}</td>
             <td class="center">${num(i.no_figuran, "amber")}</td>`}
        <td class="right acciones-tabla">
          <button class="btn sm" data-ver="${i.id}">${i.primera_carga ? "Ver" : "Ver detalle"}</button>
          <button class="btn sm red" data-del="${i.id}">🗑</button>
        </td>
      </tr>`).join("");
    body.querySelectorAll("[data-ver]").forEach((b) => b.onclick = () => verInforme(+b.dataset.ver));
    body.querySelectorAll("[data-factura]").forEach((b) => b.onclick = async () => {
      try { formFactura(await apiGet(`/api/facturas/${b.dataset.factura}`)); }
      catch (e) { toast("La factura ya no existe", true); }
    });
    body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      if (!confirm("¿Eliminar este informe? (los productos y precios no se tocan)")) return;
      await api("DELETE", `/api/informes/${b.dataset.del}`); toast("Informe eliminado"); cargar();
    });
  };
  sel.onchange = cargar;
  cargar();
};

// Detalle de un informe: resumen + lista de cambios filtrable por tipo y texto.
async function verInforme(id) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === "informes"));
  const inf = await apiGet(`/api/informes/${id}`);
  const TIPOS = [
    { id: "aumento", label: "Aumentos", n: inf.aumentos },
    { id: "baja", label: "Bajas", n: inf.bajas },
    { id: "nuevo", label: "Nuevos", n: inf.nuevos },
    { id: "no_figura", label: "Ya no figuran", n: inf.no_figuran },
  ];
  content.innerHTML = `
    <h2 class="view-title">📑 Informe: ${esc(inf.proveedor?.nombre || "")}</h2>
    <div class="card">
      <div class="inline" style="align-items:center">
        <div class="muted" style="flex:1">Lista cargada el ${fechaLarga(inf.fecha)} · ${esc(inf.archivo || "")} · ${inf.total_lista} productos en el archivo
          ${inf.primera_carga ? ` · <span class="badge blue">primera carga</span>` : ""}</div>
        <button class="btn ghost sm" id="inf-volver" style="flex:0 0 auto">← Volver a informes</button>
      </div>
      ${inf.deshecho
        ? `<div class="deshacer-imp deshecho">↩ <strong>Importación deshecha</strong> el ${fechaLarga(inf.deshecho_en)}: los productos que agregó se borraron y los precios volvieron a como estaban.</div>`
        : inf.puede_deshacer
          ? `<div class="deshacer-imp"><button class="btn red sm" id="inf-deshacer">↩ Deshacer esta importación</button>
               <span class="muted">Borra los productos que agregó y vuelve los modificados a como estaban.</span></div>`
          : inf.motivo_no_deshacer && !inf.factura_id ? `<div class="deshacer-imp muted">No se puede deshacer: ${esc(inf.motivo_no_deshacer)}</div>` : ""}
      <div class="stat-grid" style="margin-top:14px">
        <div class="stat" style="border-left-color:var(--red)"><div class="label">Aumentos · promedio ${fmtVariacion(inf.aumento_promedio)}</div><div class="value">${inf.aumentos}</div></div>
        <div class="stat" style="border-left-color:var(--green)"><div class="label">Bajas · promedio ${fmtVariacion(inf.baja_promedio)}</div><div class="value">${inf.bajas}</div></div>
        <div class="stat" style="border-left-color:var(--accent-2)"><div class="label">Productos nuevos</div><div class="value">${inf.nuevos}</div></div>
        <div class="stat"><div class="label">Ya no figuran</div><div class="value">${inf.no_figuran}</div></div>
        <div class="stat" style="border-left-color:var(--border)"><div class="label">Sin cambios</div><div class="value">${inf.sin_cambios}</div></div>
      </div>
    </div>
    <div class="card">
      <div class="inline" style="align-items:flex-end">
        <div class="tabs" id="inf-tabs" style="flex:0 0 auto">
          ${TIPOS.map((t) => `<button class="tab" data-tipo="${t.id}">${t.label} <span class="muted">${t.n}</span></button>`).join("")}
        </div>
        <div><input id="inf-q" placeholder="Filtrar por nombre o marca..." autocomplete="off" /></div>
      </div>
      <div class="table-scroll" style="margin-top:12px"><table class="tabla-densa">
        <thead><tr><th>Producto</th><th>Marca</th><th>Código</th><th class="right" data-corto="P. ant.">Precio anterior</th><th class="right" data-corto="P. nuevo">Precio nuevo</th><th class="right" data-corto="Var.">Variación</th></tr></thead>
        <tbody id="infd-body"></tbody>
      </table></div>
      <div class="inline" style="margin-top:14px; align-items:center">
        <div class="muted" id="infd-info" style="flex:1"></div>
        <button class="btn ghost sm" id="infd-prev" style="flex:0 0 auto">← Anterior</button>
        <button class="btn ghost sm" id="infd-next" style="flex:0 0 auto">Siguiente →</button>
      </div>
    </div>
  `;
  document.getElementById("inf-volver").onclick = () => navegar("informes");
  const btnDes = document.getElementById("inf-deshacer");
  if (btnDes) btnDes.onclick = () => deshacerImportacion(id, btnDes, () => verInforme(id));

  const PAGE_SIZE = 100;
  let pagina = 0;
  let pedido = 0;
  let tipo = (TIPOS.find((t) => t.n > 0) || TIPOS[0]).id; // arranca en el primer tipo con datos
  const cargar = async () => {
    document.querySelectorAll("#inf-tabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.tipo === tipo));
    const params = new URLSearchParams({ tipo, limit: PAGE_SIZE, offset: pagina * PAGE_SIZE });
    const q = val("inf-q");
    if (q) params.set("q", q);
    const miPedido = ++pedido;
    const { items, total } = await apiGetConTotal(`/api/informes/${id}/cambios?` + params.toString());
    const body = document.getElementById("infd-body");
    if (!body || miPedido !== pedido) return; // se cambió de vista o llegó una respuesta vieja
    body.innerHTML = items.length ? items.map((c) => `
      <tr>
        <td>${esc(c.nombre)}</td><td>${esc(c.marca || "")}</td><td class="muted codigo">${esc(c.codigo || "—")}</td>
        <td class="right">${c.precio_anterior == null ? "—" : money(c.precio_anterior)}</td>
        <td class="right">${c.precio_nuevo == null ? "—" : `<strong>${money(c.precio_nuevo)}</strong>`}</td>
        <td class="right ${c.variacion > 0 ? "var-sube" : c.variacion < 0 ? "var-baja" : "muted"}">${fmtVariacion(c.variacion)}</td>
      </tr>`).join("")
      : `<tr><td colspan="6" class="empty">Nada en esta categoría.</td></tr>`;
    const totalPaginas = Math.max(1, Math.ceil(total / PAGE_SIZE));
    const desde = total ? pagina * PAGE_SIZE + 1 : 0;
    document.getElementById("infd-info").textContent =
      `Mostrando ${desde}–${Math.min((pagina + 1) * PAGE_SIZE, total)} de ${total} · Página ${pagina + 1} de ${totalPaginas}`;
    document.getElementById("infd-prev").disabled = pagina <= 0;
    document.getElementById("infd-next").disabled = pagina >= totalPaginas - 1;
  };
  document.querySelectorAll("#inf-tabs .tab").forEach((b) => b.onclick = () => { tipo = b.dataset.tipo; pagina = 0; cargar(); });
  let timer;
  document.getElementById("inf-q").oninput = () => { clearTimeout(timer); timer = setTimeout(() => { pagina = 0; cargar(); }, 250); };
  document.getElementById("infd-prev").onclick = () => { if (pagina > 0) { pagina--; cargar(); } };
  document.getElementById("infd-next").onclick = () => { pagina++; cargar(); };
  cargar();
}

// ============================================================
//  VISTA: FALTANTES (qué hay que reponer y a quién pedírselo)
//  El stock se controla a mano; acá solo se anota lo que falta.
// ============================================================
const MAX_PROV_FALTANTE = 3;
// pendiente (hay que pedirlo) -> pedido (ya se encargó) -> entregado (ya llegó)
const ESTADOS_FALTANTE = {
  pendiente: { texto: "pendiente", clase: "amber" },
  pedido: { texto: "ya pedido", clase: "blue" },
  entregado: { texto: "entregado", clase: "green" },
};

const faltFiltro = { proveedor: null, pagina: 1, entregados: false };
views.faltantes = async function () {
  await recargarCaches();
  if (faltFiltro.proveedor != null && !cacheProveedores.some((p) => p.id === faltFiltro.proveedor)) faltFiltro.proveedor = null;
  content.innerHTML = `
    <h2 class="view-title">📝 Faltantes</h2>
    <div class="card" data-form>
      <h3>Anotar un faltante</h3>
      <div class="inline" style="align-items:flex-end">
        <div style="flex:2">
          <label>Producto que falta</label>
          <input id="fa-desc" placeholder="Ej: abrazadera 12-22, cinta aisladora..." autocomplete="off" spellcheck="false" />
        </div>
        <div><label>Nota (cantidad, medida, urgencia...)</label><input id="fa-nota" placeholder="Opcional" autocomplete="off" /></div>
      </div>
      <div class="inline" style="margin-top:12px; align-items:flex-end">
        <div style="flex:3"><label>Pedir a (hasta ${MAX_PROV_FALTANTE} proveedores)</label><div id="fa-provs"></div></div>
        <div style="flex:0 0 auto"><button class="btn accent" id="fa-agregar" data-principal>+ Agregar</button></div>
      </div>
      <p class="muted" style="margin:10px 0 0">El producto se escribe como quieras (texto libre). Los proveedores se eligen en «Pedir a». Enter lo guarda.</p>
    </div>
    <div class="card">
      <div class="inline" style="align-items:flex-end">
        <div style="flex:0 0 300px"><label>Ver lo que se le puede pedir a</label><div id="fa-filtro"></div></div>
        <div style="flex:0 0 auto"><label style="display:flex;gap:6px;align-items:center;color:var(--text);margin-bottom:9px">
          <input type="checkbox" id="fa-ver-entregados" style="width:auto" ${faltFiltro.entregados ? "checked" : ""} /> Mostrar también los entregados</label></div>
        <div class="muted right" id="fa-cuenta" style="margin-bottom:9px"></div>
      </div>
      <div class="table-scroll" style="margin-top:8px"><table class="tabla-tarjetas tabla-faltantes">
        <thead><tr><th>Producto</th><th>Nota</th><th>Pedir a</th><th>Anotado</th><th class="center">Estado</th><th></th></tr></thead>
        <tbody id="fa-body"></tbody>
      </table></div>
      <div id="fa-pag"></div>
    </div>
  `;
  const desc = document.getElementById("fa-desc");
  const selProv = crearSelectorProveedores(document.getElementById("fa-provs"), { max: MAX_PROV_FALTANTE });

  // --- Alta (Enter en cualquier campo = «+ Agregar», con el Enter compartido) ---
  const btnAgregar = document.getElementById("fa-agregar");
  btnAgregar.onclick = () => guardando(btnAgregar, async () => {
    const descripcion = desc.value.trim();
    if (!descripcion) { toast("Anotá qué producto falta", true); desc.focus(); return; }
    try {
      await api("POST", "/api/faltantes", { descripcion, nota: val("fa-nota") || null, proveedor_ids: selProv.ids() });
      toast("Faltante anotado ✓");
      desc.value = ""; document.getElementById("fa-nota").value = "";
      selProv.set([]);
      desc.focus();
      faltFiltro.pagina = 1;
      cargar();
    } catch (e) { toast(e.message, true); }
  });

  // --- Listado (paginado en el servidor, con los filtros) ---
  crearFiltroProveedor(document.getElementById("fa-filtro"), {
    elegido: faltFiltro.proveedor,
    onChange: (id) => { faltFiltro.proveedor = id; faltFiltro.pagina = 1; cargar(); },
  });
  const verEntregados = document.getElementById("fa-ver-entregados");
  let pedido = 0;
  const cargar = async () => {
    const params = new URLSearchParams({ pagina: faltFiltro.pagina });
    if (faltFiltro.proveedor != null) params.set("proveedor_id", faltFiltro.proveedor);
    // Por defecto: pendientes + ya pedidos. Los entregados solo si se tilda la casilla.
    if (!faltFiltro.entregados) params.set("ocultar_entregados", "true");
    const este = ++pedido;
    const r = await apiGet("/api/faltantes/listado?" + params.toString());
    const body = document.getElementById("fa-body");
    if (!body || este !== pedido) return;
    faltFiltro.pagina = r.pagina;
    const faltantes = r.faltantes;
    const pe = r.por_estado;
    document.getElementById("fa-cuenta").innerHTML = `${plural(r.total, "faltante", "faltantes")}` +
      (r.total ? ` <span class="chico">(${pe.pendiente || 0} por pedir · ${plural(pe.pedido || 0, "pedido", "pedidos")}${faltFiltro.entregados ? ` · ${plural(pe.entregado || 0, "entregado", "entregados")}` : ""})</span>` : "");
    const pag = document.getElementById("fa-pag");
    pag.innerHTML = r.total ? paginadorHTML(r, "faltante", "faltantes") : "";
    conectarPaginador(pag, (n) => { faltFiltro.pagina = n; cargar(); });
    if (!faltantes.length) {
      body.innerHTML = `<tr><td colspan="6" class="empty">${faltFiltro.proveedor != null ? "No hay faltantes para pedirle a este proveedor." : "No hay faltantes anotados 👍"}</td></tr>`;
      return;
    }
    body.innerHTML = faltantes.map((f) => `
      <tr>
        <td><strong>${esc(f.descripcion)}</strong></td>
        <td>${esc(f.nota || "")}</td>
        <td>${f.proveedores.length ? f.proveedores.map((p) => `<span class="badge blue">${esc(p.nombre)}</span>`).join(" ") : `<span class="muted">sin asignar</span>`}</td>
        <td class="muted">${fechaCorta(f.fecha)}</td>
        <td class="center"><span class="badge ${ESTADOS_FALTANTE[f.estado]?.clase || "amber"}">${ESTADOS_FALTANTE[f.estado]?.texto || esc(f.estado)}</span></td>
        <td class="right acciones-tabla">
          ${f.estado === "pendiente" ? `<button class="btn sm" data-estado="pedido" data-id="${f.id}">Ya lo pedí</button>` : ""}
          ${f.estado === "pedido" ? `<button class="btn sm green" data-estado="entregado" data-id="${f.id}">Entregado ✓</button>
            <button class="btn sm ghost" data-estado="pendiente" data-id="${f.id}" title="Volver a pendiente">↩</button>` : ""}
          ${f.estado === "entregado" ? `<button class="btn sm ghost" data-estado="pedido" data-id="${f.id}" title="Volver a 'ya pedido'">↩ No llegó</button>` : ""}
          <button class="btn sm ghost" data-edit="${f.id}">✎</button>
          <button class="btn sm red" data-del="${f.id}" title="Borrar de la lista">🗑</button>
        </td>
      </tr>`).join("");
    body.querySelectorAll("[data-estado]").forEach((b) => b.onclick = async () => {
      await api("PUT", `/api/faltantes/${b.dataset.id}`, { estado: b.dataset.estado });
      toast(`Marcado como ${ESTADOS_FALTANTE[b.dataset.estado].texto}`); cargar();
    });
    body.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => formFaltante(faltantes.find((f) => f.id == b.dataset.edit), cargar));
    body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      if (!confirm("¿Quitar este faltante de la lista?")) return;
      await api("DELETE", `/api/faltantes/${b.dataset.del}`); toast("Quitado"); cargar();
    });
  };
  verEntregados.onchange = () => { faltFiltro.entregados = verEntregados.checked; faltFiltro.pagina = 1; cargar(); };
  if (!esTactil) desc.focus();
  cargar();
};

function formFaltante(f, alGuardar) {
  openModal("Editar faltante", `
    <div class="field"><label>Producto que falta *</label><input id="fe-desc" value="${esc(f.descripcion)}" /></div>
    <div class="inline">
      <div class="field" style="flex:2"><label>Nota</label><input id="fe-nota" value="${esc(f.nota || "")}" /></div>
      <div class="field"><label>Estado</label><select id="fe-estado">
        ${Object.entries(ESTADOS_FALTANTE).map(([id, e]) => `<option value="${id}" ${f.estado === id ? "selected" : ""}>${e.texto}</option>`).join("")}</select></div>
    </div>
    <div class="field"><label>Pedir a (hasta ${MAX_PROV_FALTANTE} proveedores)</label><div id="fe-provs"></div></div>
    <div style="text-align:right; margin-top:14px"><button class="btn accent" id="fe-guardar" data-principal>Guardar</button></div>
  `);
  const selProv = crearSelectorProveedores(document.getElementById("fe-provs"),
    { max: MAX_PROV_FALTANTE, elegidos: f.proveedores.map((p) => p.id) });
  document.getElementById("fe-guardar").onclick = async () => {
    const descripcion = val("fe-desc");
    if (!descripcion) { toast("Anotá qué producto falta", true); return; }
    try {
      await api("PUT", `/api/faltantes/${f.id}`, { descripcion, nota: val("fe-nota"), estado: val("fe-estado"), proveedor_ids: selProv.ids() });
      closeModal(); toast("Guardado"); alGuardar();
    } catch (e) { toast(e.message, true); }
  };
}

// ====================== Arranque ======================
// ============================================================
//  VISTA: USAR EN EL CELULAR (dirección en la red + QR + PIN)
// ============================================================
views.celular = async function () {
  content.innerHTML = `<h2 class="view-title">📱 Usar en el celular</h2>
    <div id="cel-cuerpo"><div class="card muted">Buscando la dirección de esta PC en la red…</div></div>`;
  const d = await apiGet("/api/acceso/celular");
  const cuerpo = document.getElementById("cel-cuerpo");
  if (!cuerpo) return;
  const [principal, ...otras] = d.direcciones;
  const qrHTML = (dir, chico) => `<div class="cel-qr ${chico ? "chico" : ""}" title="${esc(dir.url)}">${dir.qr_svg}</div>`;
  cuerpo.innerHTML = `
    ${d.en_red === false ? `<div class="card aviso-sin-detalle">⚠ Ahora la app <strong>no se está compartiendo en la red</strong>
      (se abrió con FERRETERIA_RED=0 o el puerto ${d.puerto} estaba ocupado): solo se puede usar desde esta PC.
      Cerrá y volvé a abrir el programa para compartirla.</div>` : ""}
    ${principal ? `
    <div class="card cel-principal">
      <div class="cel-datos">
        <div class="muted">En el celular (conectado al <strong>mismo WiFi</strong>), abrí Chrome y entrá a:</div>
        <div class="cel-url" id="cel-url">${esc(principal.url)}</div>
        <ol class="cel-pasos">
          <li>Escaneá el código con la cámara del celular (o escribí la dirección en Chrome).</li>
          <li>Poné el PIN (se pide una sola vez en cada celular).</li>
          <li>En Chrome: menú <strong>⋮</strong> → <strong>Agregar a la pantalla principal</strong>. Queda como una app.</li>
        </ol>
        <p class="muted" style="font-size:.85rem">La PC tiene que estar prendida y con el programa abierto (o el modo servidor).
          La primera vez, Windows pregunta si permite el acceso a la red: elegí <strong>Redes privadas</strong>.</p>
      </div>
      ${qrHTML(principal, false)}
    </div>` : `<div class="card"><strong>No se encontró la dirección de esta PC en la red.</strong>
      <p class="muted">¿Está conectada al WiFi (o por cable al router)? Conectala y volvé a abrir esta pantalla.</p></div>`}
    ${otras.length ? `
    <div class="card">
      <h3>Otras direcciones de esta PC</h3>
      <p class="muted" style="margin-top:0">Si la de arriba no anda, probá con estas (algunas pueden ser de placas virtuales).</p>
      <div class="cel-otras">${otras.map((o) => `<div class="cel-otra">${qrHTML(o, true)}<div class="cel-url chica">${esc(o.url)}</div></div>`).join("")}</div>
    </div>` : ""}
    <div class="card">
      <h3>PIN para entrar desde el celular
        <span class="badge ${d.pin_configurado ? "green" : "red"}" style="vertical-align:middle; margin-left:6px">${d.pin_configurado ? "configurado" : "sin PIN: acceso bloqueado"}</span></h3>
      ${d.local ? `
      <p class="muted" style="margin-top:0">${d.pin_configurado
        ? "Para cambiarlo, escribí uno nuevo. Al cambiarlo, los celulares que ya habían entrado lo tienen que poner de nuevo."
        : "Mientras no haya PIN, nadie puede entrar desde otro dispositivo. Elegí uno de 4 a 6 números."}</p>
      <div class="inline" style="align-items:flex-end" data-form>
        <div style="flex:0 0 auto"><label>PIN nuevo (4 a 6 números)</label>
          <input id="cel-pin" type="password" inputmode="numeric" maxlength="6" autocomplete="new-password" style="width:190px; font-size:1.3rem; letter-spacing:.3em" /></div>
        <div style="flex:0 0 auto"><button class="btn accent" id="cel-pin-guardar" data-principal>Guardar PIN</button></div>
        ${d.pin_configurado ? `<div style="flex:0 0 auto"><button class="btn ghost" id="cel-pin-quitar">Quitar PIN (bloquear el celular)</button></div>` : ""}
      </div>` : `<p class="muted" style="margin:0">El PIN se cambia desde la PC donde corre el programa.</p>`}
    </div>`;
  if (!d.local) return;
  const inp = document.getElementById("cel-pin");
  inp.oninput = () => { inp.value = inp.value.replace(/\D/g, "").slice(0, 6); };
  const guardar = async () => {
    if (!/^\d{4,6}$/.test(inp.value)) { toast("El PIN tiene que ser de 4 a 6 números", true); inp.focus(); return; }
    try { await api("POST", "/api/acceso/pin", { pin: inp.value }); toast("PIN guardado ✓"); views.celular(); }
    catch (e) { toast(e.message, true); }
  };
  document.getElementById("cel-pin-guardar").onclick = guardar;
  const quitar = document.getElementById("cel-pin-quitar");
  if (quitar) quitar.onclick = async () => {
    if (!confirm("¿Quitar el PIN? Nadie va a poder entrar desde el celular hasta que pongas uno nuevo.")) return;
    try { await api("DELETE", "/api/acceso/pin"); toast("PIN quitado: acceso desde la red bloqueado"); views.celular(); }
    catch (e) { toast(e.message, true); }
  };
};

// Al abrir: la vista (y el día o período) que diga la URL
{
  const { vista, params } = leerHash();
  if (vista === "ventas" && esDiaISO(params.get("dia"))) ventasDia = params.get("dia");
  if (vista === "metricas" && params.get("periodo")) metricasPeriodo = params.get("periodo");
  navegar(views[vista] ? vista : "ventas");
}
