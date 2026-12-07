/* Homelab: entrada al panel (usuario, contraseña y TOTP). */
"use strict";
document.addEventListener("DOMContentLoaded", async () => {
  const $ = (id) => document.getElementById(id);
  try {
    const r = await fetch("/api/preparado", { cache: "no-store" });
    const d = await r.json();
    if (!d.usuario_creado) { $("formulario").classList.add("oculto"); $("sin-usuario").classList.remove("oculto"); }
  } catch (e) { /* el formulario dirá el error */ }
  $("formulario").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const boton = $("entrar"), msg = $("mensaje");
    boton.disabled = true; msg.className = "mensaje"; msg.textContent = "Comprobando…";
    try {
      const r = await fetch("/api/entrar", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Panel": "1" },
        body: JSON.stringify({ usuario: $("usuario").value, clave: $("clave").value, codigo: $("codigo").value }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok) { msg.textContent = "Dentro."; location.href = "/"; return; }
      msg.className = "mensaje grave"; msg.textContent = d.error || `Error ${r.status}`;
      $("codigo").value = ""; $("codigo").focus();
    } catch (e) {
      msg.className = "mensaje grave"; msg.textContent = "Sin conexión con el panel.";
    }
    boton.disabled = false;
  });
});
