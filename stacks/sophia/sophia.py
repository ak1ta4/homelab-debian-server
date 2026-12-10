#!/usr/bin/env python3
"""S.O.P.H.I.A — Bot ligero de Discord para el homelab (Ollama local en RTX 3050).

Reusa el usuario aislado `hermes`, las variables de `/srv/hermes/.env`
(DISCORD_BOT_TOKEN, DISCORD_ALLOWED_USERS) y los helpers locales sin sudo.
"""

import asyncio
import json
import os
import subprocess
import time
import urllib.request
from collections import defaultdict, deque
from pathlib import Path

import discord

OLLAMA_URL = os.environ.get("SOPHIA_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MODELO = os.environ.get("SOPHIA_MODEL", "qwen2.5:3b")
MEMORIA_PATH = Path("/srv/datos/archivos/cerebro/sophia/memoria.md")
INBOX_PATH = Path("/srv/datos/archivos/cerebro/inbox.md")
HISTORIAL = defaultdict(lambda: deque(maxlen=8))

ALLOWED_USERS = {
    u.strip(" \x27\"").lower() for u in os.environ.get("DISCORD_ALLOWED_USERS", "").split(",") if u.strip(" \x27\"")
}
TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "").strip()


def run_cmd(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "").strip()
        err = (p.stderr or "").strip()
        return out or err or "(sin salida)"
    except Exception as e:
        return f"(error ejecutando {cmd[0]}: {e})"


def leer_texto(path, max_chars=2500):
    try:
        if path.exists():
            txt = path.read_text(encoding="utf-8", errors="replace").strip()
            return txt[-max_chars:] if len(txt) > max_chars else txt
    except OSError:
        pass
    return ""


def construir_contexto(texto_usuario, nombre_canal):
    estado = run_cmd(["/usr/local/bin/homelab-estado"], timeout=10)
    descargas = run_cmd(["/usr/local/bin/homelab-descargas"], timeout=10)
    memoria = leer_texto(MEMORIA_PATH, 1800)

    partes = [
        "=== ESTADO ACTUAL DEL SERVIDOR (DATOS REALES AHORA MISMO) ===\n" + estado,
        "=== DESCARGAS Y BIBLIOTECA (DATOS REALES AHORA MISMO) ===\n" + descargas,
    ]
    if memoria:
        partes.append("=== TU MEMORIA PROPIA (sophia/memoria.md) ===\n" + memoria)

    palabras_cerebro = (
        "cerebro", "pendiente", "tarea", "proyecto", "wiki", "nota", "apunte",
        "obsidian", "inbox", "acuerda", "recuerda", "memoria", "server", "hacer",
    )
    if "cerebro" in nombre_canal.lower() or any(w in texto_usuario.lower() for w in palabras_cerebro):
        cerebro = run_cmd(["/usr/local/bin/homelab-cerebro"], timeout=10)
        partes.append("=== CEREBRO (wiki/hot.md + index + inbox) ===\n" + cerebro[:3500])

    return "\n\n".join(partes)


def consultar_ollama(canal_id, mensaje_usuario, contexto):
    sistema = (
        "Eres S.O.P.H.I.A, la asistente personal del homelab de <USUARIO_DUENO> en Discord.\n"
        "Hablas siempre en español de España, tono cercano, directo y conciso (1 a 4 frases).\n"
        "REGLAS ESTRICTAS:\n"
        "1. Usa EXCLUSIVAMENTE los DATOS REALES de abajo. NUNCA inventes cifras, pelis, series ni comandos.\n"
        "2. Si un dato no está en los datos reales, di claramente que no tienes acceso a ese dato.\n"
        "3. Si el usuario pide algo que requiera root/sudo (reiniciar servicios, tocar firewall/SSH/sistema), "
        "dile explícitamente que necesitas su aprobación/ejecución como root.\n"
        "4. Responde SIEMPRE con un único JSON válido con exactamente estas 3 claves:\n"
        '   {"respuesta": "tu respuesta natural en español", "accion": null|"borrar_media"|"guardar_memoria"|"apuntar_inbox", "parametro": null|"texto"}\n'
        "CUÁNDO USAR ACCIONES:\n"
        '- "borrar_media": SOLO si el usuario pide borrar/eliminar una película o serie concreta de la biblioteca. parametro = nombre corto (ej. "mi-pelicula").\n'
        '- "guardar_memoria": si el usuario te pide recordar algo sobre él, sus gustos o el homelab. parametro = nota breve.\n'
        '- "apuntar_inbox": si el usuario te pide apuntar una nota/idea/tarea en Cerebro o escribe un apunte en #cerebro. parametro = nota breve.\n'
        '- null: en cualquier pregunta o conversación normal.\n\n'
        + contexto
    )

    mensajes = [{"role": "system", "content": sistema}]
    for rol, txt in HISTORIAL[canal_id]:
        mensajes.append({"role": rol, "content": txt})
    mensajes.append({"role": "user", "content": mensaje_usuario})

    payload = json.dumps({
        "model": MODELO,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2, "num_ctx": 8192},
        "messages": mensajes,
    }).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = json.loads(resp.read())["message"]["content"]
    data = json.loads(raw)
    return (
        str(data.get("respuesta") or "").strip(),
        data.get("accion"),
        str(data.get("parametro") or "").strip() if data.get("parametro") else None,
    )


def ejecutar_accion(accion, parametro):
    if not accion or not parametro:
        return None
    ts = time.strftime("%Y-%m-%d %H:%M")
    if accion == "borrar_media":
        res = run_cmd(["/usr/local/bin/homelab-borrar-media", parametro], timeout=30)
        return f"**Resultado:** {res}"
    if accion == "guardar_memoria":
        try:
            MEMORIA_PATH.parent.mkdir(parents=True, exist_ok=True)
            with MEMORIA_PATH.open("a", encoding="utf-8") as f:
                f.write(f"\n- [{ts}] {parametro}\n")
            return f"**Guardado en `sophia/memoria.md`:** {parametro}"
        except OSError as e:
            return f"**Error guardando memoria:** {e}"
    if accion == "apuntar_inbox":
        try:
            with INBOX_PATH.open("a", encoding="utf-8") as f:
                f.write(f"\n- [{ts}] {parametro}\n")
            return f"**Apuntado en `inbox.md`:** {parametro}"
        except OSError as e:
            return f"**Error apuntando en inbox:** {e}"
    return None


intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)


@client.event
async def on_ready():
    print(f"S.O.P.H.I.A conectada como {client.user} (modelo={MODELO})", flush=True)


@client.event
async def on_message(message):
    if message.author.bot:
        return
    if ALLOWED_USERS and str(message.author.id) not in ALLOWED_USERS and message.author.name.lower() not in ALLOWED_USERS:
        return
    texto = (message.content or "").strip()
    if not texto:
        return

    # Quitar mención al bot si la hay
    if client.user:
        texto = texto.replace(f"<@{client.user.id}>", "").replace(f"<@!{client.user.id}>", "").strip()
    if not texto:
        return

    canal_id = message.channel.id
    nombre_canal = getattr(message.channel, "name", "dm")

    if texto.lower() in ("/new", "!new", "/reset"):
        HISTORIAL[canal_id].clear()
        await message.channel.send("Historial limpio. ¿En qué te ayudo?")
        return

    async with message.channel.typing():
        try:
            contexto = await asyncio.to_thread(construir_contexto, texto, nombre_canal)
            respuesta, accion, parametro = await asyncio.to_thread(
                consultar_ollama, canal_id, texto, contexto
            )
            extra = await asyncio.to_thread(ejecutar_accion, accion, parametro)
            salida = respuesta or "Listo."
            if extra:
                salida = f"{salida}\n{extra}"
            HISTORIAL[canal_id].append(("user", texto))
            HISTORIAL[canal_id].append(("assistant", salida))
        except Exception as e:
            salida = f"Error hablando con la IA local: `{e}`"

    for i in range(0, len(salida), 1900):
        await message.channel.send(salida[i:i + 1900])


def main():
    if not TOKEN:
        raise SystemExit("Falta DISCORD_BOT_TOKEN en el entorno")
    client.run(TOKEN)


if __name__ == "__main__":
    main()
