# Stack Voz Local (Plan Jarvis + Discord VC)

> **Estado (2026-12-24): aparcado como proyecto aparte, sin desplegar.** No depende de Nuphos (eliminado el 2026-12-24); se retomará cuando el dueño lo decida.

Motor compartido de **oído (`faster-whisper`) y voz (`piper-tts` en español)** en la RTX 3050 (con fallback automático a CPU), expuesto solo en `127.0.0.1:8120` con endpoints compatibles con OpenAI y **autenticación Bearer obligatoria**:

- `GET /health` (sin token, solo estado)
- `POST /v1/audio/transcriptions` (STT, requiere `Authorization: Bearer <token>`)
- `POST /v1/audio/speech` (TTS en WAV, requiere `Authorization: Bearer <token>`)

Incluye `voz-discord`, un puente ligero que conecta un canal de voz de Discord (`!entrar` / `!salir`) con este motor de voz y con **Ollama local** (`ia-local`, red externa `ia-local_default`) o **OpenCode Go**.

## Endurecimiento aplicado

- `voz-api` exige `Authorization: Bearer` en `/v1/audio/*` (token en `secrets/voz_api_token`, 600).
- Secretos por archivo en `secrets/` (600, UID 10001): `voz_api_token`, `discord_bot_token`, `discord_allowed_user_ids`, `llm_api_key`; no se pasan por variables de entorno ni se exponen en `docker inspect`.
- Sin `extra_hosts: host.docker.internal`: `voz-discord` entra a Ollama por la red externa `ia-local_default` (`http://ia-local:11434/v1/chat/completions`).
- `read_only: true` + `tmpfs` en `/tmp`, `cap_drop: ALL`, `no-new-privileges:true`, `pids_limit`, `logging` rotado y `package-lock.json` con `npm ci`.
- Si `discord_allowed_user_ids` está vacío, `voz-discord` **rechaza a todos** los usuarios (fallo cerrado).

## Despliegue

Requiere `stacks/ia-local` levantado (crea `ia-local_default`). Si usas OpenCode Go en vez de Ollama, cambia `LLM_API_URL` en `.env` a `https://opencode.ai/zen/go/v1/chat/completions`.

```bash
cd /opt/homelab/stacks/voz-local
sudo bash instalar.sh
```

El script crea `.env` (600) y `secrets/` con el token aleatorio de `voz-api`. **Resultado:** `docker compose ps` con `voz-api` sano y `voz-discord` en espera si aún no hay token de Discord.

Comprobar la API (sin escribir el token en la salida):

```bash
curl -sS http://127.0.0.1:8120/health
```

**Resultado:** JSON con `"ok": true`, `"stt_model": "small"` y `"tts_voice": "es_ES-davefx-medium"`.

Prueba rápida de que sin token responde `401`:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8120/v1/audio/speech -H 'Content-Type: application/json' -d '{"input":"hola"}'
```

**Resultado:** `401`.

## Activar el bot de VC de Discord

Rellena los archivos de `secrets/` (600) como root; no los pegues en el chat ni en Git:

```bash
sudo nano /opt/homelab/stacks/voz-local/secrets/discord_bot_token
sudo nano /opt/homelab/stacks/voz-local/secrets/discord_allowed_user_ids
```

- `discord_bot_token`: token del bot de Discord.
- `discord_allowed_user_ids`: uno o varios IDs de usuario separados por comas (si está vacío no se acepta a nadie).
- `llm_api_key`: solo si `LLM_API_URL` apunta a OpenCode Go u otro proveedor con clave; para Ollama local queda vacío.

Reinicia el puente:

```bash
cd /opt/homelab/stacks/voz-local
sudo docker compose up -d voz-discord
```
