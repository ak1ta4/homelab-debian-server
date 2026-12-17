# Estado actual (caché rápida)

> **Última actualización:** 2026-12-17. Resumen corto para arrancar rápido cada sesión; el histórico completo está en [`PROGRESO.md`](PROGRESO.md).

## Foco actual
- **Orca Remote Server (2026-12-17):** cockpit principal de agentes en el homelab. Headless v1.4.312 en `/opt/orca-server` (usuario `orca` sin `sudo` ni `docker.sock`, `ORCA_TERMINAL_MEMORY_MAX=4G`, LAN/tailnet `:6768`), OpenCode 2 v2.5.1 y `agy`, OpenCode Go, repos en `~/proyectos/` por SSH con `gh`, Cerebro en `/srv/datos/archivos/cerebro` (lectura y escritura solo en `raw/t3`). 4 bots DeepSeek en `Homelab HQ`: `Sophia` (`deepseek-v4.1-flash-fast`) y `Aegis`, `Pulse` y `Kino` (`deepseek-v4.1-flash`), sin ejecutar cambios en el servidor. Guía: [`docs/07-ia-local/03-orca-servidor-y-flujo.md`](07-ia-local/03-orca-servidor-y-flujo.md).
- **Nuphos suspendido (2026-12-17):** 5 contenedores parados (`restart=no`), datos y volúmenes intactos; se conserva hasta validar avisos locales y una semana de uso de Orca. La guía queda como referencia: [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](07-ia-local/02-orquestacion-nuphos-y-voz.md).
- **Alertas locales y automatizaciones Orca:** `stacks/estado/generar-snapshot.py` (commit `84c03ab`) avisa anomalías por Telegram/Discord local leyendo `/etc/homelab/avisos/avisos.conf`, sin depender de Nuphos; instalado y verificado en el servidor el 2026-12-17. En Orca, 4 automatizaciones con precheck `precheck-anomalias.py` (`rendimiento` y `seguridad`): alertas cada 5 min e informes diario/semanal; sin anomalías nuevas el precheck sale con 1 y Orca se salta la ejecución sin gastar tokens.
- **Aegis y Pulse con Wazuh y ClamAV:** el snapshot expone `seguridad_y_tareas.wazuh` y `seguridad_y_tareas.antivirus`; las anomalías de Wazuh/ClamAV (`wazuh_caido`, `wazuh_agente`, `wazuh_contenedores`, `antivirus_infeccion`, `antivirus_error`, `antivirus_firmas`, `antivirus_parado`) despiertan a Aegis/Pulse vía precheck, y sus `SOUL.md` en Orca obligan a revisar ambos. Pendiente probar un turno real de Aegis/Pulse con el snapshot nuevo.
- **Papelera con vaciado a 14 días:** `homelab-vaciar-papelera.timer` activo (diario 04:30) borra lo que tenga más de 14 días en `/srv/datos/papelera`; los 580 MiB de restos de `/tmp` se movieron a `/srv/datos/papelera/20261217-035710/`.
- **Motor de voz local (`stacks/voz-local/`) — aparcado para futuro lejano:** build arreglado con Python 3.11; `voz-api` había quedado unhealthy sin diagnosticar y `voz-discord` sin arrancar; no se despliega por ahora. Proyecto independiente de Orca y Nuphos.
- **Sigue vigente:** Fase 5.0 con dominio `<DOMINIO>` en Cloudflare + Caddy `2.11` (DNS-01 comodín `*.<DOMINIO>`), panel propio, Vaultwarden y Obsidian LiveSync; T3 Code sustituido por Orca; ADR 0002 sin `sudo` para `homelab-agent`/`orca`.

## Cambios recientes (2026-12-17)
- **Nuphos fuera de servicio:** 5 contenedores parados y `restart=no`, sin borrar volúmenes; libera ~1,1 GiB reales. `/` al 67 % (145 GB libres) y `/srv/datos` al 22 %.
- **Limpieza:** 580 MiB de restos de `/tmp` movidos a la papelera y timer diario de vaciado a 14 días.
- **Orca:** servidor headless, permisos Manual/Ask, proyectos clonados desde GitHub por SSH (`gh` 2.108.0 instalado en `~/.local/bin`), 4 bots y grupo `Homelab HQ`, y 4 automatizaciones con precheck.
- **Alertas locales y snapshot:** `stacks/estado/` fuera de Nuphos; `generar-snapshot.py` instalado y verificado en el servidor, con bloque `antivirus` (ClamAV) y anomalías de Wazuh/ClamAV.
- **Voz local:** aparcada; no se toca nada de Orca/Nuphos para ella.

## Pendientes inmediatos
- **Seguridad inmediata:** cerrar SSH temporal (`99-qwen-temp.conf`) de `homelab-agent` cuando Qwen4 Cyber acabe la auditoría y aplicar los hallazgos.
- **Webhooks automáticos de alertas (suspendidos con Nuphos):** no crear triggers ni ejecutar `configurar-webhooks.sh` mientras Nuphos siga parado; los avisos locales por Telegram/Discord ya funcionan sin Nuphos. Confirmar un aviso real con anomalía.
- **Nuphos:** mantener parado y retirar cuando los avisos locales y una semana de uso de Orca lo confirmen; conservar notas en `/srv/datos/archivos/cerebro/agentes` y el repo.
- **Orca:** probar una tarea real de código en worktree (`OpenCode 2`, Chat), probar un turno real de Aegis/Pulse con el snapshot nuevo, configurar `gh auth login` si se quieren PR/issues y revisar `Look around`/`Memory upkeep` en los bots.
- **Kino / biblioteca:** propuesto volcado de solo lectura `/var/lib/homelab-estado/biblioteca.json` (Radarr, Sonarr, qBittorrent, Prowlarr, Jellyfin, Seerr); pendiente de aprobación del dueño.
- **Fase 6 (copias 3-2-1):** configurar copia externa fuera de casa (*off-site* de solo añadir con `restic`) y simulacro de restauración.
- **Fase 7 (aprobación L3 sin `sudo` + WoL):** ayudante root de verbos fijos con TOTP (`despertar-pc` para escalado local a Tintero + `Qwen4-35B-A3B-Cyber` vía Tailscale) y activar Antigravity (`Neon Medium`) en `Sophia` cuando el dueño decida.
- **Voz local (aparcada):** no desplegar `stacks/voz-local/` mientras siga aparcada; retomarla como proyecto aparte cuando el dueño quiera: diagnosticar `voz-api`, rellenar secretos de Discord y probar `!entrar`/`!salir`.
