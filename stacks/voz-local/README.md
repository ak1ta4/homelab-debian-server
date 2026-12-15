# Stack Voz Local (Plan Jarvis + Discord VC)

Motor compartido de **oído (`faster-whisper`) y voz (`piper-tts` en español)** en la RTX 3050 (con fallback automático a CPU), expuesto solo en `127.0.0.1:8120` con endpoints compatibles con OpenAI:

- `GET /health`
- `POST /v1/audio/transcriptions` (STT)
- `POST /v1/audio/speech` (TTS en WAV)

Incluye `voz-discord`, un puente ligero que conecta un canal de voz de Discord (`!entrar` / `!salir`) con este motor de voz y con **Ollama local** o **OpenCode Go**.

## Despliegue

```bash
cd /opt/homelab/stacks/voz-local
sudo bash instalar.sh
curl -sS http://127.0.0.1:8120/health
```

**Resultado:** JSON con `"ok": true`, `"stt_model": "small"` y `"tts_voice": "es_ES-davefx-medium"`.

## Activar el bot de VC de Discord

Edita `/opt/homelab/stacks/voz-local/.env` (permisos `600`), rellena `DISCORD_BOT_TOKEN` y `DISCORD_ALLOWED_USER_IDS` (y opcionalmente `LLM_API_URL=https://opencode.ai/zen/go/v1/chat/completions` + `LLM_API_KEY` de OpenCode Go), y reinicia:

```bash
cd /opt/homelab/stacks/voz-local
sudo docker compose up -d voz-discord
```
