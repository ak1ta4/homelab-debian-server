#!/usr/bin/python3 -I
"""Homelab: consultas al bot de Telegram (Fase 5.2, E).

Corre como homelab-avisos, sin privilegios, y pregunta a Telegram por
mensajes nuevos (long polling): no abre ningún puerto. Solo contesta al
dueño (USUARIO_DUENO), en su chat privado o en el grupo de avisos, y solo a
una lista cerrada de órdenes de solo lectura. Nada de lo que recibe se
ejecuta ni se pasa a un comando.

  bot.py                 escucha (lo lanza homelab-bot.service)
  bot.py --prueba ORDEN  imprime la respuesta a una orden, sin Telegram
"""
import html
import http.cookiejar
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# Funciones comunes del avisador (conf, credenciales, comprobaciones).
_ruta = os.path.join(os.path.dirname(os.path.realpath(__file__)), "avisador.py")
_spec = importlib.util.spec_from_file_location("avisador", _ruta)
avisador = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(avisador)
cod = avisador.cod

ESTADO_ROOT = avisador.ESTADO_ROOT
PREVIO = avisador.PREVIO
INFORME = os.path.join(os.path.dirname(PREVIO), "informe.json")
MAX_POR_MINUTO = 20

MODELO_IA = "gemma3:4b"  # IA local (Ollama) para preguntas en lenguaje natural

ORDENES = {
    "estado": "Todo junto: sistema, discos, contenedores, seguridad y red",
    "rendimiento": "CPU, carga, RAM, swap, temperaturas y red",
    "contenedores": "Cada contenedor: estado, salud, tiempo en marcha, CPU y RAM",
    "disco": "Espacio de cada disco y errores de btrfs",
    "seguridad": "IPs bloqueadas, actualizaciones, reinicio pendiente y problemas",
    "red": "Tailscale, AdGuard y el DNS que reparte el router",
    "copias": "La última copia de seguridad de cada disco y cuándo se comprobó",
    "descargas": "Descargas: cola de Radarr y qBittorrent (seeds, velocidad, ETA)",
    "menu": "Pone los botones con las órdenes en la caja de texto",
    "informe": "El informe diario de las 9:00: problemas por gravedad, actualizaciones, red y recursos",
    "ayuda": "Esta guía",
}


# ---------- Datos (solo lectura) ----------

def num(x, decimales=1):
    return f"{x:.{decimales}f}".replace(".", ",")


def gb(bytes_):
    return num(bytes_ / 1024 ** 3)


def duracion(segundos):
    segundos = int(segundos)
    d, h, m = segundos // 86400, segundos % 86400 // 3600, segundos % 3600 // 60
    return f"{d} d {h} h" if d else f"{h} h {m} min" if h else f"{m} min"


def datos_root():
    try:
        with open(ESTADO_ROOT) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def problemas_activos():
    try:
        with open(PREVIO) as f:
            previos = json.load(f)
    except (OSError, ValueError):
        return None
    return [v[0] if isinstance(v, list) else html.escape(v)
            for k, v in previos.items() if not k.startswith("evento:")]


def cpu_y_red(interfaz):
    """CPU (total y por núcleo) y velocidad de red, midiendo 1 segundo."""
    def leer():
        with open("/proc/stat") as f:
            cpus = [list(map(int, l.split()[1:])) for l in f if l.startswith("cpu")]
        with open("/proc/net/dev") as f:
            red = next((l.split(":")[1].split() for l in f
                        if l.strip().startswith(interfaz + ":")), None)
        return cpus, red
    c1, r1 = leer()
    time.sleep(1)
    c2, r2 = leer()
    usos = []
    for a, b in zip(c1, c2):
        total = sum(b) - sum(a)
        reposo = (b[3] + b[4]) - (a[3] + a[4])
        usos.append(100 * (total - reposo) / total if total else 0.0)
    red = None
    if r1 and r2:
        red = (int(r2[0]) - int(r1[0]), int(r2[8]) - int(r1[8]))
    return usos[0], usos[1:], red


def memoria():
    m = {}
    with open("/proc/meminfo") as f:
        for l in f:
            clave, valor = l.split(":")
            m[clave] = int(valor.split()[0]) * 1024
    return m


def temperaturas():
    nombres = {"k10temp": "CPU", "amdgpu": "GPU AMD", "nvme": "NVMe", "acpitz": "placa"}
    t = {}
    base = "/sys/class/hwmon"
    for h in sorted(os.listdir(base)):
        try:
            with open(f"{base}/{h}/name") as f:
                nombre = nombres.get(f.read().strip())
            with open(f"{base}/{h}/temp1_input") as f:
                valor = int(f.read()) / 1000
        except OSError:
            continue
        if nombre and nombre not in t:
            t[nombre] = valor
    return t


nombres_temp = ("CPU", "GPU AMD", "NVMe", "placa")


def discos(conf):
    filas = []
    for punto in conf.get("DISCOS", "/,/srv/datos").split(","):
        try:
            s = os.statvfs(punto)
        except OSError:
            continue
        total, libre = s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize
        usado = total - s.f_bfree * s.f_frsize
        filas.append((punto, usado, total, libre, 100 * usado / total if total else 0))
    return filas


def actualizaciones_pendientes():
    codigo, salida = avisador.ejecutar("apt", "list", "--upgradable")
    return [l.split("/")[0] for l in salida.splitlines() if "/" in l and "[" in l]


def desde(iso):
    """Tiempo desde una fecha ISO de Docker o Tailscale ("" si no hay)."""
    try:
        inicio = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    if inicio.year < 2000:  # Docker y Tailscale usan el año 1 para "nunca"
        return ""
    return duracion((datetime.now(timezone.utc) - inicio).total_seconds())


def equipos_tailscale():
    """(estado de Tailscale, [(nombre, situación)]) o (None, [])."""
    codigo, salida = avisador.ejecutar("tailscale", "status", "--json")
    try:
        ts = json.loads(salida)
    except ValueError:
        return None, []
    equipos = []
    for p in sorted(ts.get("Peer", {}).values(), key=lambda p: p.get("DNSName", "")):
        # iOS dice "localhost" como HostName; el nombre de la tailnet es mejor.
        nombre = (p.get("DNSName") or "").split(".")[0] or p.get("HostName", "?")
        if p.get("Online"):
            situacion = "conectado"
        elif desde(p.get("LastSeen", "")):
            situacion = f"desconectado hace {desde(p['LastSeen'])}"
        else:
            situacion = "desconectado"
        equipos.append((nombre, situacion))
    return ts.get("BackendState", "?"), equipos


# ---------- Descargas (Radarr y qBittorrent, solo lectura) ----------


def _llamar(url, datos=None, cabeceras=None, form=None, cookiejar=None, espera=20):
    """GET/POST JSON o formulario; devuelve JSON. Solo lectura en este bot."""
    data, cab = None, dict(cabeceras or {})
    if datos is not None:
        data = json.dumps(datos).encode()
        cab["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        cab["Content-Type"] = "application/x-www-form-urlencoded"
    opener = (urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookiejar))
              if cookiejar is not None else urllib.request.build_opener())
    req = urllib.request.Request(url, data=data, headers=cab)
    with opener.open(req, timeout=espera) as r:
        cuerpo = r.read()
        return json.loads(cuerpo) if cuerpo else {}  # qBittorrent responde 204 sin cuerpo al iniciar sesión


def datos_descargas(conf):
    """Estado vivo de las descargas. Claves vía LoadCredential (radarr_api y,
    opcional, qbittorrent_password). Sin credenciales, devuelve el motivo."""
    clave = avisador.credencial("radarr_api")
    if not clave:
        return {"error": "falta la credencial radarr_api"}
    try:
        d = _llamar(conf.get("RADARR_URL", "http://172.30.0.11:7878")
                    + "/api/v3/queue?pageSize=20", cabeceras={"X-Api-Key": clave})
    except Exception as e:
        return {"error": f"radarr no responde ({e.__class__.__name__})"}
    salida = {"cola_radarr": [{
        "titulo": t.get("title"),
        "estado": t.get("trackedDownloadState"),
        "tamano_gb": round(t.get("size", 0) / 2**30, 2),
        "restan_gb": round(t.get("sizeleft", 0) / 2**30, 2),
        "min_restantes_radarr": round(t.get("timeleft", 0) / 60, 1),
    } for t in d.get("records", [])]}
    pw_qb = avisador.credencial("qbittorrent_password")
    if pw_qb:
        url_qb = conf.get("QB_URL", "http://172.30.0.13:8080")
        try:
            jar = http.cookiejar.CookieJar()
            _llamar(url_qb + "/api/v2/auth/login",
                    form={"username": conf.get("QB_USUARIO", "admin"), "password": pw_qb},
                    cabeceras={"Referer": url_qb},  # qBittorrent 5.x valida CSRF
                    cookiejar=jar)
            ts = _llamar(url_qb + "/api/v2/torrents/info", cookiejar=jar,
                         cabeceras={"Referer": url_qb})
            salida["qbittorrent"] = [{
                "nombre": t.get("name"), "estado": t.get("state"),
                "pct": round(t.get("progress", 0) * 100, 1),
                "seeds": t.get("num_seeds"), "conectados": t.get("num_complete"),
                "mb_s": round(t.get("dlspeed", 0) / 2**20, 1),
                "min_restantes": round(t.get("eta", 0) / 60, 1),
                "gb": round(t.get("size", 0) / 2**30, 2),
            } for t in ts[:10]]
        except Exception as e:
            salida["qbittorrent_error"] = e.__class__.__name__
    return salida


def r_descargas(conf):
    d = datos_descargas(conf)
    if d.get("error"):
        return f"<b>Descargas</b>\n{cod(d['error'])}"
    lineas = ["<b>Descargas</b>"]
    cola = d.get("cola_radarr", [])
    if not cola:
        lineas.append("Radarr: cola vacía.")
    for t in cola:
        extra = (f", ETA Radarr {t['min_restantes_radarr']} min"
                 if t.get("min_restantes_radarr") else "")
        lineas.append(f"• {cod(t['titulo'])}: {t['estado']}, {t['tamano_gb']} GB, "
                      f"restan {t['restan_gb']} GB{extra}")
    if d.get("qbittorrent") is not None:
        lineas.append("<b>qBittorrent</b>")
        if not d["qbittorrent"]:
            lineas.append("sin descargas activas (ni siquiera semilla).")
        for t in d["qbittorrent"]:
            lineas.append(f"• {cod(t['nombre'])}: {t['pct']} %, {t['seeds']} seeds, "
                          f"{t['mb_s']} MB/s, faltan {t['min_restantes']} min")
    elif d.get("qbittorrent_error"):
        lineas.append(f"qBittorrent: no se pudo leer ({cod(d['qbittorrent_error'])})")
    return "\n".join(lineas)


def responder_ia(conf, pregunta):
    """Pregunta en lenguaje natural: contexto vivo a la IA local (gemma3:4b)."""
    contexto = json.dumps(datos_descargas(conf), ensure_ascii=False)
    mensajes = [
        {"role": "system", "content": (
            "Eres el asistente del homelab de Adrián (Debian, Jellyfin, Radarr, Sonarr, "
            "qBittorrent, Prowlarr). Responde SIEMPRE en español, breve y claro, basado "
            "solo en este contexto JSON. Si los datos no bastan, dilo en vez de inventar. "
            "Sin markdown."),
        },
        {"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"},
    ]
    try:
        r = _llamar("http://127.0.0.1:11434/api/chat", datos={
            "model": MODELO_IA, "messages": mensajes, "stream": False}, espera=120)
        return r["message"]["content"].strip()[:4000]
    except Exception as e:
        return f"La IA local no contestó: {cod(e.__class__.__name__)}"


# ---------- Respuestas ----------

def r_estado(conf):
    """Todo junto, por secciones: lo que más se mira, arriba."""
    activos = {k: v for k, v in avisador.problemas(conf).items() if not k.startswith("evento:")}
    with open("/proc/uptime") as f:
        encendido = float(f.read().split()[0])
    with open("/proc/loadavg") as f:
        carga = f.read().split()[0].replace(".", ",")
    cpu, _, _ = cpu_y_red(conf.get("INTERFAZ", "eno1"))
    m = memoria()
    usada = m["MemTotal"] - m["MemAvailable"]
    temp = temperaturas()
    root = datos_root()
    todos = root.get("todos_contenedores", [])
    ips = root.get("fail2ban", [])
    pendientes = actualizaciones_pendientes()

    if activos:
        cabecera = (f"<b>{len(activos)} problema{'s' if len(activos) > 1 else ''}</b>\n"
                    + avisador.lista(a for a, _ in activos.values()))
    else:
        cabecera = "Todo en orden."

    sistema = [f"Encendido desde hace {duracion(encendido)}",
               f"CPU {num(cpu, 0)} % · carga {carga} · {os.cpu_count()} núcleos",
               f"RAM {gb(usada)} de {gb(m['MemTotal'])} GB ({num(100 * usada / m['MemTotal'], 0)} %)"
               f" · swap {gb(m['SwapTotal'] - m['SwapFree'])} GB"]
    if temp:
        sistema.append("Temperaturas: " + " · ".join(f"{k} {num(temp[k], 0)} °C"
                                                     for k in ("CPU", "GPU AMD", "NVMe") if k in temp))

    discos_ = [f"{cod(p)} {num(pc, 0)} % · {gb(libre)} GB libres"
               for p, _, _, libre, pc in discos(conf)]

    if todos:
        mal = root.get("contenedores", [])
        contenedores = [f"{len(todos) - len(mal)} de {len(todos)} bien"]
        contenedores += [f"• {cod(c['nombre'])}: {html.escape(c['problema'])}" for c in mal]
    else:
        contenedores = ["Sin datos del recolector"]

    seguridad = ["Fail2ban: " + (", ".join(cod(i) for i in ips) if ips
                                 else "ninguna IP bloqueada"),
                 f"Actualizaciones pendientes: {len(pendientes)} · reinicio pendiente: "
                 + ("sí" if os.path.exists("/run/reboot-required") else "no")]

    red = ["AdGuard " + ("NO responde" if "adguard" in activos else "responde")
           + " · el router " + ("NO reparte AdGuard" if "router-dns" in activos
                                else "reparte AdGuard")]
    estado_ts, equipos = equipos_tailscale()
    if estado_ts is None:
        red.append("Tailscale: sin respuesta")
    else:
        red.append("Tailscale: " + (", ".join(f"{cod(n)} {s}" for n, s in equipos)
                                    or html.escape(estado_ts)))

    secciones = [("Sistema", sistema), ("Discos", discos_), ("Contenedores", contenedores),
                 ("Seguridad", seguridad), ("Red", red)]
    return ("<b>Estado del homelab</b>\n" + cabecera + "\n\n"
            + "\n\n".join(f"<b>{titulo}</b>\n" + "\n".join(lineas)
                            for titulo, lineas in secciones))


def r_rendimiento(conf):
    interfaz = conf.get("INTERFAZ", "eno1")
    cpu, nucleos, red = cpu_y_red(interfaz)
    with open("/proc/loadavg") as f:
        c1, c5, c15 = f.read().split()[:3]
    m = memoria()
    usada = m["MemTotal"] - m["MemAvailable"]
    lineas = [
        "<b>Rendimiento</b>",
        f"CPU {num(cpu, 0)} % (el núcleo más ocupado, {num(max(nucleos or [0]), 0)} %)",
        f"Carga: {c1} / {c5} / {c15} (1, 5 y 15 min) con {os.cpu_count()} núcleos".replace(".", ","),
        f"RAM {gb(usada)} de {gb(m['MemTotal'])} GB; disponible {gb(m['MemAvailable'])} GB",
        f"Swap {gb(m['SwapTotal'] - m['SwapFree'])} de {gb(m['SwapTotal'])} GB",
    ]
    temp = temperaturas()
    if temp:
        lineas.append("Temperaturas: " + ", ".join(f"{k} {num(temp[k], 0)} °C"
                                                   for k in nombres_temp if k in temp))
    if red:
        lineas.append(f"Red ({cod(interfaz)}): baja {num(red[0] / 1024)} KB/s, "
                      f"sube {num(red[1] / 1024)} KB/s")
    return "\n".join(lineas)


def r_contenedores(conf):
    root = datos_root()
    if root.get("contenedores_error"):
        return f"<b>Contenedores</b>\nNo se pudo leer Docker: {cod(root['contenedores_error'])}"
    todos = root.get("todos_contenedores")
    if not todos:
        return "<b>Contenedores</b>\nSin datos del recolector todavía."
    traduce = {"running": "en marcha", "exited": "parado", "restarting": "reiniciándose",
               "paused": "en pausa", "created": "creado", "dead": "muerto"}
    lineas = [f"<b>Contenedores</b> ({len(todos)})"]
    for c in sorted(todos, key=lambda c: (c["estado"] == "running", c["nombre"])):
        estado = traduce.get(c["estado"], c["estado"])
        if c["salud"]:
            estado += f", {c['salud']}"
        if c["estado"] == "running" and desde(c["desde"]):
            estado += f", desde hace {desde(c['desde'])}"
        uso = (f" · CPU {c['cpu'].replace('.', ',')}, RAM {c['memoria'].replace('.', ',')}"
               if c["cpu"] and c["estado"] == "running" else "")
        lineas.append(f"• {cod(c['nombre'])}: {html.escape(estado)}{html.escape(uso)}")
    edad = time.time() - root.get("hora", 0)
    lineas.append(f"<i>Datos de hace {duracion(edad)}</i>")
    return "\n".join(lineas)


def r_disco(conf):
    lineas = ["<b>Discos</b>"]
    for punto, usado, total, libre, pc in discos(conf):
        lineas.append(f"• {cod(punto)}: {gb(usado)} de {gb(total)} GB ({num(pc, 0)} %), "
                      f"libres {gb(libre)} GB")
    errores = [t for k, (t, _) in avisador.problemas(conf).items() if k.startswith("btrfs:")]
    lineas.append("Errores de btrfs: " + ("\n" + avisador.lista(errores) if errores else "ninguno"))
    lineas.append("Snapshots: " + avisador.resumen_snapshots(avisador.leer_json(avisador.SNAPSHOTS)))
    lineas.append("Base AISENS: " + avisador.resumen_externa(
        avisador.leer_json(avisador.EXTERNA), avisador.leer_json(avisador.SCRUB)))
    salud = avisador.leer_json(avisador.DISCOS)
    lineas.append("Salud (SMART): " + avisador.resumen_discos(salud))
    for d in salud.get("discos", []):
        if d.get("ok") and d.get("reserva") is None and not d.get("desconectado"):
            lineas.append(f"• {d['nombre']}: {d.get('horas', '?')} h encendido, "
                          f"{d.get('errores_medio', 0)} sectores malos, "
                          f"{d.get('errores_cable', 0)} errores del cable o la base")
        elif d.get("ok") and not d.get("desconectado"):
            lineas.append(f"• {d['nombre']}: {d.get('horas', '?')} h encendido, "
                          f"{d.get('escrito_tb', '?')} TB escritos, {d.get('errores_medio', 0)} errores, "
                          f"reserva {d.get('reserva', '?')} %, {d.get('apagados_bruscos', '?')} apagados bruscos")
    return "\n".join(lineas)


def r_seguridad(conf):
    root = datos_root()
    ips = root.get("fail2ban", [])
    pendientes = actualizaciones_pendientes()
    lineas = ["<b>Seguridad</b>",
              "IP bloqueadas por Fail2ban: " + (", ".join(cod(i) for i in ips)
                                                 if ips else "ninguna")]
    if pendientes:
        muestra = ", ".join(cod(p) for p in pendientes[:10])
        resto = f" y {len(pendientes) - 10} más" if len(pendientes) > 10 else ""
        lineas.append(f"Actualizaciones pendientes: {len(pendientes)} ({muestra}{resto})")
    else:
        lineas.append("Actualizaciones pendientes: ninguna")
    lineas.append("Reinicio pendiente: " + ("sí, se hará entre las 7:00 y las 8:00"
                                           if os.path.exists("/run/reboot-required") else "no"))
    lineas.append("Integridad (AIDE): " + avisador.resumen_aide(avisador.leer_json(avisador.AIDE)))
    lineas.append("Antivirus: " + avisador.resumen_antivirus(avisador.leer_json(avisador.ANTIVIRUS)))
    su = avisador.leer_json(avisador.SURICATA)
    lineas.append("Red (Suricata): " + avisador.resumen_suricata(su))
    for f in su.get("frecuentes", [])[1:5]:
        lineas.append(f"• {html.escape(f['firma'])}: {f['n']}")
    lineas.append("Detección (Wazuh): " + avisador.resumen_wazuh(avisador.leer_json(avisador.WAZUH)))
    activos = problemas_activos()
    if activos:
        lineas.append("Problemas activos:\n" + avisador.lista(activos))
    elif activos is not None:
        lineas.append("Problemas activos: ninguno")
    return "\n".join(lineas)


def r_red(conf):
    lineas = ["<b>Red</b>"]
    estado_ts, equipos = equipos_tailscale()
    if estado_ts is None:
        lineas.append("Tailscale: sin respuesta")
    else:
        lineas.append(f"Tailscale: {html.escape(estado_ts)}")
        lineas += [f"• {cod(n)}: {s}" for n, s in equipos]
    problemas = avisador.problemas(conf)
    lineas.append("AdGuard: " + ("NO responde" if "adguard" in problemas else "responde"))
    dns = avisador.dns_del_router(conf)
    if dns:
        bien = dns[0] == conf.get("IP_SERVIDOR")
        lineas.append(f"DNS que reparte el router: {cod(' '.join(dns))}"
                      + ("" if bien else " (NO es AdGuard)"))
    else:
        lineas.append("DNS que reparte el router: no se sabe")
    return "\n".join(lineas)


def r_copias(conf):
    return "<b>Copias de seguridad</b>\n" + "\n".join(avisador.lineas_copias(avisador.leer_copias()))


# Teclado fijo con las órdenes. El botón "menú" de la izquierda solo existe en
# los chats privados; en un grupo, esto es lo más parecido. Cada botón manda su
# orden, y el bot la recibe aunque tenga el modo privado: es el único bot del grupo.
TECLADO = {"keyboard": [[{"text": "/estado"}, {"text": "/informe"}],
                        [{"text": "/rendimiento"}, {"text": "/contenedores"}],
                        [{"text": "/disco"}, {"text": "/copias"}],
                        [{"text": "/seguridad"}, {"text": "/red"}],
                        [{"text": "/descargas"}, {"text": "/ayuda"}]],
           "is_persistent": True, "resize_keyboard": True,
           "input_field_placeholder": "Elige una orden"}
CON_TECLADO = ("menu", "ayuda", "start")


def r_menu(conf):
    return ("Botones listos. Se muestran y se ocultan con el icono de la caja de texto. "
            "Si desaparecen, escribe /menu.")


def r_informe(conf):
    try:
        with open(INFORME) as f:
            guardado = json.load(f)
    except (OSError, ValueError):
        return "Todavía no hay informe: llega cada día a las 9:00."
    hora = time.strftime("%d/%m a las %H:%M", time.localtime(guardado["hora"]))
    return f"<i>Informe del {hora}. Lo de ahora mismo, con /estado.</i>\n\n" + guardado["texto"]


def r_ayuda(conf):
    return ("<b>Guía del bot del homelab</b>\n"
            "Escribe una orden, o elígela en el menú <code>/</code>:\n\n"
            + "\n".join(f"/{o}: {d}" for o, d in ORDENES.items())
            + "\n\n<b>Avisos</b>: llegan solos al grupo cuando algo falla y cuando se arregla."
            "\n<b>Botones</b>: con el icono de la caja de texto; si no están, /menu."
            "\n<b>Informe</b>: cada día a las 9:00 en el grupo, con los problemas por gravedad."
            "\n<b>En el grupo</b>: si una orden no responde, elígela en el menú <code>/</code>,"
            " que le añade el nombre del bot."
            "\n<b>Seguridad</b>: solo leo, no cambio nada del servidor, y solo te contesto a ti."
            "\n\nFija este mensaje para tenerlo a mano.")


RESPUESTAS = {"estado": r_estado, "rendimiento": r_rendimiento, "contenedores": r_contenedores,
              "disco": r_disco, "seguridad": r_seguridad, "red": r_red, "informe": r_informe,
              "copias": r_copias, "menu": r_menu, "descargas": r_descargas,
              "ayuda": r_ayuda,
              "start": r_ayuda}


def responder(conf, orden):
    funcion = RESPUESTAS.get(orden)
    if not funcion:
        return "Todavía no entiendo frases ni otras órdenes. Escribe /ayuda para ver la guía."
    try:
        return funcion(conf)
    except Exception as e:  # una consulta rota no tumba el bot
        return f"Error al consultar {cod(orden)}: {cod(e.__class__.__name__)}"


# ---------- Telegram ----------

class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}/"

    def llamar(self, metodo, datos, espera=30):
        peticion = urllib.request.Request(self.base + metodo, data=json.dumps(datos).encode(),
                                          headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(peticion, timeout=espera) as r:
                return json.load(r)
        except (urllib.error.URLError, OSError, ValueError) as e:
            # Sin la URL ni el mensaje completo: llevan el token.
            print(f"Telegram {metodo}: {e.__class__.__name__} {getattr(e, 'code', '')}",
                  file=sys.stderr)
            return {"ok": False}

    def enviar(self, chat, texto, teclado=None):
        datos = {"chat_id": chat, "text": texto[:4000], "parse_mode": "HTML",
                 "disable_web_page_preview": True}
        if teclado:
            datos["reply_markup"] = teclado
        self.llamar("sendMessage", datos)


def escuchar(conf):
    token = avisador.credencial("telegram_token")
    if not token:
        sys.exit("Sin token (LoadCredential=telegram_token).")
    dueno = int(conf["USUARIO_DUENO"])
    chats = {dueno, int(conf["CHAT_ID"])}
    tg = Telegram(token)
    tg.llamar("setMyCommands", {"commands": [{"command": o, "description": d}
                                             for o, d in ORDENES.items()]})
    arranque, offset, recientes = time.time(), None, []
    while True:
        datos = {"timeout": 50, "allowed_updates": ["message"]}
        if offset:
            datos["offset"] = offset
        r = tg.llamar("getUpdates", datos, espera=60)
        if not r.get("ok"):
            time.sleep(10)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            if "message" in u:
                m = u["message"]
                autor, chat = m.get("from", {}).get("id"), m["chat"]["id"]
                texto, fecha = m.get("text", ""), m.get("date", 0)
                if m["chat"]["type"] != "private" and not texto.startswith("/"):
                    continue  # en el grupo, solo órdenes
                orden = texto[1:].split()[0].split("@")[0].lower() if texto.startswith("/") else ""
            else:
                continue
            if autor != dueno or chat not in chats:
                print(f"Ignorado: usuario {autor} en el chat {chat} (dueño configurado: "
                      f"{dueno}; chats: {sorted(chats)})", file=sys.stderr)
                continue
            if fecha < arranque - 60:
                continue  # pendiente de antes de arrancar
            ahora = time.time()
            recientes = [t for t in recientes if ahora - t < 60] + [ahora]
            if len(recientes) > MAX_POR_MINUTO:
                continue
            # En el chat privado, texto libre (sin /) se lo pasa la IA local;
            # en el grupo, como antes, solo órdenes.
            if m["chat"]["type"] == "private" and not orden:
                tg.enviar(chat, responder_ia(conf, texto))
                continue
            tg.enviar(chat, responder(conf, orden), TECLADO if orden in CON_TECLADO else None)


def main():
    conf = avisador.leer_conf()
    if "--prueba" in sys.argv:
        orden = sys.argv[sys.argv.index("--prueba") + 1] if len(sys.argv) > 2 else "estado"
        print(responder(conf, orden))
        return
    escuchar(conf)


if __name__ == "__main__":
    main()
