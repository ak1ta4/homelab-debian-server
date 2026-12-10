#!/usr/bin/env python3
"""Homelab: cuarentena anti-malware + verificación real de calidad/idioma con IA local.

Lo llama homelab-cuarentena.path tras un cambio en /srv/datos/Videos/Películas o /Series.
Para cada carpeta reciente no analizada:
  1. Análisis estructural (extensiones, dobles extensiones, ocultos, tamaños).
  2. ClamAV (clamscan del host).
  3. Inspección técnica real con ffprobe (resolución 4K/1080p/720p/SD, códec/HDR,
     pistas de audio Castellano vs Latino vs otros, subtítulos).
  4. Veredicto de seguridad + explicación clara en español con la IA local
     (qwen2.5:3b en Ollama 127.0.0.1:11434, 100% GPU en la RTX 3050).
  5. Acción fallo cerrado: malware/sospecha/error => cuarentena y aviso en #seguridad
     (+ resumen en #multimedia). Si es seguro => aviso en #multimedia indicando si es
     4K + Castellano o explicando exactamente qué llegó diferente.

Modo prueba sin mover nada:
  python3 /srv/multimedia/cuarentena/analisis.py --prueba /ruta/a/carpeta
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BIBLIOTECAS = [Path("/srv/datos/Videos/Películas"), Path("/srv/datos/Videos/Series")]
VENTANA_MINUTOS = 10
BASE = Path("/srv/multimedia/cuarentena")
ESTADO = BASE / "estado.json"
LOG = Path("/var/log/homelab-cuarentena.log")
MODELO = "qwen2.5:3b"
OLLAMA = "http://127.0.0.1:11434/api/chat"
TIMEOUT_CLAMSCAN = 3600

WEBHOOK_SEGURIDAD = Path("/etc/homelab/avisos/discord_seguridad")
WEBHOOK_MULTIMEDIA = Path("/etc/homelab/avisos/discord_multimedia")
WEBHOOK_ALERTAS = Path("/etc/homelab/avisos/discord_alertas")

EXT_VIDEO = {".mkv", ".mp4", ".avi", ".m2ts", ".ts", ".mov", ".wmv", ".mpg", ".mpeg"}
EXT_OK = EXT_VIDEO | {
    ".srt", ".ass", ".ssa", ".sub", ".idx", ".sup", ".vtt",
    ".nfo", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
    ".txt", ".md", ".cue", ".log", ".json", ".xml",
}
EXT_MALA = {
    ".exe", ".scr", ".bat", ".cmd", ".com", ".lnk", ".js", ".jse", ".vbs",
    ".vbe", ".wsf", ".wsh", ".msi", ".dll", ".jar", ".ps1", ".pif", ".hta",
    ".html", ".htm", ".zip", ".rar", ".7z", ".iso", ".apk", ".py", ".sh",
}
TAM_MIN_ARCHIVO = 10 * 1024
TAM_MIN_CARPETA_PELI = 50 * 1024 * 1024


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def leer_webhook(ruta):
    try:
        if ruta.exists():
            u = ruta.read_text(encoding="utf-8").strip()
            if u.startswith("https://"):
                return u
    except OSError:
        pass
    return None


def enviar_discord(ruta_webhook, texto):
    url = leer_webhook(ruta_webhook)
    if not url:
        return False
    bloque = texto[:1950]
    datos = json.dumps({"content": bloque}).encode("utf-8")
    req = urllib.request.Request(
        url, data=datos,
        headers={"Content-Type": "application/json", "User-Agent": "homelab-cuarentena"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return 200 <= r.status < 300
    except OSError as error:
        registrar({"tipo": "discord-fallo", "webhook": ruta_webhook.name, "error": str(error)})
        return False


def cargar_estado():
    if ESTADO.exists():
        try:
            return json.loads(ESTADO.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def guardar_estado(estado):
    BASE.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ESTADO)


def registrar(evento):
    evento["hora"] = ahora()
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(evento, ensure_ascii=False) + "\n")
    except OSError:
        pass


def analizar_estructura(carpeta):
    listado, sospechas = [], []
    for ruta in sorted(carpeta.rglob("*")):
        if not ruta.is_file():
            continue
        try:
            tam = ruta.stat().st_size
        except OSError as error:
            sospechas.append(f"no se pudo leer {ruta.name}: {error}")
            continue
        nombre = ruta.name
        ext = ruta.suffix.lower()
        listado.append({"nombre": nombre, "bytes": tam, "ext": ext})
        if ext not in EXT_OK:
            grav = "alta" if ext in EXT_MALA else "media"
            sospechas.append(f"({grav}) extensión inusual: {nombre} ({ext}, {tam} bytes)")
        partes = [p for p in nombre.split(".") if p]
        if len(partes) >= 3 and ("." + partes[-1].lower()) in EXT_MALA:
            sospechas.append(f"(alta) doble extensión: {nombre}")
        if nombre.startswith("."):
            sospechas.append(f"(media) archivo oculto: {nombre}")
        if tam < TAM_MIN_ARCHIVO and ext not in {
            ".srt", ".ass", ".ssa", ".nfo", ".txt", ".json", ".xml", ".idx", ".sub"
        }:
            sospechas.append(f"(media) archivo muy pequeño ({tam} B): {nombre}")
    total = sum(item["bytes"] for item in listado)
    if not listado:
        sospechas.append("(alta) carpeta sin archivos")
    elif total < TAM_MIN_CARPETA_PELI and carpeta.parent.name != "Series":
        sospechas.append(f"(media) tamaño total inusual para una película: {total} bytes")
    return listado, sospechas


def clamscan(carpeta):
    try:
        proc = subprocess.run(
            ["clamscan", "-r", "--no-summary", "--infected",
             "--max-filesize=4000M", str(carpeta)],
            capture_output=True, text=True, timeout=TIMEOUT_CLAMSCAN,
        )
        infectados = [l.strip() for l in proc.stdout.splitlines() if l.endswith(" FOUND")]
        return infectados, None
    except (subprocess.TimeoutExpired, OSError) as error:
        return [], str(error)


def clasificar_resolucion(w, h):
    if w >= 3200 or h >= 1600:
        return "4K (2160p)"
    if w >= 1700 or h >= 800:
        return "1080p"
    if w >= 1100 or h >= 540:
        return "720p"
    return "SD"


def inspeccionar_video(carpeta):
    """Inspecciona el vídeo principal con ffprobe para verificar calidad e idioma reales."""
    videos = [p for p in carpeta.rglob("*") if p.is_file() and p.suffix.lower() in EXT_VIDEO]
    if not videos:
        return {"ok": False, "error": "No se encontró ningún archivo de vídeo"}
    principal = max(videos, key=lambda p: p.stat().st_size)
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", "-show_format", str(principal)],
            capture_output=True, text=True, timeout=30,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"ok": False, "archivo": principal.name, "error": "ffprobe no pudo leer el vídeo"}
        info = json.loads(proc.stdout)
    except Exception as error:
        return {"ok": False, "archivo": principal.name, "error": str(error)}

    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        return {"ok": False, "archivo": principal.name, "error": "Sin pista de vídeo válida"}

    w = int(v_stream.get("width") or 0)
    h = int(v_stream.get("height") or 0)
    calidad = clasificar_resolucion(w, h)
    codec_v = v_stream.get("codec_name", "?")
    ct = (v_stream.get("color_transfer") or "").lower()
    hdr = ct in {"smpte2084", "arib-std-b67"} or "hdr" in principal.name.lower()

    audios = []
    tiene_castellano = False
    solo_latino = False
    for s in streams:
        if s.get("codec_type") != "audio":
            continue
        tags = s.get("tags") or {}
        lang = (tags.get("language") or "und").lower()
        title = (tags.get("title") or "").strip()
        codec_a = s.get("codec_name", "?")
        ch = s.get("channels", "?")
        desc = f"{lang}" + (f" ({title})" if title else "") + f" [{codec_a} {ch}ch]"
        audios.append(desc)

        es_latino = bool(re.search(r"latino|\blat\b|es-419|mexico|mex", title, re.IGNORECASE))
        es_esp = lang in {"spa", "es", "esp", "es-es"} or bool(
            re.search(r"castellano|español|espanol|spanish|es-es", title, re.IGNORECASE)
        )
        if es_esp and not es_latino:
            tiene_castellano = True
        elif es_esp and es_latino:
            solo_latino = True

    # Si las pistas vienen etiquetadas 'und' pero el nombre del archivo indica Castellano explícitamente
    nombre_lower = (carpeta.name + " " + principal.name).lower()
    if not tiene_castellano and not solo_latino and any(a.startswith("und") for a in audios):
        if any(k in nombre_lower for k in ("castellano", "spanish", "es-es", "es-en", "esp")):
            tiene_castellano = True

    subs = []
    for s in streams:
        if s.get("codec_type") == "subtitle":
            tags = s.get("tags") or {}
            subs.append((tags.get("language") or "und").lower())

    incidencias = []
    if calidad != "4K (2160p)":
        incidencias.append(f"calidad {calidad} ({w}x{h}) en lugar de 4K")
    if not tiene_castellano:
        if solo_latino:
            incidencias.append("audio en Español Latino (sin Castellano)")
        else:
            incidencias.append("sin pista de audio en Castellano")

    return {
        "ok": True,
        "archivo": principal.name,
        "tam_gb": round(principal.stat().st_size / (1024**3), 2),
        "resolucion": f"{w}x{h}",
        "calidad": calidad,
        "codec_video": codec_v,
        "hdr": hdr,
        "audios": audios[:8],
        "subtitulos": sorted(set(subs))[:8],
        "tiene_castellano": tiene_castellano,
        "incidencias": incidencias,
    }


def veredicto_ia(listado, infectados, sospechas, media, whitelist, blacklist, carpeta):
    resumen_arch = "\n".join(f"- {i['nombre']} ({i['bytes']} bytes, {i['ext']})" for i in listado[:40])
    resumen_media = json.dumps(media, ensure_ascii=False)
    prompt = (
        "Eres el filtro de seguridad y calidad multimedia de un homelab en España. "
        "Evalúa una carpeta recién incorporada en la biblioteca.\n\n"
        f"Carpeta: {carpeta.name}\n"
        f"Archivos:\n{resumen_arch}\n\n"
        f"ClamAV: {'limpio' if not infectados else '; '.join(infectados)}\n"
        f"Anomalías estructurales: {'ninguna' if not sospechas else '; '.join(sospechas)}\n"
        f"Inspección técnica ffprobe: {resumen_media}\n"
        f"Whitelist: {', '.join(whitelist) or 'vacía'} | Blacklist: {', '.join(blacklist) or 'vacía'}\n\n"
        "Responde SOLO un JSON válido con estas claves:\n"
        '{"veredicto": "permitir"|"cuarentena", "riesgo": 0-10, '
        '"motivo_seguridad": "texto breve en español", '
        '"explicacion_calidad": "explicación clara y directa en español de la calidad real (4K/1080p/etc.), '
        'audio (Castellano o lo que traiga) y si hay algún problema o diferencia respecto a 4K en Castellano"}.\n'
        "Regla: si hay virus, ejecutables o duda de seguridad => cuarentena. "
        "Si es seguro pero NO es 4K o NO está en Castellano => veredicto 'permitir' y explícalo claro en explicacion_calidad."
    )
    datos = json.dumps({
        "model": MODELO,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    try:
        resp = urllib.request.urlopen(
            urllib.request.Request(OLLAMA, data=datos, headers={"Content-Type": "application/json"}),
            timeout=120,
        )
        texto = json.loads(resp.read())["message"]["content"]
        res = json.loads(texto)
        ver = str(res.get("veredicto", "")).lower()
        if ver not in {"permitir", "cuarentena", "borrar"}:
            return None
        return {
            "veredicto": "cuarentena" if ver == "borrar" else ver,
            "riesgo": int(res.get("riesgo", 5)),
            "motivo": str(res.get("motivo_seguridad") or res.get("motivo") or "")[:350],
            "explicacion_calidad": str(res.get("explicacion_calidad") or "")[:500],
        }
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        registrar({"tipo": "ollama-fallo", "error": str(error)})
        return None


def listas(base):
    def leer(nombre):
        ruta = base / nombre
        if ruta.exists():
            return [l.strip() for l in ruta.read_text(encoding="utf-8").splitlines()
                    if l.strip() and not l.startswith("#")]
        return []
    return leer("whitelist.txt"), leer("blacklist.txt")


def cuarentenar(carpeta):
    destino = BASE / "cuarentena" / f"{int(time.time())}_{carpeta.name}"
    shutil.move(str(carpeta), str(destino))
    return destino


def procesar(carpeta, solo_prueba=False):
    whitelist, blacklist = listas(BASE)
    nombre = carpeta.name
    if any(m.lower() in nombre.lower() for m in blacklist):
        destino = None if solo_prueba else cuarentenar(carpeta)
        registrar({"tipo": "cuarentena-blacklist", "carpeta": str(carpeta)})
        msg = f"**Cuarentena (blacklist)** — `{nombre}`"
        if not solo_prueba:
            enviar_discord(WEBHOOK_SEGURIDAD, msg)
            enviar_discord(WEBHOOK_MULTIMEDIA, msg)
        return "cuarentena", msg

    listado, sospechas = analizar_estructura(carpeta)
    infectados, error_clam = clamscan(carpeta)
    media = inspeccionar_video(carpeta)
    ia = veredicto_ia(listado, infectados, sospechas, media, whitelist, blacklist, carpeta)

    if error_clam:
        accion, motivo = "cuarentena", f"ClamAV falló ({error_clam}); fallo cerrado"
    elif infectados:
        accion, motivo = "cuarentena", "ClamAV detectó infección: " + "; ".join(infectados)[:300]
    elif ia is None:
        accion, motivo = "cuarentena", "la IA local no respondió; fallo cerrado"
    elif ia["veredicto"] == "permitir" and not sospechas:
        accion, motivo = "permitir", ia["motivo"]
    else:
        accion, motivo = "cuarentena", ia["motivo"] or "; ".join(sospechas)[:300]

    destino = None if (solo_prueba or accion != "cuarentena") else cuarentenar(carpeta)
    explicacion = ia["explicacion_calidad"] if ia else ""
    incidencias = media.get("incidencias", []) if media.get("ok") else [media.get("error", "error ffprobe")]

    evento = {
        "tipo": "analisis",
        "carpeta": str(carpeta),
        "accion": accion,
        "riesgo_ia": ia["riesgo"] if ia else None,
        "motivo": motivo,
        "media": media,
        "incidencias": incidencias,
        "infectados": infectados,
        "sospechas": sospechas[:20],
        "destino": str(destino) if destino else None,
    }
    if not solo_prueba:
        registrar(evento)

    if accion == "cuarentena":
        msg_seg = (
            f"**CUARENTENA ANTI-MALWARE** — `{nombre}`\n"
            f"- **Riesgo IA:** {evento['riesgo_ia'] if ia else 'n/d'}/10\n"
            f"- **Motivo:** {motivo}\n"
            f"- **Movido a:** `{destino.name if destino else '(prueba)'}`"
        )
        if not solo_prueba:
            enviar_discord(WEBHOOK_SEGURIDAD, msg_seg)
            enviar_discord(WEBHOOK_MULTIMEDIA, f"**Archivo bloqueado por seguridad:** `{nombre}` — {motivo}")
        return accion, msg_seg

    # Limpio de malware: formatear informe técnico + explicación IA para #multimedia
    if media.get("ok"):
        hdr_txt = " HDR" if media.get("hdr") else ""
        resumen_tec = (
            f"{media['calidad']} ({media['resolucion']} {media['codec_video']}{hdr_txt}, {media['tam_gb']} GB)\n"
            f"- **Audios:** {', '.join(media['audios']) or 'ninguno'}"
        )
    else:
        resumen_tec = f"Error al leer vídeo: {media.get('error')}"

    if incidencias:
        cabecera = f"**AVISO CALIDAD / IDIOMA** — `{nombre}`"
        aviso_inc = f"- **Diferencias detectadas:** {', '.join(incidencias)}"
    else:
        cabecera = f"**VERIFICADO OK (4K + Castellano + Limpio)** — `{nombre}`"
        aviso_inc = "- **Seguridad:** ClamAV + IA local limpios"

    lineas = [cabecera, f"- **Vídeo:** {resumen_tec}", aviso_inc]
    if explicacion:
        lineas.append(f"- **Análisis IA:** {explicacion}")
    msg_multi = "\n".join(lineas)

    if not solo_prueba:
        destino_wh = WEBHOOK_MULTIMEDIA if leer_webhook(WEBHOOK_MULTIMEDIA) else WEBHOOK_ALERTAS
        enviar_discord(destino_wh, msg_multi)
    return accion, msg_multi


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) >= 3 and sys.argv[1] == "--prueba":
        accion, msg = procesar(Path(sys.argv[2]), solo_prueba=True)
        print(f"ACCION: {accion}\n---\n{msg}")
        return

    estado = cargar_estado()
    limite = time.time() - VENTANA_MINUTOS * 60
    for biblioteca in BIBLIOTECAS:
        if not biblioteca.is_dir():
            continue
        for entrada in sorted(biblioteca.iterdir()):
            if not entrada.is_dir():
                continue
            clave = str(entrada)
            try:
                mtime = entrada.stat().st_mtime
            except OSError:
                continue
            if mtime < limite or estado.get(clave, {}).get("analizado"):
                continue
            try:
                accion, _ = procesar(entrada, solo_prueba=False)
                estado[clave] = {"analizado": True, "accion": accion, "hora": ahora()}
            except Exception as error:
                try:
                    destino = cuarentenar(entrada)
                    estado[clave] = {"analizado": True, "accion": "cuarentena", "error": str(error)}
                    registrar({"tipo": "excepcion", "carpeta": clave, "error": str(error), "destino": str(destino)})
                    enviar_discord(
                        WEBHOOK_SEGURIDAD,
                        f"**Error en cuarentena** en `{entrada.name}`: {error}. Movido a cuarentena por seguridad.",
                    )
                except OSError as error_mover:
                    registrar({"tipo": "excepcion-grave", "carpeta": clave, "error": str(error), "error_mover": str(error_mover)})
    guardar_estado(estado)


if __name__ == "__main__":
    main()
