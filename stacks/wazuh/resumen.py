#!/usr/bin/env python3
"""Homelab: resumen de Wazuh cada 15 minutos (Fase 5.9.6).

Pregunta al indexer (con docker exec, la contraseña por la entrada estándar,
nunca en la línea de órdenes) y al manager, y deja en
/var/lib/homelab-wazuh/resultado.json:
- las alertas de los agentes en las últimas 24 h por nivel (12 o más, de 7 a 11, menos de 7),
  las graves, las más repetidas de nivel 7 o más y la última nota CIS;
- el estado de los agentes y de los tres contenedores, y la versión.
Lo leen el avisador, el informe y /seguridad del bot. Las alertas graves a
Telegram son el paso 5, con el dueño.
"""

import json
import os
import re
import subprocess
import time

ENV = "/srv/wazuh/.env"
ESTADO = "/var/lib/homelab-wazuh"
RESULTADO = f"{ESTADO}/resultado.json"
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


def agentes():
    r = orden("docker", "exec", "wazuh-manager", "/var/ossec/bin/agent_control", "-l")
    salida = []
    for m in re.finditer(r"ID: (\d+), Name: ([^,]+), IP: [^,]+, (.+)", r.stdout):
        if m.group(1) != "000":  # el 000 es el propio manager
            salida.append({"id": m.group(1), "nombre": m.group(2), "estado": m.group(3).strip()})
    return salida


def main():
    resultado = {"hora": time.time(), "ok": True, "contenedores": {}}
    for c in CONTENEDORES:
        r = orden("docker", "inspect", "-f", "{{.State.Status}}|{{.Config.Image}}", c)
        estado, _, imagen = r.stdout.strip().partition("|")
        resultado["contenedores"][c] = estado or "no existe"
        if c == "wazuh-manager" and imagen:
            resultado["version"] = imagen.split("@")[0].rpartition(":")[2]
    try:
        resultado["agentes"] = agentes()
        resultado.update(alertas())
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as e:
        resultado.update(ok=False, error=str(e)[-200:])
    os.makedirs(ESTADO, exist_ok=True)
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
