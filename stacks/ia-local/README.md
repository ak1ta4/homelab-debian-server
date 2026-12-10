# IA local: Ollama en la RTX 3050 (CDI)

> **Versión usada:** Ollama `0.40.21` (digest fijado en `compose.yaml`), `nvidia-container-toolkit-base` `1.20.2-1`, Docker Engine `29.10.1`, Compose `5.8.1`.

La guía completa, con los parámetros validados en 4 GB de VRAM y el perfil medido con `qwen2.5:3b`, está en la [Fase 7, paso 1](../../docs/07-ia-local/01-motor-local.md). Aquí, solo los archivos.

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/ia-local/`. Un contenedor, usuario sin privilegios (`ia-local`), sin capacidades (`cap_drop: ALL`), `no-new-privileges:true`, sistema de archivos raíz de solo lectura salvo `/datos` y `/tmp`, acceso a la GPU por CDI (`nvidia.com/gpu=all`, [ADR 0029](../../docs/decisiones/0029-nvidia-solo-para-computo.md)). Incluye `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_MAX_LOADED_MODELS=1` y `OLLAMA_NUM_PARALLEL=1`.
- [`.env.example`](.env.example): lo escribe `instalar.sh` (`OLLAMA_UID`, `OLLAMA_GID` y ruta de datos).
- [`instalar.sh`](instalar.sh): comprueba CDI y el montaje de `/srv/datos`, crea el usuario `ia-local` y las carpetas, arranca el contenedor, ejecuta 4 pruebas y muestra el digest de la imagen.
- `/srv/datos/ia-local/` (de `ia-local`, `700`): modelos (`models/`) y clave del nodo (`.ollama/`), en el disco de datos de 2 TB. **No va al repositorio.**

## Puertos

| Dónde | Puerto | Para qué | Quién llega |
|---|---|---|---|
| Servidor | 127.0.0.1:11434 | API REST de Ollama | Solo procesos locales del servidor |

No hay regla de UFW, ni exposición a la LAN, ni a la tailnet ni a internet.
