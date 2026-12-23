# Decisiones (ADR)

Cada decisión importante tiene un documento corto con su **contexto**, las **opciones** consideradas, la **decisión** y sus **consecuencias**. Si una decisión cambia, se escribe un ADR nuevo que la sustituye, y el antiguo se marca como reemplazado.

| ADR | Decisión | Estado |
|---|---|---|
| [0001](0001-sin-cifrado-de-disco.md) | No cifrar los discos ni reinstalar Debian | Aceptada |
| [0002](0002-permisos-del-agente-de-ia.md) | Agente de IA en una cuenta sin privilegios, sin sandbox por ahora | Aceptada |
| [0003](0003-ssh-clave-totp-fail2ban.md) | SSH de emergencia con clave + TOTP y Fail2ban, sin cambiar el puerto | Aceptada |
| [0004](0004-tapar-ssh-del-router.md) | Tapar el SSH del router con un reenvío a una IP sin uso | Aceptada |
| [0005](0005-gitleaks-local-y-en-github.md) | gitleaks con configuración de root fuera del repositorio y workflow propio | Aceptada |
| [0006](0006-reinicio-e-inicio-de-sesion-automaticos.md) | Reinicio automático tras actualizar e inicio de sesión automático con bloqueo | Aceptada |
| [0007](0007-filtro-de-salida-del-agente.md) | Filtro de salida del agente: sin LAN ni servicios locales, solo DNS y HTTPS | Aceptada |
| [0008](0008-docker-y-ufw.md) | Docker publica por defecto solo en el propio equipo; lo de la LAN, a propósito | Aceptada |
| [0009](0009-tailscale.md) | Acceso desde fuera con Tailscale, sin tocar el router | Aceptada |
| [0010](0010-dns-de-casa-con-adguard.md) | DNS de casa y de la tailnet con AdGuard, con respaldo público en casa | Aceptada |
| [0011](0011-nube-con-syncthing-y-samba.md) | Nube con Syncthing del PC al servidor y Samba (espejo de solo lectura) | Aceptada |
| [0012](0012-fotos-con-immich.md) | Fotos con Immich sin root, IA en CPU y las fotos del PC en solo lectura | Aceptada |
| [0013](0013-panel-con-homepage.md) | Panel con Homepage sin socket de Docker y nombre `homelab.home.arpa` en AdGuard | Aceptada |
| [0014](0014-beszel-y-dozzle.md) | Beszel con el agente fuera de Docker y Dozzle tras un proxy de solo lectura | Aceptada |
| [0015](0015-usuario-servercat.md) | Usuario `servercat` sin TOTP, solo desde casa y la tailnet, para el widget del iPhone | Aceptada |
| [0016](0016-instrucciones-comunes-agents-md.md) | Instrucciones comunes para varios agentes en `AGENTS.md`, importado por `CLAUDE.md` | Aceptada |
| [0017](0017-avisos-por-telegram.md) | Avisos por Telegram con un bot propio, sin IA, y latido vacío de Beszel a Healthchecks.io | Aceptada |
| [0018](0018-contenedores-que-se-actualizan-solos.md) | Contenedores que se actualizan solos con un script propio, con copia, comprobación y vuelta atrás (no Dockhand) | Aceptada |
| [0019](0019-copias-locales-con-restic.md) | Copias locales con restic, cada disco con la copia del otro; la de fuera, más adelante | Aceptada |
| [0020](0020-integridad-con-aide.md) | Integridad de archivos con AIDE cada día; sin rkhunter ni logwatch | Aceptada |
| [0021](0021-catalogo-y-descargas.md) | Catálogo y descargas con Prowlarr, Radarr, Sonarr y qBittorrent, sin VPN ni puertos; sin indexadores de serie | En pausa |
| [0022](0022-deteccion-con-suricata-y-wazuh.md) | Detección con Suricata 8 y Wazuh de un solo nodo, solo detectar y sin nada expuesto | Aceptada |
| [0023](0023-panel-propio.md) | Panel propio, con acciones de lista cerrada y un ayudante con root aparte | Aceptada |
| [0024](0024-vaultwarden-por-tailscale-serve.md) | Vaultwarden en el servidor, solo por la tailnet con Tailscale Serve | Actualizada (Caddy en 5.0) |
| [0025](0025-obsidian-con-livesync.md) | Notas de Obsidian con LiveSync y CouchDB, solo por la tailnet | Aceptada |
| [0026](0026-nodo-de-salida-por-dispositivo.md) | El servidor como nodo de salida de Tailscale, dispositivo a dispositivo | Aceptada, en prueba |
| [0028](0028-sudo-para-antigravity.md) | `sudo` sin contraseña para Antigravity, hasta que el dueño lo quite | Sustituida (vuelta a 0002) |
| [0029](0029-nvidia-solo-para-computo.md) | RTX 3050 solo para cómputo en contenedores mediante CDI | Aceptada |
| [0030](0030-sudo-para-orca-y-homelab-agent.md) | `sudo` completo para `orca` y `sudo` temporal de `homelab-agent` | Aceptada (19 y 21-dic) |

**Pendientes, en su fase:**
- Conexión directa, Peer Relay o DERP.
- LiveSync.
- Caddy con DNS-01.
- `network_mode: host`.
- `rest-server` en modo `append-only`.
- Moshi con Mosh frente a SSH con tmux.
