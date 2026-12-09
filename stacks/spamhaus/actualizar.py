#!/usr/bin/python3 -I
"""Homelab: actualiza la lista Spamhaus DROP (IPv4) en una tabla nftables propia.

Descarga https://www.spamhaus.org/drop/drop_v4.json, valida cada prefijo con
ipaddress (solo direcciones globales: nunca privadas, loopback ni CGNAT/Tailscale),
comprueba la sintaxis con `nft -c -f` y carga la tabla `inet homelab_spamhaus`
de forma atómica. No toca UFW, DOCKER-USER ni el filtro del agente.
"""
import ipaddress
import json
import os
import subprocess
import sys
import time
import urllib.request

URL = "https://www.spamhaus.org/drop/drop_v4.json"
NFT_RUTA = "/etc/homelab/spamhaus.nft"
ESTADO = "/var/lib/homelab-spamhaus/resultado.json"
MIN_REDES = 500


def descargar():
    req = urllib.request.Request(URL, headers={"User-Agent": "homelab-spamhaus/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        lineas = r.read().decode("utf-8").splitlines()
    redes = []
    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
        obj = json.loads(linea)
        cidr = obj.get("cidr")
        if not cidr:
            continue
        net = ipaddress.ip_network(cidr, strict=True)
        # Solo redes IPv4 públicamente enrutables (excluye RFC1918, loopback, CGNAT/Tailscale, etc.)
        if net.version == 4 and net.is_global:
            redes.append(str(net))
    return sorted(set(redes))


def generar_nft(redes):
    elementos = ",\n        ".join(redes)
    return (
        "# Generado automáticamente por homelab-spamhaus (Spamhaus DROP IPv4).\n"
        "table inet homelab_spamhaus\n"
        "delete table inet homelab_spamhaus\n"
        "table inet homelab_spamhaus {\n"
        "    set drop_v4 {\n"
        "        type ipv4_addr\n"
        "        flags interval\n"
        "        auto-merge\n"
        "        elements = {\n"
        f"        {elementos}\n"
        "        }\n"
        "    }\n"
        "    chain input {\n"
        "        type filter hook input priority -10; policy accept;\n"
        '        iifname "eno1" ip saddr @drop_v4 counter drop\n'
        "    }\n"
        "    chain output {\n"
        "        type filter hook output priority -10; policy accept;\n"
        '        oifname "eno1" ip daddr @drop_v4 counter drop\n'
        "    }\n"
        "    chain forward {\n"
        "        type filter hook forward priority -10; policy accept;\n"
        '        iifname "tailscale0" ip daddr @drop_v4 counter drop\n'
        '        oifname "tailscale0" ip saddr @drop_v4 counter drop\n'
        "    }\n"
        "}\n"
    )


def guardar_estado(ok, n_redes=0, error=None):
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    tmp = ESTADO + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"hora": time.time(), "ok": ok, "redes": n_redes, "error": error}, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, ESTADO)


def main():
    try:
        redes = descargar()
    except Exception as e:
        # Si falla la descarga al arrancar pero ya tenemos copia local, la cargamos.
        if os.path.exists(NFT_RUTA):
            r = subprocess.run(["nft", "-f", NFT_RUTA], capture_output=True, text=True)
            if r.returncode == 0:
                print(f"AVISO: descarga fallida ({e}); cargada copia local {NFT_RUTA}.")
                return
        guardar_estado(False, error=str(e)[:200])
        print(f"FALLA: no se pudo descargar Spamhaus DROP: {e}", file=sys.stderr)
        sys.exit(1)

    if len(redes) < MIN_REDES:
        msg = f"lista demasiado corta ({len(redes)} < {MIN_REDES})"
        guardar_estado(False, len(redes), msg)
        print(f"FALLA: {msg}", file=sys.stderr)
        sys.exit(1)

    os.makedirs(os.path.dirname(NFT_RUTA), exist_ok=True)
    tmp_nft = NFT_RUTA + ".tmp"
    with open(tmp_nft, "w") as f:
        f.write(generar_nft(redes))
    os.chmod(tmp_nft, 0o644)

    chk = subprocess.run(["nft", "-c", "-f", tmp_nft], capture_output=True, text=True)
    if chk.returncode != 0:
        os.unlink(tmp_nft)
        guardar_estado(False, len(redes), chk.stderr.strip()[:200])
        print(f"FALLA: nft -c rechazó la tabla: {chk.stderr}", file=sys.stderr)
        sys.exit(1)

    os.replace(tmp_nft, NFT_RUTA)
    ap = subprocess.run(["nft", "-f", NFT_RUTA], capture_output=True, text=True)
    if ap.returncode != 0:
        guardar_estado(False, len(redes), ap.stderr.strip()[:200])
        print(f"FALLA: no se pudo cargar nftables: {ap.stderr}", file=sys.stderr)
        sys.exit(1)

    guardar_estado(True, len(redes))
    print(f"BIEN: Spamhaus DROP cargado ({len(redes)} redes IPv4 en inet homelab_spamhaus).")


if __name__ == "__main__":
    main()
