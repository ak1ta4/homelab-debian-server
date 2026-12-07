#!/usr/bin/env python3
"""Homelab: resumen de Wazuh cada 5 minutos (Fase 5.9.5 y 5.9.6).

Pregunta al indexer (con docker exec, la contraseña por la entrada estándar,
nunca en la línea de órdenes) y al manager, y deja en
/var/lib/homelab-wazuh/resultado.json:
- las alertas de los agentes en las últimas 24 h por nivel (12 o más, de 7 a 11, menos de 7),
  las graves, las más repetidas de nivel 7 o más y la última nota CIS;
- el estado de los agentes y de los tres contenedores, y la versión;
- las alertas de nivel 12 o más que no se habían visto, en tandas que el
  avisador manda a Telegram (5.9.5). Así el token del bot no entra en Wazuh.
Lo leen el avisador, el informe, /seguridad del bot y el panel.
"""

import json
import os
import re
import subprocess
import time

ENV = "/srv/wazuh/.env"
ESTADO = "/var/lib/homelab-wazuh"
RESULTADO = f"{ESTADO}/resultado.json"
VISTAS = f"{ESTADO}/graves-vistas.json"
TANDA = 3600  # cada tanda de graves se ofrece al avisador durante una hora
# Las detecciones del antivirus (reglas 1002xx, grupo clamav) ya las avisa el
# avisador por su cuenta: aquí no se repiten.
SIN_TELEGRAM = ["clamav"]
CONTENEDORES = ["wazuh-manager", "wazuh-indexer", "wazuh-dashboard"]


def orden(*args, entrada=None):
    return subprocess.run(args, input=entrada, capture_output=True, text=True, timeout=90)


def clave():
    with open(ENV) as f:
        for linea in f:
            if linea.startswith("WAZUH_INDEXER_PASSWORD="):
                return linea.rstrip("\n").split("=", 1)[1]
    raise RuntimeError(f"no está WAZUH_INDEXER_PASSWORD en {ENV}")


def buscar(cuerpo):
    r = orden("docker", "exec", "-i", "wazuh-indexer", "curl", "-sk", "--max-time", "60", "-K", "-",
              "-H", "Content-Type: application/json",
              "https://localhost:9200/wazuh-alerts-*/_search", "-d", json.dumps(cuerpo),
              entrada=f'user = "admin:{clave()}"\n')
    datos = json.loads(r.stdout or "{}")
    if "aggregations" not in datos:
        raise RuntimeError((datos.get("error", {}) or {}).get("type") or r.stderr.strip()[-150:]
                           or "el indexer no responde")
    return datos


def lista(cubos):
    return [{"regla": b["key"], "n": b["doc_count"]} for b in cubos]


def alertas():
    nivel = lambda desde: {"range": {"rule.level": {"gte": desde}}}
    d = buscar({
        "size": 0,
        # Sin el agente 000 (el propio contenedor del manager): su CIS es de
        # otra distribución y solo mete ruido.
        "query": {"bool": {"must": [{"range": {"timestamp": {"gte": "now-24h"}}}],
                           "must_not": [{"term": {"agent.id": "000"}}]}},
        "aggs": {
            "niveles": {"range": {"field": "rule.level", "keyed": True, "ranges": [
                {"key": "leves", "to": 7}, {"key": "medias", "from": 7, "to": 12},
                {"key": "graves", "from": 12}]}},
            "graves": {"filter": nivel(12),
                       "aggs": {"r": {"terms": {"field": "rule.description", "size": 5}}}},
            # Las comprobaciones CIS fallidas salen una vez cada una: van en "cis".
            "frecuentes": {"filter": {"bool": {"must": [nivel(7)],
                                               "must_not": [{"term": {"rule.groups": "sca"}}]}},
                           "aggs": {"r": {"terms": {"field": "rule.description", "size": 5}}}},
        }})
    a = d["aggregations"]
    cis = buscar({"size": 1, "sort": [{"timestamp": "desc"}], "_source": ["data.sca.score"],
                  "query": {"bool": {"must": [{"exists": {"field": "data.sca.score"}}],
                                     "must_not": [{"term": {"agent.id": "000"}}]}},
                  "aggs": {"x": {"value_count": {"field": "rule.id"}}}})["hits"]["hits"]  # buscar() pide aggs
    return {"cis": int(cis[0]["_source"]["data"]["sca"]["score"]) if cis else None,"total_24h": d["hits"]["total"]["value"],
            "por_nivel": {k: v["doc_count"] for k, v in a["niveles"]["buckets"].items()},
            "graves": lista(a["graves"]["r"]["buckets"]),
            "frecuentes": lista(a["frecuentes"]["r"]["buckets"])}


def detalle(s):
    """Lo que distingue una alerta de otra de la misma regla: usuario, IP o archivo."""
    d = s.get("data") or {}
    if d.get("dstuser"):
        return d["dstuser"] + (f" (desde {d['srcuser']})" if d.get("srcuser") else "")
    return d.get("srcip") or d.get("dstip") or (s.get("syscheck") or {}).get("path")


def graves_para_telegram():
    """Las alertas de nivel 12 o más que no se habían visto, en tandas para el avisador.

    Se recuerdan por su identificador en el indexer, no por la hora, porque
    pueden llegar desordenadas. Cada tanda se ofrece al avisador una hora: él la
    manda una vez y, si Telegram falla, la reintenta. La primera vez solo se
    toma nota, sin avisar de lo que ya había.
    """
    try:
        with open(VISTAS) as f:
            previo = json.load(f)
    except (FileNotFoundError, ValueError):
        previo = None
    ahora = time.time()
    # Se mira hacia atrás hora y media, o más si alguna pasada no se hizo (hasta 24 h).
    minutos = int(min(24 * 60, max(90, (ahora - (previo or {}).get("pasada", ahora)) / 60 + 30)))
    hits = buscar({
        "size": 500, "sort": [{"timestamp": "asc"}],
        "_source": ["rule.id", "rule.level", "rule.description", "data.srcuser", "data.dstuser",
                    "data.srcip", "data.dstip", "syscheck.path"],
        "query": {"bool": {"must": [{"range": {"timestamp": {"gte": f"now-{minutos}m"}}},
                                    {"range": {"rule.level": {"gte": 12}}}],
                           "must_not": [{"term": {"agent.id": "000"}},
                                        {"terms": {"rule.groups": SIN_TELEGRAM}}]}},
        "aggs": {"x": {"value_count": {"field": "rule.id"}}}})["hits"]["hits"]  # buscar() pide aggs
    vistas = dict((previo or {}).get("ids", {}))
    nuevas = [h for h in hits if h["_id"] not in vistas] if previo is not None else []
    for h in hits:
        vistas.setdefault(h["_id"], ahora)
    grupos = {}
    for h in nuevas:
        regla = h["_source"]["rule"]
        g = grupos.setdefault(regla["id"], {"regla": regla["description"], "nivel": regla["level"],
                                            "n": 0, "otras": 0, "detalle": detalle(h["_source"])})
        g["n"] += 1
        g["nivel"] = max(g["nivel"], regla["level"])
        if regla["description"] != g["regla"]:
            g["otras"] += 1  # p. ej., varias CVE de la misma regla
    tandas = [t for t in (previo or {}).get("tandas", []) if ahora - t["hora"] < TANDA]
    if nuevas:
        tandas.append({"hora": ahora, "n": len(nuevas),
                       "grupos": sorted(grupos.values(), key=lambda g: (-g["nivel"], -g["n"]))[:10]})
    estado = {"pasada": ahora, "tandas": tandas,
              # 25 h: más que la ventana más larga (24 h), para no avisar dos veces.
              "ids": {i: t for i, t in vistas.items() if ahora - t < 25 * 3600}}
    with open(VISTAS + ".tmp", "w") as f:
        json.dump(estado, f)
    os.chmod(VISTAS + ".tmp", 0o600)
    os.replace(VISTAS + ".tmp", VISTAS)
    return {"n_graves_nuevas": len(nuevas), "tandas_graves": tandas}


def agentes():
    r = orden("docker", "exec", "wazuh-manager", "/var/ossec/bin/agent_control", "-l")
    salida = []
    for m in re.finditer(r"ID: (\d+), Name: ([^,]+), IP: [^,]+, (.+)", r.stdout):
        if m.group(1) != "000":  # el 000 es el propio manager
            salida.append({"id": m.group(1), "nombre": m.group(2), "estado": m.group(3).strip()})
    return salida


def main():
    resultado = {"hora": time.time(), "ok": True, "contenedores": {}}
    os.makedirs(ESTADO, exist_ok=True)
    for c in CONTENEDORES:
        r = orden("docker", "inspect", "-f", "{{.State.Status}}|{{.Config.Image}}", c)
        estado, _, imagen = r.stdout.strip().partition("|")
        resultado["contenedores"][c] = estado or "no existe"
        if c == "wazuh-manager" and imagen:
            resultado["version"] = imagen.split("@")[0].rpartition(":")[2]
    try:
        resultado["agentes"] = agentes()
        resultado.update(alertas())
        resultado.update(graves_para_telegram())
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as e:
        resultado.update(ok=False, error=str(e)[-200:])
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
