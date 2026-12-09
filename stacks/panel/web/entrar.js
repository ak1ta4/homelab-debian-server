/* Homelab: entrada al panel en dos pasos (usuario y contraseña -> TOTP). */
"use strict";
document.addEventListener("DOMContentLoaded", async () => {
  const $ = (id) => document.getElementById(id);
  let preToken = null;

  try {
    const r = await fetch("/api/preparado", { cache: "no-store" });
    const d = await r.json();
    if (!d.usuario_creado) { $("formulario").classList.add("oculto"); $("sin-usuario").classList.remove("oculto"); }
  } catch (e) { /* el formulario dirá el error */ }

  const aPasoClave = () => {
    preToken = null;
    $("paso-totp").classList.add("oculto");
    $("paso-clave").classList.remove("oculto");
    $("volver").classList.add("oculto");
    $("codigo").required = false;
    $("codigo").value = "";
    $("usuario").required = true;
    $("clave").required = true;
    $("entrar").textContent = "Continuar";
    $("mensaje").className = "mensaje";
    $("mensaje").textContent = "";
    $("clave").focus();
  };

  const aPasoTotp = (token) => {
    preToken = token;
    $("paso-clave").classList.add("oculto");
    $("paso-totp").classList.remove("oculto");
    $("volver").classList.remove("oculto");
    $("usuario").required = false;
    $("clave").required = false;
    $("codigo").required = true;
    $("codigo").value = "";
    $("entrar").textContent = "Entrar";
    $("mensaje").className = "mensaje";
    $("mensaje").textContent = "Introduce el código de 6 dígitos.";
    $("codigo").focus();
  };

  $("volver").addEventListener("click", aPasoClave);

  $("formulario").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const boton = $("entrar"), msg = $("mensaje");
    boton.disabled = true; msg.className = "mensaje"; msg.textContent = "Comprobando…";
    try {
      const cuerpo = preToken
        ? { pre_token: preToken, codigo: $("codigo").value }
        : { usuario: $("usuario").value, clave: $("clave").value };
      const r = await fetch("/api/entrar", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Panel": "1" },
        body: JSON.stringify(cuerpo),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.totp_requerido && d.pre_token) {
        aPasoTotp(d.pre_token);
        boton.disabled = false;
        return;
      }
      if (r.ok && d.ok) { msg.textContent = "Dentro."; location.href = "/"; return; }
      msg.className = "mensaje grave"; msg.textContent = d.error || `Error ${r.status}`;
      if (preToken) {
        if (d.error && d.error.includes("caducada")) { aPasoClave(); msg.className = "mensaje grave"; msg.textContent = d.error; }
        else { $("codigo").value = ""; $("codigo").focus(); }
      } else {
        $("clave").value = ""; $("clave").focus();
      }
    } catch (e) {
      msg.className = "mensaje grave"; msg.textContent = "Sin conexión con el panel.";
    }
    boton.disabled = false;
  });
});
