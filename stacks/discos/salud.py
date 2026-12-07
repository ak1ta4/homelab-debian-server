#!/usr/bin/env python3
"""Homelab: salud de los discos con SMART (smartctl).

Corre como root cada hora, sin red. Lee el registro de salud de cada disco y
deja el resultado, sin números de serie, en
/var/lib/homelab-discos/resultado.json. Lo leen el avisador, el informe y
/disco del bot.

Los discos se buscan por lo que tienen montado (el del sistema, por /, y el de
datos, por /srv/datos), no por su nombre: /dev/sda puede cambiar de letra. El
de datos es un SSD externo por USB; su adaptador no se reconoce solo y se
prueba con los tipos de smartctl para adaptadores USB.
"""

import json
import os
import subprocess
import sys
import time

ESTADO = "/var/lib/homelab-discos"
RESULTADO = f"{ESTADO}/resultado.json"
SMARTCTL = "/usr/sbin/smartctl"
# Nombre, punto de montaje y si puede faltar. Los de la base AISENS pueden
# estar apagados: entonces salen como desconectados, sin aviso de SMART (el
# avisador vigila aparte cuánto tiempo llevan sin copia).
DISCOS = [("sistema", "/", False), ("datos", "/srv/datos", False),
          ("hdd-copias", "/mnt/hdd-copias", True), ("hdd-replica", "/mnt/hdd-replica", True)]
# Para discos por USB: el adaptador del Crucial X9 es ASMedia (NVMe dentro).
# Los discos SATA de la base responden como "sat"; se prueba antes en esos.
TIPOS_USB = ["sntasmedia", "sntjmicron", "sntrealtek", "sat"]
TIPOS_USB_SATA = ["sat"] + TIPOS_USB[:-1]


def ejecutar(*orden):
    return subprocess.run(orden, capture_output=True, text=True, timeout=120)


def disco_de(punto):
    """/dev/<disco> que contiene lo montado en punto, y su transporte (usb, nvme...).
    None si no hay nada montado justo en ese punto."""
    fuente = ejecutar("findmnt", "-no", "SOURCE", "--mountpoint", punto).stdout.strip().split("[")[0]
    if not fuente:
        return None, None
    padre = ejecutar("lsblk", "-no", "PKNAME", fuente).stdout.strip() or os.path.basename(fuente)
    transporte = ejecutar("lsblk", "-dno", "TRAN", f"/dev/{padre}").stdout.strip()
    return f"/dev/{padre}", transporte


def smart(dispositivo, tipo=None):
    orden = [SMARTCTL, "-j", "-a"] + (["-d", tipo] if tipo else []) + [dispositivo]
    r = ejecutar(*orden)
    try:
        datos = json.loads(r.stdout)
    except ValueError:
        return None
    return datos if "smart_status" in datos else None


def leer(nombre, punto, opcional):
    d = {"nombre": nombre, "punto": punto}
    try:
        dispositivo, transporte = disco_de(punto)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {**d, "ok": False, "error": f"no encuentro el disco: {e}"}
    if dispositivo is None:
        if opcional:
            return {**d, "ok": True, "desconectado": True}
        return {**d, "ok": False, "error": f"no hay nada montado en {punto}"}
    datos, tipo = None, None
    tipos = TIPOS_USB_SATA if opcional else TIPOS_USB
    for tipo in ([None] if transporte != "usb" else tipos):
        datos = smart(dispositivo, tipo)
        if datos:
            break
    if not datos:
        return {**d, "ok": False, "error": f"SMART no responde en {dispositivo}"}
    d.update(dispositivo=dispositivo, tipo=tipo or "auto", transporte=transporte,
             modelo=datos.get("model_name", "?"), ok=True,
             sano=datos["smart_status"].get("passed"),
             temperatura=datos.get("temperature", {}).get("current"),
             horas=datos.get("power_on_time", {}).get("hours"))
    nvme = datos.get("nvme_smart_health_information_log")
    if nvme:
        d.update(aviso_critico=nvme.get("critical_warning", 0),
                 desgaste=nvme.get("percentage_used"),
                 reserva=nvme.get("available_spare"),
                 umbral_reserva=nvme.get("available_spare_threshold"),
                 errores_medio=nvme.get("media_errors", 0),
                 apagados_bruscos=nvme.get("unsafe_shutdowns"),
                 escrito_tb=round(nvme.get("data_units_written", 0) * 512_000 / 1e12, 1))
    else:
        # SATA: sectores reasignados y pendientes (5, 197, 198).
        attrs = {a["id"]: a["raw"]["value"] for a in datos.get("ata_smart_attributes", {}).get("table", [])}
        d.update(errores_medio=sum(attrs.get(i, 0) for i in (5, 197, 198)),
                 errores_cable=attrs.get(199, 0))
    return d


def main():
    resultado = {"hora": time.time(), "discos": [leer(n, p, o) for n, p, o in DISCOS]}
    os.makedirs(ESTADO, exist_ok=True)
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if all(d["ok"] for d in resultado["discos"]) else 1


if __name__ == "__main__":
    sys.exit(main())
