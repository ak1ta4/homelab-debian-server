#!/usr/bin/env python3
"""Homelab: resumen de las alertas de Suricata, cada 5 minutos.

Lee las líneas nuevas de /srv/suricata/log/eve.json (recuerda por dónde iba y
vuelve al principio si logrotate lo ha vaciado) y deja en
/var/lib/homelab-suricata/resultado.json:
- las alertas de las últimas 24 h, por gravedad y las firmas más frecuentes;
- las graves (gravedad 1) nuevas de esta pasada, para el aviso al momento;
- el estado del contenedor y de las reglas.
Lo leen el avisador, el informe y /seguridad del bot. Hasta que esté Wazuh,
es el camino de Suricata a Telegram.
"""

import collections
import json
import os
import subprocess
import sys
import time

EVE = "/srv/suricata/log/eve.json"
REGLAS = "/srv/suricata/lib/rules/suricata.rules"
ESTADO = "/var/lib/homelab-suricata"
RESULTADO = f"{ESTADO}/resultado.json"
POSICION = f"{ESTADO}/posicion.json"
VENTANA = 24 * 3600
MAXIMO = 20000  # alertas recordadas, por si hay una avalancha


def leer(ruta, defecto):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def guardar(ruta, datos, modo=0o644):
    with open(ruta + ".tmp", "w") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.chmod(ruta + ".tmp", modo)
    os.replace(ruta + ".tmp", ruta)


def nuevas(pos):
    """Alertas escritas desde la última pasada."""
    try:
        st = os.stat(EVE)
    except OSError:
        return [], pos
    if st.st_ino != pos.get("inodo") or st.st_size < pos.get("offset", 0):
        pos = {"inodo": st.st_ino, "offset": 0}
    alertas = []
    with open(EVE, "rb") as f:
        f.seek(pos["offset"])
        for linea in f:
            if not linea.endswith(b"\n"):
                break  # a medio escribir: la próxima vez
            pos["offset"] += len(linea)
            try:
                e = json.loads(linea)
            except ValueError:
                continue
            if e.get("event_type") != "alert":
                continue
            a = e.get("alert", {})
            alertas.append({"t": time.time(), "hora": e.get("timestamp", "")[:19],
                            "sid": a.get("signature_id"), "gravedad": a.get("severity"),
                            "firma": a.get("signature", "?"),
                            "origen": f"{e.get('src_ip')}:{e.get('src_port', '')}",
                            "destino": f"{e.get('dest_ip')}:{e.get('dest_port', '')}"})
    return alertas, pos


def contenedor():
    r = subprocess.run(["docker", "inspect", "-f", "{{.State.Status}}", "suricata"],
                       capture_output=True, text=True, timeout=30)
    return r.stdout.strip() or "no existe"


def main():
    os.makedirs(ESTADO, exist_ok=True)
    pos = leer(POSICION, {})
    previas = leer(f"{ESTADO}/ventana.json", [])
    recientes, pos = nuevas(pos)
    limite = time.time() - VENTANA
    ventana = ([a for a in previas if a["t"] >= limite] + recientes)[-MAXIMO:]
    guardar(f"{ESTADO}/ventana.json", ventana, 0o600)
    guardar(POSICION, pos, 0o600)

    firmas = collections.Counter((a["sid"], a["firma"]) for a in ventana)
    try:
        hora_reglas = os.path.getmtime(REGLAS)
        with open(REGLAS) as f:
            n_reglas = sum(1 for l in f if l.startswith("alert"))
    except OSError:
        hora_reglas, n_reglas = 0, 0
    resultado = {
        "hora": time.time(), "contenedor": contenedor(),
        "reglas": n_reglas, "reglas_hora": hora_reglas,
        "total_24h": len(ventana),
        "por_gravedad": dict(collections.Counter(str(a["gravedad"]) for a in ventana)),
        "frecuentes": [{"sid": s, "firma": f, "n": n} for (s, f), n in firmas.most_common(5)],
        "graves_nuevas": [a for a in recientes if a["gravedad"] == 1][:10],
        "n_graves_nuevas": sum(1 for a in recientes if a["gravedad"] == 1),
    }
    guardar(RESULTADO, resultado)
    print(json.dumps({k: v for k, v in resultado.items() if k != "graves_nuevas"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
