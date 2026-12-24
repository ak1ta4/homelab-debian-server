# Fase 7.2 (histórico): Nuphos eliminado y voz local aparcada

> **Estado (2026-12-24): Nuphos eliminado; `stacks/voz-local` aparcado como proyecto aparte.** El cockpit principal es **Orca Remote Server** ([guía](03-orca-servidor-y-flujo.md)). Esta página solo conserva un resumen histórico breve.

## 1. Nuphos (eliminado el 2026-12-24)

Se desplegó en la Fase 7.2 como workspace multi-agente self-hosted con cinco contenedores (`mongo`, `redis`, `rustfs`, `backend` y `runtime`) y cinco bots de prueba (`Sophia`, `Aegis`, `Pulse`, `Kino` y `Forge`). Se suspendió el 2026-12-17 al pasar el trabajo a Orca y se eliminó por completo el 2026-12-24:

- borrados los 5 contenedores, 6 volúmenes, imágenes propias, `/opt/nuphos-src` y `nuphos-webhooks.env`;
- retirados `stacks/nuphos/` del repositorio y los subdominios de Caddy;
- sin rastros en Docker; no queda ningún pendiente ni plan de reactivación.

La memoria de trabajo de aquellos bots sigue en `/srv/datos/archivos/cerebro/agentes/` como histórico, y el detalle de la etapa está en [`docs/PROGRESO.md`](../PROGRESO.md) (sesiones del 2026-12-15/16 y 2026-12-17) y en Cerebro `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md`.

## 2. Voz local (`stacks/voz-local/`, aparcada)

Como proyecto aparte, sin relación con Nuphos, se conserva [`stacks/voz-local/`](../../stacks/voz-local/README.md) sin desplegar: `faster-whisper` en la RTX 3050 + `piper-tts` en CPU (`127.0.0.1:8120`) y un puente de canal de voz de Discord (`!entrar` / `!salir`). Su estado y endurecimiento están en el README del stack; retomarlo es una tarea futura independiente.

## 3. Fase 7 y aprobaciones

La aprobación externa por TOTP con ayudante root de verbos fijos (incluido el de `despertar-pc`) quedó **descartada** el 2026-12-24: el homelab va con bots de Orca. El TOTP se conserva para el SSH y el login del panel propio. Los detalles de la decisión están en Cerebro `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md`.

## Referencias

- [Orca Remote Server y flujo de trabajo](03-orca-servidor-y-flujo.md)
- [Arch Linux en el PC principal](04-arch-pc-y-ecosistema.md)
- [Voz local](../../stacks/voz-local/README.md)
- [`docs/PROGRESO.md`](../PROGRESO.md)
