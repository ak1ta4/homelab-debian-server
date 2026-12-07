#!/usr/bin/python3
"""Homelab: deja CouchDB listo para LiveSync y lo comprueba. Como root, lo llama
instalar.sh con el contenedor ya en marcha.

- Una sola cuenta, "obsidian", administradora de CouchDB: la que usan las apps.
  Tiene que serlo porque el primer equipo inicializa el servidor (borra y crea
  la base), y eso solo lo puede hacer un administrador. Ver el ADR 0025.
- La contraseña se lee de /etc/homelab/obsidian/clave y nunca se muestra ni va
  en la línea de órdenes.

Escribe una línea BIEN o MAL por comprobación y sale con 1 si alguna falla.
"""
import base64
import glob
import json
import sys
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:5984"
BASE = "obsidian"
CONFIG = "/srv/obsidian/config"
with open("/etc/homelab/obsidian/clave") as f:
    CUENTA = ("obsidian", f.read().strip())
fallos = 0


def pedir(metodo, ruta, cuerpo=None, quien=CUENTA, cabeceras=None):
    """Devuelve (código, cabeceras, json o None)."""
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    peticion = urllib.request.Request(URL + ruta, data=datos, method=metodo)
    if datos is not None:
        peticion.add_header("Content-Type", "application/json")
    if quien:
        peticion.add_header("Authorization", "Basic " + base64.b64encode(f"{quien[0]}:{quien[1]}".encode()).decode())
    for clave, valor in (cabeceras or {}).items():
        peticion.add_header(clave, valor)
    try:
        with urllib.request.urlopen(peticion, timeout=10) as r:
            texto, codigo, cab = r.read(), r.status, r.headers
    except urllib.error.HTTPError as e:
        texto, codigo, cab = e.read(), e.code, e.headers
    try:
        return codigo, cab, json.loads(texto)
    except ValueError:
        return codigo, cab, None


def comprobar(bien, texto):
    global fallos
    print(("BIEN: " if bien else "MAL: ") + texto)
    fallos += 0 if bien else 1


# ---------- Preparar (idempotente) ----------

for _ in range(10):  # la cuenta puede tardar unos segundos en valer tras arrancar
    if pedir("GET", "/_session")[0] == 200:
        break
    time.sleep(2)
if pedir("GET", f"/{BASE}")[0] == 404:
    print(f"base {BASE}: creada ({pedir('PUT', f'/{BASE}')[0]})")
# Solo los administradores de CouchDB (la cuenta obsidian) ven la base.
seguridad = {"admins": {"names": [], "roles": ["_admin"]}, "members": {"names": [], "roles": ["_admin"]}}
codigo = pedir("PUT", f"/{BASE}/_security", seguridad)[0]
print(f"permisos de {BASE}: {'al día' if codigo == 200 else f'fallo {codigo}'}")

# ---------- Comprobaciones ----------

codigo = pedir("GET", "/", quien=None)[0]
comprobar(codigo == 401, f"sin usuario no responde ({codigo})")
codigo = pedir("GET", "/_up", quien=None)[0]
comprobar(codigo == 200, f"/_up responde sin usuario, para la comprobación de salud ({codigo})")
codigo = pedir("GET", "/", quien=("obsidian", "no-es-la-clave"))[0]
comprobar(codigo == 401, f"con una contraseña falsa, rechaza ({codigo})")

_, _, admins = pedir("GET", "/_node/_local/_config/admins")
comprobar(list(admins or {}) == ["obsidian"], f"una sola cuenta de administrador: {list(admins or {})}")
texto = "".join(open(f).read() for f in glob.glob(f"{CONFIG}/*.ini"))
comprobar(CUENTA[1] not in texto and "-pbkdf2" in texto,
          "la contraseña solo está cifrada en la configuración")

doc = "/_local/prueba-instalar"
codigo, _, r = pedir("PUT", f"/{BASE}{doc}", {"prueba": True})
codigo2, _, leido = pedir("GET", f"/{BASE}{doc}")
if r and r.get("rev"):
    pedir("DELETE", f"/{BASE}{doc}?rev={r['rev']}")
comprobar(codigo == 201 and codigo2 == 200 and (leido or {}).get("prueba") is True,
          f"escribe y lee en la base {BASE} ({codigo}, {codigo2})")

_, _, tam = pedir("GET", "/_node/_local/_config/couchdb/max_document_size")
_, _, peticion = pedir("GET", "/_node/_local/_config/chttpd/max_http_request_size")
_, _, n = pedir("GET", "/_node/_local/_config/cluster/n")
comprobar(tam == "50000000" and peticion == "4294967296" and n == "1",
          f"ajustes de LiveSync: documento {tam}, petición {peticion}, copias {n}")

preflight = {"Access-Control-Request-Method": "PUT",
             "Access-Control-Request-Headers": "authorization, content-type"}
_, cab, _ = pedir("OPTIONS", f"/{BASE}/", quien=None, cabeceras={"Origin": "app://obsidian.md", **preflight})
comprobar(cab.get("Access-Control-Allow-Origin") == "app://obsidian.md", "CORS: la app de Obsidian puede llamar")
_, cab, _ = pedir("OPTIONS", f"/{BASE}/", quien=None, cabeceras={"Origin": "https://ejemplo.invalid", **preflight})
comprobar(not cab.get("Access-Control-Allow-Origin"), "CORS: otra web no puede")

sys.exit(1 if fallos else 0)
