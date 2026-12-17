# Estado actual (caché rápida)

> **Última actualización:** 2026-12-17. Resumen corto para arrancar rápido cada sesión; el histórico completo está en [`PROGRESO.md`](PROGRESO.md).

## Foco actual
- **Orca Remote Server (2026-12-17):** cockpit principal de agentes en el homelab (usuario `orca` sin sudo, LAN/tailnet `:6768`, proyectos por SSH con `gh`, 4 bots DeepSeek + `Homelab HQ`, automatizaciones con precheck y avisos locales). Nuphos queda suspendido con datos conservados. Guía: [`docs/07-ia-local/03-orca-servidor-y-flujo.md`](07-ia-local/03-orca-servidor-y-flujo.md).
- **Fase 7.2 — Orquestación multi-agente (Nuphos), suspendida (2026-12-17):** [`stacks/nuphos/`](../stacks/nuphos/) se desplegó en `https://nuphos.<DOMINIO>` (~`1,89 GiB` RAM en 5 contenedores, red `data` `internal: true` aislada del `runtime`, telemetría desactivada y bloqueada en AdGuard). Equipo de 5 bots (`Sophia`, `Aegis`, `Pulse`, `Kino`, `Forge`) verificado con handoffs de 6 campos, escala de privilegios **L0–L4**, regla de silencio en grupos y memoria persistente *append-only* en Obsidian (`/cerebro-rw:rw` con `/cerebro:ro` y `/homelab-repo:ro` protegidos). **Ahora los 5 contenedores están parados (`restart=no`) y los datos y volúmenes se conservan.** La guía queda como referencia: [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](07-ia-local/02-orquestacion-nuphos-y-voz.md).
- **Motor de voz local (`stacks/voz-local/`) — aparcado junto con Nuphos:** endurecido con los hallazgos de `Forge` (Bearer, secretos por archivo `600`, red `ia-local_default` sin `extra_hosts`, `read_only`/`tmpfs`/`pids_limit`/`logging`, `package-lock.json`); se desplegará si se reactiva esa línea.
- **Vuelta a ADR 0002 (sin `sudo` para `homelab-agent`):** el agente prepara scripts revisables y `<USUARIO_ADMIN>` los ejecuta.
- **Fase 5.0:** dominio `<DOMINIO>` en Cloudflare + Caddy `2.11` (DNS-01 comodín `*.<DOMINIO>`), panel propio, Vaultwarden y Obsidian LiveSync. T3 Code fue sustituido por Orca Remote Server y Nuphos (`https://nuphos.<DOMINIO>`) está suspendido.

## Cambios recientes (2026-12-15 / 2026-12-16)
- **Nuphos self-hosted (`stacks/nuphos/`):** auditoría completa del código fuente (`nuphos/nuphos`, Apache-2.0), despliegue con Mongo capado (`0.5 GB`), Redis (`64 MB`) para crons, RustFS (`127.0.0.1:9100`), backend (`127.0.0.1:3100`) y runtime OpenCode (`2048m`).
- **Memoria persistente en Obsidian (`/cerebro-rw`):** montada `/srv/datos/archivos/cerebro/agentes:/cerebro-rw:rw` (`node:node`), sincronizada con PC e iPhone y respaldada en copias 3-2-1.
- **Bloqueo DNS de telemetría en AdGuard Home:** reglas `||posthog.com^` y `||telemetry.nuphos.ai^`.
- **Voz local (`stacks/voz-local/`):** servicio compartido STT/TTS compatible OpenAI en RTX 3050 (CDI) + puente `voz-discord`.
- **Investigación de modelos 3B/4B *cyber/abliterated*:** identificados candidatos GGUF `Q4_K_M` compatibles con 4 GB VRAM (`sillykiwi/Qwen3-4B-Cybersecurity-Heretic-16bit-Q4_K_M-GGUF`, `Voidreaper2026/qwen3-4b-cybersec-GGUF`, `ferhatcil/Cybersecurity-LLM-Qwen2.5-3B-GGUF`).

## Pendientes inmediatos
- **Seguridad inmediata:** cerrar SSH temporal (`99-qwen-temp.conf`) de `homelab-agent` y aplicar hallazgos de auditoría.
- **Webhooks automáticos de alertas (suspendidos con Nuphos):** no crear triggers ni ejecutar `configurar-webhooks.sh` mientras Nuphos siga parado; los avisos locales por Telegram/Discord ya funcionan sin Nuphos.
- **Voz local (aparcada):** no desplegar `stacks/voz-local/` mientras siga aparcada; conservar el código y los secretos hasta que se reactive.
- **Fase 6 (copias 3-2-1):** configurar copia externa fuera de casa (*off-site* de solo añadir con `restic`) y simulacro de restauración.
- **Fase 7 (aprobación L3 sin `sudo` + WoL):** ayudante root de verbos fijos con TOTP (`despertar-pc` para escalado local a Tintero + `Qwen4-35B-A3B-Cyber` vía Tailscale) y activar Antigravity (`Neon Medium`) en `Sophia` cuando el dueño decida.
