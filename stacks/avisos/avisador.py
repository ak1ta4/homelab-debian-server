#!/usr/bin/python3 -I
"""Homelab: avisos del sistema por Telegram (Fase 5.2, D).

Corre como homelab-avisos, sin privilegios. Junta lo que deja el recolector
(root, sin red) con sus propias comprobaciones, lo compara con la pasada
anterior y manda a Telegram solo los cambios: lo nuevo y lo resuelto,
en HTML de Telegram (negrita y <code>).
Después hace ping a Healthchecks (o /fail si Telegram falló), para que un
avisador roto también se note.

  avisador.py            una pasada (la lanza el temporizador)
  avisador.py --prueba   imprime lo que mandaría, sin enviar ni guardar
  avisador.py --arranque manda "me he reiniciado"
"""
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

CONF = "/etc/homelab/avisos/avisos.conf"
ESTADO_ROOT = "/run/homelab-avisos/estado.json"
PREVIO = "/var/lib/homelab-avisos/previo.json"
DATOS_VIEJOS = 15 * 60
ACTUALIZADOR = "/var/lib/homelab-actualizador/resultado.json"
COPIAS = "/var/lib/homelab-copias/resultado.json"
COPIA_VIEJA = 36 * 3600
AIDE = "/var/lib/homelab-aide/resultado.json"
DISCOS = "/var/lib/homelab-discos/resultado.json"
ANTIVIRUS = "/var/lib/homelab-antivirus/resultado.json"
SNAPSHOTS = "/var/lib/homelab-snapshots/resultado.json"
EXTERNA = "/var/lib/homelab-externa/resultado.json"
SCRUB = "/var/lib/homelab-externa/scrub.json"
BASE_SIN_COPIA = 3 * 86400
SCRUB_VIEJO = 40 * 86400
LLENO = 85
SURICATA = "/var/lib/homelab-suricata/resultado.json"
WAZUH = "/var/lib/homelab-wazuh/resultado.json"
TEMP_DISCO = 70
DESGASTE = 80


def leer_conf():
    conf = {}
    with open(CONF) as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                conf[clave.strip()] = valor.strip()
    return conf


def credencial(nombre):
    carpeta = os.environ.get("CREDENTIALS_DIRECTORY")
    if not carpeta:
        return None
    try:
        with open(os.path.join(carpeta, nombre)) as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def ejecutar(*orden):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


def cod(x):
    return f"<code>{html.escape(str(x))}</code>"


# Cada problema: clave estable -> [texto del aviso, texto de resuelto], en el
# HTML de Telegram. Las claves "evento:" se avisan una vez y no se resuelven.
def problemas(conf):
    p = {}

    try:
        with open(ESTADO_ROOT) as f:
            root = json.load(f)
        edad = time.time() - root.get("hora", 0)
        if edad > DATOS_VIEJOS:
            p["recolector"] = [f"El recolector no actualiza desde hace {int(edad // 60)} min",
                               "El recolector vuelve a actualizar"]
    except (OSError, ValueError) as e:
        root = {}
        p["recolector"] = [f"Sin datos del recolector ({e.__class__.__name__})",
                           "El recolector vuelve a dar datos"]
    for clave, texto in (("fail2ban_error", "Fail2ban"), ("contenedores_error", "Docker"),
                         ("actualizaciones_error", "el registro de actualizaciones")):
        if root.get(clave):
            p[clave] = [f"No se puede leer {texto}: {cod(root[clave])}",
                        f"Se vuelve a leer {texto}"]
    for ip in root.get("fail2ban", []):
        p[f"f2b:{ip}"] = [f"Fail2ban ha bloqueado {cod(ip)} (SSH)",
                          f"Fail2ban ha desbloqueado {cod(ip)}"]
    for c in root.get("contenedores", []):
        p[f"docker:{c['nombre']}"] = [
            f"Contenedor {cod(c['nombre'])}: {html.escape(c['problema'])}",
            f"Contenedor {cod(c['nombre'])}: vuelve a funcionar"]
    for linea in root.get("actualizaciones", []):
        p[f"evento:apt:{linea}"] = [
            f"Error en las actualizaciones automáticas: {html.escape(linea)}", None]

    # Contenedores que volvieron atrás esta noche (G): se avisa una vez.
    try:
        with open(ACTUALIZADOR) as f:
            act = json.load(f)
    except (OSError, ValueError):
        act = {}
    prueba = " (era una prueba)" if act.get("prueba") else ""
    for s in act.get("servicios", []) if time.time() - act.get("hora", 0) < 86400 else []:
        clave = f"evento:actualizador:{s['servicio']}:{s.get('hora')}"
        if s.get("resultado") == "vuelta-atras":
            p[clave] = [f"{html.escape(s['servicio'])} no funcionó con {cod(s.get('a'))} y ha vuelto "
                        f"a {cod(s.get('de'))}, que sí funciona{prueba}. Falló: "
                        f"{html.escape(s.get('motivo', '?'))}", None]
        elif s.get("resultado") in ("vuelta-atras-fallida", "error"):
            p[clave] = [f"{html.escape(s['servicio'])}: la actualización falló y el servicio "
                        f"puede estar caído{prueba}: {html.escape(s.get('motivo', '?'))}. "
                        f"{html.escape(s.get('error_vuelta', ''))}", None]

    # Copias de seguridad (Fase 6): aviso si una falló o si la última es vieja.
    cop = leer_copias()
    for r in cop.get("repos", []):
        if not r.get("ok"):
            p[f"evento:copias:{r['nombre']}:{int(cop['hora'])}"] = [
                f"La copia de seguridad {cod(r['nombre'])} ({html.escape(r.get('que', ''))}) "
                f"falló: {html.escape(r.get('error', '?'))}", None]
    if cop and time.time() - cop.get("hora", 0) > COPIA_VIEJA:
        horas = int((time.time() - cop["hora"]) / 3600)
        p["copias"] = [f"La última copia de seguridad es de hace {horas} h: revisa "
                       f"{cod('homelab-copias.service')}",
                       "Las copias de seguridad vuelven a estar al día"]

    # Integridad (AIDE, 5.8): cambios en archivos críticos, al momento.
    aide = leer_json(AIDE)
    criticos = aide.get("cambios", {}).get("criticos", [])
    if criticos and time.time() - aide.get("hora", 0) < 86400:
        p[f"evento:aide:{int(aide['hora'])}"] = [
            "Cambios en archivos críticos (claves, sudo, cuentas o SSH):\n"
            + lista([cod(r) for r in criticos[:8]]), None]
    if aide and not aide.get("ok"):
        p[f"evento:aide-error:{int(aide['hora'])}"] = [
            f"La comprobación de integridad (AIDE) falló: {html.escape(aide.get('error', '?'))}",
            None]
    if aide and time.time() - aide.get("hora", 0) > COPIA_VIEJA:
        p["aide"] = ["La comprobación de integridad (AIDE) no se hace desde hace "
                     f"{int((time.time() - aide['hora']) / 3600)} h",
                     "La comprobación de integridad vuelve a hacerse"]

    # Antivirus (ClamAV, 5.7): lo encontrado, al momento.
    av = leer_json(ANTIVIRUS)
    if av.get("n_infectados") and time.time() - av.get("hora", 0) < 86400:
        p[f"evento:antivirus:{int(av['hora'])}"] = [
            f"El antivirus ha encontrado {av['n_infectados']} archivo(s) sospechoso(s). "
            "No se ha borrado nada:\n" + lista([cod(r) for r in av.get("infectados", [])[:8]]), None]
    if av and not av.get("ok"):
        p[f"evento:antivirus-error:{int(av['hora'])}"] = [
            f"El antivirus falló: {html.escape(av.get('error', '?'))}", None]
    if av and time.time() - av.get("hora", 0) > 50 * 3600:
        p["antivirus"] = ["El antivirus no analiza desde hace "
                          f"{int((time.time() - av['hora']) / 3600)} h",
                          "El antivirus vuelve a analizar"]
    if av and time.time() - av.get("firmas_hora", 0) > 3 * 86400:
        p["antivirus-firmas"] = ["Las firmas del antivirus tienen más de 3 días "
                                 f"(revisa {cod('clamav-freshclam')})",
                                 "Las firmas del antivirus vuelven a estar al día"]

    # Suricata (5.9): envío inmediato a Telegram silenciado temporalmente (2026-12-09)
    # a petición del dueño hasta practicar con Suricata. Sigue registrando en Wazuh,
    # en /seguridad y en el informe diario.
    su = leer_json(SURICATA)
    if su and time.time() - su.get("hora", 0) > 3600:
        p["suricata-resumen"] = ["El resumen de Suricata no se hace desde hace "
                                 f"{int((time.time() - su['hora']) / 3600)} h",
                                 "El resumen de Suricata vuelve a hacerse"]
    if su and su.get("contenedor") != "running":
        p["suricata"] = [f"Suricata no está en marcha ({cod(su.get('contenedor', '?'))})",
                         "Suricata vuelve a estar en marcha"]
    if su and time.time() - su.get("reglas_hora", 0) > 3 * 86400:
        p["suricata-reglas"] = ["Las reglas de Suricata tienen más de 3 días "
                                f"(revisa {cod('homelab-suricata-reglas')})",
                                "Las reglas de Suricata vuelven a estar al día"]

    # Wazuh (5.9.6): que el resumen se haga, que el indexer responda y que el
    # agente esté conectado. Los contenedores parados ya los avisa "docker:".
    wz = leer_json(WAZUH)
    # Wazuh (5.9.5): las alertas de nivel 12 o más, una vez por tanda. Si Telegram
    # falla, la tanda sigue en el resumen una hora y se reintenta.
    for t in wz.get("tandas_graves", []):
        if time.time() - t.get("hora", 0) < 3600:
            grupos, n = t.get("grupos", []), t.get("n", 0)
            p[f"evento:wazuh:{int(t['hora'])}"] = [
                f"Wazuh: {n} {'alerta grave' if n == 1 else 'alertas graves'}, de nivel 12 o más:\n"
                + lista([texto_grave(g) for g in grupos[:5]])
                + (f"\n• y {len(grupos) - 5} reglas más" if len(grupos) > 5 else "")
                + "\nDetalle en Wazuh: Threat Hunting.", None]
    if wz and time.time() - wz.get("hora", 0) > 3600:
        p["wazuh-resumen"] = ["El resumen de Wazuh no se hace desde hace "
                              f"{int((time.time() - wz['hora']) / 3600)} h",
                              "El resumen de Wazuh vuelve a hacerse"]
    elif wz and not wz.get("ok"):
        p["wazuh"] = [f"Wazuh no responde: {cod(wz.get('error', '?'))}", "Wazuh vuelve a responder"]
    caidos = [a.get("nombre", "?") for a in wz.get("agentes", []) if a.get("estado") != "Active"]
    if wz and wz.get("ok") and caidos:
        p["wazuh-agente"] = ["Agente de Wazuh sin conexión: " + ", ".join(cod(c) for c in caidos),
                             "Los agentes de Wazuh vuelven a estar conectados"]

    # Snapshots del disco de datos (btrbk). Si falla, ya avisa "Servicio fallido".
    sn = leer_json(SNAPSHOTS)
    if sn and time.time() - sn.get("hora", 0) > 3 * 3600:
        p["snapshots"] = ["No se hacen snapshots del disco de datos desde hace "
                          f"{int((time.time() - sn['hora']) / 3600)} h",
                          "Vuelven a hacerse snapshots del disco de datos"]

    # Copias a la base AISENS (6.3): lo que falla, si lleva días sin copiar
    # (base apagada o desconectada), si un disco se llena y el scrub mensual.
    ext = leer_json(EXTERNA)
    for parte, nombre in (("copias", "hdd-copias"), ("replica", "hdd-replica")):
        e = ext.get(parte, {})
        for r in e.get("repos", []) if e.get("conectado") else []:
            if not r.get("ok"):
                p[f"evento:externa:{r['nombre']}:{int(ext['hora'])}"] = [
                    f"La copia de {cod(r['nombre'])} al disco {cod(nombre)} falló: "
                    f"{html.escape(r.get('error', '?'))}", None]
        if e.get("conectado") and e.get("errores"):
            p[f"evento:externa:{parte}:{int(ext['hora'])}"] = [
                f"La réplica al disco {cod(nombre)} falló: "
                + html.escape("; ".join(e["errores"])), None]
        ultimo = ext.get("ultimo_ok", {}).get(parte, 0)
        if ext and time.time() - ultimo > BASE_SIN_COPIA:
            dias = int((time.time() - ultimo) / 86400) if ultimo else None
            motivo = "la base está apagada o desconectada" if not e.get("conectado") else "falla"
            p[f"externa:{parte}"] = [
                f"El disco {cod(nombre)} lleva " + (f"{dias} días" if dias else "días")
                + f" sin copia: {motivo}",
                f"El disco {cod(nombre)} vuelve a tener copia"]
        pc = e.get("uso", {}).get("pc", 0) if e.get("conectado") else 0
        if pc >= LLENO:
            p[f"externa-lleno:{parte}"] = [f"El disco {cod(nombre)} está al {pc:.0f} %",
                                          f"El disco {cod(nombre)} ya no está casi lleno"]
    if ext and time.time() - ext.get("hora", 0) > COPIA_VIEJA:
        p["externa"] = ["Las copias a la base AISENS no se hacen desde hace "
                        f"{int((time.time() - ext['hora']) / 3600)} h: revisa "
                        f"{cod('homelab-externa.service')}",
                        "Las copias a la base AISENS vuelven a hacerse"]
    sc = leer_json(SCRUB)
    for d in sc.get("discos", []):
        if d.get("conectado") and not d.get("ok"):
            p[f"evento:scrub:{d['punto']}:{int(sc['hora'])}"] = [
                f"El scrub de {cod(d['punto'])} encontró errores: "
                f"{html.escape(d.get('resumen', '?'))}", None]
    if sc and time.time() - sc.get("hora", 0) > SCRUB_VIEJO:
        p["scrub"] = ["El scrub mensual de los discos no se hace desde hace "
                      f"{int((time.time() - sc['hora']) / 86400)} días",
                      "El scrub mensual vuelve a hacerse"]

    # Salud de los discos (SMART).
    salud = leer_json(DISCOS)
    for d in salud.get("discos", []):
        fallos = problemas_disco(d)
        if fallos:
            p[f"smart:{d['nombre']}"] = [
                f"Disco {cod(d['nombre'])} ({html.escape(d.get('modelo', '?'))}): " + "; ".join(fallos),
                f"El disco {cod(d['nombre'])} vuelve a estar bien"]
    if salud and time.time() - salud.get("hora", 0) > 3 * 3600:
        p["smart"] = ["La salud de los discos (SMART) no se mira desde hace "
                      f"{int((time.time() - salud['hora']) / 3600)} h",
                      "La salud de los discos vuelve a mirarse"]

    if os.path.exists("/run/reboot-required"):
        try:
            with open("/run/reboot-required.pkgs") as f:
                paquetes = ", ".join(sorted(set(f.read().split())))
        except OSError:
            paquetes = "?"
        p["reinicio"] = [f"Reinicio pendiente por {html.escape(paquetes)}. "
                         "Se reinicia solo entre las 7:00 y las 8:00",
                         "Ya no hay reinicio pendiente"]

    codigo, salida = ejecutar("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")
    for linea in salida.splitlines():
        if linea.split():
            unidad = linea.split()[0]
            p[f"unidad:{unidad}"] = [f"Servicio fallido: {cod(unidad)}",
                                     f"El servicio {cod(unidad)} ya no está fallido"]

    for raiz, _, archivos in os.walk("/sys/fs/btrfs"):
        if "error_stats" in archivos:
            with open(os.path.join(raiz, "error_stats")) as f:
                cuentas = dict(l.split() for l in f if l.strip())
            malos = {k: v for k, v in cuentas.items() if v != "0"}
            if malos:
                p[f"btrfs:{raiz}"] = [
                    f"Errores de btrfs en {cod(punto_btrfs(raiz))}: " + ", ".join(
                        f"{k} {v}" for k, v in sorted(malos.items())),
                    "Los contadores de errores de btrfs vuelven a cero"]

    ip = conf.get("IP_SERVIDOR", "")
    respuesta = []
    for _ in range(2):
        codigo, salida = ejecutar("dig", "+short", "+time=3", "+tries=2",
                                  f"@{ip}", "example.com", "A")
        # Con +short, dig también escribe sus errores en la salida normal.
        respuesta = [l for l in salida.split() if l.count(".") == 3
                     and l.replace(".", "").isdigit()] if codigo == 0 else []
        if respuesta:
            break
        time.sleep(5)
    if not respuesta:
        p["adguard"] = ["AdGuard no responde: la casa usa el DNS de respaldo",
                        "AdGuard vuelve a responder"]

    servidores = dns_del_router(conf)
    if servidores and servidores[0] != ip:
        p["router-dns"] = [
            f"El router reparte otro DNS por DHCP: {cod(' '.join(servidores))}. "
            "Revisa el pool (Fase 4)",
            "El router vuelve a repartir AdGuard por DHCP"]
    return p


def leer_json(ruta):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def leer_copias():
    """El resultado de la última copia (Fase 6), o {} si todavía no hay."""
    return leer_json(COPIAS)


def resumen_antivirus(av):
    """El último análisis en una línea."""
    if not av:
        return "todavía no ha analizado"
    if not av.get("ok"):
        return f"FALLÓ: {html.escape(av.get('error', '?'))}"
    modo = "todo" if av.get("modo") == "completo" else "lo cambiado"
    encontrado = (f"{av['n_infectados']} SOSPECHOSO" + ("S" if av["n_infectados"] > 1 else "")
                  if av.get("n_infectados") else "nada")
    hora = time.strftime("%H:%M", time.localtime(av["hora"]))
    return f"{hora}, {modo} ({av.get('archivos', 0)} archivos): {encontrado}"


def resumen_suricata(su):
    """Las alertas de red de las últimas 24 h en una línea."""
    if not su:
        return "todavía no hay datos"
    g = su.get("por_gravedad", {})
    partes = [f"{su.get('total_24h', 0)} alertas en 24 h"]
    if su.get("total_24h"):
        partes[0] += (f" ({g.get('1', 0)} graves, {g.get('2', 0)} medias, "
                      f"{g.get('3', 0)} leves)")
    if su.get("frecuentes"):
        f = su["frecuentes"][0]
        partes.append(f"la más repetida: {html.escape(f['firma'])} ({f['n']})")
    if su.get("contenedor") != "running":
        partes.insert(0, f"PARADO ({html.escape(su.get('contenedor', '?'))})")
    return "; ".join(partes)


def texto_grave(g):
    """Una regla de Wazuh en el aviso: qué, cuántas veces, sobre qué y el nivel."""
    t = html.escape(str(g.get("regla", "?")).rstrip("."))
    if g.get("otras"):
        t += f" y {g['n'] - 1} más"
    elif g.get("n", 1) > 1:
        t += f" ({g['n']} veces)"
    if g.get("detalle"):
        t += ": " + cod(g["detalle"])
    return t + f" (nivel {g.get('nivel', '?')})"


def resumen_wazuh(wz):
    """Wazuh en una línea: alertas de 24 h por nivel, las graves, CIS y el agente."""
    if not wz:
        return "todavía no hay datos"
    if not wz.get("ok"):
        return "FALLA: " + html.escape(wz.get("error", "?"))
    n = wz.get("por_nivel", {})
    partes = [f"{wz.get('total_24h', 0)} alertas en 24 h ({n.get('graves', 0)} graves, "
              f"{n.get('medias', 0)} medias)"]
    if wz.get("graves"):
        partes.append("graves: " + ", ".join(f"{html.escape(g['regla'])} ({g['n']})"
                                             for g in wz["graves"][:3]))
    elif wz.get("frecuentes") and wz["frecuentes"][0]["n"] > 1:
        f = wz["frecuentes"][0]
        partes.append(f"la más repetida: {html.escape(f['regla'])} ({f['n']})")
    if wz.get("cis") is not None:
        partes.append(f"CIS {wz['cis']} %")
    caidos = [a.get("nombre", "?") for a in wz.get("agentes", []) if a.get("estado") != "Active"]
    partes.append("agente SIN CONEXIÓN: " + ", ".join(html.escape(c) for c in caidos)
                  if caidos else "agente conectado")
    return "; ".join(partes)


def resumen_snapshots(sn):
    """Cuántos snapshots hay de cada subvolumen y el último."""
    if not sn:
        return "todavía no hay"
    partes = []
    for nombre, s in sorted(sn.get("subvolumenes", {}).items()):
        u = s.get("ultimo", "")
        ultimo = f"{u[6:8]}/{u[4:6]} {u[9:11]}:{u[11:13]}" if len(u) >= 13 else "?"
        partes.append(f"{nombre} {s['n']} (último {ultimo})")
    return ("FALLA · " if not sn.get("ok") else "") + (" · ".join(partes) or "ninguno")


def punto_btrfs(raiz):
    """Dónde está montado el btrfs de /sys/fs/btrfs/<uuid>/devinfo/N."""
    partes = raiz.split("/")
    uuid = partes[4] if len(partes) > 4 else ""
    _, salida = ejecutar("findmnt", "-no", "TARGET", "-S", f"UUID={uuid}")
    return salida.split("\n")[0].strip() or uuid


def problemas_disco(d):
    """Lo que está mal en un disco, según SMART."""
    if d.get("desconectado"):
        return []
    if not d.get("ok"):
        return [html.escape(d.get("error", "no se puede leer"))]
    fallos = []
    if d.get("sano") is False:
        fallos.append("SMART dice que FALLA")
    if d.get("aviso_critico"):
        fallos.append(f"aviso crítico del disco ({d['aviso_critico']})")
    if d.get("errores_medio"):
        fallos.append(f"{d['errores_medio']} errores de lectura o escritura")
    if d.get("reserva") is not None and d.get("umbral_reserva") is not None \
            and d["reserva"] <= d["umbral_reserva"] + 10:
        fallos.append(f"le queda poca reserva ({d['reserva']} %)")
    if (d.get("desgaste") or 0) >= DESGASTE:
        fallos.append(f"gastado al {d['desgaste']} %")
    if (d.get("temperatura") or 0) >= TEMP_DISCO:
        fallos.append(f"a {d['temperatura']} °C")
    return fallos


def resumen_discos(salud):
    """Una línea: cada disco con su estado, temperatura y desgaste."""
    if not salud:
        return "todavía no se mira"
    partes = []
    for d in salud.get("discos", []):
        if d.get("desconectado"):
            partes.append(f"{d['nombre']} desconectado")
            continue
        if not d.get("ok"):
            partes.append(f"{d['nombre']} sin datos")
            continue
        estado = "MAL" if problemas_disco(d) else "bien"
        extra = f", {d['desgaste']} % gastado" if d.get("desgaste") is not None else ""
        partes.append(f"{d['nombre']} {estado} ({d.get('temperatura', '?')} °C{extra})")
    return " · ".join(partes)


def resumen_aide(aide):
    """La última comprobación de integridad en una línea."""
    if not aide:
        return "todavía no se comprueba"
    if not aide.get("ok"):
        return f"FALLÓ: {html.escape(aide.get('error', '?'))}"
    if aide.get("base_nueva"):
        return "base de referencia creada"
    c = aide.get("cambios", {})
    n_criticos = len(c.get("criticos", []))
    partes = [f"{c['actualizaciones']} de actualizaciones" if c.get("actualizaciones") else "",
              f"{c['repositorio']} del repositorio" if c.get("repositorio") else "",
              (f"{c['n_otros']} otro" + ("s" if c["n_otros"] > 1 else "")) if c.get("n_otros") else "",
              (f"{n_criticos} CRÍTICO" + ("S" if n_criticos > 1 else "")) if n_criticos else ""]
    partes = [x for x in partes if x]
    return "sin cambios" if not partes else "archivos cambiados: " + ", ".join(partes)


def tamano(n):
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unidad == "TB":
            return f"{n:.0f} {unidad}" if unidad in ("B", "KB") else \
                f"{n:.1f} {unidad}".replace(".", ",")
        n /= 1024


def resumen_copias(cop):
    """La última copia en una línea, para el informe."""
    if not cop:
        return "todavía no hay"
    hora = time.strftime("%H:%M" if time.time() - cop["hora"] < 86400 else "%d/%m %H:%M",
                         time.localtime(cop["hora"]))
    malas = [r["nombre"] for r in cop.get("repos", []) if not r.get("ok")]
    if malas:
        return f"FALLÓ {', '.join(cod(n) for n in malas)} a las {hora}: mira /copias"
    repos = ", ".join(f"{r['nombre']} {tamano(r.get('ocupa', 0))}" for r in cop.get("repos", []))
    nuevo = sum(r.get("nuevo", 0) for r in cop.get("repos", []))
    return f"bien a las {hora} ({repos}; {tamano(nuevo)} nuevos)"


def resumen_externa(ext, sc=None):
    """Las copias a la base AISENS en una línea, para el informe y el bot."""
    if not ext:
        return "todavía no hay"
    partes = []
    for parte, nombre in (("copias", "hdd-copias"), ("replica", "hdd-replica")):
        e = ext.get(parte, {})
        ultimo = ext.get("ultimo_ok", {}).get(parte)
        cuando = time.strftime("%d/%m %H:%M", time.localtime(ultimo)) if ultimo else "nunca"
        if not e.get("conectado"):
            estado = f"desconectado (última copia buena: {cuando})"
        elif e.get("ok"):
            estado = f"bien a las {time.strftime('%H:%M', time.localtime(ext['hora']))}, " \
                     f"al {e.get('uso', {}).get('pc', 0):.0f} %"
        else:
            estado = f"FALLÓ (última buena: {cuando})"
        partes.append(f"{nombre} {estado}")
    if sc:
        malos = [d["punto"] for d in sc.get("discos", []) if d.get("conectado") and not d.get("ok")]
        dia = time.strftime("%d/%m", time.localtime(sc["hora"]))
        partes.append(f"scrub del {dia}: " + ("ERRORES en " + ", ".join(malos) if malos else "sin errores"))
    return " · ".join(partes)


def lineas_copias(cop):
    """La última copia, una línea por repositorio: para el bot y el informe."""
    if not cop:
        return ["Todavía no hay copias de seguridad"]
    hora = time.strftime("%d/%m a las %H:%M", time.localtime(cop["hora"]))
    minutos = round((cop.get("fin", cop["hora"]) - cop["hora"]) / 60)
    lineas = [f"Última copia: {hora} ({minutos} min)"]
    for r in cop.get("repos", []):
        if r.get("ok"):
            linea = (f"• {cod(r['nombre'])} ({html.escape(r.get('que', ''))}): "
                     f"{tamano(r.get('copiado', 0))}, {tamano(r.get('nuevo', 0))} nuevos. "
                     f"Ocupa {tamano(r.get('ocupa', 0))} en {cod(r.get('repo', '?'))}")
        else:
            linea = f"• {cod(r['nombre'])}: FALLÓ: {html.escape(r.get('error', '?'))}"
        if r.get("aviso"):
            linea += f". Aviso: {html.escape(r['aviso'])}"
        if r.get("comprobado"):
            dia = time.strftime("%d/%m", time.localtime(r["comprobado"]))
            linea += f". Comprobada el {dia}: {html.escape(r.get('comprobacion') or '?')}"
        lineas.append(linea)
    if cop.get("sqlite_errores"):
        lineas.append(f"SQLite sin volcar: {len(cop['sqlite_errores'])}")
    return lineas


def dns_del_router(conf):
    """DNS que da el router en la concesión DHCP del servidor ([] si no se sabe).

    Con -g, nmcli junta todas las opciones en una línea; con -t, una por línea:
    DHCP4.OPTION[5]:domain_name_servers = a b
    """
    codigo, salida = ejecutar("nmcli", "-t", "-f", "DHCP4.OPTION", "device", "show",
                              conf.get("INTERFAZ", "eno1"))
    for linea in salida.splitlines():
        opcion = linea.split(":", 1)[-1].strip()
        if opcion.startswith("domain_name_servers "):
            return opcion.split("=", 1)[1].split()
    return []


def lista(textos):
    return "\n".join(f"• {t}" for t in textos)


def mensaje(actuales, previos):
    if previos is None:
        if actuales:
            return ("<b>Avisos del sistema activados</b>\nAhora mismo:\n"
                    + lista(a for a, _ in actuales.values()))
        return "<b>Avisos del sistema activados</b>\nTodo en orden."
    # Estado guardado por la versión anterior: solo el texto del aviso.
    previos = {k: v if isinstance(v, list) else [html.escape(v), "Resuelto: " + html.escape(v)]
               for k, v in previos.items()}
    nuevos = [a for k, (a, _) in actuales.items() if k not in previos]
    resueltos = [r for k, (_, r) in previos.items() if k not in actuales and r]
    partes = []
    if nuevos:
        partes.append("<b>Aviso</b>\n" + lista(nuevos))
    if resueltos:
        partes.append("<b>Resuelto</b>\n" + lista(resueltos))
    return "\n\n".join(partes)


CLAVES_SEGURIDAD = {
    "fail2ban_error",
    "aide",
    "antivirus",
    "antivirus-firmas",
    "suricata",
    "suricata-resumen",
    "suricata-reglas",
    "wazuh",
    "wazuh-resumen",
    "wazuh-agente",
}
PREFIJOS_SEGURIDAD = (
    "f2b:",
    "evento:aide",
    "evento:antivirus",
    "evento:wazuh",
)


def es_seguridad(clave):
    return clave in CLAVES_SEGURIDAD or clave.startswith(PREFIJOS_SEGURIDAD)


def canales(conf):
    bruto = conf.get("CANALES", "telegram")
    return {c.strip().lower() for c in bruto.split(",") if c.strip()}


def html_a_discord(texto):
    """Convierte el subconjunto HTML de Telegram a Markdown de Discord."""
    texto = re.sub(r'<a\s+href=["\']([^"\']+)["\']>(.*?)</a>', r'[\2](\1)', texto, flags=re.DOTALL)
    texto = re.sub(r'<b>(.*?)</b>', r'**\1**', texto, flags=re.DOTALL)
    texto = re.sub(r'<i>(.*?)</i>', r'*\1*', texto, flags=re.DOTALL)
    texto = re.sub(r'<code>(.*?)</code>', r'`\1`', texto, flags=re.DOTALL)
    texto = re.sub(r'<[^>]+>', '', texto)
    return html.unescape(texto)


def trocear_discord(texto, limite=1950):
    """Divide el texto en bloques de <= limite caracteres, cortando por líneas."""
    if not texto:
        return []
    if len(texto) <= limite:
        return [texto]
    bloques = []
    actual = []
    largo = 0
    for linea in texto.splitlines():
        while len(linea) > limite:
            if actual:
                bloques.append("\n".join(actual))
                actual = []
                largo = 0
            bloques.append(linea[:limite])
            linea = linea[limite:]
        extra = len(linea) + (1 if actual else 0)
        if largo + extra > limite:
            bloques.append("\n".join(actual))
            actual = [linea]
            largo = len(linea)
        else:
            actual.append(linea)
            largo += extra
    if actual:
        bloques.append("\n".join(actual))
    return bloques


def enviar_discord(nombre_cred, texto):
    """Envía un mensaje en HTML de Telegram a un webhook de Discord."""
    url = credencial(nombre_cred)
    if not url:
        return True
    md = html_a_discord(texto)
    for bloque in trocear_discord(md):
        datos = json.dumps({"content": bloque}).encode()
        peticion = urllib.request.Request(
            url, data=datos,
            headers={"Content-Type": "application/json", "User-Agent": "homelab-avisos"})
        try:
            with urllib.request.urlopen(peticion, timeout=20) as r:
                if not 200 <= r.status < 300:
                    print(f"Discord ({nombre_cred}) respondió {r.status}", file=sys.stderr)
                    return False
        except (urllib.error.URLError, OSError, ValueError) as e:
            # Sin la URL: lleva el token del webhook.
            print(f"Discord ({nombre_cred}) falló: {e.__class__.__name__} {getattr(e, 'code', '')}",
                  file=sys.stderr)
            return False
    return True


def enviar_telegram(conf, texto):
    if "telegram" not in canales(conf):
        return True
    token = credencial("telegram_token")
    if not token:
        return True
    if len(texto) > 4000:  # límite de Telegram, cortando por líneas
        texto = texto[:texto.rfind("\n", 0, 3900)] + "\n…"
    datos = json.dumps({"chat_id": conf["CHAT_ID"], "text": texto, "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                        # Para las pruebas de noche: AVISOS_SILENCIO=1 lo manda sin sonido.
                        "disable_notification": os.environ.get("AVISOS_SILENCIO") == "1"}).encode()
    peticion = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=datos,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=20) as r:
            return json.load(r).get("ok", False)
    except (urllib.error.URLError, OSError, ValueError) as e:
        # Sin la URL: lleva el token.
        print(f"Telegram falló: {e.__class__.__name__} {getattr(e, 'code', '')}",
              file=sys.stderr)
        return False


def enviar(conf, texto, canal_discord="discord_alertas"):
    ok = enviar_telegram(conf, texto)
    if canal_discord and "discord" in canales(conf):
        if not enviar_discord(canal_discord, texto):
            ok = False
    return ok


def enviar_a_canales(conf, actuales, previos):
    """Envía los cambios a los canales configurados (Telegram y/o Discord)."""
    ok = True
    texto_tg = mensaje(actuales, previos)
    if texto_tg and not enviar(conf, texto_tg, canal_discord=None):
        ok = False
    if "discord" in canales(conf):
        seg_act = {k: v for k, v in actuales.items() if es_seguridad(k)}
        ale_act = {k: v for k, v in actuales.items() if not es_seguridad(k)}
        seg_prev = None if previos is None else {k: v for k, v in previos.items() if es_seguridad(k)}
        ale_prev = None if previos is None else {k: v for k, v in previos.items() if not es_seguridad(k)}
        texto_seg = mensaje(seg_act, seg_prev) if (seg_act or previos is not None) else ""
        texto_ale = mensaje(ale_act, ale_prev)
        if texto_seg and not enviar_discord("discord_seguridad", texto_seg):
            ok = False
        if texto_ale and not enviar_discord("discord_alertas", texto_ale):
            ok = False
    return ok


def latido(bien):
    url = credencial("hc_ping")
    if not url:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(
            url if bien else url + "/fail", method="HEAD"), timeout=10).close()
    except (urllib.error.URLError, OSError) as e:
        print(f"Healthchecks falló: {e.__class__.__name__}", file=sys.stderr)


def arranque(conf):
    with open("/proc/stat") as f:
        inicio = next(int(l.split()[1]) for l in f if l.startswith("btime"))
    texto = ("<b>Servidor reiniciado</b>\nArrancó el "
             + time.strftime("%d/%m/%Y a las %H:%M", time.localtime(inicio)) + ".")
    for _ in range(6):  # la red puede tardar en estar lista
        if enviar(conf, texto):
            return
        time.sleep(20)
    sys.exit(1)


def main():
    conf = leer_conf()
    if "--arranque" in sys.argv:
        return arranque(conf)
    actuales = problemas(conf)
    try:
        with open(PREVIO) as f:
            previos = json.load(f)
    except FileNotFoundError:
        previos = None
    texto = mensaje(actuales, previos)
    if "--prueba" in sys.argv:
        print(texto or "(nada nuevo que avisar)")
        return
    bien = enviar_a_canales(conf, actuales, previos) if texto else True
    if bien:
        temporal = PREVIO + ".tmp"
        with open(temporal, "w") as f:
            json.dump(actuales, f, ensure_ascii=False)
        os.replace(temporal, PREVIO)
    latido(bien)
    if not bien:
        sys.exit(1)


if __name__ == "__main__":
    main()
