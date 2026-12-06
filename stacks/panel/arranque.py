#!/usr/bin/python3 -I
"""Homelab: arranca el panel (Uvicorn con HTTPS) en el 443, y en el 80 una redirección a él.

La redirección es un servidor HTTP mínimo de la biblioteca estándar, en un hilo:
no sirve nada, solo manda al navegador a https:// con el mismo nombre y ruta.
"""
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn  # noqa: E402

from panel.app import app  # noqa: E402

CERT = "/etc/homelab-panel"
IP = os.environ.get("PANEL_IP", "0.0.0.0")
PUERTO = int(os.environ.get("PANEL_PUERTO", "443"))
REDIRECCION = int(os.environ.get("PANEL_REDIRECCION", "80"))  # 0: sin redirección
NOMBRE = re.compile(r"[A-Za-z0-9.-]{1,253}")


class Redireccion(BaseHTTPRequestHandler):
    server_version = ""
    sys_version = ""

    def _ir(self):
        nombre = (self.headers.get("Host") or "").split(":")[0]
        if not NOMBRE.fullmatch(nombre):
            nombre = "homelab.home.arpa"
        destino = f"https://{nombre}" + ("" if PUERTO == 443 else f":{PUERTO}")
        ruta = self.path if self.path.startswith("/") else "/"
        self.send_response(308)
        self.send_header("Location", destino + ruta)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    do_GET = do_HEAD = do_POST = _ir

    def log_message(self, *args):
        pass  # sin registro: solo redirige


if REDIRECCION:
    http = ThreadingHTTPServer((IP, REDIRECCION), Redireccion)
    http.daemon_threads = True
    threading.Thread(target=http.serve_forever, daemon=True, name="redireccion").start()

uvicorn.run(app, host=IP, port=PUERTO,
            ssl_certfile=f"{CERT}/certificado.pem", ssl_keyfile=f"{CERT}/clave.pem",
            server_header=False, proxy_headers=False, access_log=False, log_level="warning", ws="none")
