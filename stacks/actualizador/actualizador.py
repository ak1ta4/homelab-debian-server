#!/usr/bin/python3 -I
"""Homelab: contenedores que se actualizan solos, con vuelta atrás (Fase 5.2, G).

Corre como root (necesita Docker) a las 06:45, antes de apt. Por cada servicio,
de uno en uno:
  1. Busca la última versión publicada en GitHub. Solo sigue si tiene
     DIAS_MINIMOS días o más (0 desde el 2026-12-23), si es compatible (misma
     versión grande) y si sus notas no hablan de cambios que rompen ("breaking").
  2. Descarga la imagen nueva sin parar nada. Si aún no está publicada, espera.
  3. Para el servicio, copia sus datos y su compose.yaml (y .env), cambia la
     versión y lo arranca.
  4. Comprueba que funciona de verdad: contenedores en marcha y sanos, y una
     prueba propia (DNS, HTTP). Lo repite a los 5 minutos.
  5. Si falla, vuelve atrás: los datos y el compose de antes. Lo que falló se
     guarda aparte para revisarlo; no se borra.
Si un servicio vuelve atrás, los demás esperan al día siguiente. El resultado
queda en /var/lib/homelab-actualizador/resultado.json, sin secretos: lo leen
el avisador (avisa en 5 minutos si algo volvió atrás) y el informe de las 9:00.

  actualizador.py                         una pasada (la lanza el temporizador)
  actualizador.py --prueba                qué haría y si las comprobaciones
                                          pasan ahora; no cambia nada
  actualizador.py --forzar SERVICIO VER   actualiza a esa versión (o la misma),
                                          sin mirar días ni notas
  ... --forzar SERVICIO VER --simular-fallo
                                          igual, pero la comprobación falla:
                                          prueba la vuelta atrás de verdad
"""
import fcntl
import json
import os
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

SRV = "/srv"
ESTADO = "/var/lib/homelab-actualizador"
RESULTADO = f"{ESTADO}/resultado.json"
COPIAS = f"{ESTADO}/copias"
DIAS_MINIMOS = 0
ESTABLE = 300  # segundos entre la primera comprobación y la segunda
LIBRE_EXTRA = 5 * 1024 ** 3

# Cada servicio: su carpeta en /srv, el repositorio de GitHub de sus versiones,
# las imágenes que cambian, dónde está la versión (en compose.yaml o en una
# variable de .env), qué datos se copian y cómo se comprueba que funciona.
# Fuera quedan las dependencias que fija cada proyecto (Postgres y Valkey de
# Immich) y el proxy de Docker de Dozzle: siguen a mano.
SERVICIOS = {
    "dozzle": {"repo": "amir20/dozzle", "imagenes": ["amir20/dozzle"],
               "datos": ["datos"], "espera": 180,
               "pruebas": [("http", "http://127.0.0.1:8080/", None)]},
    "homepage": {"repo": "gethomepage/homepage", "imagenes": ["ghcr.io/gethomepage/homepage"],
                 "datos": ["config"], "espera": 180,
                 "pruebas": [("http", "http://127.0.0.1:8880/", None)]},
    "vaultwarden": {"repo": "dani-garcia/vaultwarden", "imagenes": ["vaultwarden/server"],
                    "datos": ["datos"], "espera": 180,
                    "pruebas": [("http", "http://127.0.0.1:8000/alive", None)]},
    "beszel": {"repo": "henrygd/beszel", "imagenes": ["henrygd/beszel"],
               "datos": ["datos"], "espera": 180,
               "pruebas": [("http", "http://127.0.0.1:8090/api/health", None)]},
    "syncthing": {"repo": "syncthing/syncthing", "imagenes": ["syncthing/syncthing"],
                  "datos": ["var"], "espera": 300,
                  "pruebas": [("http", "https://127.0.0.1:8384/rest/noauth/health", "OK")]},
    "jellyfin": {"repo": "jellyfin/jellyfin", "imagenes": ["jellyfin/jellyfin"],
                 "datos": ["config"], "espera": 1200,
                 "pruebas": [("http", "http://127.0.0.1:8096/health", "Healthy")]},
    "adguard": {"repo": "AdguardTeam/AdGuardHome", "imagenes": ["adguard/adguardhome"],
                "datos": ["conf", "work"], "espera": 180,
                "pruebas": [("dns", "example.com", None),
                            ("http", "http://127.0.0.1:3000/", None)]},
    "immich": {"repo": "immich-app/immich", "variable": "IMMICH_VERSION",
               "imagenes": ["ghcr.io/immich-app/immich-server",
                            "ghcr.io/immich-app/immich-machine-learning"],
               "datos": ["$DB_DATA_LOCATION"], "espera": 900,
               "pruebas": [("http", "http://127.0.0.1:2283/api/server/ping", "pong")]},
    # Álbumes por carpeta: solo su contenedor; Immich entero sigue en marcha.
    "immich-albumes": {"carpeta": "immich", "servicios": ["albumes"],
                       "repo": "Salvoxia/immich-folder-album-creator",
                       "imagenes": ["docker.io/salvoxia/immich-folder-album-creator"],
                       "datos": [], "espera": 120,
                       "pruebas": [("http", "http://127.0.0.1:2283/api/server/ping", "pong")]},
    # Multimedia (5.10): sin puertos publicados, se prueban por su IP interna.
    # Las versiones, de cada proyecto; las imágenes, de linuxserver.io.
    "qbittorrent": {"carpeta": "multimedia", "servicios": ["qbittorrent"],
                    "repo": "qbittorrent/qBittorrent", "prefijo": "release-",
                    "imagenes": ["docker.io/linuxserver/qbittorrent"],
                    "datos": ["qbittorrent"], "espera": 180,
                    "pruebas": [("http", "http://{ip:qbittorrent}:8080/api/v2/app/version", "v")]},
    "prowlarr": {"carpeta": "multimedia", "servicios": ["prowlarr"], "repo": "Prowlarr/Prowlarr",
                 "imagenes": ["docker.io/linuxserver/prowlarr"], "datos": ["prowlarr"],
                 "espera": 300, "pruebas": [("http", "http://{ip:prowlarr}:9696/ping", "OK")]},
    "radarr": {"carpeta": "multimedia", "servicios": ["radarr"], "repo": "Radarr/Radarr",
               "imagenes": ["docker.io/linuxserver/radarr"], "datos": ["radarr"],
               "espera": 300, "pruebas": [("http", "http://{ip:radarr}:7878/ping", "OK")]},
    # Suricata (5.9): imagen de Jason Ish con las versiones de OISF. Sin web: se
    # le pregunta por su socket.
    "suricata": {"repo": "OISF/suricata", "prefijo": "suricata-",
                 "imagenes": ["docker.io/jasonish/suricata"], "datos": ["etc", "lib"],
                 "espera": 300,
                 "pruebas": [("orden", "docker exec --user suricata suricata suricatasc -c uptime",
                              '"return":"OK"')]},
    "sonarr": {"carpeta": "multimedia", "servicios": ["sonarr"], "repo": "Sonarr/Sonarr",
               "imagenes": ["docker.io/linuxserver/sonarr"], "datos": ["sonarr"],
               "espera": 300, "pruebas": [("http", "http://{ip:sonarr}:8989/ping", "OK")]},
}


def registro(texto):
    print(time.strftime("%H:%M:%S"), texto, flush=True)


def ejecutar(*orden, espera=600):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=espera)
    if r.returncode != 0:
        lineas = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(f"{orden[0]} {orden[1]}: " + (lineas[-1] if lineas else str(r.returncode)))
    return r.stdout


def carpeta(servicio):
    """La carpeta en /srv: la del nombre, o la de "carpeta" si varias entradas
    comparten compose (las cuatro piezas de multimedia, o los álbumes de Immich)."""
    return SERVICIOS[servicio].get("carpeta", servicio)


def compose(servicio, *orden, espera=600):
    return ejecutar("docker", "compose", "-f", f"{SRV}/{carpeta(servicio)}/compose.yaml", *orden,
                    espera=espera)


# ---------- Versiones ----------

def version(etiqueta):
    return tuple(int(x) for x in re.findall(r"\d+", etiqueta)) if re.match(r"v?\d", etiqueta) else ()


def compatible(actual, nueva):
    """Misma versión grande: la primera cifra, o la segunda si la primera es 0."""
    if not actual or not nueva:
        return False
    return actual[:2] == nueva[:2] if actual[0] == 0 else actual[0] == nueva[0]


def ultima_publicada(repo):
    peticion = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "homelab-actualizador"})
    with urllib.request.urlopen(peticion, timeout=20) as r:
        return json.load(r)


def leer_env(servicio):
    env = {}
    ruta = f"{SRV}/{carpeta(servicio)}/.env"
    if os.path.exists(ruta):
        with open(ruta) as f:
            for linea in f:
                clave, igual, valor = linea.strip().partition("=")
                if igual and not clave.startswith("#"):
                    env[clave.strip()] = valor.strip().strip('"')
    return env


def version_actual(servicio, cfg):
    """La etiqueta que usa ahora (de compose.yaml o de .env)."""
    if "variable" in cfg:
        return leer_env(servicio)[cfg["variable"]]
    with open(f"{SRV}/{carpeta(servicio)}/compose.yaml") as f:
        texto = f.read()
    m = re.search(rf"^\s*image:\s*{re.escape(cfg['imagenes'][0])}:([^\s@#]+)", texto, re.M)
    if not m:
        raise RuntimeError("no encuentro la imagen en compose.yaml")
    return m.group(1)


def etiquetas_posibles(actual, publicada):
    """Etiqueta de Docker para la versión de GitHub, con el formato de la actual.

    "v1.0.1" queda igual si la actual lleva "v", y "0.21.3" si no. Si la actual
    fija menos cifras (Jellyfin "12.4"), se prueba también con esas cifras.
    """
    base = publicada if actual.startswith("v") else publicada.lstrip("v")
    cifras = len(version(actual))
    corta = ".".join(base.split(".")[:cifras])
    return list(dict.fromkeys([base, corta]))


def candidata(servicio, cfg, forzada=None):
    """Decide si hay que actualizar. Devuelve (actual, nueva, motivo para no)."""
    actual = version_actual(servicio, cfg)
    if forzada:
        return actual, forzada, None
    ultima = ultima_publicada(cfg["repo"])
    publicada = ultima["tag_name"].removeprefix(cfg.get("prefijo", ""))
    if not version(publicada)[:len(version(actual))] > version(actual):
        return actual, None, "al día"
    if not compatible(version(actual), version(publicada)):
        return actual, publicada, "versión grande: a mano, leyendo las notas"
    dias = (time.time() - datetime.fromisoformat(ultima["published_at"]).timestamp()) / 86400
    if dias < DIAS_MINIMOS:
        return actual, publicada, f"tiene {int(dias)} día{'' if int(dias) == 1 else 's'}: espera a {DIAS_MINIMOS}"
    if "breaking" in (ultima.get("body") or "").lower():
        return actual, publicada, "sus notas hablan de cambios que rompen: a mano"
    return actual, publicada, None


# ---------- Comprobaciones ----------

def contenedores(servicio):
    """[(nombre, estado, salud, reinicios)] de los contenedores del servicio."""
    ids = compose(servicio, "ps", "-aq").split()
    if not ids:
        return []
    formato = ("{{.Name}}|{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|"
               "{{.RestartCount}}")
    return [tuple(l.lstrip("/").split("|")) for l in
            ejecutar("docker", "inspect", "--format", formato, *ids).splitlines()]


def ip_contenedor(nombre):
    ips = ejecutar("docker", "inspect", "-f",
                   "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", nombre).split()
    if not ips:
        raise RuntimeError(f"{nombre} sin IP")
    return ips[0]


def prueba(tipo, objetivo, esperado):
    # "{ip:radarr}": la IP interna del contenedor, para los que no publican puertos.
    try:
        objetivo = re.sub(r"\{ip:([\w.-]+)\}", lambda m: ip_contenedor(m.group(1)), objetivo)
    except RuntimeError as e:
        return str(e)
    if tipo == "orden":
        r = subprocess.run(shlex.split(objetivo), capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and (not esperado or esperado in r.stdout):
            return None
        return f"{objetivo}: {(r.stderr or r.stdout).strip()[-150:] or r.returncode}"
    if tipo == "dns":
        r = subprocess.run(["dig", "+short", "+time=3", "+tries=1", "@127.0.0.1", objetivo, "A"],
                           capture_output=True, text=True, timeout=20)
        ips = [l for l in r.stdout.split() if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", l)]
        return None if r.returncode == 0 and ips else f"DNS sin respuesta para {objetivo}"
    # HTTP: vale cualquier respuesta por debajo de 500 (una página de acceso
    # también demuestra que el servicio está vivo), y el texto si se pide.
    contexto = ssl._create_unverified_context()  # certificados propios de cada servicio
    try:
        with urllib.request.urlopen(objetivo, timeout=10, context=contexto) as r:
            codigo, cuerpo = r.status, r.read(2000).decode(errors="replace")
    except urllib.error.HTTPError as e:
        codigo, cuerpo = e.code, ""
    except (urllib.error.URLError, OSError) as e:
        return f"{objetivo}: sin respuesta ({e.__class__.__name__})"
    if codigo >= 500:
        return f"{objetivo}: HTTP {codigo}"
    if esperado and esperado not in cuerpo:
        return f"{objetivo}: no dice {esperado!r}"
    return None


def fallos(servicio, cfg):
    lista_ = []
    for nombre, estado, salud, _ in contenedores(servicio):
        if estado != "running":
            lista_.append(f"{nombre}: {estado}")
        elif salud and salud != "healthy":
            lista_.append(f"{nombre}: {salud}")
    for p in cfg["pruebas"]:
        error = prueba(*p)
        if error:
            lista_.append(error)
    return lista_


def comprobar(servicio, cfg, simular_fallo=False):
    """Espera a que funcione y lo repite a los 5 minutos. Devuelve los fallos."""
    fin = time.time() + cfg["espera"]
    while True:
        error = fallos(servicio, cfg)
        if not error:
            break
        if time.time() > fin:
            return error
        time.sleep(10)
    reinicios = {c[0]: c[3] for c in contenedores(servicio)}
    registro(f"{servicio}: funciona; repito la comprobación en {ESTABLE // 60} min")
    time.sleep(ESTABLE)
    error = fallos(servicio, cfg)
    error += [f"{n}: se ha reiniciado" for n, _, _, r in contenedores(servicio)
              if reinicios.get(n) != r]
    if simular_fallo:
        error.append("fallo simulado (--simular-fallo)")
    return error


# ---------- Actualizar y volver atrás ----------

def rutas_datos(servicio, cfg):
    base = f"{SRV}/{carpeta(servicio)}"
    rutas = []
    for d in cfg["datos"]:
        if d.startswith("$"):
            d = leer_env(servicio)[d[1:]]
        ruta = os.path.realpath(os.path.join(base, d))
        # Nunca fuera de /srv/<servicio>, ni la carpeta entera.
        if not ruta.startswith(base + "/") or not os.path.isdir(ruta):
            raise RuntimeError(f"ruta de datos rara: {ruta}")
        rutas.append(ruta)
    return rutas


def tamano(ruta):
    return int(ejecutar("du", "-sb", ruta).split()[0])


class ImagenNoPublicada(RuntimeError):
    pass


def descargar(cfg, actual, nueva):
    """Descarga las imágenes nuevas sin parar nada. Devuelve {imagen: referencia}."""
    for etiqueta in etiquetas_posibles(actual, nueva):
        try:
            for imagen in cfg["imagenes"]:
                ejecutar("docker", "pull", "--quiet", f"{imagen}:{etiqueta}", espera=1800)
        except RuntimeError:
            continue
        refs = {}
        for imagen in cfg["imagenes"]:
            digests = json.loads(ejecutar("docker", "image", "inspect", "--format",
                                          "{{json .RepoDigests}}", f"{imagen}:{etiqueta}"))
            digest = next((d.split("@")[1] for d in digests
                           if d.split("@")[0].removeprefix("docker.io/") == imagen.removeprefix("docker.io/")),
                          None)
            refs[imagen] = (etiqueta, digest)
        return refs
    raise ImagenNoPublicada(f"la imagen {nueva} aún no está publicada")


def cambiar_version(servicio, cfg, refs):
    if "variable" in cfg:
        ruta = f"{SRV}/{carpeta(servicio)}/.env"
        etiqueta = next(iter(refs.values()))[0]
        patron, nuevo = rf"^{cfg['variable']}=.*$", f"{cfg['variable']}={etiqueta}"
        with open(ruta) as f:
            texto = f.read()
        texto, n = re.subn(patron, nuevo, texto, flags=re.M)
    else:
        ruta = f"{SRV}/{carpeta(servicio)}/compose.yaml"
        with open(ruta) as f:
            texto = f.read()
        n = 0
        for imagen, (etiqueta, digest) in refs.items():
            patron = rf"^(\s*image:\s*){re.escape(imagen)}:[^\s#]+"
            fijada = re.search(patron + "@sha256", texto, re.M) and digest
            nueva_ref = f"{imagen}:{etiqueta}" + (f"@{digest}" if fijada else "")
            texto, k = re.subn(patron, lambda m: m.group(1) + nueva_ref, texto, flags=re.M)
            n += k
    if n < 1:
        raise RuntimeError(f"no pude cambiar la versión en {ruta}")
    with open(ruta + ".nuevo", "w") as f:
        f.write(texto)
    shutil.copymode(ruta, ruta + ".nuevo")
    st = os.stat(ruta)
    os.chown(ruta + ".nuevo", st.st_uid, st.st_gid)
    os.replace(ruta + ".nuevo", ruta)


def actualizar(servicio, cfg, actual, nueva, simular_fallo=False):
    """Devuelve el resultado: actualizado, vuelta-atras o vuelta-atras-fallida."""
    fecha = time.strftime("%Y%m%d-%H%M")
    if fallos(servicio, cfg):
        return {"resultado": "omitido", "motivo": "ya fallaba antes de actualizar: "
                + "; ".join(fallos(servicio, cfg))}
    try:
        refs = descargar(cfg, actual, nueva)
    except ImagenNoPublicada as e:
        return {"resultado": "sin cambios", "motivo": str(e)}
    except RuntimeError as e:
        return {"resultado": "omitido", "motivo": str(e)}
    datos = rutas_datos(servicio, cfg)
    necesario = sum(tamano(d) for d in datos) + LIBRE_EXTRA
    if shutil.disk_usage(ESTADO).free < necesario:
        return {"resultado": "omitido", "motivo": "no hay espacio para la copia de los datos"}

    copia = f"{COPIAS}/{servicio}"
    if os.path.isdir(copia):
        shutil.rmtree(copia)  # solo se guarda la copia de la última actualización
    os.makedirs(f"{copia}/datos", mode=0o700)
    archivos = [f for f in ("compose.yaml", ".env") if os.path.exists(f"{SRV}/{carpeta(servicio)}/{f}")]
    registro(f"{servicio}: paro, copio los datos y paso de {actual} a {nueva}")
    solo = SERVICIOS[servicio].get("servicios", [])  # [] = todo el compose
    compose(servicio, "stop", *solo)
    try:
        for f in archivos:
            ejecutar("cp", "-a", f"{SRV}/{carpeta(servicio)}/{f}", f"{copia}/{f}")
        for d in datos:
            ejecutar("cp", "-a", d, f"{copia}/datos/")
        cambiar_version(servicio, cfg, refs)
        compose(servicio, "up", "-d", "--no-build", *solo, espera=1800)
        error = comprobar(servicio, cfg, simular_fallo)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        error = [f"{e.__class__.__name__}: {e}"]
    if not error:
        registro(f"{servicio}: actualizado a {nueva} y comprobado")
        return {"resultado": "actualizado"}

    registro(f"{servicio}: falla ({'; '.join(error)}). Vuelvo atrás")
    aparte = f"{COPIAS}/{servicio}-fallida-{fecha}"
    try:
        compose(servicio, "stop", *solo)
        os.makedirs(aparte, mode=0o700)
        for f in archivos:
            ejecutar("cp", "-a", f"{SRV}/{carpeta(servicio)}/{f}", f"{aparte}/{f}")
            ejecutar("cp", "-a", f"{copia}/{f}", f"{SRV}/{carpeta(servicio)}/{f}")
        for d in datos:
            ejecutar("mv", d, f"{aparte}/")  # lo que falló, aparte y sin borrar
            ejecutar("cp", "-a", f"{copia}/datos/{os.path.basename(d)}", d)
        compose(servicio, "up", "-d", "--no-build", *solo, espera=1800)
        error_atras = comprobar(servicio, cfg)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        error_atras = [f"{e.__class__.__name__}: {e}"]
    return {"resultado": "vuelta-atras" if not error_atras else "vuelta-atras-fallida",
            "motivo": "; ".join(error)[:300], "aparte": aparte,
            "error_vuelta": "; ".join(error_atras)[:300]}


def main():
    prueba_ = "--prueba" in sys.argv
    forzar = None
    if "--forzar" in sys.argv:
        i = sys.argv.index("--forzar")
        forzar = (sys.argv[i + 1], sys.argv[i + 2])
        if forzar[0] not in SERVICIOS:
            sys.exit(f"Servicio desconocido. Son: {', '.join(SERVICIOS)}")
    simular = "--simular-fallo" in sys.argv
    os.makedirs(ESTADO, mode=0o755, exist_ok=True)
    cerrojo = open(f"{ESTADO}/.cerrojo", "w")
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("Ya hay otra pasada en marcha.")

    resultados, parar = [], False
    for servicio, cfg in SERVICIOS.items():
        if forzar and servicio != forzar[0]:
            continue
        r = {"servicio": servicio}
        if not os.path.exists(f"{SRV}/{carpeta(servicio)}/compose.yaml"):
            continue  # no está instalado en este equipo
        try:
            try:
                actual, nueva, motivo = candidata(servicio, cfg, forzar[1] if forzar else None)
            except (urllib.error.URLError, TimeoutError) as e:
                actual, nueva = None, None
                motivo = f"GitHub no responde ({e.__class__.__name__})"
            r.update(de=actual, a=nueva)
            if prueba_:
                error = fallos(servicio, cfg)
                r.update(resultado="prueba", motivo=motivo or "se actualizaría",
                         comprobacion="; ".join(error) if error else "funciona")
            elif motivo:
                r.update(resultado="sin cambios", motivo=motivo)
            elif parar:
                r.update(resultado="omitido", motivo="otro servicio volvió atrás: mañana")
            else:
                r.update(actualizar(servicio, cfg, actual, nueva, simular))
                parar = r["resultado"] not in ("actualizado", "omitido", "sin cambios")
        except Exception as e:  # un servicio roto no para a los demás
            r.update(resultado="error", motivo=f"{e.__class__.__name__}: {e}"[:300])
            parar = True
        r["hora"] = int(time.time())
        registro(f"{servicio}: {r.get('resultado')} {r.get('de', '')} -> {r.get('a') or ''} "
                 f"{r.get('motivo', '')} {r.get('comprobacion', '')}")
        resultados.append(r)

    if not prueba_:
        temporal = RESULTADO + ".tmp"
        with open(temporal, "w") as f:
            json.dump({"hora": int(time.time()), "prueba": simular, "forzado": bool(forzar),
                       "servicios": resultados}, f, ensure_ascii=False, indent=1)
        os.chmod(temporal, 0o644)
        os.replace(temporal, RESULTADO)
    if any(r["resultado"] in ("vuelta-atras-fallida", "error") for r in resultados):
        sys.exit(1)


if __name__ == "__main__":
    main()
