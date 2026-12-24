# Fase 7, paso 1: motor de IA local en la RTX 3050

> **Versiones usadas:** Ollama `0.40.21` (digest fijado en `compose.yaml`), `nvidia-container-toolkit-base` `1.20.2-1` (CDI), Docker Engine `29.10.1`, Compose `5.8.1`.

## 1. Qué vamos a hacer y por qué

**En sencillo:** levantar un motor de IA local (Ollama) en la **NVIDIA GeForce RTX 3050 Laptop (4 GB VRAM)** dentro de un contenedor aislado, escuchando solo en `127.0.0.1:11434` y guardando los modelos en el disco de datos (`/srv/datos/ia-local`).

- No toca la GPU AMD integrada, Sunshine/Moonlight ni `/etc/docker/daemon.json`, porque la GPU entra por CDI (`devices: ["nvidia.com/gpu=all"]`, [ADR 0029](../decisiones/0029-nvidia-solo-para-computo.md)).
- Queda accesible únicamente para procesos locales del servidor (como el asistente local o el análisis de cuarentena), nunca en la LAN, la tailnet ni internet.
- Al terminar una petición, `OLLAMA_KEEP_ALIVE=5m` descarga el modelo de la VRAM a los 5 minutos para que la RTX 3050 vuelva a estado de reposo (`P8`, ~6,35 W).

## 2. Conceptos previos y disponibilidad de modelos

- **Límite de 4 GB de VRAM:** una RTX 3050 de 4 GB no puede alojar modelos grandes completos en VRAM. Si un modelo más su caché de contexto supera unos 3,5-4 GB, Ollama reparte capas hacia la RAM del sistema (*offloading*), lo que reduce la velocidad en tokens/s pero permite ejecutarlo. Por eso fijamos `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_FLASH_ATTENTION=1` y `OLLAMA_KV_CACHE_TYPE=q8_0` (cuantización de caché KV en 8 bits para reducir consumo de VRAM).
- **Usuario sin privilegios y `$HOME`:** Ollama guarda su clave (`id_ed25519`) en `$HOME/.ollama` y los modelos en `OLLAMA_MODELS`. Al correr como usuario sin privilegios (`ia-local`), `compose.yaml` fija `HOME=/datos` y `OLLAMA_MODELS=/datos/models` sobre `/srv/datos/ia-local`, con el sistema raíz del contenedor en solo lectura.
- **Modelos de referencia:**
  - `qwen2.5:3b`: modelo compacto validado en la RTX 3050 (4 GB VRAM). Cabe íntegro en GPU (`100% GPU`, ~2,3 GB VRAM) y ofrece respuestas rápidas para clasificación y consultas ligeras.
  - `gemma3:4b`: disponible en la biblioteca oficial de Ollama (`ollama.com/library/gemma3`). Ocupa ~3,3 GB en disco, es multimodal y tiene ventana de 128K. **Importante:** la etiqueta oficial `gemma3:4b` en Ollama **no soporta *tool calling* nativo** en `/api/chat` (devuelve error si se pasa el campo `tools`). Para usarlo con herramientas hay que usar salida JSON estructurada (`format: "json"`), un `Modelfile` propio con plantilla de herramientas o una variante adaptada.
  - `nemotron-3.5-bolt:e4b`: disponible en la biblioteca oficial de Ollama (`ollama.com/library/nemotron-3.5-bolt`). Es un modelo híbrido de NVIDIA (8B totales, 4B efectivos) con soporte nativo de *tool calling*, razonamiento y visión. Su etiqueta por defecto pesa ~7,2-7,9 GB, por lo que en 4 GB de VRAM descargará parte de las capas a RAM. Si se necesita menor consumo de VRAM, existe la alternativa GGUF en Hugging Face (`hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF`) o mediante `Modelfile` local (`FROM ./modelo.gguf`).

## 3. Requisitos y estado inicial

- CDI de NVIDIA instalado y probado ([ADR 0029](../decisiones/0029-nvidia-solo-para-computo.md)): debe existir `/var/run/cdi/nvidia.yaml` (si falta, ejecutar `sudo bash /opt/homelab/stacks/gpu/nvidia-cdi.sh`).
- Disco de datos de 2 TB montado en `/srv/datos`. El script de instalación aborta si `/srv/datos` no es un punto de montaje, para no llenar el disco del sistema.

## 4. Pasos

### 4.1 Instalar el stack (el dueño, como root)

Revisa antes [`compose.yaml`](../../stacks/ia-local/compose.yaml) e [`instalar.sh`](../../stacks/ia-local/instalar.sh) y ejecútalo en el servidor:

```bash
cd /opt/homelab/stacks/ia-local
sudo bash instalar.sh
```
**Resultado:** 4 líneas `BIEN` (`contenedor sano`, `API responde en 127.0.0.1:11434`, `solo escucha en 127.0.0.1`, `RTX 3050 visible dentro del contenedor`), el digest `ollama/ollama@sha256:...` impreso al final y `HECHO: http://127.0.0.1:11434`.

### 4.2 Prueba real con `nvidia-smi` dentro del contenedor

Comprueba que la GPU responde dentro del contenedor y que el resto del servidor sigue intacto:

```bash
sudo docker exec ia-local nvidia-smi
```
**Resultado:** tabla de `nvidia-smi` mostrando `NVIDIA GeForce RTX 3050 Laptop GPU` y `4096MiB`.

Comprueba también que no se ha alterado el servicio de pantalla:

```bash
pgrep -x sunshine && cat /sys/class/drm/card0-eDP-1/enabled
```
**Resultado:** PID de Sunshine y `enabled`.

### 4.3 Descargar los modelos (y alternativa GGUF)

Descarga el modelo validado y los modelos de prueba desde la biblioteca oficial de Ollama (se guardan en `/srv/datos/ia-local/models`):

```bash
sudo docker exec ia-local ollama pull qwen2.5:3b
sudo docker exec ia-local ollama pull gemma3:4b
sudo docker exec ia-local ollama pull nemotron-3.5-bolt:e4b
```
**Resultado:** descarga completada sin errores y `sudo docker exec ia-local ollama list` muestra los modelos.

**Alternativa GGUF / `Modelfile` (opcional si `nemotron-3.5-bolt:e4b` descarga demasiadas capas a RAM):**

1. Descarga una cuantización más ligera (por ejemplo `Q4_K_S` o `IQ4_XS` de `unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF`) en `/srv/datos/ia-local/gguf/`, o tira directamente desde Hugging Face si el contenedor tiene salida HTTPS:
   ```bash
   sudo docker exec ia-local ollama pull hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF:IQ4_XS
   ```
2. Si lo prefieres desde un archivo local `.gguf`, crea un `Modelfile` con `FROM /datos/gguf/modelo.gguf` y regístralo con `sudo docker exec ia-local ollama create nemotron-bolt-local -f /datos/gguf/Modelfile`.

### 4.4 Perfil validado y comparativa en 4 GB de VRAM

**1. Perfil validado (`qwen2.5:3b`):**

Con `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_MAX_LOADED_MODELS=1` y `OLLAMA_NUM_PARALLEL=1` en `stacks/ia-local/compose.yaml`, el modelo `qwen2.5:3b` ha quedado validado en la RTX 3050 (4 GB VRAM):

- **Carga en GPU:** `100% GPU` sin *offloading* a RAM.
- **Consumo de VRAM:** ~2,3 GB de los 4 GB disponibles.
- **Reposo energético:** descarga automática de la VRAM a los 5 minutos de inactividad, volviendo a estado `P8` con ~6,35 W en reposo.

**2. Prueba de velocidad y JSON estructurado (`gemma3:4b`):**

```bash
curl -s http://127.0.0.1:11434/api/chat -d '{
  "model": "gemma3:4b",
  "stream": false,
  "format": "json",
  "messages": [{"role": "user", "content": "Responde en JSON con claves estado y resumen sobre un disco al 80%."}]
}' | python3 -m json.tool
```
**Resultado:** JSON válido en `message.content`; calcula los tokens/s dividiendo `eval_count` entre `eval_duration / 1e9`.

Justo después, mira cuánta VRAM usa en la RTX 3050:

```bash
sudo docker exec ia-local ollama ps
```
**Resultado:** columna `PROCESSOR` en `100% GPU` (o porcentaje alto en GPU) y tamaño en VRAM menor de 4 GB.

**3. Prueba de *tool calling* nativo (`nemotron-3.5-bolt:e4b`):**

```bash
curl -s http://127.0.0.1:11434/api/chat -d '{
  "model": "nemotron-3.5-bolt:e4b",
  "stream": false,
  "messages": [{"role": "user", "content": "Consulta el estado del servicio caddy"}],
  "tools": [{
    "type": "function",
    "function": {
      "name": "estado_servicio",
      "description": "Devuelve el estado de un servicio systemd",
      "parameters": {
        "type": "object",
        "properties": {"nombre": {"type": "string"}},
        "required": ["nombre"]
      }
    }
  }]
}' | python3 -m json.tool
```
**Resultado:** campo `message.tool_calls` con `estado_servicio` y `{"nombre": "caddy"}`. Comprueba después `sudo docker exec ia-local ollama ps` para anotar el reparto GPU/CPU en 4 GB y los tokens/s obtenidos.

### 4.5 Prueba mínima desde Python estándar

Desde el servidor, cualquier servicio local apunta a `http://127.0.0.1:11434/api/chat` (o `/v1/chat/completions` si usa cliente compatible OpenAI). Prueba mínima sin dependencias externas:

```bash
python3 -c '
import json, urllib.request
req = urllib.request.Request(
    "http://127.0.0.1:11434/api/chat",
    data=json.dumps({
        "model": "qwen2.5:3b",
        "stream": False,
        "messages": [{"role": "user", "content": "Di OK"}]
    }).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    print(json.loads(r.read())["message"]["content"])
'
```
**Resultado:** imprime `OK` (o una respuesta corta) sin usar internet ni claves externas.

## 5. Verificación

- [x] `instalar.sh` termina con 4 `BIEN` y `HECHO: http://127.0.0.1:11434`.
- [x] `ss -tlnH "sport = :11434"` muestra únicamente `127.0.0.1:11434`.
- [x] `docker exec ia-local nvidia-smi` muestra la RTX 3050 (4096 MiB).
- [x] `/etc/docker/daemon.json`, Sunshine y la pantalla del portátil siguen intactos.
- [x] Digest `@sha256:...` fijado en `stacks/ia-local/compose.yaml`.
- [x] Perfil `qwen2.5:3b` validado (`100% GPU`, ~2,3 GB VRAM, descarga a los 5 min, reposo P8 ~6,35 W).
- [x] Prueba de conexión en `127.0.0.1:11434` correcta.

## 6. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| `open /.ollama/id_ed25519: permission denied` | Falta `HOME=/datos` o permisos de `ia-local` | Comprueba `HOME: /datos` en `compose.yaml` y `chown -R ia-local:ia-local /srv/datos/ia-local` |
| `nvidia-smi` falla dentro del contenedor con usuario `ia-local` | Permisos de `/dev/nvidia*` en el host | Revisa `ls -l /dev/nvidia*`; si pertenecen al grupo `video` o `render`, añade `group_add` con ese grupo en `compose.yaml` |
| `nemotron-3.5-bolt:e4b` va lento o usa mucha RAM | Supera los 4 GB de VRAM y hace *offloading* | Normal por tamaño (~7,2-7,9 GB); prueba `qwen2.5:3b` o una cuantización GGUF `IQ4_XS` |
| `gemma3:4b` devuelve error `does not support tools` | La etiqueta oficial no incluye plantilla de `tools` | Usa `format: "json"` en `/api/chat` o `nemotron-3.5-bolt:e4b` |
| `instalar.sh` aborta con `/srv/datos no está montado` | El disco de datos de 2 TB no está montado | Monta `/srv/datos` antes de instalar |

## 7. Cómo revertirlo

Para retirar por completo el motor de IA local sin tocar CDI ni el resto de servicios:

```bash
sudo docker compose -f /srv/ia-local/compose.yaml down
sudo rm -rf /srv/ia-local
```
Si también quieres borrar los modelos descargados y el usuario del sistema:

```bash
sudo rm -rf /srv/datos/ia-local
sudo deluser --system ia-local
```

## 8. Seguridad

- **Sin exposición de red:** solo escucha en `127.0.0.1:11434`. No hay puertos en la LAN, ni en Tailscale, ni en internet, ni reglas en UFW.
- **Contenedor endurecido:** usuario sin privilegios `ia-local`, `cap_drop: ALL`, `no-new-privileges:true`, sistema de archivos raíz de solo lectura (`read_only: true`), solo `/datos` y `/tmp` (`nosuid,nodev`) escribibles.
- **Aislamiento de GPU por CDI:** no modifica `/etc/docker/daemon.json` ni requiere privilegios de root en el contenedor ([ADR 0029](../decisiones/0029-nvidia-solo-para-computo.md)).
- **Filtro del agente:** `homelab-agent` y `orca` tienen acceso directo a puertos locales bloqueado por el filtro nftables ([ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md)), aunque con `sudo` se saltan ese filtro ([ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md)). Cualquier integración automatizada corre bajo su propio usuario o servicio dedicado.

<!--
## 9. Para la entrevista

- Por qué usar CDI (`nvidia.com/gpu=all`) en lugar de cambiar `/etc/docker/daemon.json`.
- Cómo afecta el límite de 4 GB de VRAM al *offloading* entre GPU y RAM y por qué conviene `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_FLASH_ATTENTION=1` y `OLLAMA_KV_CACHE_TYPE=q8_0` en un portátil que también hace de servidor doméstico.
- Diferencia práctica entre salida JSON guiada (`format: "json"`) y *tool calling* nativo en modelos locales de ~3-4B.
-->

## Fuentes

- Ollama, documentación oficial y biblioteca de modelos: [ollama/ollama (GitHub Releases)](https://github.com/ollama/ollama/releases), [qwen2.5](https://ollama.com/library/qwen2.5), [gemma3](https://ollama.com/library/gemma3), [nemotron-3.5-bolt](https://ollama.com/library/nemotron-3.5-bolt).
- NVIDIA Container Toolkit y CDI: [ADR 0029](../decisiones/0029-nvidia-solo-para-computo.md) y [`stacks/gpu/nvidia-cdi.sh`](../../stacks/gpu/nvidia-cdi.sh).
