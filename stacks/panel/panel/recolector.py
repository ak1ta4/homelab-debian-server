"""Homelab: lecturas del sistema para el panel, sin root.

Cada 2 s: CPU, RAM, swap, red, disco, sensores, GPU, ventiladores y batería.
La RTX 3050 se apaga sola cuando no se usa (runtime D3) y nvidia-smi la
despierta: solo se le pregunta si ya está encendida.
"""
import glob
import os
import subprocess
import time

INTERFACES = ("eno1", "tailscale0")
GPU_PCI = "/sys/bus/pci/drivers/nvidia"
SECTOR = 512


def _leer(ruta, defecto=None):
    try:
        with open(ruta) as f:
            return f.read().strip()
    except OSError:
        return defecto


def _num(ruta, escala=1.0):
    v = _leer(ruta)
    try:
        return float(v) / escala
    except (TypeError, ValueError):
        return None


class Recolector:
    def __init__(self):
        self.previo = None
        self.t_previo = None
        self.gpu_cache = {"t": 0, "datos": None}
        self.discos_bloque = self._discos_bloque()

    @staticmethod
    def _discos_bloque():
        nombres = []
        for d in sorted(os.listdir("/sys/block")):
            if d.startswith(("loop", "ram", "zram", "dm-", "sr")):
                continue
            if os.path.exists(f"/sys/block/{d}/device"):
                nombres.append(d)
        return nombres

    # ---- contadores acumulados ----
    def _contadores(self):
        cpu = []
        with open("/proc/stat") as f:
            for linea in f:
                if linea.startswith("cpu"):
                    partes = linea.split()
                    v = list(map(int, partes[1:9]))
                    ocioso = v[3] + v[4]
                    cpu.append((sum(v), ocioso))
                else:
                    break
        red = {}
        with open("/proc/net/dev") as f:
            for linea in f.readlines()[2:]:
                nombre, datos = linea.split(":", 1)
                nombre = nombre.strip()
                if nombre in INTERFACES:
                    d = datos.split()
                    red[nombre] = (int(d[0]), int(d[8]))
        io = {}
        with open("/proc/diskstats") as f:
            for linea in f:
                d = linea.split()
                if d[2] in self.discos_bloque:
                    io[d[2]] = (int(d[5]) * SECTOR, int(d[9]) * SECTOR, int(d[12]))
        return {"cpu": cpu, "red": red, "io": io}

    # ---- sensores ----
    @staticmethod
    def sensores():
        temp, vent = {}, {}
        for h in glob.glob("/sys/class/hwmon/hwmon*"):
            nombre = _leer(f"{h}/name", "")
            for entrada in glob.glob(f"{h}/temp*_input"):
                base = entrada[:-6]
                etiqueta = _leer(base + "_label", "") or ""
                v = _num(entrada, 1000)
                if v is None:
                    continue
                if nombre == "k10temp" and etiqueta in ("Tctl", "Tdie", ""):
                    temp.setdefault("cpu", v)
                elif nombre == "amdgpu" and etiqueta in ("edge", ""):
                    temp["igpu"] = v
                elif nombre == "nvme" and etiqueta in ("Composite", ""):
                    temp["nvme"] = v
                elif nombre == "acpitz":
                    temp.setdefault("placa", v)
            for entrada in glob.glob(f"{h}/fan*_input"):
                v = _num(entrada)
                if v is not None:
                    vent[os.path.basename(entrada)[:-6]] = v
        return temp, vent

    def gpu(self):
        """RTX 3050: si está en reposo no se le pregunta (se despertaría)."""
        disp = sorted(glob.glob(f"{GPU_PCI}/0000:*"))
        if not disp:
            return {"estado": "sin_driver"}
        estado = _leer(f"{disp[0]}/power/runtime_status", "desconocido")
        if estado != "active":
            return {"estado": "reposo"}
        ahora = time.time()
        if ahora - self.gpu_cache["t"] < 4 and self.gpu_cache["datos"]:
            return self.gpu_cache["datos"]
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
                 "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
            nombre, t, uso, usada, total = [x.strip() for x in r.stdout.strip().split(",")]
            datos = {"estado": "activa", "nombre": nombre, "temp": float(t), "uso": float(uso),
                     "vram_usada": float(usada) * 1048576, "vram_total": float(total) * 1048576}
        except Exception:
            datos = {"estado": "activa"}
        self.gpu_cache = {"t": ahora, "datos": datos}
        return datos

    @staticmethod
    def bateria():
        b = "/sys/class/power_supply/BAT0"
        if not os.path.isdir(b):
            return None
        lleno = _num(f"{b}/energy_full") or _num(f"{b}/charge_full")
        diseno = _num(f"{b}/energy_full_design") or _num(f"{b}/charge_full_design")
        enchufado = None
        for ac in glob.glob("/sys/class/power_supply/AC*"):
            enchufado = _leer(f"{ac}/online") == "1"
        return {"carga": _num(f"{b}/capacity"), "estado": _leer(f"{b}/status", ""),
                "salud": round(lleno / diseno * 100, 1) if lleno and diseno else None,
                "ciclos": _num(f"{b}/cycle_count"), "enchufado": enchufado}

    @staticmethod
    def memoria():
        m = {}
        with open("/proc/meminfo") as f:
            for linea in f:
                k, v = linea.split(":", 1)
                m[k] = int(v.split()[0]) * 1024
        return {"total": m["MemTotal"], "disponible": m["MemAvailable"],
                "usada": m["MemTotal"] - m["MemAvailable"],
                "cache": m.get("Cached", 0) + m.get("Buffers", 0),
                "swap_total": m["SwapTotal"], "swap_usada": m["SwapTotal"] - m["SwapFree"]}

    @staticmethod
    def espacio():
        salida = []
        vistos = set()
        with open("/proc/mounts") as f:
            for linea in f:
                disp, punto, tipo = linea.split()[:3]
                if tipo not in ("ext4", "btrfs", "xfs", "vfat") or not disp.startswith("/dev/"):
                    continue
                if disp in vistos or punto.startswith(("/snap", "/var/lib/docker")):
                    continue
                vistos.add(disp)
                try:
                    s = os.statvfs(punto)
                except OSError:
                    continue
                total = s.f_blocks * s.f_frsize
                libre = s.f_bavail * s.f_frsize
                salida.append({"punto": punto, "tipo": tipo, "total": total,
                               "usado": total - s.f_bfree * s.f_frsize, "libre": libre})
        return salida

    def muestra(self):
        ahora = time.time()
        c = self._contadores()
        m = {"t": ahora}
        if self.previo:
            dt = ahora - self.t_previo
            usos = []
            for (tot, oc), (tot0, oc0) in zip(c["cpu"], self.previo["cpu"]):
                d = tot - tot0
                usos.append(round(100 * (1 - (oc - oc0) / d), 1) if d > 0 else 0.0)
            m["cpu"] = usos[0]
            m["nucleos"] = usos[1:]
            m["red"] = {i: {"rx": (v[0] - self.previo["red"][i][0]) / dt, "tx": (v[1] - self.previo["red"][i][1]) / dt}
                        for i, v in c["red"].items() if i in self.previo["red"]}
            m["io"] = {d: {"lee": (v[0] - self.previo["io"][d][0]) / dt,
                           "escribe": (v[1] - self.previo["io"][d][1]) / dt,
                           "ocupado": min(100.0, (v[2] - self.previo["io"][d][2]) / (dt * 10))}
                       for d, v in c["io"].items() if d in self.previo["io"]}
        self.previo, self.t_previo = c, ahora
        carga = _leer("/proc/loadavg", "0 0 0").split()[:3]
        m["carga"] = [float(x) for x in carga]
        frec = [_num(p, 1000) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
        frec = [f for f in frec if f]
        m["frec_mhz"] = round(sum(frec) / len(frec)) if frec else None
        m["mem"] = self.memoria()
        m["temp"], m["vent"] = self.sensores()
        m["gpu"] = self.gpu()
        if m["gpu"].get("temp") is not None:
            m["temp"]["gpu"] = m["gpu"]["temp"]
        m["bat"] = self.bateria()
        m["arranque"] = ahora - float(_leer("/proc/uptime", "0").split()[0])
        return m


def plano(m):
    """Una muestra en series planas, para el historial y las gráficas."""
    if "cpu" not in m:
        return None
    red = m.get("red", {})
    io = m.get("io", {})
    t = m.get("temp", {})
    s = {
        "cpu": m["cpu"], "carga1": m["carga"][0],
        "ram": m["mem"]["usada"], "swap": m["mem"]["swap_usada"],
        "rx_lan": red.get("eno1", {}).get("rx"), "tx_lan": red.get("eno1", {}).get("tx"),
        "rx_ts": red.get("tailscale0", {}).get("rx"), "tx_ts": red.get("tailscale0", {}).get("tx"),
        "io_lee": sum(v["lee"] for v in io.values()) if io else None,
        "io_escribe": sum(v["escribe"] for v in io.values()) if io else None,
        "t_cpu": t.get("cpu"), "t_igpu": t.get("igpu"), "t_nvme": t.get("nvme"),
        "t_placa": t.get("placa"), "t_gpu": t.get("gpu"),
        "gpu_uso": m["gpu"].get("uso"),
    }
    return s


SERIES = ("cpu", "carga1", "ram", "swap", "rx_lan", "tx_lan", "rx_ts", "tx_ts", "io_lee",
          "io_escribe", "t_cpu", "t_igpu", "t_nvme", "t_placa", "t_gpu", "gpu_uso")
