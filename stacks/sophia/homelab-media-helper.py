#!/usr/bin/env python3
"""Ayudante socket-activado (root) para que S.O.P.H.I.A pueda borrar 1 peli/serie por nombre.
Solo opera sobre subcarpetas directas de /srv/datos/Videos/Películas y /Series,
y la elimina también de Radarr/Sonarr para que no se vuelva a importar.
"""
import json, os, re, shutil, socket, subprocess, sys, time, unicodedata, urllib.request
from pathlib import Path

BIBLIOTECAS = [Path("/srv/datos/Videos/Películas"), Path("/srv/datos/Videos/Series")]
ENV = Path("/srv/multimedia/.env")
LOG = Path("/var/log/homelab-media-borrados.log")


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def cargar_env():
    d = {}
    if ENV.exists():
        for l in ENV.read_text(encoding="utf-8").splitlines():
            s = l.strip()
            if "=" in s and not s.startswith("#"):
                k, v = s.split("=", 1)
                d[k.strip()] = v.strip().strip('"').strip("'")
    return d


def borrar_en_arr(es_peli, carpeta_real, env):
    base = "http://127.0.0.1:7878/api/v3/movie" if es_peli else "http://127.0.0.1:8989/api/v3/series"
    key = env.get("RADARR_API" if es_peli else "SONARR_API")
    if not key:
        return "sin API key"
    try:
        req = urllib.request.Request(base, headers={"X-Api-Key": key})
        items = json.loads(urllib.request.urlopen(req, timeout=10).read())
        objetivo = norm(carpeta_real.name)
        for it in items:
            p = Path(it.get("path") or "")
            if norm(p.name) == objetivo or norm(it.get("title") or "") in objetivo:
                del_url = f"{base}/{it['id']}?deleteFiles=true&addImportExclusion=false"
                dreq = urllib.request.Request(del_url, headers={"X-Api-Key": key}, method="DELETE")
                urllib.request.urlopen(dreq, timeout=15).read()
                return f"eliminado de {'Radarr' if es_peli else 'Sonarr'} (id={it['id']})"
        return f"no estaba en {'Radarr' if es_peli else 'Sonarr'}"
    except Exception as e:
        return f"aviso API: {e}"


def procesar(consulta):
    q = norm(consulta)
    if len(q) < 3:
        return "Error: indica al menos 3 caracteres del título a borrar."
    coincidencias = []
    for base in BIBLIOTECAS:
        if not base.is_dir():
            continue
        for p in sorted(base.iterdir()):
            if p.is_dir() and q in norm(p.name):
                coincidencias.append((base.name == "Películas", p.resolve()))
    if not coincidencias:
        return f"No se encontró ninguna película ni serie que coincida con '{consulta}'."
    if len(coincidencias) > 1:
        lista = "\n".join(f"- {p.parent.name}/{p.name}" for _, p in coincidencias[:10])
        return f"Hay varias coincidencias, especifica mejor cuál borrar:\n{lista}"

    es_peli, objetivo = coincidencias[0]
    if objetivo.parent not in [b.resolve() for b in BIBLIOTECAS]:
        return "Error de seguridad: ruta fuera de biblioteca."

    env = cargar_env()
    arr_msg = borrar_en_arr(es_peli, objetivo, env)
    if objetivo.exists():
        shutil.rmtree(objetivo)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} BORRADO {objetivo.parent.name}/{objetivo.name} ({arr_msg})\n")
    try:
        subprocess.run(["/usr/bin/python3", "/usr/local/bin/homelab-descargas-recolector"], timeout=15)
    except Exception:
        pass
    return f"Borrado correctamente: {objetivo.parent.name}/{objetivo.name} ({arr_msg})."


def main():
    # systemd Accept=yes entrega el socket conectado en fd 0 (stdin)
    conn = socket.fromfd(0, socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        data = conn.recv(512).decode("utf-8", errors="replace").strip()
        resp = procesar(data)
        conn.sendall((resp + "\n").encode("utf-8"))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
