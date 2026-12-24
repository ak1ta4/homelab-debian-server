"""Homelab: el panel (Starlette). Corre como `panel`, sin root.

- Entrada con usuario, contraseña (argon2) y TOTP; sesión de 7 días en una
  cookie __Host- (Secure, HttpOnly, SameSite=Strict). Intentos fallidos
  limitados y en el journal.
- Lecturas propias cada 2 s (recolector.py); historial por minutos en SQLite,
  30 días. Lo que necesita root lo pide al ayudante (socket Unix).
- Acciones de la lista cerrada del ayudante, con Origin comprobado, cabecera
  propia y registro en el historial de acciones.
"""
import asyncio
import collections
import contextlib
import datetime
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import ssl
import subprocess
import time
from urllib.parse import urlparse

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .recolector import SERIES, Recolector, plano

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(BASE, "web")
ESTADO = os.environ.get("PANEL_ESTADO", "/var/lib/homelab-panel")
USUARIO = os.path.join(ESTADO, "usuario.json")
BD = os.path.join(ESTADO, "panel.db")
AYUDANTE = "/run/homelab-panel-ayudante/ayudante.sock"
SERVICIOS = os.path.join(BASE, "servicios.json")
RESULTADOS = {n: f"/var/lib/homelab-{n}/resultado.json" for n in
              ("wazuh", "suricata", "antivirus", "aide", "copias", "snapshots",
               "actualizador", "discos", "externa", "spamhaus")}
SNAPSHOT = "/var/lib/homelab-estado/snapshot.json"
CUARENTENA_ESTADO = "/srv/multimedia/cuarentena/estado.json"
CUARENTENA_DIR = "/srv/multimedia/cuarentena/cuarentena"
COOKIE = "__Host-panel"
SESION = 7 * 86400
RETENCION = 30 * 86400
CADA = 2.0

ph = PasswordHasher()
HASH_FALSO = ph.hash(secrets.token_urlsafe(16))


def log(texto):
    print("panel: " + texto, flush=True)


# ---------------- base de datos ----------------

def bd():
    c = sqlite3.connect(BD, timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    return c


def preparar_bd():
    with bd() as c:
        c.execute("CREATE TABLE IF NOT EXISTS minutos (ts INTEGER PRIMARY KEY)")
        cols = {r[1] for r in c.execute("PRAGMA table_info(minutos)")}
        for s in SERIES:
            if s not in cols:
                c.execute(f"ALTER TABLE minutos ADD COLUMN {s} REAL")
        c.execute("CREATE TABLE IF NOT EXISTS sesiones (hash TEXT PRIMARY KEY, creada INTEGER, expira INTEGER, ip TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS acciones (ts INTEGER, quien TEXT, ip TEXT, accion TEXT, objetivo TEXT, ok INTEGER, error TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT)")
        c.execute("DELETE FROM sesiones WHERE expira < ?", (int(time.time()),))


# ---------------- estado en memoria ----------------

class Estado:
    def __init__(self):
        self.rec = Recolector()
        self.ultima = None
        self.anillo = collections.deque(maxlen=int(3600 / CADA))
        self.minuto = None
        self.cubo = []
        self.espacio = []
        self.ayuda = {"contenedores": None, "temporizadores": None, "sistema": None, "discos": None}
        self.ayuda_error = None
        self.servicios = []
        self.apt = {}
        self.fallos = collections.defaultdict(list)
        self.pre_sesiones = {}
        self.acciones_recientes = collections.deque(maxlen=50)


E = Estado()


async def ayudante(peticion, espera=30):
    lector, escritor = await asyncio.wait_for(asyncio.open_unix_connection(AYUDANTE, limit=8 << 20), 5)
    try:
        escritor.write(json.dumps(peticion).encode() + b"\n")
        await escritor.drain()
        linea = await asyncio.wait_for(lector.readline(), espera)
        return json.loads(linea)
    finally:
        escritor.close()


def guardar_minuto(ts, muestras):
    fila = {}
    for s in SERIES:
        vals = [m[s] for m in muestras if m.get(s) is not None]
        fila[s] = sum(vals) / len(vals) if vals else None
    cols = ",".join(("ts",) + SERIES)
    marcas = ",".join("?" * (len(SERIES) + 1))
    with bd() as c:
        c.execute(f"INSERT OR REPLACE INTO minutos ({cols}) VALUES ({marcas})", [ts] + [fila[s] for s in SERIES])


async def bucle_recolector():
    bucle = asyncio.get_running_loop()
    ultima_purga = 0
    while True:
        inicio = time.monotonic()
        try:
            m = await bucle.run_in_executor(None, E.rec.muestra)
            E.ultima = m
            p = plano(m)
            if p:
                E.anillo.append((m["t"], p))
                minuto = int(m["t"] // 60) * 60
                if E.minuto is not None and minuto != E.minuto and E.cubo:
                    await bucle.run_in_executor(None, guardar_minuto, E.minuto, E.cubo)
                    E.cubo = []
                E.minuto = minuto
                E.cubo.append(p)
            if time.time() - ultima_purga > 3600:
                ultima_purga = time.time()

                def purgar():
                    with bd() as c:
                        c.execute("DELETE FROM minutos WHERE ts < ?", (int(time.time() - RETENCION),))
                        c.execute("DELETE FROM sesiones WHERE expira < ?", (int(time.time()),))
                await bucle.run_in_executor(None, purgar)
        except Exception as e:
            log(f"fallo en el recolector: {e}")
        await asyncio.sleep(max(0.2, CADA - (time.monotonic() - inicio)))


async def bucle_ayudante():
    n = 0
    while True:
        try:
            E.ayuda["contenedores"] = await ayudante({"verbo": "contenedores"})
            if n % 6 == 0:
                E.ayuda["temporizadores"] = await ayudante({"verbo": "temporizadores"})
                E.ayuda["discos"] = await ayudante({"verbo": "discos"})
                E.ayuda["sistema"] = await ayudante({"verbo": "sistema"})
                E.espacio = await asyncio.get_running_loop().run_in_executor(None, E.rec.espacio)
            E.ayuda_error = None
        except Exception as e:
            E.ayuda_error = str(e)[:200]
        n += 1
        await asyncio.sleep(5)


_SSL_CTX = ssl.create_default_context()


async def comprobar_servicio(s):
    """Comprueba estado real: por HTTPS vía Caddy (127.0.0.1:443 + SNI) si es
    subdominio local, o por TCP si es otro protocolo (ej. Samba)."""
    puerto = s.get("puerto")
    if not puerto:
        return {"vivo": None}
    url = s.get("url", "")
    inicio = time.monotonic()
    if url.startswith("https://") and "{dominio}" not in url and "{tailnet}" not in url:
        parsed = urlparse(url)
        host = parsed.hostname
        ruta = s.get("ruta", "/")
        try:
            r, w = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", 443, ssl=_SSL_CTX, server_hostname=host), 4
            )
            tls_dias = None
            cert = w.get_extra_info("peercert")
            if cert and cert.get("notAfter"):
                exp = ssl.cert_time_to_seconds(cert["notAfter"])
                tls_dias = max(0, int((exp - time.time()) // 86400))
            req = f"HEAD {ruta} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode()
            w.write(req)
            await w.drain()
            linea = await asyncio.wait_for(r.readline(), 4)
            w.close()
            ms = int(round((time.monotonic() - inicio) * 1000))
            partes = linea.decode("latin1", "replace").split()
            codigo = int(partes[1]) if len(partes) >= 2 and partes[1].isdigit() else None
            vivo = codigo is not None and codigo < 500
            return {"vivo": vivo, "ms": ms, "http": codigo, "tls_dias": tls_dias}
        except Exception:
            ms = int(round((time.monotonic() - inicio) * 1000))
            return {"vivo": False, "ms": ms}
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", puerto), 3)
        w.close()
        ms = int(round((time.monotonic() - inicio) * 1000))
        return {"vivo": True, "ms": ms}
    except Exception:
        return {"vivo": False}


async def bucle_servicios():
    while True:
        try:
            with open(SERVICIOS) as f:
                grupos = json.load(f)
            for g in grupos:
                for s in g["servicios"]:
                    res = await comprobar_servicio(s)
                    s.update(res)
            E.servicios = grupos
        except Exception as e:
            log(f"fallo al comprobar los servicios: {e}")
        await asyncio.sleep(60)


def comprobar_apt():
    """Paquetes pendientes, sin root: apt list lee las listas ya descargadas."""
    r = subprocess.run(["apt", "list", "--upgradable"], capture_output=True, text=True, timeout=60,
                       env={"LANG": "C", "PATH": "/usr/bin:/bin"})
    paquetes = []
    for linea in r.stdout.splitlines():
        if "/" not in linea or "upgradable" not in linea:
            continue
        nombre, resto = linea.split("/", 1)
        partes = resto.split()
        paquetes.append({"nombre": nombre, "version": partes[1] if len(partes) > 1 else "",
                         "seguridad": "-security" in partes[0]})
    return {"hora": time.time(), "total": len(paquetes), "seguridad": sum(p["seguridad"] for p in paquetes),
            "paquetes": sorted(paquetes, key=lambda p: (not p["seguridad"], p["nombre"]))[:40]}


async def bucle_apt():
    while True:
        try:
            E.apt = await asyncio.get_running_loop().run_in_executor(None, comprobar_apt)
        except Exception as e:
            log(f"fallo al mirar las actualizaciones: {e}")
        await asyncio.sleep(1800)


def leer_cuarentena():
    datos = None
    try:
        with open(CUARENTENA_ESTADO) as f:
            datos = json.load(f)
    except (OSError, ValueError):
        pass
    aislados = []
    try:
        for nombre in sorted(os.listdir(CUARENTENA_DIR)):
            if not nombre.startswith("."):
                # Quitar prefijo de timestamp UNIX si existe.
                limpio = nombre.split("_", 1)[1] if "_" in nombre and nombre.split("_", 1)[0].isdigit() else nombre
                aislados.append(limpio)
    except OSError:
        aislados = None
    if datos is None and aislados is None:
        return None
    analizados = 0
    permitidos = 0
    cuarentena_hist = 0
    ultima = 0
    if isinstance(datos, dict):
        for v in datos.values():
            if not isinstance(v, dict):
                continue
            analizados += 1
            accion = v.get("accion")
            if accion == "permitir":
                permitidos += 1
            elif accion == "cuarentena":
                cuarentena_hist += 1
            h = v.get("hora")
            if isinstance(h, str) and h:
                try:
                    ts = datetime.datetime.strptime(h, "%Y-%m-%d %H:%M:%S").timestamp()
                    if ts > ultima:
                        ultima = ts
                except ValueError:
                    pass
    return {
        "analizados": analizados,
        "permitidos": permitidos,
        "cuarentena_hist": cuarentena_hist,
        "en_cuarentena": len(aislados) if aislados is not None else None,
        "aislados": (aislados or [])[:4],
        "hora": ultima or None,
    }


def leer_snapshot():
    try:
        with open(SNAPSHOT) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    gen = d.get("generado_utc")
    gen_ts = None
    if isinstance(gen, str) and gen:
        try:
            gen_ts = datetime.datetime.fromisoformat(gen.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    anom = d.get("anomalias_activas") or {}
    seg = d.get("seguridad_y_tareas") or {}
    return {
        "generado_utc": gen,
        "generado_ts": gen_ts,
        "anomalias_activas": {
            "seguridad": list(anom.get("seguridad") or [])[:10],
            "rendimiento": list(anom.get("rendimiento") or [])[:10],
        },
        "fail2ban_sshd": seg.get("fail2ban_sshd"),
    }


def leer_resultados():
    salida = {}
    for n, ruta in RESULTADOS.items():
        try:
            with open(ruta) as f:
                salida[n] = json.load(f)
        except (OSError, ValueError):
            salida[n] = None
    salida["cuarentena"] = leer_cuarentena()
    salida["snapshot"] = leer_snapshot()
    return salida


# ---------------- avisos ----------------

def plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def calcular_avisos(m, res):
    avisos = []

    def a(nivel, texto, donde):
        avisos.append({"nivel": nivel, "texto": texto, "donde": donde})

    if m:
        t = m.get("temp", {})
        if (t.get("cpu") or 0) >= 90:
            a("grave", f"CPU a {t['cpu']:.0f} °C", "temperaturas")
        elif (t.get("cpu") or 0) >= 80:
            a("aviso", f"CPU a {t['cpu']:.0f} °C", "temperaturas")
        if (t.get("gpu") or 0) >= 85:
            a("aviso", f"RTX 3050 a {t['gpu']:.0f} °C", "temperaturas")
        if (t.get("nvme") or 0) >= 70:
            a("aviso", f"NVMe a {t['nvme']:.0f} °C", "temperaturas")
        mem = m["mem"]
        if mem["disponible"] / mem["total"] < 0.08:
            a("aviso", "Queda menos del 8 % de RAM libre", "rendimiento")
        if mem["swap_total"] and mem["swap_usada"] / mem["swap_total"] > 0.6:
            a("aviso", "Swap por encima del 60 %", "rendimiento")
        b = m.get("bat")
        if b and b.get("enchufado") is False:
            a("grave", f"Sin corriente: va con batería ({b.get('carga') or 0:.0f} %)", "estado")
        elif b and b.get("salud") and b["salud"] < 70:
            a("aviso", f"Batería al {b['salud']:.0f} % de su capacidad original", "estado")
    for e in E.espacio:
        uso = e["usado"] / e["total"] if e["total"] else 0
        if uso > 0.95:
            a("grave", f"{e['punto']} al {uso * 100:.0f} %", "copias")
        elif uso > 0.9:
            a("aviso", f"{e['punto']} al {uso * 100:.0f} %", "copias")
    cont = (E.ayuda.get("contenedores") or {}).get("contenedores")
    if cont is None:
        a("aviso", "El ayudante no responde: sin datos de los contenedores", "contenedores")
    else:
        for c in cont:
            if c["estado"] != "running":
                a("grave", f"{c['nombre']} está {c['estado']}", "contenedores")
            elif c["salud"] == "enferma":
                a("aviso", f"{c['nombre']} no pasa su comprobación de salud", "contenedores")
    for t in (E.ayuda.get("temporizadores") or {}).get("temporizadores", []):
        if t["resultado"] and t["resultado"] != "success":
            a("aviso", f"Falló la última ejecución de {t['unidad'].removesuffix('.service')}", "tareas")
    av = res.get("antivirus")
    if av:
        if av.get("n_infectados"):
            a("grave", f"El antivirus encontró {plural(av['n_infectados'], 'archivo infectado', 'archivos infectados')}", "seguridad")
        elif av.get("ok") is False:
            a("aviso", "El último análisis del antivirus falló", "seguridad")
        if av.get("firmas_hora") and time.time() - av["firmas_hora"] > 3 * 86400:
            a("aviso", "Firmas de ClamAV sin actualizar (>3 días)", "seguridad")
        if av.get("hora") and time.time() - av["hora"] > 50 * 3600:
            a("aviso", "ClamAV lleva más de 50 h sin analizar", "seguridad")
    ai = res.get("aide")
    if ai:
        if (ai.get("cambios") or {}).get("criticos"):
            a("grave", "AIDE ve cambios en archivos críticos", "seguridad")
        elif ai.get("ok") is False:
            a("aviso", "La última comprobación de AIDE falló", "seguridad")
    su = res.get("suricata")
    if su:
        if su.get("contenedor") and su.get("contenedor") != "running":
            a("grave", f"Suricata está {su.get('contenedor')}", "seguridad")
        if su.get("n_graves_nuevas"):
            a("grave", f"Suricata: {plural(su['n_graves_nuevas'], 'alerta grave nueva', 'alertas graves nuevas')}", "seguridad")
    wz = res.get("wazuh")
    if wz:
        if wz.get("ok") is False:
            a("aviso", "Wazuh no responde bien", "seguridad")
        for nombre_c, est_c in (wz.get("contenedores") or {}).items():
            if est_c != "running":
                a("grave", f"Wazuh: {nombre_c} está {est_c}", "seguridad")
        for ag in wz.get("agentes") or []:
            if ag.get("estado") != "Active":
                a("aviso", f"Wazuh: agente {ag.get('nombre') or ag.get('id')} en {ag.get('estado')}", "seguridad")
        if (wz.get("por_nivel") or {}).get("graves"):
            a("aviso", f"Wazuh: {plural(wz['por_nivel']['graves'], 'alerta grave', 'alertas graves')} en 24 h", "seguridad")
    sp = res.get("spamhaus")
    if sp and sp.get("ok") is False:
        a("aviso", "Spamhaus DROP falló al actualizar", "seguridad")
    act = res.get("actualizador")
    if act:
        fallos_act = [s for s in act.get("servicios", []) if s.get("resultado") in ("omitido", "fallo", "vuelto")]
        if fallos_act:
            a("aviso", f"Actualizador Docker: {plural(len(fallos_act), 'servicio con problema', 'servicios con problemas')}", "seguridad")
    sn_ag = res.get("snapshot")
    if sn_ag:
        anom = sn_ag.get("anomalias_activas") or {}
        if anom.get("seguridad"):
            a("aviso", f"Alertas activas de seguridad: {len(anom['seguridad'])}", "seguridad")
        if anom.get("rendimiento"):
            a("aviso", f"Alertas activas de rendimiento: {len(anom['rendimiento'])}", "rendimiento")
        if sn_ag.get("generado_ts") and time.time() - sn_ag["generado_ts"] > 900:
            a("aviso", "Snapshot de agentes lleva más de 15 min sin actualizarse", "seguridad")
    co = res.get("copias")
    if co:
        for r in co.get("repos", []):
            if not r.get("ok"):
                a("grave", f"Falló la copia «{r.get('nombre')}»", "copias")
        if time.time() - (co.get("fin") or co.get("hora") or 0) > 36 * 3600:
            a("aviso", "Más de 36 h sin copia de seguridad", "copias")
    ex = res.get("externa")
    if ex:
        ec = ex.get("copias") or {}
        er = ex.get("replica") or {}
        uok = ex.get("ultimo_ok") or {}
        if ec.get("conectado") is False:
            a("aviso", "Disco externo de copias desconectado", "copias")
        elif ec.get("ok") is False:
            a("grave", "Falló la copia externa en HDD", "copias")
        elif uok.get("copias") and time.time() - uok["copias"] > 48 * 3600:
            a("aviso", "Más de 48 h sin copia externa", "copias")
        if er.get("conectado") is False:
            a("aviso", "Disco externo de réplica desconectado", "copias")
        elif er.get("ok") is False:
            a("grave", "Falló la réplica btrfs externa", "copias")
        elif uok.get("replica") and time.time() - uok["replica"] > 48 * 3600:
            a("aviso", "Más de 48 h sin réplica externa", "copias")
    sn = res.get("snapshots")
    if sn and sn.get("ok") is False:
        a("aviso", "Fallaron los snapshots", "copias")
    di = res.get("discos")
    if di:
        for d in di.get("discos", []):
            if d.get("sano") is False:
                a("grave", f"SMART: el disco {d.get('nombre')} no está sano", "copias")
            elif (d.get("temperatura") or 0) >= 70:
                a("aviso", f"Disco {d.get('nombre')} a {d['temperatura']} °C", "temperaturas")
    orden = {"grave": 0, "aviso": 1}
    avisos.sort(key=lambda x: orden[x["nivel"]])
    return avisos


# ---------------- sesión y seguridad ----------------

def cargar_usuario():
    try:
        with open(USUARIO) as f:
            u = json.load(f)
        return u if u.get("usuario") and u.get("hash") and u.get("totp") else None
    except (OSError, ValueError):
        return None


def sesion_valida(request):
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 100:
        return None
    h = hashlib.sha256(token.encode()).hexdigest()
    with bd() as c:
        fila = c.execute("SELECT expira FROM sesiones WHERE hash = ?", (h,)).fetchone()
    if not fila or fila[0] < time.time():
        return None
    u = cargar_usuario()
    return u["usuario"] if u else None


def origen_valido(request):
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    if host.endswith(":443"):
        host = host[:-4]
    return (request.headers.get("origin") == f"https://{host}"
            and request.headers.get("x-panel") == "1"
            and request.headers.get("content-type", "").startswith("application/json"))


def ip_de(request):
    return request.client.host if request.client else "?"


def limitado(ip):
    ahora = time.time()
    for clave in (ip, "*"):
        E.fallos[clave] = [t for t in E.fallos[clave] if ahora - t < 900]
    return len(E.fallos[ip]) >= 5 or len(E.fallos["*"]) >= 20


def json_(datos, estado=200):
    return JSONResponse(datos, status_code=estado, headers={"Cache-Control": "no-store"})


def protegido(funcion):
    async def envoltura(request):
        quien = sesion_valida(request)
        if not quien:
            return json_({"error": "sin sesión"}, 401)
        request.state.quien = quien
        return await funcion(request)
    return envoltura


def verificar_totp(secreto, codigo):
    if not codigo.isdigit() or len(codigo) != 6:
        return False
    totp = pyotp.TOTP(secreto)
    ahora = time.time()
    with bd() as c:
        fila = c.execute("SELECT valor FROM ajustes WHERE clave = 'totp_ultimo'").fetchone()
        ultimo = int(fila[0]) if fila else 0
        for desfase in (-1, 0, 1):
            momento = ahora + desfase * 30
            if hmac.compare_digest(totp.at(momento), codigo):
                contador = int(momento // 30)
                if contador <= ultimo:
                    return False
                c.execute("INSERT OR REPLACE INTO ajustes VALUES ('totp_ultimo', ?)", (str(contador),))
                return True
    return False


# ---------------- rutas ----------------

async def inicio(request):
    if not sesion_valida(request):
        return RedirectResponse("/entrar", 303)
    return FileResponse(os.path.join(WEB, "index.html"), headers={"Cache-Control": "no-store"})


async def entrar_pagina(request):
    if sesion_valida(request):
        return RedirectResponse("/", 303)
    return FileResponse(os.path.join(WEB, "entrar.html"), headers={"Cache-Control": "no-store"})


async def api_preparado(request):
    return json_({"usuario_creado": cargar_usuario() is not None})


async def api_entrar(request):
    ip = ip_de(request)
    if not origen_valido(request):
        return json_({"error": "petición no válida"}, 400)
    if limitado(ip):
        log(f"entrada bloqueada (demasiados intentos) desde {ip}")
        return json_({"error": "Demasiados intentos. Espera 15 minutos."}, 429)
    try:
        datos = await request.json()
        usuario = str(datos.get("usuario", ""))[:64]
        clave = str(datos.get("clave", ""))[:256]
        codigo = str(datos.get("codigo", "")).strip()[:8]
        pre_token = str(datos.get("pre_token", "")).strip()[:100]
    except Exception:
        return json_({"error": "petición no válida"}, 400)
    u = cargar_usuario()
    if not u:
        return json_({"error": "Falta crear el usuario del panel (usuario.sh)."}, 503)
    bucle = asyncio.get_running_loop()
    ahora = time.time()
    E.pre_sesiones = {k: v for k, v in E.pre_sesiones.items() if v[0] > ahora}

    if pre_token:
        pre = E.pre_sesiones.get(pre_token)
        if not pre or pre[1] != ip:
            return json_({"error": "Sesión caducada. Vuelve a introducir usuario y contraseña."}, 401)
        ok_totp = await bucle.run_in_executor(None, verificar_totp, u["totp"], codigo)
        if not ok_totp:
            E.fallos[ip].append(ahora)
            E.fallos["*"].append(ahora)
            log(f"código TOTP fallido desde {ip}")
            await asyncio.sleep(1)
            return json_({"error": "Código TOTP incorrecto."}, 401)
        E.pre_sesiones.pop(pre_token, None)
        usuario = pre[2]
    else:
        def comprobar():
            try:
                ph.verify(u["hash"] if hmac.compare_digest(usuario, u["usuario"]) else HASH_FALSO, clave)
                return hmac.compare_digest(usuario, u["usuario"])
            except Argon2Error:
                return False
        ok_clave = await bucle.run_in_executor(None, comprobar)
        if not ok_clave:
            E.fallos[ip].append(ahora)
            E.fallos["*"].append(ahora)
            log(f"entrada fallida desde {ip}")
            await asyncio.sleep(1)
            return json_({"error": "Usuario o contraseña incorrectos."}, 401)
        if not codigo:
            pt = secrets.token_urlsafe(32)
            E.pre_sesiones[pt] = (ahora + 120, ip, u["usuario"])
            return json_({"totp_requerido": True, "pre_token": pt})
        ok_totp = await bucle.run_in_executor(None, verificar_totp, u["totp"], codigo)
        if not ok_totp:
            E.fallos[ip].append(ahora)
            E.fallos["*"].append(ahora)
            log(f"entrada fallida (TOTP) desde {ip}")
            await asyncio.sleep(1)
            return json_({"error": "Código TOTP incorrecto."}, 401)

    token = secrets.token_urlsafe(32)
    with bd() as c:
        c.execute("INSERT INTO sesiones VALUES (?, ?, ?, ?)",
                  (hashlib.sha256(token.encode()).hexdigest(), int(ahora), int(ahora + SESION), ip))
    E.fallos[ip] = []
    log(f"entrada correcta de {usuario} desde {ip}")
    r = json_({"ok": True})
    r.set_cookie(COOKIE, token, max_age=SESION, path="/", secure=True, httponly=True, samesite="strict")
    return r


async def api_salir(request):
    token = request.cookies.get(COOKIE)
    if token:
        with bd() as c:
            c.execute("DELETE FROM sesiones WHERE hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))
    r = json_({"ok": True})
    r.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return r


@protegido
async def api_estado(request):
    res = await asyncio.get_running_loop().run_in_executor(None, leer_resultados)
    m = E.ultima or {}
    return json_({"hora": time.time(), "quien": request.state.quien, "muestra": m, "espacio": E.espacio,
                  "avisos": calcular_avisos(m, res), "ayudante_error": E.ayuda_error})


@protegido
async def api_historial(request):
    rango = request.query_params.get("rango", "1h")
    if rango == "1h":
        filas = list(E.anillo)
        datos = {"t": [t for t, _ in filas]}
        for s in SERIES:
            datos[s] = [p.get(s) for _, p in filas]
        return json_(datos)
    paso, ventana = {"24h": (60, 86400), "7d": (600, 7 * 86400), "30d": (3600, 30 * 86400)}.get(rango, (None, None))
    if not paso:
        return json_({"error": "rango no válido"}, 400)

    def consulta():
        desde = int(time.time() - ventana)
        cols = ",".join(f"AVG({s})" for s in SERIES)
        with bd() as c:
            return c.execute(f"SELECT (ts / {paso}) * {paso} AS b, {cols} FROM minutos WHERE ts >= ? "
                             f"GROUP BY b ORDER BY b", (desde,)).fetchall()
    filas = await asyncio.get_running_loop().run_in_executor(None, consulta)
    datos = {"t": [f[0] for f in filas]}
    for i, s in enumerate(SERIES, 1):
        datos[s] = [f[i] for f in filas]
    return json_(datos)


@protegido
async def api_contenedores(request):
    return json_(E.ayuda.get("contenedores") or {"contenedores": None, "error": E.ayuda_error})


@protegido
async def api_homelab(request):
    res = await asyncio.get_running_loop().run_in_executor(None, leer_resultados)
    return json_({"resultados": res, "temporizadores": E.ayuda.get("temporizadores"),
                  "sistema": E.ayuda.get("sistema"), "discos_vivos": E.ayuda.get("discos"),
                  "espacio": E.espacio, "apt": E.apt})


@protegido
async def api_servicios(request):
    return json_({"grupos": E.servicios})


@protegido
async def api_acciones(request):
    def consulta():
        with bd() as c:
            return c.execute("SELECT ts, quien, ip, accion, objetivo, ok, error FROM acciones "
                             "ORDER BY ts DESC LIMIT 30").fetchall()
    filas = await asyncio.get_running_loop().run_in_executor(None, consulta)
    claves = ("ts", "quien", "ip", "accion", "objetivo", "ok", "error")
    return json_({"acciones": [dict(zip(claves, f)) for f in filas]})


@protegido
async def api_accion(request):
    if not origen_valido(request):
        return json_({"error": "petición no válida"}, 400)
    ahora = time.time()
    if sum(1 for t in E.acciones_recientes if ahora - t < 60) >= 10:
        return json_({"error": "Demasiadas acciones seguidas. Espera un minuto."}, 429)
    try:
        datos = await request.json()
        tipo = str(datos.get("tipo", ""))[:20]
        objetivo = str(datos.get("contenedor") or datos.get("tarea") or "")[:64]
    except Exception:
        return json_({"error": "petición no válida"}, 400)
    E.acciones_recientes.append(ahora)
    peticion = {"verbo": "accion", "tipo": tipo, "quien": f"{request.state.quien} ({ip_de(request)})"}
    peticion["tarea" if tipo == "tarea" else "contenedor"] = objetivo
    try:
        r = await ayudante(peticion, espera=120)
    except Exception as e:
        r = {"ok": False, "error": f"el ayudante no responde: {e}"[:200]}
    log(f"acción {tipo} {objetivo} por {request.state.quien} desde {ip_de(request)}: {'hecho' if r.get('ok') else r.get('error')}")

    def apuntar():
        with bd() as c:
            c.execute("INSERT INTO acciones VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (int(ahora), request.state.quien, ip_de(request), tipo, objetivo, int(bool(r.get("ok"))), r.get("error")))
    await asyncio.get_running_loop().run_in_executor(None, apuntar)
    if r.get("ok") and tipo != "tarea":
        try:
            E.ayuda["contenedores"] = await ayudante({"verbo": "contenedores"})
        except Exception:
            pass
    return json_(r, 200 if r.get("ok") else 502)


# ---------------- cabeceras ----------------

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")


class Cabeceras:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def enviar(mensaje):
            if mensaje["type"] == "http.response.start":
                h = list(mensaje.get("headers", []))
                h += [(b"content-security-policy", CSP.encode()),
                      (b"x-content-type-options", b"nosniff"),
                      (b"referrer-policy", b"no-referrer"),
                      (b"x-frame-options", b"DENY"),
                      (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                      (b"cross-origin-opener-policy", b"same-origin"),
                      (b"cross-origin-resource-policy", b"same-origin")]
                mensaje["headers"] = h
            await send(mensaje)
        await self.app(scope, receive, enviar)


@contextlib.asynccontextmanager
async def arranque_vida(app):
    preparar_bd()
    tareas = [asyncio.create_task(f()) for f in (bucle_recolector, bucle_ayudante, bucle_servicios, bucle_apt)]
    log("en marcha")
    yield
    for t in tareas:
        t.cancel()


rutas = [
    Route("/", inicio),
    Route("/entrar", entrar_pagina),
    Route("/api/preparado", api_preparado),
    Route("/api/entrar", api_entrar, methods=["POST"]),
    Route("/api/salir", api_salir, methods=["POST"]),
    Route("/api/estado", api_estado),
    Route("/api/historial", api_historial),
    Route("/api/contenedores", api_contenedores),
    Route("/api/homelab", api_homelab),
    Route("/api/servicios", api_servicios),
    Route("/api/acciones", api_acciones),
    Route("/api/accion", api_accion, methods=["POST"]),
    Mount("/estatico", app=StaticFiles(directory=WEB), name="estatico"),
]

app = Cabeceras(Starlette(routes=rutas, lifespan=arranque_vida))
