#!/usr/bin/env python3
"""Homelab: conecta qBittorrent, Prowlarr, Radarr y Sonarr por sus API.

Lo ejecuta instalar.sh como root, desde el servidor (llega a los contenedores
por la red `multimedia`). Lee las claves de /srv/multimedia/.env y nunca las
muestra. Se puede repetir: lo que ya existe no se duplica.
"""

import json
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

ENV = "/srv/multimedia/.env"
PUERTOS = {"qbittorrent": 8080, "prowlarr": 9696, "radarr": 7878, "sonarr": 8989,
           "seerr": 5055}
# Lo que se comparte, y hasta cuándo: ratio 1 o 7 días, y después se para.
COMPARTIR = {"max_ratio_enabled": True, "max_ratio": 1,
             "max_seeding_time_enabled": True, "max_seeding_time": 7 * 24 * 60,
             "max_ratio_act": 0}
SUBIDA_MAX = 2 * 1024 * 1024  # 2 MiB/s, para no llenar la subida de casa


def leer_env():
    valores = {}
    with open(ENV) as f:
        for linea in f:
            if "=" in linea and not linea.startswith("#"):
                k, v = linea.strip().split("=", 1)
                valores[k] = v
    return valores


def ip(contenedor):
    return subprocess.run(
        ["docker", "inspect", "-f", "{{(index .NetworkSettings.Networks \"multimedia\").IPAddress}}",
         contenedor], capture_output=True, text=True, check=True).stdout.strip()


def url(contenedor, ruta):
    return f"http://{ip(contenedor)}:{PUERTOS[contenedor]}{ruta}"


def pedir(metodo, direccion, clave=None, datos=None, formulario=None):
    cabeceras = {"X-Api-Key": clave} if clave else {}
    cuerpo = None
    if datos is not None:
        cuerpo = json.dumps(datos).encode()
        cabeceras["Content-Type"] = "application/json"
    elif formulario is not None:
        cuerpo = urllib.parse.urlencode(formulario).encode()
        cabeceras["Content-Type"] = "application/x-www-form-urlencoded"
    r = urllib.request.Request(direccion, data=cuerpo, method=metodo, headers=cabeceras)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            texto = resp.read().decode()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{metodo} {direccion.split('?')[0]}: {e.code} {e.read().decode()[:400]}")
    try:
        return json.loads(texto) if texto else None
    except ValueError:
        return texto


def esperar(contenedor, ruta, clave=None):
    for _ in range(60):
        try:
            pedir("GET", url(contenedor, ruta), clave)
            return
        except (SystemExit, OSError, subprocess.CalledProcessError):
            time.sleep(5)
    raise SystemExit(f"{contenedor} no responde")


def campo(item, nombre, valor):
    for c in item["fields"]:
        if c["name"] == nombre:
            c["value"] = valor
            return
    raise SystemExit(f"{item.get('implementation')}: no tiene el campo {nombre}")


def qbittorrent():
    esperar("qbittorrent", "/api/v2/app/version")
    # auto_tmm: cada categoría en su carpeta (peliculas/ y series/).
    prefs = {"upnp": False, "auto_tmm_enabled": True, "save_path": "/data/descargas",
             "temp_path_enabled": True,
             "temp_path": "/data/descargas/incompletas", "up_limit": SUBIDA_MAX, **COMPARTIR}
    pedir("POST", url("qbittorrent", "/api/v2/app/setPreferences"),
          formulario={"json": json.dumps(prefs)})
    actuales = pedir("GET", url("qbittorrent", "/api/v2/torrents/categories")) or {}
    for cat, ruta in (("peliculas", "/data/descargas/peliculas"), ("series", "/data/descargas/series")):
        if cat not in actuales:
            pedir("POST", url("qbittorrent", "/api/v2/torrents/createCategory"),
                  formulario={"category": cat, "savePath": ruta})
    p = pedir("GET", url("qbittorrent", "/api/v2/app/preferences"))
    assert p["upnp"] is False, "qBittorrent sigue con UPnP"
    assert p["max_ratio_enabled"] and p["max_seeding_time_enabled"], "sin límites de compartir"
    print(f"qBittorrent {pedir('GET', url('qbittorrent', '/api/v2/app/version'))}: "
          f"UPnP no, ratio {p['max_ratio']} o {p['max_seeding_time'] // 1440} días, "
          f"subida {p['up_limit'] // 1024} KiB/s, categorías peliculas y series")


def starr(nombre, clave, raiz, categoria):
    esperar(nombre, "/api/v3/system/status", clave)
    base = url(nombre, "/api/v3")
    if not any(r["path"] == raiz for r in pedir("GET", f"{base}/rootfolder", clave)):
        pedir("POST", f"{base}/rootfolder", clave, {"path": raiz})
    if not any(d["implementation"] == "QBittorrent" for d in pedir("GET", f"{base}/downloadclient", clave)):
        item = next(s for s in pedir("GET", f"{base}/downloadclient/schema", clave)
                    if s["implementation"] == "QBittorrent")
        item.update(name="qBittorrent", enable=True)
        campo(item, "host", "qbittorrent")
        campo(item, "port", 8080)
        campo(item, categoria[0], categoria[1])
        pedir("POST", f"{base}/downloadclient", clave, item)
    # Que renombre al importar, con el formato que espera Jellyfin.
    nombres = pedir("GET", f"{base}/config/naming", clave)
    clave_renombrar = "renameMovies" if nombre == "radarr" else "renameEpisodes"
    if not nombres.get(clave_renombrar):
        nombres[clave_renombrar] = True
        pedir("PUT", f"{base}/config/naming/{nombres['id']}", clave, nombres)
    estado = pedir("GET", f"{base}/system/status", clave)
    print(f"{nombre.capitalize()} {estado['version']}: carpeta {raiz}, renombra al importar, descarga con qBittorrent "
          f"(categoría {categoria[1]})")


def radarr_castellano(clave):
    base = url("radarr", "/api/v3")
    espanol = next(l["id"] for l in pedir("GET", f"{base}/language", clave) if l["name"] == "Spanish")
    ui = pedir("GET", f"{base}/config/ui", clave)
    if ui.get("movieInfoLanguage") != espanol:
        ui["movieInfoLanguage"] = espanol
        pedir("PUT", f"{base}/config/ui/{ui['id']}", clave, ui)
    print("Radarr: títulos y sinopsis en castellano")


def prowlarr(clave, claves):
    esperar("prowlarr", "/api/v1/system/status", clave)
    base = url("prowlarr", "/api/v1")
    # Sin indexadores de serie: los añade el dueño en Prowlarr (Indexers → Add).
    apps = {a["implementation"] for a in pedir("GET", f"{base}/applications", clave)}
    for app, puerto in (("Radarr", 7878), ("Sonarr", 8989)):
        if app in apps:
            continue
        item = next(s for s in pedir("GET", f"{base}/applications/schema", clave)
                    if s["implementation"] == app)
        item.update(name=app, syncLevel="fullSync")
        campo(item, "prowlarrUrl", "http://prowlarr:9696")
        campo(item, "baseUrl", f"http://{app.lower()}:{puerto}")
        campo(item, "apiKey", claves[app.upper() + "_API"])
        pedir("POST", f"{base}/applications", clave, item)
    estado = pedir("GET", f"{base}/system/status", clave)
    n = len(pedir("GET", f"{base}/indexer", clave))
    print(f"Prowlarr {estado['version']}: conectado a Radarr y Sonarr; {n} indexadores")


def seerr(claves):
    """Conecta Seerr con Jellyfin, Radarr y Sonarr. Si no hay SEERR_API en .env,
    solo avisa: el asistente del navegador (/setup) también sirve."""
    if "SEERR_API" not in claves:
        print("Seerr: sin SEERR_API en .env; conéctalo desde http://<IP>:5055/setup")
        return
    esperar("seerr", "/api/v1/status", claves["SEERR_API"])
    base = url("seerr", "/api/v1")
    clave = claves["SEERR_API"]
    # Jellyfin: a qué servidor de Jellyfin pedirle la biblioteca.
    if "JELLYFIN_API" in claves:
        jf = pedir("GET", f"{base}/settings/jellyfin", clave) or {}
        if jf.get("hostname") != "http://jellyfin:8096" or jf.get("apiKey") != claves["JELLYFIN_API"]:
            jf.update(hostname="http://jellyfin:8096", apiKey=claves["JELLYFIN_API"],
                      externalUrlHint="http://jellyfin:8096")
            pedir("PUT", f"{base}/settings/jellyfin", clave, jf)
    # Radarr y Sonarr: donde Seerr manda las peticiones.
    for app, raiz, perfil in (("radarr", "/data/Películas", "HD-1080p"),
                              ("sonarr", "/data/Series", "SD-720p")):
        cfg = pedir("GET", f"{base}/settings/{app}", clave) or {}
        cambio = (cfg.get("hostname") != app or cfg.get("apiKey") != claves[app.upper() + "_API"]
                  or cfg.get("rootFolder") != raiz)
        if cambio:
            cfg.update(hostname=app, port=PUERTOS[app], useSsl=False, baseUrl="",
                       apiKey=claves[app.upper() + "_API"], rootFolder=raiz,
                       activeProfile=perfil)
            pedir("PUT", f"{base}/settings/{app}", clave, cfg)
    print("Seerr: conectado con Jellyfin, Radarr y Sonarr")


def main():
    claves = leer_env()
    qbittorrent()
    starr("radarr", claves["RADARR_API"], "/data/Películas", ("movieCategory", "peliculas"))
    radarr_castellano(claves["RADARR_API"])
    starr("sonarr", claves["SONARR_API"], "/data/Series", ("tvCategory", "series"))
    prowlarr(claves["PROWLARR_API"], claves)
    seerr(claves)
    # Que Prowlarr llega a Radarr y Sonarr (su prueba de conexión).
    base = url("prowlarr", "/api/v1")
    for app in pedir("GET", f"{base}/applications", claves["PROWLARR_API"]):
        pedir("POST", f"{base}/applications/test", claves["PROWLARR_API"], app)
        print(f"Prowlarr llega a {app['name']}")


if __name__ == "__main__":
    main()
