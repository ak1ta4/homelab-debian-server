#!/usr/bin/python3 -I
"""Homelab: informe diario por Telegram (Fase 5.2, F).

Corre como homelab-avisos, sin privilegios. Junta:
- las muestras que guarda cada 5 minutos (CPU, RAM, temperatura, red, disco
  y los equipos de casa y de la tailnet), en /var/lib/homelab-avisos;
- lo que deja el recolector (root, sin red) en estado.json y diario.json;
- el historial de apt, las estadísticas de AdGuard y las últimas versiones de
  los contenedores en GitHub.
Lo clasifica por gravedad y lo manda al grupo. El texto queda guardado para
la orden /informe del bot.

  informe.py            manda el informe (lo lanza homelab-informe.timer)
  informe.py --prueba   lo imprime, sin enviar ni guardar
  informe.py --muestra  guarda una muestra (lo lanza homelab-avisos.service)
"""
import base64
import html
import importlib.util
import ipaddress
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

# Funciones comunes del bot y, a través de él, del avisador.
_ruta = os.path.join(os.path.dirname(os.path.realpath(__file__)), "bot.py")
_spec = importlib.util.spec_from_file_location("bot", _ruta)
bot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bot)
avisador = bot.avisador
cod, num, gb, lista = avisador.cod, bot.num, bot.gb, avisador.lista

ESTADO = "/var/lib/homelab-avisos"
MUESTRAS = f"{ESTADO}/muestras.json"
CONOCIDOS = f"{ESTADO}/conocidos.json"
PENDIENTES = f"{ESTADO}/pendientes.json"
INFORME = f"{ESTADO}/informe.json"
DIARIO = "/run/homelab-avisos/diario.json"
HISTORIAL_APT = "/var/log/apt/history.log"
ACTUALIZADOR = avisador.ACTUALIZADOR
DIA = 86400
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
# Imagen -> (servicio, repositorio de GitHub), para avisar de versiones nuevas.
REPOS = {
    "adguard/adguardhome": ("AdGuard", "AdguardTeam/AdGuardHome"),
    "ghcr.io/immich-app/immich-server": ("Immich", "immich-app/immich"),
    "henrygd/beszel": ("Beszel", "henrygd/beszel"),
    "amir20/dozzle": ("Dozzle", "amir20/dozzle"),
    "ghcr.io/gethomepage/homepage": ("Homepage", "gethomepage/homepage"),
    "syncthing/syncthing": ("Syncthing", "syncthing/syncthing"),
    "jellyfin/jellyfin": ("Jellyfin", "jellyfin/jellyfin"),
}


def leer(ruta, defecto):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def escribir(ruta, datos):
    temporal = ruta + ".tmp"
    with open(temporal, "w") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(temporal, ruta)


def miles(n):
    return f"{n:,}".replace(",", ".")


def tam(bytes_):
    bytes_ = int(bytes_)
    for unidad, tamano in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if bytes_ >= tamano:
            return f"{num(bytes_ / tamano)} {unidad}"
    return f"{bytes_} B"


def hace(segundos):
    return bot.duracion(max(segundos, 0))


# ---------- Muestras (cada 5 minutos) ----------

def interfaces(conf):
    return (conf.get("INTERFAZ", "eno1"), "tailscale0")


def muestra(conf):
    """Guarda una muestra y conserva las últimas 25 h."""
    ahora = time.time()
    with open("/proc/stat") as f:
        cpu = list(map(int, f.readline().split()[1:]))
    with open("/proc/loadavg") as f:
        carga = float(f.read().split()[0])
    red = {}
    with open("/proc/net/dev") as f:
        for linea in f:
            nombre, _, datos = linea.partition(":")
            if nombre.strip() in interfaces(conf):
                d = datos.split()
                red[nombre.strip()] = [int(d[0]), int(d[8])]
    m = bot.memoria()
    nueva = {"t": int(ahora), "cpu": [sum(cpu), cpu[3] + cpu[4]], "carga": carga,
             "ram": m["MemTotal"] - m["MemAvailable"], "ram_total": m["MemTotal"],
             "temp": bot.temperaturas().get("CPU"), "red": red,
             "disco": {p: usado for p, usado, _, _, _ in bot.discos(conf)}}
    muestras = [x for x in leer(MUESTRAS, []) if ahora - x["t"] < 25 * 3600]
    escribir(MUESTRAS, muestras + [nueva])
    equipos(ahora)


def equipos(ahora):
    """Equipos vistos en casa (tabla ARP) y en la tailnet, con la primera vez."""
    conocidos = leer(CONOCIDOS, None) or {"desde": int(ahora), "casa": {}, "tailnet": {}}
    with open("/proc/net/arp") as f:
        for linea in list(f)[1:]:
            ip, _, banderas, mac = linea.split()[:4]
            if not int(banderas, 16) & 2:  # entrada incompleta
                continue
            e = conocidos["casa"].setdefault(mac, {"primera": int(ahora)})
            e.update(ip=ip, ultima=int(ahora))
    codigo, salida = avisador.ejecutar("tailscale", "status", "--json")
    try:
        for p in json.loads(salida).get("Peer", {}).values():
            e = conocidos["tailnet"].setdefault(p.get("ID") or p.get("PublicKey", "?"),
                                                {"primera": int(ahora), "ultima": 0})
            e["nombre"] = (p.get("DNSName") or "").split(".")[0] or p.get("HostName", "?")
            e["ips"] = p.get("TailscaleIPs", [])
            if p.get("Online"):
                e["ultima"] = int(ahora)
    except ValueError:
        pass
    escribir(CONOCIDOS, conocidos)


def recursos(muestras, ahora):
    """CPU, carga, RAM, temperatura, tráfico y disco de las últimas 24 h."""
    dia = [m for m in muestras if ahora - m["t"] <= DIA]
    r = {"cpu": [], "red": {}, "pico": {}, "n": len(dia)}
    for a, b in zip(dia, dia[1:]):
        dt = b["t"] - a["t"]
        total = b["cpu"][0] - a["cpu"][0]
        if not 0 < dt <= 900 or total <= 0:
            continue  # hueco entre muestras o reinicio (los contadores vuelven a 0)
        r["cpu"].append(100 * (total - (b["cpu"][1] - a["cpu"][1])) / total)
        for i, (rx, tx) in b["red"].items():
            if i in a["red"] and rx >= a["red"][i][0] and tx >= a["red"][i][1]:
                d = (rx - a["red"][i][0], tx - a["red"][i][1])
                suma = r["red"].setdefault(i, [0, 0])
                suma[0] += d[0]
                suma[1] += d[1]
                r["pico"][i] = max(r["pico"].get(i, 0), max(d) * 8 / dt)
    if dia:
        r["carga"] = max(m["carga"] for m in dia)
        r["ram"] = max(m["ram"] for m in dia)
        r["ram_total"] = dia[-1]["ram_total"]
        temps = [m["temp"] for m in dia if m.get("temp") is not None]
        r["temp"] = max(temps) if temps else None
        r["disco"] = {p: dia[-1]["disco"][p] - dia[0]["disco"][p]
                      for p in dia[-1]["disco"] if p in dia[0]["disco"]}
    return r


# ---------- Fuentes ----------

def apt_instaladas(ahora):
    """(paquete, versión, quién) instalados o actualizados en las últimas 24 h."""
    try:
        with open(HISTORIAL_APT, errors="replace") as f:
            bloques = f.read().split("\n\n")
    except OSError:
        return []
    paquetes = []
    for bloque in bloques:
        campos = dict(l.split(": ", 1) for l in bloque.strip().splitlines() if ": " in l)
        try:
            inicio = datetime.strptime(campos.get("Start-Date", ""), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        orden = campos.get("Commandline", "")
        # "unattended-upgrade --dry-run" también deja su bloque, sin instalar nada.
        if ahora - inicio.timestamp() > DIA or re.search(r"--dry-run|--simulate|\s-s\b", orden):
            continue
        if "unattended-upgrade" in orden:
            quien = "solas"
        else:
            quien = campos.get("Requested-By", "?").split(" (")[0]
        for clave in ("Install", "Upgrade"):
            # Upgrade: "docker-ce:amd64 (antigua, nueva)"; Install: "x:amd64 (1.2, automatic)"
            for m in re.finditer(r"([^\s,()]+):[\w-]+ \(([^)]*)\)", campos.get(clave, "")):
                versiones = m.group(2).split(", ")
                version = versiones[1] if clave == "Upgrade" and len(versiones) > 1 else versiones[0]
                paquetes.append((m.group(1), version, quien))
    return paquetes


def apt_pendientes():
    codigo, salida = avisador.ejecutar("apt", "list", "--upgradable")
    pendientes = []
    for linea in salida.splitlines():
        m = re.match(r"(\S+)/(\S+) (\S+) \S+ \[upgradable from: (\S+)\]", linea)
        if m:
            pendientes.append({"paquete": m.group(1), "origen": m.group(2),
                               "nueva": m.group(3), "actual": m.group(4)})
    return pendientes


def version(etiqueta):
    return tuple(int(x) for x in re.findall(r"\d+", etiqueta)) if re.match(r"v?\d", etiqueta) else ()


def versiones_nuevas(contenedores):
    """Contenedores con una versión publicada más nueva que la suya, en GitHub."""
    nuevas, vistos = [], set()
    for c in contenedores:
        imagen, _, etiqueta = c.get("imagen", "").split("@")[0].rpartition(":")
        imagen = imagen.removeprefix("docker.io/")
        if imagen not in REPOS or imagen in vistos or not version(etiqueta):
            continue
        vistos.add(imagen)
        servicio, repo = REPOS[imagen]
        peticion = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "homelab-informe"})
        with urllib.request.urlopen(peticion, timeout=15) as r:
            ultima = json.load(r)
        actual, nueva = version(etiqueta), version(ultima.get("tag_name", ""))
        # "12.4" ya incluye 12.4.x: solo cuenta lo que cambia en las cifras que fija.
        if nueva[:len(actual)] > actual:
            publicada = datetime.fromisoformat(ultima["published_at"]).timestamp()
            nuevas.append({"servicio": servicio, "actual": etiqueta, "nueva": ultima["tag_name"],
                           "hace": time.time() - publicada, "enlace": ultima["html_url"],
                           "grande": nueva[0] > actual[0]})
    return nuevas


def adguard(conf):
    """Estadísticas de AdGuard de las últimas 24 h y nombres de los equipos."""
    credencial = avisador.credencial("adguard")
    if not credencial:
        return None, {}
    base = f"http://{conf['IP_SERVIDOR']}:3000/control/"
    cabecera = {"Authorization": "Basic " + base64.b64encode(credencial.encode()).decode()}

    def pedir(ruta):
        with urllib.request.urlopen(urllib.request.Request(base + ruta, headers=cabecera),
                                    timeout=15) as r:
            return json.load(r)

    try:
        stats = pedir(f"stats?recent={DIA * 1000}")
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        stats = pedir("stats")  # el intervalo de AdGuard es menor de 24 h
    nombres = {}
    clientes = pedir("clients")
    for c in clientes.get("auto_clients") or []:
        if c.get("name"):
            nombres[c["ip"]] = c["name"]
    for c in clientes.get("clients") or []:
        for i in c.get("ids") or []:
            nombres[i] = c["name"]
    return stats, nombres


# ---------- Informe ----------

def informe(conf, guardar):
    ahora = time.time()
    graves, importantes, leves, partes = [], [], [], []
    root = bot.datos_root()
    diario = leer(DIARIO, {})
    conocidos = leer(CONOCIDOS, {"desde": ahora, "casa": {}, "tailnet": {}})
    nombres = {ip: e["nombre"] for e in conocidos["tailnet"].values() for ip in e.get("ips", [])}

    try:
        stats, nombres_adguard = adguard(conf)
    except (urllib.error.URLError, OSError, ValueError) as e:
        stats, nombres_adguard = None, {}
        leves.append(f"No se pudieron leer las estadísticas de AdGuard ({e.__class__.__name__} "
                     f"{getattr(e, 'code', '')})".replace(" )", ")"))
    nombres = {**nombres_adguard, **nombres}

    def quien(ip):
        return f"{cod(nombres[ip])} ({ip})" if ip in nombres else cod(ip)

    # --- Problemas de ahora mismo (los mismos que avisa el avisador) ---
    for clave, (texto, _) in avisador.problemas(conf).items():
        if clave.startswith(("docker:", "unidad:", "btrfs:", "evento:copias:")) \
                or clave in ("adguard", "recolector", "copias"):
            graves.append(texto)
        elif not clave.startswith(("f2b:", "reinicio", "evento:actualizador:")):
            importantes.append(texto)
    for punto, _, total, libre, pc in bot.discos(conf):
        if pc >= 80:
            (graves if pc >= 90 else importantes).append(
                f"Disco {cod(punto)} al {num(pc, 0)} %: quedan {gb(libre)} GB")
    copias = avisador.leer_copias()
    if not copias:
        importantes.append("Todavía no hay copias de seguridad (Fase 6)")
    elif copias.get("sqlite_errores"):
        importantes.append(f"{len(copias['sqlite_errores'])} bases de datos SQLite no se "
                           "pudieron volcar para la copia: mira /copias")
    edad = ahora - diario.get("hora", 0)
    if edad > 2 * 3600:
        importantes.append(f"Los datos del registro son de hace {hace(edad)}: "
                           "revisa homelab-informe-recolector.service")
    for clave in ("ssh", "fail2ban", "cortafuegos", "errores", "arranques"):
        if diario.get(clave + "_error"):
            leves.append(f"No se pudo leer {clave}: {cod(diario[clave + '_error'])}")

    for b in diario.get("arranques", []):
        hora = time.strftime("%d/%m a las %H:%M", time.localtime(b["hora"]))
        if b["motivo"] == "inesperado":
            graves.append(f"Reinicio inesperado el {hora} (corte de luz o cuelgue): "
                          "el arranque anterior no se apagó bien")
        elif b["motivo"] == "actualizaciones":
            leves.append(f"Reinicio por las actualizaciones el {hora}")
        else:
            leves.append(f"Reinicio ordenado el {hora}")

    with open("/proc/uptime") as f:
        arranque = ahora - float(f.read().split()[0])
    for c in root.get("todos_contenedores", []):
        if c.get("reinicios", 0) >= 5:
            importantes.append(f"Contenedor {cod(c['nombre'])}: se ha reiniciado solo "
                               f"{c['reinicios']} veces")
        try:
            inicio = datetime.fromisoformat(c["desde"]).timestamp()
        except (KeyError, ValueError):
            continue
        if c["estado"] == "running" and ahora - inicio < DIA and inicio - arranque > 300:
            leves.append(f"Contenedor {cod(c['nombre'])} reiniciado hace {hace(ahora - inicio)}")

    # --- Actualizaciones ---
    act = []
    instaladas = apt_instaladas(ahora)
    if instaladas:
        por_quien = {}
        for paquete, ver, q in instaladas:
            por_quien.setdefault(q, []).append(f"{paquete} {ver}")
        for q, paquetes in por_quien.items():
            texto = ", ".join(paquetes[:8]) + (f" y {len(paquetes) - 8} más" if len(paquetes) > 8 else "")
            act.append(f"Instaladas {'solas' if q == 'solas' else 'por ' + cod(q)} "
                       f"({len(paquetes)}): {html.escape(texto)}")
            if q == "solas":
                leves.append("1 actualización instalada sola" if len(paquetes) == 1
                             else f"{len(paquetes)} actualizaciones instaladas solas")
    else:
        act.append("Instaladas en 24 h: ninguna")
    pendientes = apt_pendientes()
    vistos = leer(PENDIENTES, {})
    vistos = {f"{p['paquete']} {p['nueva']}": vistos.get(f"{p['paquete']} {p['nueva']}", int(ahora))
              for p in pendientes}
    if pendientes:
        textos = []
        for p in pendientes:
            dias = int((ahora - vistos[f"{p['paquete']} {p['nueva']}"]) // DIA)
            seguridad = " [seguridad]" if "security" in p["origen"] else ""
            textos.append(f"{cod(p['paquete'])} {html.escape(p['nueva'])}{seguridad}")
            if dias >= 2:
                importantes.append(f"{cod(p['paquete'])} lleva {dias} días sin instalarse sola")
        act.append(f"Pendientes ({len(pendientes)}): " + ", ".join(textos[:8])
                   + (f" y {len(textos) - 8} más" if len(textos) > 8 else "")
                   + ". Se instalan solas entre las 7:00 y las 8:00")
    else:
        act.append("Pendientes: ninguna")
    if os.path.exists("/run/reboot-required"):
        dias = (ahora - os.path.getmtime("/run/reboot-required")) / DIA
        (importantes if dias >= 1 else leves).append(
            f"Reinicio pendiente desde hace {hace(dias * DIA)}")
    # Lo que hizo el actualizador esta noche (G).
    noche = leer(ACTUALIZADOR, {})
    motivos = {}
    if ahora - noche.get("hora", 0) < DIA:
        prueba = " (prueba)" if noche.get("prueba") else " (a mano)" if noche.get("forzado") else ""
        for s in noche.get("servicios", []):
            nombre, res = cod(s["servicio"]), s.get("resultado")
            de, a = html.escape(str(s.get("de"))), html.escape(str(s.get("a")))
            if res == "sin cambios":
                motivos[s["servicio"]] = s.get("motivo", "")
            elif res != "actualizado":
                motivos[s["servicio"]] = "no se actualizó: ver arriba"
            if res == "actualizado":
                act.append(f"{nombre}: actualizado de {de} a {a} y comprobado{prueba}")
                leves.append(f"{nombre} actualizado a {a}{prueba}")
            elif res == "vuelta-atras":
                (leves if noche.get("prueba") else graves).append(
                    f"{nombre} no funcionó con {a} y volvió a {de}{prueba}. Lo que falló está "
                    f"en {cod(s.get('aparte', '?'))}")
            elif res in ("vuelta-atras-fallida", "error"):
                graves.append(f"{nombre}: la actualización falló y puede estar caído{prueba}: "
                              f"{html.escape(s.get('motivo', '?'))}")
            elif res == "omitido":
                importantes.append(f"{nombre} no se actualizó: {html.escape(s.get('motivo', '?'))}")
    try:
        nuevas = versiones_nuevas(root.get("todos_contenedores", []))
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        nuevas = None
        leves.append(f"No se pudo consultar GitHub ({e.__class__.__name__})")
    if nuevas:
        for n in nuevas:
            # Lo que dijo el actualizador ("tiene 1 días: espera a 3"…), o el aviso de siempre.
            motivo = motivos.get(n["servicio"].lower(), "")
            if motivo and motivo != "al día":
                aviso = f". {html.escape(motivo[0].upper() + motivo[1:])}"
            else:
                aviso = ". Versión grande: lee las notas antes" if n["grande"] else ""
            act.append(f"{n['servicio']}: {html.escape(n['nueva'])} (tienes "
                       f"{html.escape(n['actual'])}, salió hace {hace(n['hace'])}). "
                       f"<a href=\"{html.escape(n['enlace'])}\">Notas</a>{aviso}")
        leves.append(f"{len(nuevas)} contenedor{'es' if len(nuevas) > 1 else ''} "
                     "con versión nueva")
    elif nuevas is not None:
        act.append("Contenedores: todos en su última versión")
    partes.append(("Actualizaciones", act))
    partes.append(("Copias de seguridad", avisador.lineas_copias(copias)))

    # --- Red ---
    red = []
    r = recursos(leer(MUESTRAS, []), ahora)
    for i, nombre in zip(interfaces(conf), ("Casa", "Tailnet")):
        if i in r["red"]:
            baja, sube = r["red"][i]
            red.append(f"{nombre}: baja {tam(baja)} · sube {tam(sube)} · "
                       f"pico {num(r['pico'][i] / 1e6)} Mbit/s")
    s = diario.get("ssh", {})
    entradas = sorted(s.get("entradas", {}).items(), key=lambda x: -x[1])
    if entradas:
        textos = []
        for clave, veces in entradas[:6]:
            usuario, ip, metodo = clave.split("|")
            textos.append(f"{cod(usuario)} desde {quien(ip)}: {miles(veces)}")
            try:
                if ipaddress.ip_address(ip).is_global:  # ni casa, ni tailnet, ni local
                    graves.append(f"Entrada por SSH desde fuera de casa y de la tailnet: "
                                  f"{cod(usuario)} desde {cod(ip)}")
            except ValueError:
                pass
        red.append("Entradas por SSH:\n" + lista(textos))
    else:
        red.append("Entradas por SSH: ninguna")
    fallidas = s.get("fallidas", {})
    bloqueos = diario.get("fail2ban", {}).get("bloqueos", [])
    if fallidas or bloqueos:
        peores = sorted(fallidas.items(), key=lambda x: -x[1])[:3]
        red.append(f"Conexiones SSH fallidas: {miles(sum(fallidas.values()))}"
                   + (" (" + ", ".join(f"{quien(ip)} {n}" for ip, n in peores) + ")" if peores else "")
                   + f" · Fail2ban bloqueó {len(bloqueos)}")
        if sum(fallidas.values()) >= 50:
            importantes.append(f"{miles(sum(fallidas.values()))} conexiones SSH fallidas en 24 h")
        for ip in dict.fromkeys(bloqueos):
            veces = bloqueos.count(ip)
            leves.append(f"Fail2ban bloqueó {quien(ip)}" + (f" ({veces} veces)" if veces > 1 else ""))
    cf = diario.get("cortafuegos")
    if cf:
        origenes = ", ".join(f"{quien(o.split('|')[0])} ({n})" for o, n in cf["origenes"][:3])
        puertos = ", ".join(f"{html.escape(p)} ({n})" for p, n in cf["puertos"][:3])
        red.append(f"Firewall: {miles(cf['total'])} paquetes bloqueados"
                   + (f". Más desde: {origenes}. A los puertos: {puertos}" if cf["total"] else "")
                   + (f". Aparte, {miles(cf['ruido'])} de difusión de la red de casa (normal)"
                      if cf.get("ruido") else ""))
    estado_ts, equipos_ts = bot.equipos_tailscale()
    if equipos_ts:
        red.append("Tailscale: " + ", ".join(f"{cod(n)} {s_}" for n, s_ in equipos_ts))
    aprendiendo = ahora - conocidos["desde"] < DIA
    casa = {mac: e for mac, e in conocidos["casa"].items() if ahora - e["ultima"] <= DIA}
    nuevos = [] if aprendiendo else [(mac, e) for mac, e in casa.items()
                                     if ahora - e["primera"] <= DIA]
    red.append(f"Equipos en casa: {len(casa)} en 24 h"
               + (" (aprendiendo cuáles son los de siempre)" if aprendiendo else ""))
    for mac, e in nuevos:
        privada = int(mac.split(":")[0], 16) & 2  # MAC privada: móviles y tabletas
        importantes.append(f"Equipo nuevo en casa: {quien(e['ip'])}, MAC {cod(mac)}"
                           + (" (privada: suele ser un móvil)" if privada else ""))
    if not aprendiendo:
        for e in conocidos["tailnet"].values():
            if ahora - e["primera"] <= DIA:
                importantes.append(f"Equipo nuevo en la tailnet: {cod(e.get('nombre', '?'))}")
    if stats:
        consultas = stats.get("num_dns_queries", 0)
        bloqueadas = sum(stats.get(k, 0) for k in ("num_blocked_filtering",
                                                    "num_replaced_safebrowsing",
                                                    "num_replaced_parental"))
        pc = 100 * bloqueadas / consultas if consultas else 0
        dominios = ", ".join(cod(next(iter(d))) for d in stats.get("top_blocked_domains", [])[:3])
        clientes = ", ".join(quien(next(iter(c))) for c in stats.get("top_clients", [])[:3])
        red.append(f"AdGuard: {miles(consultas)} consultas, {num(pc, 0)} % bloqueadas"
                   + (f". Más bloqueados: {dominios}" if dominios else "")
                   + (f". Más activos: {clientes}" if clientes else ""))
    partes.append(("Red (24 h)", red))

    # --- Recursos ---
    rec = []
    if r["cpu"]:
        rec.append(f"CPU media {num(sum(r['cpu']) / len(r['cpu']), 0)} % · "
                   f"máxima {num(max(r['cpu']), 0)} % (en 5 min) · carga máxima "
                   f"{num(r['carga'], 2)}")
        rec.append(f"RAM máxima {gb(r['ram'])} de {gb(r['ram_total'])} GB")
        if r.get("temp") is not None:
            rec.append(f"Temperatura de la CPU máxima: {num(r['temp'], 0)} °C")
            if r["temp"] >= 80:
                (graves if r["temp"] >= 90 else importantes).append(
                    f"La CPU llegó a {num(r['temp'], 0)} °C")
        crecido = [f"{cod(p)} {'+' if d >= 0 else '-'}{tam(abs(d))}" if abs(d) >= 1024 ** 2
                   else f"{cod(p)} igual" for p, d in r["disco"].items()]
        if crecido:
            rec.append("Disco usado: " + ", ".join(crecido))
    if r["n"] < 200:
        rec.append(f"<i>Con {r['n']} muestras de 288: faltan datos de parte del día</i>")
    partes.append(("Recursos (24 h)", rec or ["Sin muestras todavía"]))

    # --- Registro del sistema ---
    reg = []
    errores = diario.get("errores")
    if errores is not None:
        criticos = [e for e in errores if e[2] <= 2]
        for origen, veces, _ in criticos:
            graves.append(f"Error crítico en el registro: {cod(origen)} ({veces})")
        total = sum(v for _, v, _ in errores)
        reg.append(f"Errores: {miles(total)}"
                   + (". Más: " + ", ".join(f"{cod(o)} {v}" for o, v, _ in
                                            sorted(errores, key=lambda x: -x[1])[:5])
                      if errores else ""))
    partes.append(("Registro del sistema (24 h)", reg or ["Sin datos"]))

    if guardar:
        escribir(PENDIENTES, vistos)

    # --- Mensaje ---
    fecha = datetime.fromtimestamp(ahora)
    resumen = [f"{len(l)} {n}{'s' if len(l) > 1 else ''}"
               for l, n in ((graves, "grave"), (importantes, "importante"), (leves, "leve")) if l]
    if not graves and not importantes:
        resumen.insert(0, "Todo bien")
    bloques = [f"<b>Informe diario</b> · {DIAS_SEMANA[fecha.weekday()]} {fecha:%d/%m}\n"
               + " · ".join(resumen)]
    for titulo, l in (("Grave", graves), ("Importante", importantes), ("Leve", leves)):
        if l:
            bloques.append(f"<b>{titulo}</b>\n" + lista(l[:10])
                           + (f"\n• y {len(l) - 10} más" if len(l) > 10 else ""))
    bloques += [f"<b>{titulo}</b>\n" + "\n".join(lineas) for titulo, lineas in partes]
    return "\n\n".join(bloques)


def main():
    conf = avisador.leer_conf()
    if "--muestra" in sys.argv:
        return muestra(conf)
    prueba = "--prueba" in sys.argv
    texto = informe(conf, guardar=not prueba)
    if prueba:
        print(texto)
        return
    if not avisador.enviar(conf, texto):
        sys.exit(1)
    escribir(INFORME, {"hora": int(time.time()), "texto": texto})


if __name__ == "__main__":
    main()
