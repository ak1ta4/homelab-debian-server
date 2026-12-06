#!/usr/bin/python3 -I
"""Homelab: arranca el panel (Uvicorn con HTTPS) en el 8800."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn  # noqa: E402

from panel.app import app  # noqa: E402

CERT = "/etc/homelab-panel"
uvicorn.run(app, host=os.environ.get("PANEL_IP", "0.0.0.0"), port=int(os.environ.get("PANEL_PUERTO", "8800")),
            ssl_certfile=f"{CERT}/certificado.pem", ssl_keyfile=f"{CERT}/clave.pem",
            server_header=False, proxy_headers=False, access_log=False, log_level="warning", ws="none")
