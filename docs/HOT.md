# Estado actual (caché rápida)

> **Última actualización:** 2026-12-09. Resumen corto para arrancar rápido cada sesión; el histórico completo está en [`PROGRESO.md`](PROGRESO.md).

## Foco actual
- **Vuelta a ADR 0002 (sin `sudo` para `homelab-agent`):** se sustituye [ADR 0028](decisiones/0028-sudo-para-antigravity.md); el agente prepara scripts revisables y el dueño los ejecuta.
- **Fase 5.0 completada:** dominio `<DOMINIO>` en Cloudflare + Caddy `2.11` (DNS-01 comodín `*.<DOMINIO>`). Panel propio en `https://homelab.<DOMINIO>` (login en 2 pasos con TOTP), Vaultwarden en `https://vault.<DOMINIO>`, y resto de servicios por HTTPS sin VPN en casa y con Tailscale fuera.
- **Calidad documental:** verificador determinista sin IA en [`scripts/verificar-docs.py`](../scripts/verificar-docs.py).
- **Siguiente paso grande:** Fase 7 — IA local en la RTX 3050 (4 GB VRAM, CDI ya listo en [ADR 0029](decisiones/0029-nvidia-solo-para-computo.md)), empezando por `gemma3:4b` y comparando *tool calling* con `Nemotron-3.5-Bolt-E4B`, más aprobación externa con TOTP sin dar `sudo` al agente.

## Cambios recientes (2026-12-09)
- **Caddy + `<DOMINIO>`:** certificado comodín por DNS-01, panel propio movido a `127.0.0.1:8800`, login en 2 pasos (usuario/clave → TOTP), stats por subdominio, Contenedores y Tareas al final con vista móvil en tarjetas.
- **Horarios nocturnos (2026-12-09):** restic `04:15`, base AISENS `05:30`, ClamAV `06:00` (con `CPUQuota=60%` para evitar picos de 85 °C) y actualizador `06:45`.
- **Obsidian LiveSync y cerebro central:** PC e iPhone sincronizando en tiempo real contra `https://obsidian.<DOMINIO>` (cifrado E2E), y cerebro privado compartido en `/srv/datos/archivos/cerebro` (`/home/homelab-agent/cerebro`) montado en Syncthing con ACL exclusiva (sin acceso a `/srv/datos/archivos/pc`).
- **Vaultwarden:** cuenta recreada con contraseña maestra nueva e importación desde Bitwarden; funcionando en PC e iPhone en `https://vault.<DOMINIO>`.
- **Suricata y Telegram:** añadido `tailscale0`, desactivado `emerging-games.rules` y ruido local, y silenciado temporalmente el envío inmediato a Telegram hasta practicar con Suricata.
- **Claude Code retirado:** desinstalado del servidor y limpiado del menú `ia`.
- **GPU NVIDIA CDI:** `nvidia-container-toolkit-base` `1.20.2-1` instalado y probado en contenedor aislado.
- **Red y AdGuard:** *AdGuard DNS Popup Hosts filter* activa y **Spamhaus DROP** (`inet homelab_spamhaus`) instalado con actualización diaria a las 06:15.

## Pendientes inmediatos
- **Dueño (PC / móvil):** verificar en Syncthing del PC que las 3 carpetas siguen en *Enviar solamente*, añadir Tailscale y LiveSync al iPad, y en unos días borrar la cuenta de Bitwarden en la nube y `/srv/vaultwarden/datos.bak-20261208`.
- **En persona:** prueba de reinicio completo (Caddy, panel, Moonlight y contenedores), prueba de cargador desenchufado (1.4) y arranque sin disco de datos (1.5).
- **Decisiones cerradas (no reabrir):** sin compra de hardware, sin tapa cerrada, sin copia fuera de casa por ahora, sin pantalla de bloqueo ni apagado de pantalla, Velociraptor aparcado por ahora.

## Ramas abiertas
- En `~/homelab-agy`: `feat/caddy-dominio-5-0` (cambios al día con `/opt/homelab`).
- En GitHub: PR #1 (`docs/ideas-ia-local-y-kali`, del antiguo agente del PC) pendiente de decisión del dueño (cerrar o rebasar).
