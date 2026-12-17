# Orquestación de Nuphos (Jerarquía, Privilegios y Capas de IA)

> **Estado (2026-12-17): proyecto suspendido.** Documento de referencia de la etapa Nuphos; los contenedores están parados (`restart=no`) y los datos se conservan. El equipo activo actual es Orca Remote Server ([guía](../../docs/07-ia-local/03-orca-servidor-y-flujo.md)).

Diseño de referencia del equipo de agentes sobre [Nuphos](https://github.com/nuphos/nuphos) self-hosted en `https://nuphos.<DOMINIO>`, siguiendo el principio de mínimo privilegio (ADR 0002).

## 1. Árbol jerárquico

- **Dueño (`<USUARIO_ADMIN>` · Nivel L4):** única autoridad con `sudo`, TOTP, cambios de red/firewall/SSH, pagos y secretos.
- **Sophia (Coordinadora · Nivel L2):** planifica por fases, delega con handoffs de 6 campos, revisa entregas y pide confirmación humana antes de cualquier acción sensible.
- **Aegis (Cyber · Nivel L1):** seguridad defensiva (Wazuh, Suricata, AIDE, Fail2ban, SSH, UFW, gitleaks).
- **Pulse (Rendimiento · Nivel L1):** CPU, RAM, swap, GPU, discos btrfs, temperaturas, Docker y Beszel.
- **Kino (Multimedia · Nivel L1):** Jellyfin, Seerr, Radarr, Sonarr, Prowlarr, qBittorrent y cuarentena.
- **Forge (Dev · Nivel L1-L2):** ingeniería de software, investigación con documentación oficial y parches en `/workspace`.

## 2. Memoria compartida, Bot-a-Bot y Subagentes

- **Base compartida en solo lectura + memoria escribible acotada:** `nuphos-runtime` monta `/cerebro:ro` y `/homelab-repo:ro` (blindando `raw/` y `wiki/`), más una única subcarpeta escribible `/cerebro/agentes:/cerebro-rw:rw` donde cada bot documenta su memoria viva (`<bot>.md`) y hallazgos (`inbox-bots.md`) en modo solo añadir (*append-only*), sincronizada con Obsidian y respaldada en las copias 3-2-1.
- **Comunicación Bot-a-Bot (en chat grupal con `@menciones`):**
  - `Kino` <-> `Pulse` (disco lleno, contenedor caído).
  - `Pulse` <-> `Aegis` (pico anómalo de red/CPU).
  - `Forge` <-> `Aegis` (revisión de seguridad obligatoria antes de proponer cambios).
  - Todos -> `Sophia` (síntesis, conflicto o propuesta al dueño).
  - **Límite anti-bucle:** máximo 2 saltos por petición; en salas de grupo responde solo el bot mencionado.
- **Subagentes efímeros:** solo `Sophia`, `Aegis` y `Forge` pueden lanzar hasta 3 subagentes en paralelo, siempre en **L0/L1 (solo lectura)** y con modelo rápido/gratuito. `Pulse` y `Kino` trabajan en modo directo sin subagentes.

## 3. Escala de privilegios (L0 a L4)

| Nivel | Roles | Permitido | Prohibido |
|---|---|---|---|
| **L0** | Bot por defecto / Subagentes | Lectura de `/cerebro:ro`, `/homelab-repo:ro`, borradores en `/workspace` | Red externa, APIs, credenciales, host |
| **L1** | `Aegis`, `Pulse`, `Kino` | Lectura operativa acotada a su dominio | Modificar configs, reiniciar, borrar, `Acceso total`, credenciales ajenas |
| **L2** | `Sophia`, `Forge` | Planificar, delegar, escribir parches en `/workspace`, proponer acciones L3 | `sudo`, `docker.sock`, `git push` directo a `main` |
| **L3** | `Sophia` + aprobación TOTP del dueño | Verbos fijos de lista blanca (reiniciar contenedor concreto, borrar cuarentena, WoL `despertar-pc`) | Cualquier comando arbitrario |
| **L4** | Solo `<USUARIO_ADMIN>` | `sudo`, SSH, UFW, red, discos, drivers, arranque, pagos, secretos | Nunca se delega |

## 4. Cuatro capas de cómputo

1. **Capa 0 — GPU local del servidor (4 GB VRAM, 24/7, 0 EUR):** oído/voz (`stacks/voz-local`: Faster-Whisper `small int8` + Piper CPU), cuarentena local (`ia-local` con Qwen 3B/4B) y fallback offline.
   - Candidatos Qwen 3B/4B *cyber/abliterated* en GGUF (`Q4_K_M`, 2-2,6 GB VRAM): `sillykiwi/Qwen3-4B-Cybersecurity-Heretic-16bit-Q4_K_M-GGUF`, `Voidreaper2026/qwen3-4b-cybersec-GGUF`, `ferhatcil/Cybersecurity-LLM-Qwen2.5-3B-GGUF`.
2. **Capa 1 — OpenCode Free (`DeepSeek V4.1 Flash`) + OpenCode Go:** especialistas 24/7 (`Pulse`, `Kino`, `Aegis`, `Forge`) y subagentes paralelos.
3. **Capa 2 — Orquestador principal (Antigravity `Neon Medium`):** asignado a `Sophia` bajo demanda del dueño para dirigir y desplegar especialistas.
4. **Capa 3 — Escalado local al PC principal vía WoL (L3):** disponible solo para `Sophia`, `Aegis` y `Kino` previa aprobación del dueño para tareas largas de alto volumen de tokens o análisis de ciberseguridad local sobre Tintero (`:8085` vía Tailscale).

## 5. Disparadores (Triggers) y alertas en tiempo real

- **Telemetría solo lectura (`/homelab-estado:ro`):** `stacks/estado/generar-snapshot.py` (timer `systemd` cada 5 min, 0 tokens) vuelca CPU, RAM, swap, discos, temperaturas, GPU, Docker, Fail2ban, Wazuh (`/var/lib/homelab-wazuh/resultado.json`), Suricata (`/var/lib/homelab-suricata/resultado.json`) y ClamAV (`/var/lib/homelab-antivirus/resultado.json`).
- **Alertas súbitas (flujo lineal de 2 turnos, cooldown 30 min):** solo ante una anomalía real (Wazuh grave **nueva**, Suricata gravedad 1 nueva, pico Fail2ban, contenedor `unhealthy`, RAM < 1,5 GiB, disco >= 88 % o temp >= 85 C) se dispara el webhook siguiendo `Webhook -> Pulse/Aegis (diagnostica y propone) -> Sophia (valida riesgos/rollback y abre tarjeta al dueño) -> FIN`.
  - **Enlace:** crear en Nuphos dos triggers webhook desde el chat privado de cada bot (`Alerta seguridad homelab` en `Aegis` y `Alerta rendimiento homelab` en `Pulse`, con `minIntervalSeconds: 1800`) y ejecutar `sudo bash stacks/nuphos/configurar-webhooks.sh`. El script escribe `/etc/homelab/nuphos-webhooks.env` (`root:root`, `600`) con `WEBHOOK_AEGIS_URL`, `WEBHOOK_AEGIS_SECRET`, `WEBHOOK_PULSE_URL` y `WEBHOOK_PULSE_SECRET`. Obsoleto desde el 2026-12-17: Nuphos está suspendido y `generar-snapshot.py` ya no envía webhooks a Nuphos; avisa por Telegram/Discord local.
  - **Anti-repetición:** `generar-snapshot.py` guarda en `alert-state.json` la última tanda grave de Wazuh y la última alerta gravedad 1 de Suricata ya procesada, y no reenvía las alertas históricas de 24 h; solo avisa de alertas nuevas.
- **Informes programados:**
  - `Pulse`: diario a las 09:00 (`Europe/Madrid`) comparando `/homelab-estado/snapshot.json` con `/cerebro-rw/pulse.md`.
  - `Aegis`: semanal los domingos a las 20:00 (`Europe/Madrid`) revisando `/homelab-estado/snapshot.json` y `/cerebro/wiki/hot.md`.
  - Resto de bots: sin disparadores automáticos (solo bajo demanda).
