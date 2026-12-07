#!/usr/bin/env python3
"""Homelab: antivirus con ClamAV (Fase 5.7).

Corre cada noche a las 4:30, después de las copias. Como root, pero con una
sola capacidad (leer cualquier archivo), el sistema de archivos en solo
lectura y sin red: clamscan comprueba los permisos con access(), que no tiene
en cuenta las capacidades de otro usuario.

- Entre semana analiza lo que ha cambiado en las últimas 50 h; los domingos y
  la primera vez, todo. A mano: --completo.
- Analiza lo que llega de fuera: los archivos del PC (Syncthing), lo subido a
  Immich y las descargas.
- No borra ni mueve nada: avisa. Borrar es decisión del dueño.
- --prueba: analiza el archivo de prueba EICAR (inofensivo) y comprueba que lo
  detecta. No guarda resultado.

El resultado, con rutas y nombres de firma, en
/var/lib/homelab-antivirus/resultado.json. Además, una línea JSON por evento
(cada detección, el fin de cada análisis y los fallos) en detecciones.json, que
lee el agente de Wazuh (Fase 5.9.4).
"""

import json
import os
import re
import subprocess
import sys
import time

ESTADO = "/var/lib/homelab-antivirus"
RESULTADO = f"{ESTADO}/resultado.json"
DETECCIONES = f"{ESTADO}/detecciones.json"
RUTAS = ["/srv/datos/archivos", "/srv/datos/immich/upload", "/srv/datos/immich/library",
         "/srv/datos/Videos/descargas"]
VENTANA = 50 * 3600
LIMITES = ["--max-filesize=500M", "--max-scansize=1000M"]
# El archivo de prueba estándar, partido en dos para que este script no salte
# en ningún antivirus (por ejemplo, el del PC si el repositorio está allí).
EICAR = r"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-" + "ANTIVIRUS-TEST-FILE!$H+H*"


def clamscan(*argumentos):
    return subprocess.run(["clamscan", "--infected", "--stdout", *LIMITES, *argumentos],
                          capture_output=True, text=True, timeout=6 * 3600)


def firmas():
    """Versión y fecha de las firmas (de clamscan --version)."""
    texto = subprocess.run(["clamscan", "--version"], capture_output=True, text=True).stdout.strip()
    hora = max((os.path.getmtime(os.path.join("/var/lib/clamav", f))
                for f in os.listdir("/var/lib/clamav") if f.startswith("daily.")), default=0)
    return texto, hora


def recientes():
    """Archivos que han cambiado (contenido o metadatos) en la ventana."""
    limite, lista = time.time() - VENTANA, []
    for raiz in RUTAS:
        for d, _, archivos in os.walk(raiz):
            for a in archivos:
                ruta = os.path.join(d, a)
                try:
                    st = os.lstat(ruta)
                except OSError:
                    continue
                if max(st.st_mtime, st.st_ctime) >= limite and os.path.isfile(ruta):
                    lista.append(ruta)
    return lista


def registrar(evento, **datos):
    """Una línea JSON para Wazuh. Si falla, el análisis sigue: el resultado manda."""
    linea = {"homelab": "antivirus", "evento": evento,
             "hora": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **datos}
    try:
        os.makedirs(ESTADO, exist_ok=True)
        fd = os.open(DETECCIONES, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"No se pudo escribir en {DETECCIONES}: {e}", file=sys.stderr)


def separar(infectado):
    """'/ruta/archivo: Firma' -> ('/ruta/archivo', 'Firma')."""
    archivo, _, firma = infectado.rpartition(": ")
    return (archivo, firma) if archivo else (infectado, "")


def resumen(salida):
    infectados = [l[:-len(" FOUND")] for l in salida.splitlines() if l.endswith(" FOUND")]
    n = re.search(r"^Scanned files: (\d+)", salida, re.M)
    e = re.search(r"^Total errors: (\d+)", salida, re.M)
    return infectados, int(n.group(1)) if n else 0, int(e.group(1)) if e else 0


def prueba():
    carpeta = f"{ESTADO}/prueba"
    os.makedirs(carpeta, exist_ok=True)
    with open(f"{carpeta}/eicar.txt", "w") as f:
        f.write(EICAR)
    r = clamscan(carpeta)
    os.remove(f"{carpeta}/eicar.txt")
    os.rmdir(carpeta)
    infectados, _, _ = resumen(r.stdout)
    print(r.stdout.strip())
    if r.returncode == 1 and any("eicar" in i.lower() for i in infectados):
        archivo, firma = separar(infectados[0])
        registrar("deteccion", archivo=archivo, firma=firma, modo="prueba")
        print("PRUEBA BIEN: detecta EICAR")
        return 0
    print(f"LA PRUEBA FALLA: código {r.returncode}")
    return 1


def main():
    if "--prueba" in sys.argv:
        return prueba()
    inicio = time.time()
    # Completo: a mano, los domingos o la primera vez.
    completo = ("--completo" in sys.argv or time.localtime().tm_wday == 6
                or not os.path.exists(RESULTADO))
    version, hora_firmas = firmas()
    resultado = {"hora": inicio, "modo": "completo" if completo else "cambios", "firmas": version,
                 "firmas_hora": hora_firmas, "ok": True}
    rutas = [r for r in RUTAS if os.path.isdir(r)]
    if completo:
        r = clamscan("--recursive", *rutas)
    else:
        lista = recientes()
        if lista:
            os.makedirs(ESTADO, exist_ok=True)
            with open(f"{ESTADO}/lista.txt", "w") as f:
                f.write("\n".join(lista) + "\n")
            r = clamscan(f"--file-list={ESTADO}/lista.txt")
            os.remove(f"{ESTADO}/lista.txt")
        else:
            r = None
    if r is None:
        infectados, analizados, errores = [], 0, 0
    else:
        infectados, analizados, errores = resumen(r.stdout)
        # 0 limpio, 1 encontrado, 2 algún error (un archivo que desapareció…).
        if r.returncode not in (0, 1) and not analizados:
            resultado.update(ok=False, error=(r.stderr or r.stdout).strip()[-300:])
    resultado.update(archivos=analizados, errores=errores, infectados=infectados[:50],
                     n_infectados=len(infectados), duracion=round(time.time() - inicio))
    for i in infectados[:200]:
        archivo, firma = separar(i)
        registrar("deteccion", archivo=archivo, firma=firma, modo=resultado["modo"])
    registrar("analisis", modo=resultado["modo"], archivos=analizados, errores=errores,
              n_infectados=len(infectados), duracion=resultado["duracion"])
    if not resultado["ok"]:
        registrar("error", modo=resultado["modo"], error=resultado["error"])
    os.makedirs(ESTADO, exist_ok=True)
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
