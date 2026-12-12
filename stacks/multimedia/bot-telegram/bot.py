#!/usr/bin/env python3
"""Homelab: bot de Telegram con IA local para el stack de descargas.

Dos trabajos, sin dependencias fuera de la stdlib (como cuarentena/analisis.py):

1. Proactivo: cada minuto compara la cola de Radarr y vigila el final del
   log de cuarentena; avisa por Telegram de capturas nuevas, descargas
   terminadas y veredictos del anti-malware.
2. A demanda: si el dueño escribe al bot, arma un contexto vivo (cola de
   Radarr, estado de qBittorrent con seeds/velocidad/ETA si hay credenciales,
   últimos análisis de cuarentena) y se lo pasa a la IA local (gemma3:4b en
   Ollama, 127.0.0.1:11434) para que responda en español a preguntas como
   «¿cuánto tarda Spider-Man?» o «¿cuántos seeds tiene?».

Configuración en /srv/multimedia/.env:
  TELEGRAM_BOT_TOKEN  token de @BotFather (obligatorio)
  TELEGRAM_CHAT_ID    chat al que avisar y del que aceptar preguntas
  RADARR_API          ya existe
  QB_USER / QB_PASS   opcionales: credenciales del WebUI de qBittorrent para
                      dar seeds/velocidad/ETA; sin ellas el bot igual contesta
                      con lo que da Radarr

Estado (offset de updates, títulos vistos de la cola, desplazamiento del log)
en /srv/multimedia/bot-telegram/estado.json. Nunca borra ni cambia nada:
solo lee y avisa.
"""

import http.cookiejar
import json
import os
import threading
import time
import urllib.parse
import urllib.request

ENV = "/srv/multimedia/.env"
ESTADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "estado.json")
OLLAMA = "http://127.0.0.1:11434/api/chat"
# IPs fijas de la red docker multimedia (el bot corre en el host, los nombres
# de contenedor no resuelven fuera del bridge; DOCKER-USER no deja pasar el
# 7878 publicado hacia el host, la subred 172.30.0.0/24 sí).
RADARR_URL = os.environ.get("RADARR_URL", "http://172.30.0.11:7878")
QB_URL = os.environ.get("QB_URL", "http://172.30.0.13:8080")
MODELO = "gemma3:4b"
LOG_CUARENTENA = "/var/log/homelab-cuarentena.log"
INTERVALO_VIGIA = 60


def cargar_env():
    env = {}
    with open(ENV, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                env[clave] = valor
    return env


def http(url, datos=None, cabeceras=None, form=None, cookiejar=None, timeout=90):
    if cookiejar is not None:
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookiejar))
    else:
        opener = urllib.request.build_opener()
    data = None
    cab = dict(cabeceras or {})
    if datos is not None:
        data = json.dumps(datos).encode()
        cab["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        cab["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=cab)
    with opener.open(req, timeout=timeout) as r:
        cuerpo = r.read()
    return json.loads(cuerpo) if cuerpo[:1] in (b"{", b"[") else cuerpo.decode("utf-8", "replace")


def cola_radarr(api):
    try:
        d = http(f"{RADARR_URL}/api/v3/queue?pageSize=20",
                 cabeceras={"X-Api-Key": api})
        return [{"titulo": t.get("title"), "estado": t.get("trackedDownloadState"),
                 "gb": round(t.get("size", 0) / 2**30, 2),
                 "restan_gb": round(t.get("sizeleft", 0) / 2**30, 2)}
                for t in d.get("records", [])]
    except Exception as e:  # fail-visible: la IA dirá que no hay datos
        return [{"error": f"radarr: {e}"}]


def estado_qbittorrent(user, pw):
    try:
        jar = http.cookiejar.CookieJar()
        http(f"{QB_URL}/api/v2/auth/login", form={"username": user, "password": pw},
             cookiejar=jar, timeout=20)
        ts = http(f"{QB_URL}/api/v2/torrents/info", cookiejar=jar, timeout=20)
        return [{"nombre": t.get("name"), "estado": t.get("state"),
                 "pct": round(t.get("progress", 0) * 100, 1),
                 "seeds": t.get("num_seeds"), "conectados": t.get("num_complete"),
                 "mb_s": round(t.get("dlspeed", 0) / 2**20, 1),
                 "min_restantes": round(t.get("eta", 0) / 60, 1),
                 "gb": round(t.get("size", 0) / 2**30, 2)}
                for t in ts[:10]]
    except Exception as e:
        return [{"error": f"qbittorrent: {e}"}]


def ultimos_cuarentena(n=5):
    try:
        with open(LOG_CUARENTENA, encoding="utf-8") as f:
            lineas = [l for l in f.read().splitlines() if l.strip()]
        salida = []
        for l in lineas[-n:]:
            d = json.loads(l)
            salida.append({"accion": d.get("accion"), "carpeta": d.get("carpeta"),
                           "motivo": (d.get("motivo") or "")[:200], "hora": d.get("hora")})
        return salida
    except Exception as e:
        return [{"error": f"cuarentena: {e}"}]


def preguntar_ia(env, pregunta, contexto):
    mensajes = [
        {"role": "system", "content": (
            "Eres el asistente del homelab de Adrián (Debian, Jellyfin, Radarr, Sonarr, "
            "qBittorrent, Prowlarr, cuarentena con ClamAV e IA local). Responde SIEMPRE en "
            "español, breve y claro, basado solo en este contexto JSON. Si los datos no "
            "bastan para responder, dilo en vez de inventar. No uses markdown."
        )},
        {"role": "user", "content": f"Contexto:\n{json.dumps(contexto, ensure_ascii=False)}\n\nPregunta: {pregunta}"},
    ]
    d = http(OLLAMA, datos={"model": MODELO, "messages": mensajes, "stream": False})
    return d["message"]["content"].strip()


def telegram_send(env, texto):
    token = env.get("TELEGRAM_BOT_TOKEN", "")
    chat = env.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        return
    http(f"https://api.telegram.org/bot{token}/sendMessage",
         datos={"chat_id": chat, "text": texto[:4000]})


def estado_cargar():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"offset": 0, "cola": [], "log_pos": 0}


def estado_guardar(e):
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False)


def hilo_actualidad(env, estado, lock):
    """Vigila cola de Radarr y log de cuarentena; avisa de novedades."""
    while True:
        try:
            with lock:
                nueva_cola = [t["titulo"] for t in cola_radarr(env.get("RADARR_API", "")) if "titulo" in t]
                vistas = set(estado.get("cola", []))
                for t in nueva_cola:
                    if t not in vistas:
                        telegram_send(env, f"Radarr ha capturado: {t}")
                for t in vistas - set(nueva_cola):
                    telegram_send(env, f"Descarga terminada (fuera de cola): {t}")
                estado["cola"] = nueva_cola

                pos = estado.get("log_pos", 0)
                with open(LOG_CUARENTENA, encoding="utf-8", errors="replace") as f:
                    f.seek(pos)
                    nuevas = f.readlines()
                    estado["log_pos"] = f.tell()
                for l in nuevas:
                    if not l.strip():
                        continue
                    try:
                        d = json.loads(l)
                    except Exception:
                        continue
                    emoji = "⚠️" if d.get("accion") != "permitir" else "✅"
                    telegram_send(env, f"{emoji} Cuarentena [{d.get('accion')}]: {d.get('carpeta')}\n{d.get('motivo', '')[:300]}")
                estado_guardar(estado)
        except Exception as e:
            telegram_send(env, f"bot: vigila falló: {e}")
        time.sleep(INTERVALO_VIGIA)


def hilo_preguntas(env, estado, lock):
    """Escucha mensajes del dueño y contesta con la IA local."""
    token = env.get("TELEGRAM_BOT_TOKEN", "")
    chat = env.get("TELEGRAM_CHAT_ID", "")
    while True:
        if not token or not chat:
            time.sleep(30)
            continue
        try:
            d = http(f"https://api.telegram.org/bot{token}/getUpdates",
                     datos={"offset": estado.get("offset", 0) + 1, "timeout": 25}, timeout=40)
            for u in d.get("result", []):
                estado["offset"] = u.get("update_id", 0)
                msg = u.get("message", {})
                if str(msg.get("chat", {}).get("id")) == str(chat) and msg.get("text"):
                    pregunta = msg["text"]
                    contexto = {
                        "cola_radarr": cola_radarr(env.get("RADARR_API", "")),
                    }
                    if env.get("QB_USER") and env.get("QB_PASS"):
                        contexto["qbittorrent"] = estado_qbittorrent(env["QB_USER"], env["QB_PASS"])
                    contexto["cuarentena_reciente"] = ultimos_cuarentena(5)
                    try:
                        respuesta = preguntar_ia(env, pregunta, contexto)
                    except Exception as e:
                        respuesta = f"La IA local no contestó: {e}"
                    telegram_send(env, respuesta)
                estado_guardar(estado)
        except Exception:
            time.sleep(10)


def main():
    env = cargar_env()
    estado = estado_cargar()
    lock = threading.Lock()
    threading.Thread(target=hilo_actualidad, args=(env, estado, lock), daemon=True).start()
    hilo_preguntas(env, estado, lock)


if __name__ == "__main__":
    main()