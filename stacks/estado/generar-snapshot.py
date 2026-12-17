#!/usr/bin/env python3
"""Homelab: genera un snapshot JSON de solo lectura para agentes en /var/lib/homelab-estado/snapshot.json.

No incluye secretos, tokens ni IPs privadas. Se escribe de forma atomica.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from typing import Any

OUT_DIR = pathlib.Path(os.getenv("HOMELAB_ESTADO_DIR", "/var/lib/homelab-estado"))
OUT_FILE = OUT_DIR / "snapshot.json"
COOLDOWN_FILE = OUT_DIR / "alert-cooldown.json"
STATE_FILE = OUT_DIR / "alert-state.json"
SURICATA_VENTANA = pathlib.Path("/var/lib/homelab-suricata/ventana.json")
AVISOS_DIR = pathlib.Path(os.getenv("HOMELAB_AVISOS_DIR", "/etc/homelab/avisos"))
COOLDOWN_SECONDS = 1800  # 30 min por tipo de anomalia para no spamear ni quemar cuota


def run_cmd(cmd: list[str], timeout: int = 8) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip()
    except Exception:
        return 1, ""


def read_meminfo() -> dict[str, int]:
    info: dict[str, int] = {}
    try:
        for line in pathlib.Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                key = parts[0].rstrip(":")
                info[key] = int(parts[1])  # KiB
    except Exception:
        return {}

    mem_total = info.get("MemTotal", 0) // 1024
    mem_avail = info.get("MemAvailable", 0) // 1024
    swap_total = info.get("SwapTotal", 0) // 1024
    swap_free = info.get("SwapFree", 0) // 1024
    return {
        "ram_total_mib": mem_total,
        "ram_usada_mib": max(0, mem_total - mem_avail),
        "ram_disponible_mib": mem_avail,
        "swap_total_mib": swap_total,
        "swap_usada_mib": max(0, swap_total - swap_free),
    }


def read_disks() -> list[dict[str, Any]]:
    mounts = ["/", "/srv/datos"]
    out: list[dict[str, Any]] = []
    seen_devs: set[int] = set()
    for m in mounts:
        p = pathlib.Path(m)
        if not p.exists():
            continue
        try:
            st = p.stat()
            if st.st_dev in seen_devs:
                continue
            seen_devs.add(st.st_dev)
            usage = shutil.disk_usage(m)
            total_gb = round(usage.total / (1024**3), 1)
            used_gb = round(usage.used / (1024**3), 1)
            free_gb = round(usage.free / (1024**3), 1)
            pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
            out.append(
                {
                    "punto": m,
                    "total_gb": total_gb,
                    "usado_gb": used_gb,
                    "libre_gb": free_gb,
                    "pct": pct,
                }
            )
        except Exception:
            continue
    return out


def read_temperatures() -> list[dict[str, Any]]:
    temps: list[dict[str, Any]] = []
    base = pathlib.Path("/sys/class/thermal")
    if not base.exists():
        return temps
    for zone in sorted(base.glob("thermal_zone*")):
        try:
            t_raw = int((zone / "temp").read_text(encoding="utf-8").strip())
            if t_raw <= 0:
                continue
            z_type = (zone / "type").read_text(encoding="utf-8").strip()
            temps.append({"sensor": z_type, "celsius": round(t_raw / 1000.0, 1)})
        except Exception:
            continue
    return temps[:8]


def read_gpu() -> dict[str, Any] | None:
    rc, out = run_cmd(
        [
            "nvidia-smi",
            "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ]
    )
    if rc != 0 or not out:
        return None
    parts = [p.strip() for p in out.splitlines()[0].split(",")]
    if len(parts) < 5:
        return None
    return {
        "modelo": parts[0],
        "temp_c": int(parts[1]) if parts[1].isdigit() else None,
        "uso_pct": int(parts[2]) if parts[2].isdigit() else None,
        "vram_usada_mib": int(parts[3]) if parts[3].isdigit() else None,
        "vram_total_mib": int(parts[4]) if parts[4].isdigit() else None,
    }


def read_docker() -> dict[str, Any]:
    rc, ps_out = run_cmd(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.State}}\t{{.Status}}"])
    if rc != 0:
        return {"disponible": False}

    stats_map: dict[str, dict[str, str]] = {}
    rc_s, st_out = run_cmd(
        ["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"],
        timeout=15,
    )
    if rc_s == 0 and st_out:
        for line in st_out.splitlines():
            cols = line.split("\t")
            if len(cols) >= 3:
                stats_map[cols[0]] = {"cpu": cols[1], "mem": cols[2]}

    containers: list[dict[str, Any]] = []
    running = 0
    unhealthy = 0
    stopped = 0

    for line in ps_out.splitlines():
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        name, state, status = cols[0], cols[1], cols[2]
        if state == "running":
            running += 1
        else:
            stopped += 1
        if "unhealthy" in status.lower():
            unhealthy += 1
        st = stats_map.get(name, {})
        containers.append(
            {
                "nombre": name,
                "estado": state,
                "detalle": status,
                "cpu": st.get("cpu"),
                "mem": st.get("mem"),
            }
        )

    return {
        "disponible": True,
        "total": len(containers),
        "running": running,
        "unhealthy": unhealthy,
        "stopped": stopped,
        "contenedores": containers,
    }


def read_security_summary() -> dict[str, Any]:
    summary: dict[str, Any] = {}
    rc, f2b = run_cmd(["fail2ban-client", "status", "sshd"])
    if rc == 0 and f2b:
        cur = re.search(r"Currently banned:\s+(\d+)", f2b)
        tot = re.search(r"Total banned:\s+(\d+)", f2b)
        summary["fail2ban_sshd"] = {
            "activos": int(cur.group(1)) if cur else 0,
            "totales": int(tot.group(1)) if tot else 0,
        }

    units = [
        "homelab-copia.service",
        "homelab-aide.service",
        "homelab-antivirus.service",
        "homelab-actualizador.service",
        "homelab-panel.service",
    ]
    servicios: dict[str, dict[str, str]] = {}
    for unit in units:
        rc_u, out_u = run_cmd(
            [
                "systemctl",
                "show",
                unit,
                "--property=LoadState,ActiveState,Result,ExecMainExitTimestamp",
            ]
        )
        if rc_u != 0 or not out_u:
            continue
        kv = dict(line.split("=", 1) for line in out_u.splitlines() if "=" in line)
        if kv.get("LoadState") == "loaded":
            servicios[unit] = {
                "estado": kv.get("ActiveState", ""),
                "resultado": kv.get("Result", ""),
                "ultima_salida": kv.get("ExecMainExitTimestamp", ""),
            }
    summary["servicios_systemd"] = servicios

    # Integrar resumenes ya generados por Wazuh, Suricata y ClamAV (sin credenciales)
    for key, ruta in (
        ("wazuh", pathlib.Path("/var/lib/homelab-wazuh/resultado.json")),
        ("suricata", pathlib.Path("/var/lib/homelab-suricata/resultado.json")),
    ):
        if ruta.exists():
            try:
                summary[key] = json.loads(ruta.read_text(encoding="utf-8"))
            except Exception:
                summary[key] = {"disponible": False}

    av_path = pathlib.Path("/var/lib/homelab-antivirus/resultado.json")
    if av_path.exists():
        try:
            av = json.loads(av_path.read_text(encoding="utf-8"))
            summary["antivirus"] = {
                "hora": av.get("hora"),
                "modo": av.get("modo"),
                "firmas": av.get("firmas"),
                "firmas_hora": av.get("firmas_hora"),
                "ok": av.get("ok", False),
                "archivos": av.get("archivos", 0),
                "errores": av.get("errores", 0),
                "n_infectados": av.get("n_infectados", 0),
                "infectados": av.get("infectados", [])[:10],
                "duracion": av.get("duracion"),
                "error": av.get("error"),
            }
        except Exception:
            summary["antivirus"] = {"disponible": False}
    else:
        summary["antivirus"] = {"disponible": False}
    return summary


def load_state() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def detect_anomalies(
    payload: dict[str, Any], state: dict[str, Any], first_run: bool
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, tuple[str, float]]]:
    sec_alerts: list[dict[str, str]] = []
    perf_alerts: list[dict[str, str]] = []
    marcas: dict[str, tuple[str, float]] = {}

    mem = payload.get("memoria") or {}
    if mem.get("ram_disponible_mib") and mem["ram_disponible_mib"] < 1500:
        perf_alerts.append(
            {
                "id": "ram_baja",
                "detalle": f"RAM disponible baja: {mem['ram_disponible_mib']} MiB",
            }
        )

    for d in payload.get("discos") or []:
        if d.get("pct", 0) >= 88.0:
            perf_alerts.append(
                {
                    "id": f"disco_{d['punto']}",
                    "detalle": f"Disco {d['punto']} al {d['pct']}% ({d['libre_gb']} GB libres)",
                }
            )

    for t in payload.get("temperaturas") or []:
        if t.get("celsius", 0) >= 85.0:
            perf_alerts.append(
                {
                    "id": f"temp_{t['sensor']}",
                    "detalle": f"Temperatura alta en {t['sensor']}: {t['celsius']} C",
                }
            )

    gpu = payload.get("gpu") or {}
    if gpu.get("temp_c") and gpu["temp_c"] >= 85:
        perf_alerts.append(
            {"id": "temp_gpu", "detalle": f"GPU a {gpu['temp_c']} C"}
        )

    dk = payload.get("docker") or {}
    if dk.get("unhealthy", 0) > 0:
        bad = [
            c["nombre"]
            for c in dk.get("contenedores", [])
            if "unhealthy" in (c.get("detalle") or "").lower()
        ]
        perf_alerts.append(
            {"id": "docker_unhealthy", "detalle": f"Contenedores unhealthy: {', '.join(bad)}"}
        )

    seg = payload.get("seguridad_y_tareas") or {}

    # Wazuh: solo alertas graves NUEVAS (n_graves_nuevas) o una tanda reciente
    # que aun no se haya procesado. No usar la lista historica "graves" de 24 h,
    # que reenviaria la misma alerta vieja cada 30 min y quemaria cuota.
    wazuh = seg.get("wazuh") or {}
    try:
        n_wazuh = int(wazuh.get("n_graves_nuevas") or 0)
    except (TypeError, ValueError):
        n_wazuh = 0
    max_tanda = 0.0
    for tanda in wazuh.get("tandas_graves") or []:
        try:
            max_tanda = max(max_tanda, float(tanda.get("hora", 0)))
        except (AttributeError, TypeError, ValueError):
            continue
    wazuh_visto = float(state.get("wazuh_tanda_vista", 0) or 0)
    if first_run and max_tanda > wazuh_visto:
        state["wazuh_tanda_vista"] = max_tanda
        wazuh_visto = max_tanda
    if n_wazuh > 0 or max_tanda > wazuh_visto:
        detalle = (
            f"Wazuh reporta {n_wazuh} alerta(s) grave(s) nueva(s)"
            if n_wazuh > 0
            else "Wazuh registra una tanda reciente de alertas graves"
        )
        sec_alerts.append({"id": "wazuh_graves", "detalle": detalle})
        if max_tanda > wazuh_visto:
            marcas["wazuh_graves"] = ("wazuh_tanda_vista", max_tanda)

    if wazuh:
        if wazuh.get("ok") is False:
            sec_alerts.append(
                {
                    "id": "wazuh_caido",
                    "detalle": f"Wazuh no responde: {str(wazuh.get('error', '?'))[:160]}",
                }
            )
        else:
            caidos = [
                str(a.get("nombre", "?"))
                for a in wazuh.get("agentes") or []
                if a.get("estado") != "Active"
            ]
            if caidos:
                sec_alerts.append(
                    {
                        "id": "wazuh_agente",
                        "detalle": "Agente de Wazuh sin conexion: " + ", ".join(caidos),
                    }
                )
            cont_bad = [
                str(nombre)
                for nombre, estado in (wazuh.get("contenedores") or {}).items()
                if estado != "running"
            ]
            if cont_bad:
                sec_alerts.append(
                    {
                        "id": "wazuh_contenedores",
                        "detalle": "Contenedores de Wazuh caidos: " + ", ".join(cont_bad),
                    }
                )

    # ClamAV: deteccion nueva del ultimo analisis, error, firmas o analisis parado
    av = seg.get("antivirus") or {}
    try:
        av_hora = float(av.get("hora") or 0)
    except (TypeError, ValueError):
        av_hora = 0.0
    try:
        av_infectados = int(av.get("n_infectados") or 0)
    except (TypeError, ValueError):
        av_infectados = 0
    av_visto = float(state.get("antivirus_hora_vista", 0) or 0)
    if first_run and av_hora > av_visto:
        state["antivirus_hora_vista"] = av_hora
        av_visto = av_hora
    if av and av.get("ok") is True and av_infectados > 0 and av_hora > av_visto:
        sec_alerts.append(
            {
                "id": "antivirus_infeccion",
                "detalle": f"ClamAV: {av_infectados} archivo(s) sospechoso(s) en el ultimo analisis ({av.get('modo', '?')})",
            }
        )
        marcas["antivirus_infeccion"] = ("antivirus_hora_vista", av_hora)
    elif av and av.get("ok") is False and av_hora > av_visto:
        sec_alerts.append(
            {
                "id": "antivirus_error",
                "detalle": "ClamAV: fallo el ultimo analisis: "
                + str(av.get("error", "?"))[:160],
            }
        )
        marcas["antivirus_error"] = ("antivirus_hora_vista", av_hora)

    try:
        av_firmas = float(av.get("firmas_hora") or 0)
    except (TypeError, ValueError):
        av_firmas = 0.0
    if av and av.get("ok") is not False and av_firmas and time.time() - av_firmas > 3 * 86400:
        sec_alerts.append(
            {"id": "antivirus_firmas", "detalle": "ClamAV: firmas con mas de 3 dias"}
        )
    if av and av.get("ok") is not False and av_hora and time.time() - av_hora > 50 * 3600:
        sec_alerts.append(
            {"id": "antivirus_parado", "detalle": "ClamAV: sin analisis desde hace mas de 50 h"}
        )

    # Suricata: graves nuevas de esta pasada o cualquier gravedad 1 de la
    # ventana de 24 h posterior a la ultima ya procesada (evita perderla si
    # el resumen y el snapshot se cruzan de orden).
    suri = seg.get("suricata") or {}
    graves_s = suri.get("graves_nuevas") or []
    try:
        n_suri = int(suri.get("n_graves_nuevas") or 0)
    except (TypeError, ValueError):
        n_suri = 0
    if n_suri == 0 and isinstance(graves_s, list):
        n_suri = len(graves_s)
    max_suri = 0.0
    if SURICATA_VENTANA.exists():
        try:
            for item in json.loads(SURICATA_VENTANA.read_text(encoding="utf-8")):
                try:
                    if int(item.get("gravedad") or 0) == 1:
                        max_suri = max(max_suri, float(item.get("t", 0)))
                except (AttributeError, TypeError, ValueError):
                    continue
        except Exception:
            pass
    suri_visto = float(state.get("suricata_grave_vista", 0) or 0)
    if first_run and max_suri > suri_visto:
        state["suricata_grave_vista"] = max_suri
        suri_visto = max_suri
    if n_suri > 0 or max_suri > suri_visto:
        sec_alerts.append(
            {
                "id": "suricata_graves",
                "detalle": f"Suricata reporta {n_suri or 1} alerta(s) gravedad 1 nueva(s)",
            }
        )
        if max_suri > suri_visto:
            marcas["suricata_graves"] = ("suricata_grave_vista", max_suri)

    f2b = seg.get("fail2ban_sshd") or {}
    if f2b.get("activos", 0) >= 3:
        sec_alerts.append(
            {"id": "fail2ban_pico", "detalle": f"Fail2ban SSH activos: {f2b['activos']}"}
        )

    return sec_alerts, perf_alerts, marcas


def _leer_texto(ruta: pathlib.Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def _leer_conf_avisos() -> dict[str, str]:
    conf: dict[str, str] = {}
    ruta = AVISOS_DIR / "avisos.conf"
    if not ruta.exists():
        return conf
    try:
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            k, v = linea.split("=", 1)
            conf[k.strip()] = v.strip()
    except Exception:
        return {}
    return conf


def notificar_local(alerts: list[dict[str, str]], dominio: str) -> bool:
    """Manda las anomalias a los canales locales de stacks/avisos (Telegram/Discord)."""
    if not alerts:
        return True
    conf = _leer_conf_avisos()
    if not conf:
        print("avisos locales: falta /etc/homelab/avisos/avisos.conf", file=sys.stderr)
        return False
    canales = {c.strip().lower() for c in conf.get("CANALES", "telegram").split(",") if c.strip()}
    texto = "Homelab: anomalia detectada (" + dominio + ")\n" + "\n".join(
        f"- {a.get('detalle', a.get('id', '?'))}" for a in alerts
    )
    enviado = False

    if "telegram" in canales:
        token = _leer_texto(AVISOS_DIR / "telegram_token")
        chat_id = conf.get("CHAT_ID", "")
        if token and chat_id:
            datos = json.dumps(
                {
                    "chat_id": chat_id,
                    "text": texto,
                    "disable_web_page_preview": True,
                    "disable_notification": os.environ.get("AVISOS_SILENCIO") == "1",
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=datos,
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    if 200 <= resp.status < 300:
                        enviado = True
            except Exception as exc:
                print(f"avisos locales: fallo Telegram ({exc})", file=sys.stderr)

    if "discord" in canales:
        cred = "discord_seguridad" if dominio == "seguridad" else "discord_alertas"
        url = _leer_texto(AVISOS_DIR / cred)
        if url:
            bloques = [texto[i : i + 1900] for i in range(0, len(texto), 1900)] or [texto]
            ok = True
            for bloque in bloques:
                req = urllib.request.Request(
                    url,
                    data=json.dumps({"content": bloque}, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "homelab-avisos"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        if not 200 <= resp.status < 300:
                            ok = False
                except Exception as exc:
                    print(f"avisos locales: fallo Discord {cred} ({exc})", file=sys.stderr)
                    ok = False
                    break
            if ok:
                enviado = True

    return enviado


def dispatch_webhooks(
    sec_alerts: list[dict[str, str]],
    perf_alerts: list[dict[str, str]],
    state: dict[str, Any],
    marcas: dict[str, tuple[str, float]],
) -> None:
    now = int(time.time())
    try:
        cooldowns = json.loads(COOLDOWN_FILE.read_text(encoding="utf-8")) if COOLDOWN_FILE.exists() else {}
    except Exception:
        cooldowns = {}

    def send_group(alerts: list[dict[str, str]], dominio: str) -> None:
        if not alerts:
            return
        fresh = [a for a in alerts if now - int(cooldowns.get(a["id"], 0)) >= COOLDOWN_SECONDS]
        if not fresh:
            return
        if not notificar_local(fresh, dominio):
            return
        for a in fresh:
            cooldowns[a["id"]] = now
            marca = marcas.get(a["id"])
            if marca:
                clave, valor = marca
                if valor > float(state.get(clave, 0) or 0):
                    state[clave] = valor

    send_group(sec_alerts, "seguridad")
    send_group(perf_alerts, "rendimiento")

    try:
        COOLDOWN_FILE.write_text(json.dumps(cooldowns, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
    try:
        STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        os.chmod(STATE_FILE, 0o600)
    except Exception:
        pass


def main() -> None:
    uptime_s = 0
    try:
        uptime_s = int(float(pathlib.Path("/proc/uptime").read_text(encoding="utf-8").split()[0]))
    except Exception:
        pass

    load1, load5, load15 = (0.0, 0.0, 0.0)
    try:
        load1, load5, load15 = [round(x, 2) for x in os.getloadavg()]
    except Exception:
        pass

    payload = {
        "generado_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "host": {
            "uptime_segundos": uptime_s,
            "load_avg": [load1, load5, load15],
        },
        "memoria": read_meminfo(),
        "discos": read_disks(),
        "temperaturas": read_temperatures(),
        "gpu": read_gpu(),
        "docker": read_docker(),
        "seguridad_y_tareas": read_security_summary(),
    }

    state = load_state()
    first_run = not STATE_FILE.exists()
    sec_alerts, perf_alerts, marcas = detect_anomalies(payload, state, first_run)
    payload["anomalias_activas"] = {
        "seguridad": sec_alerts,
        "rendimiento": perf_alerts,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file = OUT_DIR / "snapshot.json.tmp"
    tmp_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp_file, 0o644)
    os.replace(tmp_file, OUT_FILE)

    dispatch_webhooks(sec_alerts, perf_alerts, state, marcas)


if __name__ == "__main__":
    main()
