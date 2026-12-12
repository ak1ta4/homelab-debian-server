#!/usr/bin/env python3
"""Proxy TLS→QUIC para trackers que solo responden por HTTP/3.

Algunos trackers detrás de Cloudflare (p. ej. Mejortorrent) reinician la
conexión TLS sobre TCP pero aceptan QUIC/UDP 443. Los clientes .NET de
Jackett/Prowlarr no hablan QUIC, así que sus peticiones directas fallan antes
de poder detectar el reto anti-bot.

Este proxy escucha en TLS (con un certificado de la CA local, confiable en
Jackett vía SSL_CERT_FILE) y reenvía cada petición con `curl --http3` hacia
el sitio real. Así:

  1. El primer intento directo de FlareSolverrSharp recibe la página real con
     el reto (403 + "Just a moment...") en vez de un error de socket, y
     FlareSolverrSharp llama a FlareSolverr;
  2. FlareSolverr (Chrome, que sí habla QUIC) resuelve el reto y devuelve
     cookies;
  3. Jackett reintenta la petición directa (ahora con cookies y el User-Agent
     de FlareSolverr) y el proxy la trae por QUIC ya limpiada.

Sin dependencias fuera de la stdlib y de curl con soporte HTTP/3.
"""

import http.server
import os
import subprocess
import ssl
import tempfile
import threading

CERTS = os.environ.get("QUICPROXY_CERTS", "/certs")
CERT_FILE = os.path.join(CERTS, "server.crt")
KEY_FILE = os.path.join(CERTS, "server.key")
PORT = int(os.environ.get("QUICPROXY_PORT", "443"))
CURL_TIMEOUT = 90
# Cabeceras de salto de enlace que no se reenvían al cliente.
HOP_BY_HOP = {
    "transfer-encoding", "connection", "keep-alive", "te", "trailer",
    "upgrade", "proxy-authenticate", "proxy-authorization",
}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "quicproxy/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # auditoría mínima en stdout
        print("%s %s" % (self.address_string(), fmt % args), flush=True)

    def _handle(self, method):
        host = self.headers.get("Host", "")
        if not host:
            self.send_error(400, "missing Host")
            return
        body = b""
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            body = self.rfile.read(length)
        url = "https://%s%s" % (host, self.path)
        with tempfile.NamedTemporaryFile(delete=False) as hdr:
            hdr_path = hdr.name
        args = [
            "curl", "--http3", "-sS", "-L", "--max-redirs", "5",
            "--max-time", str(CURL_TIMEOUT),
            "-o", "-", "-D", hdr_path, "-w", "\n__CODE__%{http_code}",
            "-X", method,
        ]
        ua = self.headers.get("User-Agent")
        if ua:
            args += ["-A", ua]
        cookie = self.headers.get("Cookie")
        if cookie:
            args += ["-H", "Cookie: %s" % cookie]
        referer = self.headers.get("Referer")
        if referer:
            args += ["-H", "Referer: %s" % referer]
        if body:
            args += ["--data-binary", "@-"]
        args += ["--", url]
        proc = subprocess.run(args, input=body or None,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        raw = proc.stdout
        code = 502
        payload = raw
        marker = raw.rfind(b"\n__CODE__")
        if marker != -1:
            try:
                code = int(raw[marker + len(b"\n__CODE__"):].strip())
            except ValueError:
                code = 502
            payload = raw[:marker]
        # Las cabeceras van al fichero temporal; con -L hay un bloque por
        # salto, así que se usa el último (la respuesta final).
        rest = payload
        try:
            with open(hdr_path, "rb") as f:
                hdrs = f.read()
        finally:
            os.unlink(hdr_path)
        blocks = [b for b in hdrs.replace(b"\r\n", b"\n").split(b"\n\n") if b.strip()]
        head = blocks[-1] if blocks else b""
        headers_out = []
        for line in head.split(b"\n"):
            if not line or line.startswith(b"HTTP/"):
                continue
            name, _, value = line.partition(b":")
            if name.strip().lower() not in HOP_BY_HOP:
                headers_out.append((name.strip(), value.strip()))
        self.send_response(code)
        for name, value in headers_out:
            self.send_header(name.decode("latin-1"), value.decode("latin-1"))
        self.send_header("Content-Length", str(len(rest)))
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(rest)

    def do_GET(self):
        self._handle("GET")

    def do_HEAD(self):
        self._handle("HEAD")

    def do_POST(self):
        self._handle("POST")


def main():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(CERT_FILE, KEY_FILE)
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    print("quicproxy escuchando en 0.0.0.0:%d (TLS→curl --http3)" % PORT,
          flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()