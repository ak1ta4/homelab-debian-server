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
from typing import Any

OUT_DIR = pathlib.Path(os.getenv("HOMELAB_ESTADO_DIR", "/var/lib/homelab-estado"))
OUT_FILE = OUT_DIR / "snapshot.json"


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
        "homelab-clamav.service",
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
    return summary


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

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file = OUT_DIR / "snapshot.json.tmp"
    tmp_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp_file, 0o644)
    os.replace(tmp_file, OUT_FILE)


if __name__ == "__main__":
    main()
