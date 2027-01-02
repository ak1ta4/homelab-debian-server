/* Homelab: panel propio. Sin framework ni CDN. Todo lo que viene del servidor
   entra con textContent, nunca como HTML. */
"use strict";

const C = { tinta: "#ebebec", sec: "#b4b4b6", apag: "#868688", papel: "#060606", regla: "rgba(255,255,255,0.07)" };
const HOST = "homelab.home.arpa";
const $ = (id) => document.getElementById(id);
const ahora = () => Date.now() / 1000;

function el(tag, clase, texto) {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto !== undefined && texto !== null) e.textContent = texto;
  return e;
}
function guardar(k, v) { try { localStorage.setItem("panel." + k, v); } catch (e) { /* sin almacenamiento */ } }
function leer(k, d) { try { return localStorage.getItem("panel." + k) || d; } catch (e) { return d; } }

// ---------- formato ----------
const nf = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n)) ? "—"
  : Number(n).toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
function bytes(n, base = 1024) {
  if (n === null || n === undefined) return "—";
  const u = base === 1024 ? ["B", "KB", "MB", "GB", "TB"] : ["B", "kB", "MB", "GB", "TB"];
  let i = 0;
  while (Math.abs(n) >= base && i < u.length - 1) { n /= base; i++; }
  return nf(n, n < 10 && i > 0 ? 1 : 0) + " " + u[i];
}
function bits(bps) {
  if (bps === null || bps === undefined) return "—";
  const u = ["b/s", "kb/s", "Mb/s", "Gb/s"];
  let i = 0, n = bps;
  while (Math.abs(n) >= 1000 && i < u.length - 1) { n /= 1000; i++; }
  return nf(n, Math.abs(n) < 10 && i > 0 ? 1 : 0) + " " + u[i];
}
const porSeg = (bps) => bytes(bps, 1000) + "/s";
function duracion(s) {
  if (s === null || s === undefined) return "—";
  s = Math.max(0, Math.round(s));
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  if (m) return `${m} min`;
  return `${s} s`;
}
function relativo(ts) {
  if (!ts) return "—";
  const d = ts - ahora();
  return d >= 0 ? "en " + duracion(d) : "hace " + duracion(-d);
}
const fechaCorta = new Intl.DateTimeFormat("es-ES", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const soloHora = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit" });
const horaSeg = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const soloDia = new Intl.DateTimeFormat("es-ES", { day: "2-digit", month: "2-digit" });

function traducirDocker(t) {
  const u = (s) => s.replace(/About an hour/i, "1 h").replace(/About a minute/i, "1 min")
    .replace(/Less than a second/i, "1 s").replace(/^an? /, "1 ")
    .replace(/ seconds?/, " s").replace(/ minutes?/, " min").replace(/ hours?/, " h")
    .replace(/ days?/, " d").replace(/ weeks?/, " sem").replace(/ months?/, " meses").replace(/ years?/, " años");
  let m = t.match(/^Up (.+?)(?: \(.+\))?$/);
  if (m) return u(m[1]);
  m = t.match(/^Exited \((\d+)\) (.+) ago$/);
  if (m) return `salió (${m[1]}) hace ${u(m[2])}`;
  if (/^Created/.test(t)) return "creado, sin arrancar";
  if (/^Restarting/.test(t)) return "reiniciándose";
  return t;
}

// ---------- API ----------
async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { credentials: "same-origin", cache: "no-store", ...opciones });
  if (r.status === 401) { location.href = "/entrar"; throw new Error("sin sesión"); }
  const datos = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(datos.error || `HTTP ${r.status}`); e.datos = datos; throw e; }
  return datos;
}
const post = (ruta, cuerpo) => api(ruta, {
  method: "POST", body: JSON.stringify(cuerpo || {}),
  headers: { "Content-Type": "application/json", "X-Panel": "1" },
});
const patch = (ruta, cuerpo) => api(ruta, {
  method: "PATCH", body: JSON.stringify(cuerpo || {}),
  headers: { "Content-Type": "application/json", "X-Panel": "1" },
});
const del = (ruta) => api(ruta, {
  method: "DELETE", body: "{}",
  headers: { "Content-Type": "application/json", "X-Panel": "1" },
});

let toastT;
function toast(texto) {
  const t = $("toast");
  t.textContent = texto;
  t.classList.add("ver");
  clearTimeout(toastT);
  toastT = setTimeout(() => t.classList.remove("ver"), 5000);
}

// ---------- estado global ----------
const E = {
  rango: leer("rango", "1h"), filtro: leer("filtro", "todos"), busca: "",
  muestra: null, hist: null, cont: null, homelab: null, servicios: null, kairos: null, firmaCont: "",
};

function urlServicio(nombre) {
  for (const g of ((E.servicios && E.servicios.grupos) || [])) {
    for (const s of (g.servicios || [])) {
      if (s.nombre === nombre && s.url && /^https?:\/\//.test(s.url)) return s.url;
    }
  }
  return null;
}

// ---------- gráficas (uPlot) ----------
const graficas = {};

function ejeX(u, splits) {
  const ancho = (u.scales.x.max - u.scales.x.min);
  return splits.map((s) => {
    const d = new Date(s * 1000);
    return ancho > 2 * 86400 ? soloDia.format(d) : soloHora.format(d);
  });
}

function relleno(arriba) {
  return (u) => {
    const top = u.bbox.top, bot = u.bbox.top + u.bbox.height;
    const z = Math.min(bot, Math.max(top, u.valToPos(0, "y", true)));
    const g = arriba ? u.ctx.createLinearGradient(0, top, 0, z) : u.ctx.createLinearGradient(0, z, 0, bot);
    const a = arriba ? "rgba(235,235,236,0.16)" : "rgba(235,235,236,0)";
    const b = arriba ? "rgba(235,235,236,0)" : "rgba(134,134,136,0.14)";
    g.addColorStop(0, a); g.addColorStop(1, b);
    return g;
  };
}

function burbuja(cfg) {
  return (u) => {
    const b = cfg.burbuja;
    const i = u.cursor.idx;
    if (i === null || i === undefined || u.cursor.left < 0) { b.classList.add("oculto"); return; }
    const t = u.data[0][i];
    b.replaceChildren(el("div", "hora", (cfg.mini ? horaSeg : fechaCorta).format(new Date(t * 1000))));
    let ymax = -Infinity;
    cfg.series.forEach((s, k) => {
      const v = u.data[k + 1][i];
      if (v !== null && v !== undefined) ymax = Math.max(ymax, v);
      const f = el("div", "fila" + (k ? " b" : ""));
      f.append(el("i"), el("b", null, v === null || v === undefined ? "—" : s.fmt(Math.abs(v))), el("span", null, s.nombre));
      b.append(f);
    });
    const left = Math.min(u.over.offsetLeft + u.cursor.left, u.root.clientWidth - 70);
    const y = ymax === -Infinity ? 0 : u.valToPos(ymax, "y");
    b.style.left = Math.max(70, left) + "px";
    b.style.top = (u.over.offsetTop + Math.max(36, y)) + "px";
    b.classList.remove("oculto");
  };
}

function crearGrafica(id, cfg) {
  const caja = $(id);
  if (!caja || typeof uPlot === "undefined") return;
  cfg.burbuja = el("div", "burbuja oculto");
  caja.append(cfg.burbuja);
  const mini = !!cfg.mini;
  const eje = { stroke: C.apag, grid: { stroke: C.regla, width: 1 }, ticks: { show: false }, font: '10px "Geist Mono"' };
  const opts = {
    width: caja.clientWidth || 300, height: caja.clientHeight || 160,
    padding: mini ? [4, 0, 4, 0] : [10, 10, 0, 0],
    legend: { show: false },
    cursor: { y: false, drag: { x: false, y: false, setScale: false }, points: { size: 7, width: 2, stroke: C.papel, fill: C.tinta } },
    select: { show: false },
    scales: { x: { time: true }, y: { range: cfg.rangoY } },
    axes: mini ? [{ show: false }, { show: false }] : [
      { ...eje, size: 26, space: 72, values: ejeX },
      { ...eje, size: 56, space: 34, values: (u, v) => v.map((x) => cfg.series[0].fmtEje(Math.abs(x))) },
    ],
    series: [{}, ...cfg.series.map((s, k) => ({
      stroke: k ? C.apag : C.tinta, width: mini ? 1.5 : 2, fill: relleno(k === 0), fillTo: 0,
      points: { show: false }, spanGaps: false,
    }))],
    hooks: { setCursor: [burbuja(cfg)] },
  };
  const u = new uPlot(opts, [[], ...cfg.series.map(() => [])], caja);
  graficas[id] = { u, cfg };
  new ResizeObserver(() => u.setSize({ width: caja.clientWidth, height: caja.clientHeight })).observe(caja);
}

const pct = (v) => nf(v, v < 10 ? 1 : 0) + " %";
const gb = (v) => nf(v / 1073741824, 1) + " GB";
const grados = (v) => nf(v, 0) + " °C";

function prepararGraficas() {
  crearGrafica("g-cpu", { claves: ["cpu"], rangoY: [0, 100], series: [{ nombre: "CPU", fmt: pct, fmtEje: (v) => nf(v) + " %" }] });
  crearGrafica("g-ram", {
    claves: ["ram"], rangoY: (u, min, max) => [0, Math.max(max, (E.muestra && E.muestra.mem.total) || max)],
    series: [{ nombre: "RAM usada", fmt: gb, fmtEje: (v) => nf(v / 1073741824) + " GB" }],
  });
  const espejo = (u, min, max) => { const m = Math.max(Math.abs(min), Math.abs(max), 1) * 1.1; return [-m, m]; };
  crearGrafica("g-red", {
    claves: ["rx_lan", "tx_lan"], escala: [8, -8], rangoY: espejo,
    series: [{ nombre: "entrada", fmt: bits, fmtEje: bits }, { nombre: "salida", fmt: bits }],
  });
  crearGrafica("g-io", {
    claves: ["io_lee", "io_escribe"], escala: [1, -1], rangoY: espejo,
    series: [{ nombre: "lectura", fmt: porSeg, fmtEje: porSeg }, { nombre: "escritura", fmt: porSeg }],
  });
}

function datosDe(cfg) {
  const h = E.hist;
  if (!h) return null;
  return [h.t, ...cfg.claves.map((k, i) => {
    const f = (cfg.escala || [])[i] || 1;
    return (h[k] || []).map((v) => (v === null || v === undefined) ? null : v * f);
  })];
}

function estadisticas(serie) {
  const v = (serie || []).filter((x) => x !== null && x !== undefined);
  if (!v.length) return null;
  return { min: Math.min(...v), max: Math.max(...v), media: v.reduce((a, b) => a + b, 0) / v.length };
}

function pintarGraficas() {
  for (const id in graficas) {
    const { u, cfg } = graficas[id];
    const d = datosDe(cfg);
    if (d) u.setData(d);
  }
  const h = E.hist;
  if (!h) return;
  const linea = (id, s, f) => {
    const caja = $(id);
    caja.replaceChildren();
    if (!s) return;
    for (const [n, v] of [["mín", s.min], ["media", s.media], ["máx", s.max]]) {
      caja.append(el("span", null, n + " "), el("b", null, f(v)), document.createTextNode("   "));
    }
  };
  linea("res-cpu", estadisticas(h.cpu), pct);
  linea("res-ram", estadisticas(h.ram), gb);
  const maximos = (id, a, b, f) => {
    const caja = $(id);
    caja.replaceChildren();
    const sa = estadisticas(a), sb = estadisticas(b);
    if (!sa || !sb) return;
    caja.append(el("span", null, "máx ↓ "), el("b", null, f(sa.max)), document.createTextNode("   "), el("span", null, "máx ↑ "), el("b", null, f(sb.max)));
  };
  const x8 = (s) => (s || []).map((v) => v === null ? null : v * 8);
  maximos("res-red", x8(h.rx_lan), x8(h.tx_lan), bits);
  maximos("res-io", h.io_lee, h.io_escribe, porSeg);
  for (const id in minis) pintarMini(id);
}

function plano(m) {
  if (!m || m.cpu === undefined) return null;
  const red = m.red || {}, io = m.io || {}, t = m.temp || {};
  const suma = (k) => Object.values(io).reduce((a, x) => a + (x[k] || 0), 0);
  return {
    cpu: m.cpu, carga1: m.carga[0], ram: m.mem.usada, swap: m.mem.swap_usada,
    rx_lan: (red.eno1 || {}).rx ?? null, tx_lan: (red.eno1 || {}).tx ?? null,
    rx_ts: (red.tailscale0 || {}).rx ?? null, tx_ts: (red.tailscale0 || {}).tx ?? null,
    io_lee: suma("lee"), io_escribe: suma("escribe"),
    t_cpu: t.cpu ?? null, t_igpu: t.igpu ?? null, t_nvme: t.nvme ?? null, t_placa: t.placa ?? null, t_gpu: t.gpu ?? null,
    gpu_uso: (m.gpu || {}).uso ?? null,
  };
}

function añadirMuestra(m) {
  if (E.rango !== "1h" || !E.hist) return;
  const p = plano(m);
  if (!p) return;
  const h = E.hist;
  if (h.t.length && m.t <= h.t[h.t.length - 1]) return;
  h.t.push(m.t);
  for (const k in p) (h[k] = h[k] || []).push(p[k]);
  const limite = m.t - 3600;
  let quitar = 0;
  while (quitar < h.t.length && h.t[quitar] < limite) quitar++;
  if (quitar) for (const k in h) h[k].splice(0, quitar);
}

async function cargarHistorial() {
  try {
    E.hist = await api("/api/historial?rango=" + E.rango);
    pintarGraficas();
  } catch (e) { if (e.message !== "sin sesión") toast("No se pudo leer el historial: " + e.message); }
}

// ---------- 00 estado ----------
function pintarEstado(d) {
  const m = d.muestra || {};
  E.muestra = m.mem ? m : E.muestra;
  const av = d.avisos || [];
  const titular = $("titular");
  titular.replaceChildren();
  if (!av.length) titular.append("Todo", el("em", null, " en orden."));
  else {
    const graves = av.filter((a) => a.nivel === "grave").length;
    titular.append(String(av.length), el("em", null, av.length === 1 ? " cosa pide atención." : " cosas piden atención."));
    if (graves) titular.title = `${graves} grave(s)`;
  }
  const lista = $("avisos");
  lista.replaceChildren();
  if (!av.length) {
    const li = el("li");
    li.append(el("span", "estado bien", "Bien"), el("span", null, "Sin avisos: sensores, contenedores, tareas, copias y seguridad en orden."));
    lista.append(li);
  }
  for (const a of av.slice(0, 8)) {
    const li = el("li");
    const enlace = el("a", null, a.texto);
    enlace.href = "#" + a.donde;
    li.append(el("span", "estado " + (a.nivel === "grave" ? "grave" : "atencion"), a.nivel === "grave" ? "Grave" : "Aviso"), enlace);
    lista.append(li);
  }
  if (!m.mem) return;
  $("subtitulo").textContent = `Encendido desde el ${fechaCorta.format(new Date(m.arranque * 1000))}. Último dato a las ${horaSeg.format(new Date(m.t * 1000))}.`;
  $("d-carga").textContent = m.carga.map((x) => nf(x, 2)).join(" · ");
  $("d-frec").textContent = m.frec_mhz ? nf(m.frec_mhz / 1000, 2) + " GHz" : "—";
  const b = m.bat;
  $("d-bat").textContent = b ? `${nf(b.carga)} %${b.enchufado === false ? " · sin corriente" : ""}` : "—";
  // anillos
  const anillo = (id, frac, clase) => {
    const c = $(id), r = Number(c.getAttribute("r")), l = 2 * Math.PI * r;
    c.setAttribute("stroke-dasharray", l.toFixed(1));
    c.setAttribute("stroke-dashoffset", (l * (1 - Math.max(0.004, Math.min(1, frac)))).toFixed(1));
    c.setAttribute("class", "arco " + (clase || ""));
  };
  const ram = m.mem.usada / m.mem.total;
  const tc = (m.temp || {}).cpu;
  anillo("arco-cpu", (m.cpu || 0) / 100, m.cpu > 90 ? "atencion" : "");
  anillo("arco-ram", ram, ram > 0.92 ? "atencion" : "");
  anillo("arco-temp", tc ? (tc - 30) / 70 : 0, tc >= 90 ? "grave" : tc >= 80 ? "atencion" : "");
  $("t-cpu").textContent = pct(m.cpu || 0);
  $("t-ram").textContent = nf(ram * 100) + " %";
  $("t-temp").textContent = tc ? grados(tc) : "—";
  const arriba = ahora() - m.arranque;
  $("centro").textContent = arriba > 86400 ? nf(Math.floor(arriba / 86400)) + " d" : nf(Math.floor(arriba / 3600)) + " h";
  // valores grandes de 01
  const red = (m.red || {}).eno1 || {};
  const valor = (id, grande, peque) => { const v = $(id); v.replaceChildren(grande, el("small", null, peque)); };
  valor("v-cpu", pct(m.cpu || 0), `carga ${nf(m.carga[0], 2)}`);
  valor("v-ram", gb(m.mem.usada), `de ${gb(m.mem.total)} · swap ${gb(m.mem.swap_usada)}`);
  valor("v-red", "↓ " + bits((red.rx || 0) * 8), `↑ ${bits((red.tx || 0) * 8)}`);
  const io = Object.values(m.io || {});
  valor("v-io", "↓ " + porSeg(io.reduce((a, x) => a + x.lee, 0)), `↑ ${porSeg(io.reduce((a, x) => a + x.escribe, 0))}`);
  pintarSensores(m);
  pintarCinta(m, av);
  añadirMuestra(m);
  if (E.rango === "1h") pintarGraficas();
}

// ---------- cinta ----------
const cintaB = {};
function pintarCinta(m, av) {
  const pista = $("cinta");
  const red = (m.red || {}).eno1 || {};
  const g = m.gpu || {};
  const cont = (E.cont && E.cont.contenedores) || [];
  const items = [
    ["CPU", pct(m.cpu || 0)], ["RAM", gb(m.mem.usada)], ["Swap", gb(m.mem.swap_usada)],
    ["CPU", grados((m.temp || {}).cpu)], ["NVMe", grados((m.temp || {}).nvme)],
    ["RTX 3050", g.estado === "activa" ? grados(g.temp) : "en reposo"],
    ["↓ LAN", bits((red.rx || 0) * 8)], ["↑ LAN", bits((red.tx || 0) * 8)],
    ["Contenedores", cont.length ? `${cont.filter((c) => c.estado === "running").length}/${cont.length}` : "—"],
    ["Avisos", String(av.length)], ["Carga", nf(m.carga[0], 2)],
  ];
  if (!pista.childElementCount) {
    for (let vuelta = 0; vuelta < 2; vuelta++) {
      items.forEach(([n], i) => {
        const s = el("span", null, n);
        const b = el("b");
        s.append(b);
        (cintaB[i] = cintaB[i] || []).push(b);
        pista.append(s);
      });
    }
  }
  items.forEach(([, v], i) => (cintaB[i] || []).forEach((b) => { b.textContent = v; }));
}

// ---------- 03 temperaturas ----------
const SENSORES = [
  { id: "cpu", nombre: "CPU", sub: "AMD Ryzen · Tctl", clave: "t_cpu", aviso: 80, grave: 90 },
  { id: "gpu", nombre: "RTX 3050", sub: "NVIDIA · portátil", clave: "t_gpu", aviso: 80, grave: 88 },
  { id: "igpu", nombre: "Gráfica integrada", sub: "AMD Radeon · Sunshine", clave: "t_igpu", aviso: 80, grave: 90 },
  { id: "nvme", nombre: "NVMe del sistema", sub: "WD SN730 · 512 GB", clave: "t_nvme", aviso: 60, grave: 70 },
  { id: "placa", nombre: "Placa", sub: "ACPI · zona térmica", clave: "t_placa", aviso: 80, grave: 90 },
];
const minis = {};

function pintarMini(id) {
  const g = graficas["m-" + id];
  const s = SENSORES.find((x) => x.id === id);
  if (!g || !E.hist) return;
  g.u.setData([E.hist.t, (E.hist[s.clave] || []).slice()]);
  const st = estadisticas(E.hist[s.clave]);
  const r = $("r-" + id);
  r.replaceChildren();
  if (st) r.append(el("span", null, "mín "), el("b", null, grados(st.min)), document.createTextNode("   "), el("span", null, "máx "), el("b", null, grados(st.max)));
}

function construirSensores() {
  const caja = $("sensores");
  for (const s of SENSORES) {
    const t = el("article", "tarjeta sensor");
    const cab = el("div", "tarjeta-cab");
    cab.append(el("span", "etiqueta", s.nombre), el("span", "estado", "—"));
    cab.lastChild.id = "e-" + s.id;
    const v = el("div", "valor", "—"); v.id = "s-" + s.id;
    const sub = el("div", "resumen"); sub.id = "r-" + s.id;
    const gr = el("div", "grafica mini"); gr.id = "m-" + s.id;
    const ex = el("p", "explica", s.sub); ex.id = "x-" + s.id;
    t.append(cab, v, sub, gr, ex);
    caja.append(t);
    minis[s.id] = true;
  }
  for (const [id, nombre] of [["datos", "Disco de datos"], ["vent", "Ventiladores"], ["bat", "Batería"]]) {
    const t = el("article", "tarjeta sensor");
    const cab = el("div", "tarjeta-cab");
    cab.append(el("span", "etiqueta", nombre), el("span", "estado", "—"));
    cab.lastChild.id = "e-" + id;
    const v = el("div", "valor", "—"); v.id = "s-" + id;
    const kv = el("dl", "kv"); kv.id = "k-" + id;
    t.append(cab, v, kv);
    caja.append(t);
  }
  for (const s of SENSORES) {
    crearGrafica("m-" + s.id, { mini: true, claves: [s.clave], rangoY: (u, min, max) => [Math.min(min, 30) - 2, Math.max(max, 60) + 2], series: [{ nombre: s.nombre, fmt: grados, fmtEje: grados }] });
  }
}

function estadoTexto(id, clase, texto) {
  const e = $("e-" + id);
  if (!e) return;
  e.className = "estado " + clase;
  e.textContent = texto;
}
function kv(id, pares) {
  const dl = $("k-" + id);
  if (!dl) return;
  dl.replaceChildren();
  for (const [k, v] of pares) dl.append(el("dt", null, k), el("dd", null, v));
}

function pintarSensores(m) {
  const t = m.temp || {};
  for (const s of SENSORES) {
    const v = $("s-" + s.id);
    $("m-" + s.id).classList.toggle("oculto", s.id === "gpu" && (m.gpu || {}).estado !== "activa");
    if (s.id === "gpu" && (m.gpu || {}).estado !== "activa") {
      v.className = "valor reposo";
      v.textContent = (m.gpu || {}).estado === "sin_driver" ? "SIN DRIVER" : "EN REPOSO";
      estadoTexto(s.id, "bien", "Apagada");
      $("x-gpu").textContent = "Apagada por ahorro de energía. El panel no la despierta para leerla.";
      continue;
    }
    v.className = "valor";
    const x = t[s.id];
    v.textContent = x === undefined ? "—" : grados(x);
    if (s.id === "gpu") {
      const g = m.gpu;
      v.append(el("small", null, `uso ${nf(g.uso)} % · VRAM ${bytes(g.vram_usada)}`));
      $("x-gpu").textContent = "Encendida: alguien la está usando.";
    }
    if (x === undefined) estadoTexto(s.id, "", "Sin dato");
    else if (x >= s.grave) estadoTexto(s.id, "grave", "Muy caliente");
    else if (x >= s.aviso) estadoTexto(s.id, "atencion", "Caliente");
    else estadoTexto(s.id, "bien", "Normal");
  }
  const vent = m.vent || {};
  const vs = Object.entries(vent);
  $("s-vent").textContent = vs.length ? (vs.every(([, r]) => !r) ? "PARADOS" : vs.map(([, r]) => nf(r)).join(" · ") + " rpm") : "—";
  if (!vs.every(([, r]) => r)) $("s-vent").className = "valor reposo";
  estadoTexto("vent", "bien", vs.every(([, r]) => !r) ? "En silencio" : "Girando");
  kv("vent", vs.map(([k, r]) => [k.replace("fan", "Ventilador "), r ? nf(r) + " rpm" : "parado"]));
  const b = m.bat;
  if (b) {
    $("s-bat").replaceChildren(nf(b.carga) + " %", el("small", null, b.enchufado === false ? "sin corriente" : "enchufado"));
    estadoTexto("bat", b.enchufado === false ? "grave" : (b.salud && b.salud < 70 ? "atencion" : "bien"),
      b.enchufado === false ? "Con batería" : (b.salud && b.salud < 70 ? "Gastada" : "Bien"));
    const estados = { Full: "llena", Charging: "cargando", Discharging: "descargando", "Not charging": "sin cargar" };
    kv("bat", [["Estado", estados[b.estado] || b.estado], ["Salud", b.salud ? nf(b.salud, 1) + " %" : "—"], ["Ciclos", nf(b.ciclos)]]);
  }
}

function pintarDiscoDatos() {
  const h = E.homelab;
  if (!h) return;
  const lista = ((h.resultados || {}).discos || {}).discos || [];
  const d = lista.find((x) => x.nombre === "datos");
  if (!d) return;
  const vivo = (((h.discos_vivos || {}).vivos) || {}).datos;
  const temp = vivo && vivo.temperatura !== undefined ? vivo.temperatura : d.temperatura;
  $("s-datos").replaceChildren(vivo && vivo.reposo ? "EN REPOSO" : grados(temp), el("small", null, vivo && vivo.temperatura !== undefined ? "al momento" : "último SMART"));
  estadoTexto("datos", d.sano === false ? "grave" : temp >= 70 ? "atencion" : "bien", d.sano === false ? "No sano" : temp >= 70 ? "Caliente" : "Normal");
  kv("datos", [["Modelo", d.modelo], ["Conexión", (d.transporte || "").toUpperCase()], ["Horas", nf(d.horas)]]);
}

// ---------- 04 contenedores ----------
const AVISOS_CONT = {
  adguard: "Es el DNS de la casa: mientras esté parado, los equipos usan el DNS de respaldo.",
  "wazuh-indexer": "Wazuh deja de guardar alertas mientras tanto.",
  "wazuh-manager": "Wazuh deja de recibir alertas mientras tanto.",
  immich_postgres: "Immich deja de funcionar mientras tanto.",
  immich_server: "Las fotos no se ven ni se suben mientras tanto.",
  suricata: "Se deja de vigilar la red mientras tanto.",
  beszel: "Beszel deja de guardar gráficas mientras tanto.",
  homepage: "La página de inicio de siempre deja de verse.",
};

function claseCont(c) {
  if (c.estado !== "running") return c.estado === "restarting" ? ["atencion", "Reiniciando"] : ["grave", "Parado"];
  if (c.salud === "enferma") return ["grave", "Enfermo"];
  if (c.salud === "arrancando") return ["atencion", "Arrancando"];
  return ["bien", c.salud === "sana" ? "Sano" : "En marcha"];
}

function filaVisible(c) {
  const busca = E.busca.toLowerCase();
  if (busca && !(c.nombre + " " + c.imagen + " " + c.proyecto).toLowerCase().includes(busca)) return false;
  if (E.filtro === "marcha") return c.estado === "running";
  if (E.filtro === "problemas") return claseCont(c)[0] !== "bien";
  return true;
}

function pintarContenedores() {
  const d = E.cont;
  const tb = $("tabla-cont");
  if (!d || !d.contenedores) {
    if (!tb.childElementCount) { const tr = el("tr"); const td = el("td", null, "Sin datos del ayudante todavía."); td.colSpan = 7; tr.append(td); tb.append(tr); }
    return;
  }
  const lista = d.contenedores;
  const enMarcha = lista.filter((c) => c.estado === "running").length;
  $("titulo-cont").textContent = `${enMarcha} de ${lista.length} en marcha`;
  $("d-cont").textContent = `${enMarcha} / ${lista.length}`;
  const firma = lista.map((c) => c.nombre + c.estado + c.salud).join("|") + E.filtro + E.busca;
  if (firma !== E.firmaCont) {
    E.firmaCont = firma;
    tb.replaceChildren();
    let proyecto = null;
    for (const c of lista.filter(filaVisible)) {
      if (c.proyecto !== proyecto) {
        proyecto = c.proyecto;
        const tr = el("tr", "lista-proyecto");
        const td = el("td", null, proyecto || "sin proyecto"); td.colSpan = 7;
        tr.append(td); tb.append(tr);
      }
      const [clase, texto] = claseCont(c);
      const tr = el("tr");
      tr.dataset.nombre = c.nombre;
      const nombre = el("td", "celda-nombre");
      nombre.append(el("span", "nombre", c.nombre), el("span", "sub", c.puertos.length ? "puerto " + c.puertos.join(", ") : "sin puertos fuera"));
      const imagen = el("td", "num ocultable", c.imagen.replace(/^(docker\.io|ghcr\.io|lscr\.io)\//, ""));
      const acciones = el("td", "celda-acciones");
      const caja = el("div", "acciones");
      if (c.estado === "running") {
        caja.append(boton("Reiniciar", () => confirmarCont("reiniciar", c.nombre)), boton("Parar", () => confirmarCont("parar", c.nombre)));
      } else {
        caja.append(boton("Arrancar", () => confirmarCont("arrancar", c.nombre)));
      }
      acciones.append(caja);
      const estado = el("td", "celda-estado"); estado.append(el("span", "estado " + clase, texto));
      const tdCpu = el("td", "num c-cpu celda-dato"); tdCpu.dataset.etiqueta = "CPU";
      const tdRam = el("td", "num c-ram celda-dato"); tdRam.dataset.etiqueta = "RAM";
      tr.append(estado, nombre, imagen, tdCpu, tdRam, el("td", "num ocultable c-desde"), acciones);
      tb.append(tr);
    }
    if (!tb.childElementCount) { const tr = el("tr"); const td = el("td", null, "Ningún contenedor con ese filtro."); td.colSpan = 7; tr.append(td); tb.append(tr); }
  }
  for (const c of lista) {
    const tr = tb.querySelector(`tr[data-nombre="${CSS.escape(c.nombre)}"]`);
    if (!tr) continue;
    tr.querySelector(".c-cpu").textContent = c.uso ? nf(c.uso.cpu, 1) + " %" : "—";
    tr.querySelector(".c-ram").textContent = c.uso ? bytes(c.uso.ram) : "—";
    tr.querySelector(".c-desde").textContent = traducirDocker(c.texto);
  }
}

function boton(texto, accion, deshabilitado) {
  const b = el("button", "boton-fantasma", texto);
  b.type = "button";
  b.disabled = !!deshabilitado;
  b.addEventListener("click", accion);
  return b;
}

// ---------- confirmación y acciones ----------
let pendiente = null;
function confirmar({ etiqueta, titulo, texto, boton: textoBoton, peligro, ejecutar }) {
  $("conf-etiqueta").textContent = etiqueta;
  $("conf-titulo").textContent = titulo;
  $("conf-texto").textContent = texto;
  const si = $("conf-si");
  si.textContent = textoBoton;
  si.className = "boton-accion" + (peligro ? " peligro" : "");
  si.disabled = false;
  pendiente = ejecutar;
  $("confirmar").showModal();
}

function confirmarCont(tipo, nombre) {
  const textos = {
    reiniciar: "Se para y vuelve a arrancar. Tarda unos segundos; mientras, su web no responde.",
    parar: "Se queda parado hasta que lo arranques desde aquí.",
    arrancar: "Arranca con su configuración de siempre.",
  };
  const extra = tipo === "arrancar" ? "" : (AVISOS_CONT[nombre] ? " " + AVISOS_CONT[nombre] : "");
  const verbo = { reiniciar: "Reiniciar", parar: "Parar", arrancar: "Arrancar" }[tipo];
  confirmar({
    etiqueta: "06 — Contenedores", titulo: `¿${verbo} ${nombre}?`, texto: textos[tipo] + extra,
    boton: verbo, peligro: tipo === "parar",
    ejecutar: () => post("/api/accion", { tipo, contenedor: nombre }),
  });
}

function confirmarTarea(clave, descripcion) {
  confirmar({
    etiqueta: "07 — Tareas", titulo: `¿Ejecutar ahora: ${descripcion}?`,
    texto: "Se lanza en el momento, en segundo plano. Su resultado aparecerá en la tabla cuando termine; sigue también en su horario de siempre.",
    boton: "Ejecutar", peligro: false,
    ejecutar: () => post("/api/accion", { tipo: "tarea", tarea: clave }),
  });
}

async function ejecutarPendiente() {
  const si = $("conf-si");
  si.disabled = true;
  si.textContent = "Un momento…";
  try {
    await pendiente();
    toast("Hecho. Queda en el historial de acciones.");
  } catch (e) {
    toast("No se pudo: " + e.message);
  }
  $("confirmar").close();
  pendiente = null;
  E.firmaCont = "";
  refrescarContenedores();
  refrescarAcciones();
  setTimeout(refrescarHomelab, 1500);
}

// ---------- 05 tareas ----------
function pintarTareas() {
  const h = E.homelab;
  const tb = $("tabla-tareas");
  const t = h && h.temporizadores;
  tb.replaceChildren();
  if (!t || !t.temporizadores) { const tr = el("tr"); const td = el("td", null, "Sin datos del ayudante todavía."); td.colSpan = 6; tr.append(td); tb.append(tr); return; }
  const lista = [...t.temporizadores].sort((a, b) => (a.proxima || 9e12) - (b.proxima || 9e12));
  for (const x of lista) {
    let clase = "", texto = "—";
    if (x.activa === "activating" || x.activa === "active") { clase = "atencion"; texto = "En curso"; }
    else if (x.resultado === "success") { clase = "bien"; texto = "Bien"; }
    else if (x.resultado) { clase = "grave"; texto = "Falló"; }
    const tr = el("tr");
    const e = el("td", "celda-estado"); e.append(el("span", "estado " + clase, texto));
    const n = el("td", "celda-nombre");
    const desc = (x.descripcion || "").replace(/^Homelab:\s*/i, "");
    n.append(el("span", "nombre", desc || x.unidad), el("span", "sub", x.unidad.replace(/\.service$/, "")));
    const acc = el("td", "celda-acciones"); const caja = el("div", "acciones");
    if (x.tarea) caja.append(boton("Ejecutar ahora", () => confirmarTarea(x.tarea, desc || x.unidad), clase === "atencion"));
    acc.append(caja);
    const tdUlt = el("td", "num celda-dato", x.ultima ? relativo(x.ultima) : "nunca"); tdUlt.dataset.etiqueta = "Última";
    const tdProx = el("td", "num celda-dato", x.proxima ? (x.proxima < ahora() ? "ahora" : relativo(x.proxima)) : "—"); tdProx.dataset.etiqueta = "Próxima";
    tr.append(e, n, tdUlt, el("td", "num ocultable", x.duracion !== null ? duracion(x.duracion) : "—"), tdProx, acc);
    tb.append(tr);
  }
}

async function refrescarAcciones() {
  try {
    const d = await api("/api/acciones");
    const ul = $("historial-acciones");
    ul.replaceChildren();
    if (!d.acciones.length) { ul.append(el("li", null, "Todavía no se ha hecho nada desde el panel.")); return; }
    const nombres = { reiniciar: "Reiniciar", parar: "Parar", arrancar: "Arrancar", tarea: "Ejecutar" };
    for (const a of d.acciones.slice(0, 10)) {
      const li = el("li");
      const izq = el("span");
      izq.append(el("b", null, `${nombres[a.accion] || a.accion} ${a.objetivo}`), document.createTextNode(` · ${a.quien} desde ${a.ip} · ${relativo(a.ts)}`));
      const der = el("span", "estado " + (a.ok ? "bien" : "grave"), a.ok ? "Hecho" : "Falló");
      if (!a.ok && a.error) der.title = a.error;
      li.append(izq, der);
      ul.append(li);
    }
  } catch (e) { /* se reintenta luego */ }
}

// ---------- 06 seguridad ----------
function caja(padre, { etiqueta, estado, valor, peque, pares, top, enlace }) {
  const t = el("article", "tarjeta");
  const cab = el("div", "tarjeta-cab");
  cab.append(el("span", "etiqueta", etiqueta));
  if (estado) cab.append(el("span", "estado " + estado[0], estado[1]));
  const v = el("div", "valor", valor);
  if (peque) v.append(el("small", null, peque));
  t.append(cab, v);
  if (pares && pares.length) {
    const dl = el("dl", "kv");
    for (const [k, x] of pares) dl.append(el("dt", null, k), el("dd", null, x));
    t.append(dl);
  }
  if (top && top.length) {
    const ul = el("ul", "top");
    for (const [k, x] of top) { const li = el("li"); li.append(el("span", null, k), el("b", null, x)); ul.append(li); }
    t.append(ul);
  }
  if (enlace) {
    const p = el("p");
    const a = el("a", "enlace", enlace[0]);
    a.href = enlace[1]; a.target = "_blank"; a.rel = "noopener noreferrer";
    p.append(a); t.append(p);
  }
  padre.append(t);
}

function pintarSeguridad() {
  const h = E.homelab;
  if (!h) return;
  const r = h.resultados || {};
  const padre = $("cajas-seguridad");
  padre.replaceChildren();
  const wz = r.wazuh;
  if (wz) {
    const pn = wz.por_nivel || {};
    const ags = wz.agentes || [];
    const ag = ags[0];
    const agMal = ags.some((x) => x.estado !== "Active");
    const cWz = Object.entries(wz.contenedores || {});
    const cWzOk = cWz.filter(([, est]) => est === "running").length;
    const cWzMal = cWz.length > 0 && cWzOk < cWz.length;
    const estWz = (!wz.ok || cWzMal) ? ["grave", cWzMal ? "Contenedor caído" : "Con fallos"]
      : (pn.graves || agMal) ? ["atencion", pn.graves ? "Hay graves" : "Agente caído"]
      : ["bien", "En marcha"];
    const paresWz = [
      ["Leves", nf(pn.leves)], ["Medias", nf(pn.medias)], ["Graves", nf(pn.graves)],
      ["Graves nuevas", nf(wz.n_graves_nuevas || 0)],
      ["CIS", wz.cis !== undefined ? nf(wz.cis) + " %" : "—"],
      ["Agente", ag ? (ag.estado === "Active" ? "conectado" : ag.estado) : "—"],
    ];
    if (cWz.length) paresWz.push(["Contenedores", `${cWzOk}/${cWz.length}`]);
    paresWz.push(["Versión", wz.version || "—"], ["Resumen", relativo(wz.hora)]);
    caja(padre, {
      etiqueta: "Wazuh", estado: estWz,
      valor: nf(wz.total_24h), peque: "alertas en 24 h",
      pares: paresWz,
      top: (wz.graves && wz.graves.length ? wz.graves : wz.frecuentes || []).slice(0, 4).map((x) => [x.regla, nf(x.n)]),
      enlace: ["Abrir Wazuh", urlServicio("Wazuh") || `https://${HOST}:8443`],
    });
  }
  const su = r.suricata;
  if (su) {
    const pg = su.por_gravedad || {};
    caja(padre, {
      etiqueta: "Suricata · red", estado: su.contenedor !== "running" ? ["grave", "Parado"] : su.n_graves_nuevas ? ["grave", "Graves nuevas"] : ["bien", "Vigilando"],
      valor: nf(su.total_24h), peque: "alertas en 24 h",
      pares: [["Graves (1)", nf(pg["1"] || 0)], ["Medias (2)", nf(pg["2"] || 0)], ["Bajas (3)", nf(pg["3"] || 0)],
        ["Reglas", nf(su.reglas)], ["Reglas al día", relativo(su.reglas_hora)]],
      top: (su.frecuentes || []).slice(0, 4).map((x) => [x.firma.replace(/^ET /, ""), nf(x.n)]),
    });
  }
  const sp = r.spamhaus;
  if (sp) {
    const paresSp = [["Actualizado", relativo(sp.hora)], ["Tabla", "inet homelab_spamhaus"]];
    if (sp.error) paresSp.push(["Error", String(sp.error).slice(0, 80)]);
    caja(padre, {
      etiqueta: "Spamhaus DROP", estado: sp.ok ? ["bien", "Activo"] : ["grave", "Con fallos"],
      valor: nf(sp.redes), peque: "redes bloqueadas",
      pares: paresSp,
    });
  }
  const av = r.antivirus;
  if (av) {
    const firmasViejas = av.firmas_hora && (ahora() - av.firmas_hora) > 3 * 86400;
    const escaneoViejo = av.hora && (ahora() - av.hora) > 50 * 3600;
    const estAv = av.n_infectados ? ["grave", "Detecciones"]
      : !av.ok ? ["atencion", "Con fallos"]
      : firmasViejas ? ["atencion", "Firmas viejas"]
      : escaneoViejo ? ["atencion", "Sin escaneo"]
      : ["bien", "Limpio"];
    const verFirmas = av.firmas ? String(av.firmas).split("/").slice(0, 2).join("/") : "—";
    caja(padre, {
      etiqueta: "Antivirus · ClamAV", estado: estAv,
      valor: av.n_infectados ? nf(av.n_infectados) : "Limpio", peque: av.n_infectados ? "detecciones" : `${nf(av.archivos)} archivos`,
      pares: [["Último análisis", relativo(av.hora)], ["Modo", av.modo || "—"], ["Duración", duracion(av.duracion)], ["Errores", nf(av.errores)],
        ["Base", verFirmas], ["Firmas", relativo(av.firmas_hora)]],
      top: (av.infectados || []).slice(0, 4).map((x) => [String(x), ""]),
    });
  }
  const cu = r.cuarentena;
  if (cu) {
    const nAislados = cu.en_cuarentena !== null && cu.en_cuarentena !== undefined ? cu.en_cuarentena : cu.cuarentena_hist;
    caja(padre, {
      etiqueta: "Cuarentena · media", estado: nAislados ? ["atencion", "Con aislados"] : ["bien", "Limpia"],
      valor: nf(nAislados), peque: nAislados === 1 ? "archivo aislado" : "archivos aislados",
      pares: [["Analizados", nf(cu.analizados)], ["Permitidos", nf(cu.permitidos)],
        ["Aislados (hist.)", nf(cu.cuarentena_hist)], ["Último análisis", cu.hora ? relativo(cu.hora) : "—"]],
      top: (cu.aislados || []).slice(0, 4).map((x) => [String(x), "cuarentena"]),
    });
  }
  const ai = r.aide;
  if (ai) {
    const cm = ai.cambios || {};
    caja(padre, {
      etiqueta: "Integridad · AIDE", estado: (cm.criticos || []).length ? ["grave", "Críticos"] : ai.ok ? ["bien", "Sin sorpresas"] : ["atencion", "Con fallos"],
      valor: nf((cm.actualizaciones || 0) + (cm.repositorio || 0) + (cm.n_otros || 0) + (cm.criticos || []).length), peque: "cambios",
      pares: [["Comprobado", relativo(ai.hora)], ["Archivos vigilados", nf(ai.total)], ["De paquetes", nf(cm.actualizaciones)], ["Del repositorio", nf(cm.repositorio)],
        ["Otros", nf(cm.n_otros)], ["Críticos", nf((cm.criticos || []).length)], ["Duración", duracion(ai.duracion)]],
      top: (cm.criticos || []).slice(0, 4).map((x) => [String(x), ""]),
    });
  }
  const si = h.sistema || {};
  const bans = si.fail2ban || [];
  const f2b = (r.snapshot || {}).fail2ban_sshd;
  const paresF2b = [["Datos", relativo(si.hora)]];
  if (f2b && f2b.totales !== undefined) paresF2b.push(["Bloqueos (hist.)", nf(f2b.totales)]);
  caja(padre, {
    etiqueta: "Fail2ban · SSH", estado: bans.length ? ["atencion", "Bloqueos"] : ["bien", "Activo"], valor: nf(bans.length), peque: bans.length === 1 ? "IP bloqueada" : "IP bloqueadas",
    pares: paresF2b, top: bans.slice(0, 6).map((ip) => [ip, "bloqueada"]),
  });
  const ap = h.apt || {};
  const errores = si.actualizaciones || [];
  const tApt = ((h.temporizadores || {}).temporizadores || []).find((x) => x.unidad === "homelab-apt-nightly.service");
  const paresApt = [["Comprobado", relativo(ap.hora)], ["Errores (días)", nf(errores.length)]];
  if (tApt) paresApt.push(["Nocturna", tApt.ultima ? `${tApt.resultado === "success" ? "bien" : (tApt.resultado || "—")} · ${relativo(tApt.ultima)}` : "nunca"]);
  caja(padre, {
    etiqueta: "Actualizaciones · APT", estado: errores.length ? ["atencion", "Con errores"] : (ap.seguridad ? ["atencion", "Pendientes"] : ["bien", "Al día"]),
    valor: ap.total !== undefined ? nf(ap.total) : "—", peque: `pendientes · ${nf(ap.seguridad || 0)} de seguridad`,
    pares: paresApt,
    top: (ap.paquetes || []).slice(0, 6).map((p) => [p.nombre, p.seguridad ? "seguridad" : p.version]),
  });
  const act = r.actualizador;
  if (act) {
    const svcs = act.servicios || [];
    const actualizados = svcs.filter((s) => s.resultado === "actualizado");
    const fallos = svcs.filter((s) => s.resultado === "omitido" || s.resultado === "fallo" || s.resultado === "vuelto");
    const manuales = svcs.filter((s) => s.resultado === "sin cambios" && s.motivo && s.motivo !== "al día");
    const alDia = svcs.filter((s) => s.resultado === "sin cambios" && (!s.motivo || s.motivo === "al día"));
    const topAct = [
      ...fallos.map((s) => [s.servicio, s.resultado]),
      ...actualizados.map((s) => [s.servicio, s.a ? `→ ${s.a}` : "actualizado"]),
      ...manuales.map((s) => [s.servicio, s.a ? `manual (${s.a})` : "manual"]),
    ].slice(0, 6);
    caja(padre, {
      etiqueta: "Actualizador · Docker",
      estado: fallos.length ? ["atencion", "Con problemas"] : ["bien", "Al día"],
      valor: fallos.length ? nf(fallos.length) : nf(actualizados.length),
      peque: fallos.length ? (fallos.length === 1 ? "servicio omitido/fallo" : "servicios omitidos/fallos") : "actualizados hoy",
      pares: [["Última ejecución", relativo(act.hora)], ["Actualizados", nf(actualizados.length)],
        ["Omitidos / fallos", nf(fallos.length)], ["A mano", nf(manuales.length)], ["Al día", nf(alDia.length)]],
      top: topAct,
    });
  }
  const snap = r.snapshot;
  if (snap) {
    const anom = snap.anomalias_activas || {};
    const aSeg = anom.seguridad || [];
    const aRen = anom.rendimiento || [];
    const totalAnom = aSeg.length + aRen.length;
    const retrasado = snap.generado_ts && (ahora() - snap.generado_ts) > 900;
    const estSnap = aSeg.length ? ["grave", "Anomalías"]
      : aRen.length ? ["atencion", "Rendimiento"]
      : retrasado ? ["atencion", "Retrasado"]
      : ["bien", "En orden"];
    const fmtAnom = (x) => (typeof x === "string" ? x : (x && (x.tipo || x.clave || x.mensaje || JSON.stringify(x))) || "—");
    const orcaEst = si.orca_estado === "active" ? "activo" : (si.orca_estado || "—");
    caja(padre, {
      etiqueta: "Vigilancia · agentes", estado: estSnap,
      valor: nf(totalAnom), peque: totalAnom === 1 ? "anomalía activa" : "anomalías activas",
      pares: [["Snapshot", snap.generado_ts ? relativo(snap.generado_ts) : "—"],
        ["Orca Server", orcaEst], ["Seguridad", nf(aSeg.length)], ["Rendimiento", nf(aRen.length)]],
      top: [...aSeg.map((x) => [fmtAnom(x), "seguridad"]), ...aRen.map((x) => [fmtAnom(x), "rendimiento"])].slice(0, 6),
    });
  }
}

// ---------- 07 copias ----------
function pintarCopias() {
  const h = E.homelab;
  if (!h) return;
  const r = h.resultados || {};
  const padre = $("cajas-copias");
  padre.replaceChildren();
  for (const rp of ((r.copias || {}).repos || [])) {
    caja(padre, {
      etiqueta: "Copia · " + rp.nombre, estado: rp.ok ? ["bien", "Bien"] : ["grave", "Falló"],
      valor: relativo(rp.comprobado || r.copias.fin), peque: "última",
      pares: [["Qué", rp.que], ["Instantánea", rp.instantanea || "—"], ["Archivos", nf(rp.archivos)], ["Copiado", bytes(rp.copiado, 1000)],
        ["Nuevo", bytes(rp.nuevo, 1000)], ["Ocupa", bytes(rp.ocupa, 1000)], ["Comprobación", rp.comprobacion || "—"]],
    });
  }
  const sn = r.snapshots;
  if (sn) {
    const fecha = (s) => s ? s.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)$/, "$3/$2 $4:$5") : "—";
    caja(padre, {
      etiqueta: "Snapshots · btrfs", estado: sn.ok ? ["bien", "Bien"] : ["grave", "Falló"], valor: relativo(sn.hora), peque: "último",
      pares: Object.entries(sn.subvolumenes || {}).map(([k, v]) => [k, `${nf(v.n)} · último ${fecha(v.ultimo)}`]),
    });
  }
  const ex = r.externa;
  if (ex) {
    const fecha = (s) => s ? s.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)$/, "$3/$2 $4:$5") : "—";
    const uok = ex.ultimo_ok || {};
    const ec = ex.copias;
    if (ec) {
      const estEc = ec.conectado === false ? ["atencion", "Desconectado"] : (ec.ok ? ["bien", "Bien"] : ["grave", "Falló"]);
      const paresEc = [];
      for (const rp of (ec.repos || [])) {
        paresEc.push([rp.nombre, `${nf(rp.instantaneas)} inst. · ${bytes(rp.ocupa, 1000)}`]);
      }
      if (ec.uso) paresEc.push(["Disco", `${bytes(ec.uso.libre, 1000)} libres (${nf(ec.uso.pc, 1)} %)`]);
      caja(padre, {
        etiqueta: "Copia externa · HDD", estado: estEc,
        valor: uok.copias ? relativo(uok.copias) : (ec.conectado === false ? "Sin disco" : "—"), peque: "última",
        pares: paresEc,
      });
    }
    const er = ex.replica;
    if (er) {
      const estEr = er.conectado === false ? ["atencion", "Desconectado"] : (er.ok ? ["bien", "Bien"] : ["grave", "Falló"]);
      const paresEr = Object.entries(er.subvolumenes || {}).map(([k, v]) => [k, `${nf(v.n)} · último ${fecha(v.ultimo)}`]);
      if (er.immich) paresEr.push(["Immich", `${er.immich.ok ? "bien" : "falló"} · ${nf(er.immich.n)}`]);
      if (er.uso) paresEr.push(["Disco", `${bytes(er.uso.libre, 1000)} libres (${nf(er.uso.pc, 1)} %)`]);
      if ((er.errores || []).length) paresEr.push(["Errores", nf(er.errores.length)]);
      caja(padre, {
        etiqueta: "Réplica · btrfs HDD", estado: estEr,
        valor: uok.replica ? relativo(uok.replica) : (er.conectado === false ? "Sin disco" : "—"), peque: "última",
        pares: paresEr,
      });
    }
  }
  const vivos = ((h.discos_vivos || {}).vivos) || {};
  for (const d of ((r.discos || {}).discos || [])) {
    const vivo = vivos[d.nombre];
    caja(padre, {
      etiqueta: "Disco · " + d.nombre, estado: d.sano === false ? ["grave", "No sano"] : ["bien", "Sano"],
      valor: grados(vivo && vivo.temperatura !== undefined ? vivo.temperatura : d.temperatura), peque: d.punto,
      pares: [["Modelo", d.modelo], ["Horas", nf(d.horas)], ["Desgaste", d.desgaste !== undefined ? nf(d.desgaste) + " %" : "—"],
        ["Escrito", d.escrito_tb !== undefined ? nf(d.escrito_tb, 1) + " TB" : "—"], ["Reserva", d.reserva !== undefined ? nf(d.reserva) + " %" : "—"],
        ["Apagados bruscos", nf(d.apagados_bruscos)]],
    });
  }
  const t = el("article", "tarjeta");
  const cab = el("div", "tarjeta-cab"); cab.append(el("span", "etiqueta", "Espacio"));
  t.append(cab);
  for (const e of (h.espacio || [])) {
    const uso = e.total ? e.usado / e.total : 0;
    const fila = el("div");
    const tx = el("div", "tarjeta-cab");
    tx.append(el("span", "mono", e.punto), el("span", "resumen", `${bytes(e.libre, 1000)} libres de ${bytes(e.total, 1000)}`));
    const barra = el("div", "barra-cap");
    const s = el("span", uso > 0.95 ? "grave" : uso > 0.9 ? "atencion" : "");
    s.style.width = Math.max(1, uso * 100).toFixed(1) + "%";
    barra.append(s);
    fila.append(tx, barra);
    fila.title = `${nf(uso * 100)} % usado`;
    t.append(fila);
  }
  padre.append(t);
}

// ---------- 01 accesos ----------
function pintarAccesos(d) {
  const padre = $("accesos-grupos");
  padre.replaceChildren();
  // Una sola rejilla, en el orden de servicios.json; el grupo va en cada tarjeta.
  for (const g of d.grupos || []) {
    for (const s of g.servicios) {
      const a = el("a", "tarjeta acceso");
      if (/^(https?|smb):\/\//.test(s.url)) a.href = s.url;
      a.target = "_blank"; a.rel = "noopener noreferrer";
      let est;
      if (s.vivo === null || s.vivo === undefined) est = ["", "Externo"];
      else if (s.vivo) est = ["bien", s.ms !== undefined ? `${s.ms} ms` : "En línea"];
      else est = ["grave", "Sin respuesta"];
      const cab = el("div", "acceso-cab");
      cab.append(el("span", "etiqueta", g.grupo), el("span", "estado " + est[0], est[1]));
      const nombre = el("h4", null, s.nombre);
      const flecha = el("span", "flecha", "↗");
      flecha.setAttribute("aria-hidden", "true");
      nombre.append(flecha);
      const pie = [s.url.replace(/^https?:\/\//, "")];
      if (s.http) pie.push(`HTTP ${s.http}`);
      if (s.tls_dias !== null && s.tls_dias !== undefined) pie.push(`TLS ${s.tls_dias} d`);
      a.append(cab, nombre, el("p", null, s.que), el("span", "url", pie.join(" · ")));
      padre.append(a);
    }
  }
}

// ---------- 08 kairos ----------
let kairosTokenReciente = "";
let kairosSnippetReciente = "";
let kairosConfirmFn = null;

function fechaIsoCorta(iso) {
  if (!iso) return "Nunca";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : fechaCorta.format(d);
}

async function copiarTexto(texto, etiqueta) {
  try {
    await navigator.clipboard.writeText(texto);
    toast(etiqueta + " copiado al portapapeles.");
  } catch (e) {
    toast("No se pudo copiar automáticamente; selecciónalo manualmente.");
  }
}

function mostrarTokenCreado(token, scope) {
  const caja = $("kairos-token-creado");
  const valEl = $("kairos-token-valor");
  const snipEl = $("kairos-mado-snippet");
  const btnMado = $("kairos-copiar-mado");
  kairosTokenReciente = token;
  valEl.textContent = token;
  caja.classList.remove("oculto");

  const lan = (E.kairos && E.kairos.lan_url) || "http://<IP_SERVIDOR>:3080";
  const ts = (E.kairos && E.kairos.tailscale_url) || "http://<IP_TAILSCALE_SERVIDOR>:3080";

  if (scope === "mcp" || scope === "full") {
    kairosSnippetReciente =
      `# %APPDATA%\\mado\\config.toml\n` +
      `kairos_url = "${lan}" # o Tailscale: "${ts}"\n` +
      `kairos_token = "${token}"`;
    snipEl.textContent = kairosSnippetReciente;
    snipEl.classList.remove("oculto");
    btnMado.textContent = "Copiar config Mado";
    btnMado.classList.remove("oculto");
  } else if (scope === "expense") {
    kairosSnippetReciente =
      `POST ${ts}/api/expenses/quick\n` +
      `Authorization: Bearer ${token}\n` +
      `{"merchant": "Comercio", "amount": "Importe", "source": "apple_pay"}`;
    snipEl.textContent = kairosSnippetReciente;
    snipEl.classList.remove("oculto");
    btnMado.textContent = "Copiar plantilla Apple Pay";
    btnMado.classList.remove("oculto");
  } else {
    kairosSnippetReciente = "";
    snipEl.classList.add("oculto");
    btnMado.classList.add("oculto");
  }
}

function confirmarKairos(etiqueta, titulo, texto, peligro, fn) {
  $("conf-etiqueta").textContent = etiqueta;
  $("conf-titulo").textContent = titulo;
  $("conf-texto").textContent = texto;
  $("conf-si").classList.toggle("peligro", Boolean(peligro));
  kairosConfirmFn = fn;
  $("confirmar").showModal();
}

function pintarKairos(d) {
  E.kairos = d;
  const est = $("kairos-estado");
  const meta = $("kairos-meta");
  const cajaVinc = $("kairos-vincular-caja");
  const cont = $("kairos-contenido");

  if (!d || !d.conectado) {
    est.className = "estado atencion";
    est.textContent = "Sin vincular";
    meta.textContent = (d && d.motivo) || "";
    $("kairos-vincular-motivo").textContent = (d && d.motivo) || "";
    cajaVinc.classList.remove("oculto");
    cont.classList.add("oculto");
    return;
  }

  est.className = "estado bien";
  est.textContent = "Conectado · " + ((d.admin && d.admin.username) || "admin");
  const pend = d.recordatorios_pendientes || 0;
  const tot = d.recordatorios_total || 0;
  meta.textContent = `${pend} pendientes / ${tot} recordatorios · ${(d.tokens || []).length} tokens`;
  cajaVinc.classList.add("oculto");
  cont.classList.remove("oculto");

  // Tabla de tokens
  const tbTk = $("kairos-tabla-tokens");
  tbTk.replaceChildren();
  const tokens = d.tokens || [];
  if (!tokens.length) {
    const tr = el("tr");
    const td = el("td", "resumen", "No hay tokens de API creados.");
    td.colSpan = 5;
    tr.append(td);
    tbTk.append(tr);
  }
  for (const t of tokens) {
    const tr = el("tr");
    const tdNom = el("td", "celda-nombre");
    tdNom.append(el("span", "nombre", t.name || "—"));
    const tdSc = el("td", "celda-estado");
    tdSc.append(el("span", "kairos-scope", t.scope || "—"));
    const tdPre = el("td", "num celda-dato", (t.prefix || "") + "…");
    tdPre.dataset.etiqueta = "Prefijo";
    const tdUso = el("td", "num ocultable celda-dato", fechaIsoCorta(t.last_used_at));
    tdUso.dataset.etiqueta = "Último uso";
    const tdAcc = el("td", "celda-acciones");
    const acc = el("div", "acciones");
    const bRev = el("button", "boton-fantasma", "Revocar");
    bRev.type = "button";
    bRev.addEventListener("click", () => confirmarKairos(
      "Kairos · Token",
      `Revocar "${t.name}"`,
      `El token ${t.prefix}… (${t.scope}) dejará de funcionar de inmediato.`,
      true,
      async () => {
        await del(`/api/kairos/tokens/${t.id}`);
        toast(`Token "${t.name}" revocado.`);
        await refrescarKairos();
        await refrescarAcciones();
      }
    ));
    acc.append(bRev);
    tdAcc.append(acc);
    tr.append(tdNom, tdSc, tdPre, tdUso, tdAcc);
    tbTk.append(tr);
  }

  // Tabla de usuarios
  const tbUs = $("kairos-tabla-usuarios");
  tbUs.replaceChildren();
  const usuarios = d.usuarios || [];
  $("kairos-usuarios-total").textContent = `${usuarios.length} cuenta${usuarios.length === 1 ? "" : "s"}`;
  const adminId = d.admin && d.admin.id;
  for (const u of usuarios) {
    const tr = el("tr");
    const tdNom = el("td", "celda-nombre");
    tdNom.append(el("span", "nombre", u.username));
    const tdRol = el("td", "celda-dato");
    tdRol.dataset.etiqueta = "Rol";
    tdRol.append(el("span", "kairos-scope", u.role));
    const tdLim = el("td", "num celda-dato", `${u.ai_daily_limit}/día`);
    tdLim.dataset.etiqueta = "Límite IA";
    const td2fa = el("td", "num ocultable celda-dato", u.totp_enabled ? "Activo" : "No");
    td2fa.dataset.etiqueta = "2FA";
    const tdEst = el("td", "celda-estado");
    tdEst.append(el("span", "estado " + (u.active ? "bien" : "grave"), u.active ? "Activo" : "Desactivado"));
    const tdAcc = el("td", "celda-acciones");
    const acc = el("div", "acciones");
    if (u.id !== adminId) {
      if (u.role !== "admin") {
        const bDev = el("button", "boton-fantasma", "Revocar dispositivo");
        bDev.type = "button";
        bDev.addEventListener("click", () => confirmarKairos(
          "Kairos · Sesión",
          `Revocar dispositivo de ${u.username}`,
          "Se cerrarán sus sesiones activas y podrá entrar desde un nuevo dispositivo.",
          false,
          async () => {
            await del(`/api/kairos/usuarios/${u.id}/sesiones`);
            toast(`Dispositivo de ${u.username} revocado.`);
            await refrescarAcciones();
          }
        ));
        acc.append(bDev);
      }
      const bAct = el("button", "boton-fantasma", u.active ? "Desactivar" : "Activar");
      bAct.type = "button";
      bAct.addEventListener("click", () => confirmarKairos(
        "Kairos · Usuario",
        `${u.active ? "Desactivar" : "Activar"} a ${u.username}`,
        u.active
          ? "El usuario no podrá iniciar sesión y sus sesiones actuales se cerrarán."
          : "El usuario volverá a tener acceso a Kairos.",
        u.active,
        async () => {
          await patch(`/api/kairos/usuarios/${u.id}`, { active: !u.active });
          toast(`Usuario ${u.username} ${u.active ? "desactivado" : "activado"}.`);
          await refrescarKairos();
          await refrescarAcciones();
        }
      ));
      acc.append(bAct);
    } else {
      acc.append(el("span", "resumen", "Admin actual"));
    }
    tdAcc.append(acc);
    tr.append(tdNom, tdRol, tdLim, td2fa, tdEst, tdAcc);
    tbUs.append(tr);
  }
}

async function refrescarKairos() {
  try {
    const d = await api("/api/kairos/resumen");
    pintarKairos(d);
  } catch (e) {
    if (e.message !== "sin sesión") {
      $("kairos-estado").className = "estado grave";
      $("kairos-estado").textContent = "Error";
    }
  }
}

async function crearTokenKairos(name, scope) {
  const msg = $("kairos-token-msg");
  msg.textContent = "";
  msg.className = "mensaje";
  try {
    const r = await post("/api/kairos/tokens", { name, scope });
    if (r.token) mostrarTokenCreado(r.token, scope);
    toast(`Token "${name}" (${scope}) generado.`);
    await refrescarKairos();
    await refrescarAcciones();
  } catch (e) {
    msg.textContent = e.message;
    msg.className = "mensaje grave";
  }
}

function iniciarKairos() {
  $("kairos-refrescar").addEventListener("click", refrescarKairos);
  $("kairos-copiar-token").addEventListener("click", () => {
    if (kairosTokenReciente) copiarTexto(kairosTokenReciente, "Token");
  });
  $("kairos-copiar-mado").addEventListener("click", () => {
    if (kairosSnippetReciente) copiarTexto(kairosSnippetReciente, "Configuración");
  });
  $("kairos-btn-mado").addEventListener("click", () => crearTokenKairos("Mado Windows 11", "mcp"));
  $("kairos-btn-apple").addEventListener("click", () => crearTokenKairos("Apple Pay Shortcuts", "expense"));

  $("kairos-vincular-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const msg = $("kairos-vincular-msg");
    msg.textContent = "Vinculando…";
    msg.className = "mensaje";
    try {
      await post("/api/kairos/vincular", {
        usuario: $("kv-user").value.trim(),
        clave: $("kv-pass").value,
        totp: $("kv-totp").value.trim(),
      });
      $("kv-pass").value = "";
      $("kv-totp").value = "";
      msg.textContent = "";
      toast("Homelab Panel vinculado con Kairos.");
      await refrescarKairos();
      await refrescarAcciones();
    } catch (e) {
      msg.textContent = e.message;
      msg.className = "mensaje grave";
    }
  });

  $("kairos-token-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const nombre = $("kt-nombre").value.trim();
    const scope = $("kt-scope").value;
    if (!nombre) return;
    await crearTokenKairos(nombre, scope);
    $("kt-nombre").value = "";
  });

  $("kairos-user-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const msg = $("kairos-user-msg");
    msg.textContent = "";
    msg.className = "mensaje";
    const username = $("ku-nombre").value.trim();
    const password = $("ku-pass").value;
    const role = $("ku-rol").value;
    const ai_daily_limit = Math.max(0, Number($("ku-limite").value) || 0);
    try {
      await post("/api/kairos/usuarios", { username, password, role, ai_daily_limit });
      $("ku-nombre").value = "";
      $("ku-pass").value = "";
      $("ku-rol").value = "user";
      $("ku-limite").value = "25";
      msg.textContent = `Usuario "${username}" creado correctamente.`;
      msg.className = "mensaje bien";
      toast(`Usuario ${username} (${role}) creado en Kairos.`);
      await refrescarKairos();
      await refrescarAcciones();
    } catch (e) {
      msg.textContent = e.message;
      msg.className = "mensaje grave";
    }
  });
}

// ---------- bucles ----------
async function refrescarEstado() {
  try {
    const d = await api("/api/estado");
    pintarEstado(d);
    $("pie").textContent = `Usuario ${d.quien} · ${d.ayudante_error ? "ayudante sin respuesta" : "ayudante bien"}`;
  } catch (e) {
    if (e.message !== "sin sesión") $("subtitulo").textContent = "Sin conexión con el panel. Reintentando…";
  }
}
async function refrescarContenedores() {
  try { E.cont = await api("/api/contenedores"); pintarContenedores(); } catch (e) { /* luego */ }
}
async function refrescarHomelab() {
  try { E.homelab = await api("/api/homelab"); pintarTareas(); pintarSeguridad(); pintarCopias(); pintarDiscoDatos(); } catch (e) { /* luego */ }
}
async function refrescarServicios() {
  try {
    const d = await api("/api/servicios");
    E.servicios = d;
    pintarAccesos(d);
    if (E.homelab) pintarSeguridad();
  } catch (e) { /* luego */ }
}
function cada(ms, f) {
  const paso = async () => { await f(); setTimeout(paso, document.hidden ? Math.max(ms, 15000) : ms); };
  paso();
}

function iniciar() {
  prepararGraficas();
  construirSensores();
  // rango
  document.querySelectorAll(".rango button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.rango === E.rango));
    b.addEventListener("click", () => {
      E.rango = b.dataset.rango; guardar("rango", E.rango);
      // Hay un selector en Rendimiento y otro en Temperaturas: van a la par.
      document.querySelectorAll(".rango button").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.rango === E.rango)));
      cargarHistorial();
    });
  });
  // filtros
  document.querySelectorAll(".chip").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.filtro === E.filtro));
    b.addEventListener("click", () => {
      E.filtro = b.dataset.filtro; guardar("filtro", E.filtro);
      document.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      pintarContenedores();
    });
  });
  $("buscar").addEventListener("input", (e) => { E.busca = e.target.value; pintarContenedores(); });
  $("conf-no").addEventListener("click", () => { kairosConfirmFn = null; $("confirmar").close(); });
  $("confirmar").addEventListener("cancel", () => { kairosConfirmFn = null; });
  $("conf-si").addEventListener("click", async () => {
    if (kairosConfirmFn) {
      const fn = kairosConfirmFn;
      kairosConfirmFn = null;
      $("confirmar").close();
      try { await fn(); } catch (e) { toast("Error: " + e.message); }
      return;
    }
    ejecutarPendiente();
  });
  iniciarKairos();
  $("salir").addEventListener("click", async () => { try { await post("/api/salir"); } finally { location.href = "/entrar"; } });
  // reloj
  setInterval(() => { $("reloj").textContent = horaSeg.format(new Date()); }, 1000);
  // aparición al bajar y sección activa
  const io = new IntersectionObserver((es) => es.forEach((x) => { if (x.isIntersecting) { x.target.classList.add("visible"); io.unobserve(x.target); } }), { threshold: 0.08 });
  document.querySelectorAll(".revelar").forEach((x) => io.observe(x));
  const enlaces = [...document.querySelectorAll(".indice a")];
  const activo = new IntersectionObserver((es) => es.forEach((x) => {
    if (x.isIntersecting) enlaces.forEach((a) => a.classList.toggle("activo", a.getAttribute("href") === "#" + x.target.id));
  }), { rootMargin: "-40% 0px -55% 0px" });
  document.querySelectorAll("main section").forEach((s) => activo.observe(s));

  cargarHistorial();
  cada(2000, refrescarEstado);
  cada(5000, refrescarContenedores);
  cada(30000, refrescarHomelab);
  cada(60000, refrescarServicios);
  cada(30000, refrescarAcciones);
  cada(60000, refrescarKairos);
  cada(60000, async () => { if (E.rango !== "1h") await cargarHistorial(); });
}

document.addEventListener("DOMContentLoaded", iniciar);
