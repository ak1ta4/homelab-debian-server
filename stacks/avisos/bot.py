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
import importlib.util
import json
import os
import sys
import time
import urllib.error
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
MAX_POR_MINUTO = 20

ORDENES = {
    "estado": "Resumen del servidor",
    "rendimiento": "CPU, carga, RAM, temperaturas y red",
    "contenedores": "Estado, CPU y RAM de cada contenedor",
    "disco": "Uso de los discos y errores",
    "seguridad": "Fail2ban, actualizaciones y problemas activos",
    "red": "Tailscale, AdGuard y el DNS del router",
    "ayuda": "Esta lista",
}
BOTONES = {"inline_keyboard": [
    [{"text": "Estado", "callback_data": "estado"},
     {"text": "Rendimiento", "callback_data": "rendimiento"},
     {"text": "Contenedores", "callback_data": "contenedores"}],
    [{"text": "Disco", "callback_data": "disco"},
     {"text": "Seguridad", "callback_data": "seguridad"},
     {"text": "Red", "callback_data": "red"}],
]}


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
    nombres = {"k10temp": "CPU", "nvme": "NVMe", "amdgpu": "GPU AMD", "acpitz": "placa"}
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


# ---------- Respuestas ----------

def r_estado(conf):
    with open("/proc/uptime") as f:
        encendido = float(f.read().split()[0])
    with open("/proc/loadavg") as f:
        carga = f.read().split()[0]
    cpu, _, _ = cpu_y_red(conf.get("INTERFAZ", "eno1"))
    m = memoria()
    usada = m["MemTotal"] - m["MemAvailable"]
    temp = temperaturas().get("CPU")
    root = datos_root()
    todos = root.get("todos_contenedores", [])
    mal = len(root.get("contenedores", []))
    activos = problemas_activos()
    lineas = [
        "<b>Estado</b>",
        f"Encendido desde hace {duracion(encendido)}",
        f"CPU {num(cpu, 0)} %, carga {carga.replace('.', ',')} ({os.cpu_count()} núcleos)",
        f"RAM {gb(usada)} de {gb(m['MemTotal'])} GB ({num(100 * usada / m['MemTotal'], 0)} %)",
    ]
    if temp is not None:
        lineas.append(f"Temperatura de la CPU: {num(temp, 0)} °C")
    lineas.append("Discos: " + ", ".join(f"{cod(p)} {num(pc, 0)} %"
                                         for p, _, _, _, pc in discos(conf)))
    if todos:
        lineas.append(f"Contenedores: {len(todos) - mal} de {len(todos)} bien")
    if activos is None:
        lineas.append("Problemas: sin datos del avisador")
    elif activos:
        lineas.append("Problemas:\n" + avisador.lista(activos))
    else:
        lineas.append("Problemas: ninguno")
    return "\n".join(lineas)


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
        lineas.append("Temperaturas: " + ", ".join(f"{k} {num(v, 0)} °C" for k, v in temp.items()))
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
    lineas.append("Reinicio pendiente: " + ("sí, se hará sobre las 6:00"
                                           if os.path.exists("/run/reboot-required") else "no"))
    activos = problemas_activos()
    if activos:
        lineas.append("Problemas activos:\n" + avisador.lista(activos))
    elif activos is not None:
        lineas.append("Problemas activos: ninguno")
    return "\n".join(lineas)


def r_red(conf):
    lineas = ["<b>Red</b>"]
    codigo, salida = avisador.ejecutar("tailscale", "status", "--json")
    try:
        ts = json.loads(salida)
        lineas.append(f"Tailscale: {html.escape(ts.get('BackendState', '?'))}")
        for p in sorted(ts.get("Peer", {}).values(), key=lambda p: p.get("DNSName", "")):
            if p.get("Online"):
                estado = "conectado"
            else:
                visto = p.get("LastSeen", "")
                estado = f"desconectado, visto hace {desde(visto)}" if desde(visto) else "desconectado"
            # iOS dice "localhost" como HostName; el nombre de la tailnet es mejor.
            nombre = (p.get("DNSName") or "").split(".")[0] or p.get("HostName", "?")
            lineas.append(f"• {cod(nombre)}: {estado}")
    except ValueError:
        lineas.append("Tailscale: sin respuesta")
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


def r_ayuda(conf):
    return ("<b>Órdenes</b> (solo leen, no cambian nada)\n"
            + "\n".join(f"/{o}: {d}" for o, d in ORDENES.items())
            + "\n\nO usa los botones.")


RESPUESTAS = {"estado": r_estado, "rendimiento": r_rendimiento, "contenedores": r_contenedores,
              "disco": r_disco, "seguridad": r_seguridad, "red": r_red, "ayuda": r_ayuda,
              "start": r_ayuda}


def responder(conf, orden):
    funcion = RESPUESTAS.get(orden)
    if not funcion:
        return "Todavía no entiendo frases ni otras órdenes. Usa /ayuda o los botones."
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

    def enviar(self, chat, texto):
        self.llamar("sendMessage", {"chat_id": chat, "text": texto[:4000], "parse_mode": "HTML",
                                    "disable_web_page_preview": True, "reply_markup": BOTONES})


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
        datos = {"timeout": 50, "allowed_updates": ["message", "callback_query"]}
        if offset:
            datos["offset"] = offset
        r = tg.llamar("getUpdates", datos, espera=60)
        if not r.get("ok"):
            time.sleep(10)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            if "callback_query" in u:
                q = u["callback_query"]
                autor, chat = q["from"]["id"], q.get("message", {}).get("chat", {}).get("id")
                orden, fecha = q.get("data", ""), time.time()
            elif "message" in u:
                m = u["message"]
                autor, chat = m.get("from", {}).get("id"), m["chat"]["id"]
                texto, fecha = m.get("text", ""), m.get("date", 0)
                if m["chat"]["type"] != "private" and not texto.startswith("/"):
                    continue  # en el grupo, solo órdenes
                orden = texto[1:].split()[0].split("@")[0].lower() if texto.startswith("/") else ""
            else:
                continue
            if autor != dueno or chat not in chats:
                print(f"Ignorado: usuario {autor} en el chat {chat}", file=sys.stderr)
                continue
            if fecha < arranque - 60:
                continue  # pendiente de antes de arrancar
            ahora = time.time()
            recientes = [t for t in recientes if ahora - t < 60] + [ahora]
            if len(recientes) > MAX_POR_MINUTO:
                continue
            if "callback_query" in u:
                tg.llamar("answerCallbackQuery", {"callback_query_id": u["callback_query"]["id"]})
            tg.enviar(chat, responder(conf, orden))


def main():
    conf = avisador.leer_conf()
    if "--prueba" in sys.argv:
        orden = sys.argv[sys.argv.index("--prueba") + 1] if len(sys.argv) > 2 else "estado"
        print(responder(conf, orden))
        return
    escuchar(conf)


if __name__ == "__main__":
    main()
