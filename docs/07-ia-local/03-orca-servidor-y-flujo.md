# Orca en el homelab: red, flujo de trabajo y actualizaciones

> **Estado:** 2026-12-27. Orca Remote Server está en `1.4.323` (actualizado automáticamente el 2026-12-26 a las 04:00). Sustituye a T3 Code como cockpit principal de agentes (T3 Code permanece suspendido temporalmente desde el 2026-12-24). Nuphos fue eliminado por completo el 2026-12-24 y `stacks/voz-local` sigue aparcado como proyecto aparte. El PC principal corre Arch Linux con Hyprland/Quickshell; ver [guía de Arch](04-arch-pc-y-ecosistema.md). Los detalles de código y configuración viven en Cerebro `raw/t3/2026-12-23-*.md`, `raw/t3/2026-12-24-*.md` y `raw/t3/2026-12-27-homelab-swarm-updates-fixes.md`.

## 1. Resumen

- **Orca Remote Server:** servicio systemd en `/opt/orca-server`, usuario `orca`, puerto `6768` escuchando en LAN y tailnet. UFW solo permite `<RED_LAN>` y `tailscale0`; el router no reenvía puertos. `orca` tiene `sudo` completo desde el 2026-12-19 y no está en el grupo `docker` ([ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md)).
- **Versión y copias:** `orca 1.4.323` (autoactualizado el 2026-12-26 a las 04:00 desde `1.4.322`). El proceso antiguo de `.orca-remote` (runtime 1.4.313) quedó fuera; ahora corre el runtime embebido de `/opt/orca-server`. `orca-server.service` activo, puerto `6768` escuchando y `orca status` en `ready`.
- **Clientes:** Orca Desktop en el PC (Arch Linux y, en el arranque de Windows, Orca Desktop), Orca Mobile en iPad/iPhone y Orca local en Arch por LAN (`<IP_SERVIDOR>:6768`) y fuera de casa por Tailscale (`<IP_TAILSCALE_SERVIDOR>:6768`).
- **Proyectos:** repos clonados en `/home/orca/proyectos/` (por SSH) y tareas de código en worktrees aislados desde `origin/main` con agente OpenCode 2 en modo Chat. `gh` en `/home/orca/.local/bin/gh` con clave SSH de `orca` para `git push` y PRs.
- **Cerebro:** `/srv/datos/archivos/cerebro` (lectura para `orca` y escritura solo en `raw/t3`), sincronizado con Obsidian del PC/iPhone, Arch (`/home/<USUARIO_ARCH>/Cerebro`) y Windows (`C:\Cerebro`). Las reglas globales de OpenCode están en `/home/orca/.config/opencode/AGENTS.md`.
- **Bots de Orca en `Homelab HQ` (Gemini):** 6 bots: `Sophia` (coordinadora), `Aegis` (seguridad), `Pulse` (rendimiento), `Kino` (multimedia) y `rym` en `antigravity`; `Gwen` en `pi`. Las 4 automatizaciones de Sophia en `Homelab HQ` (aviso de actualizaciones, estado de actualizaciones, informe diario y escalado grave — esta última deshabilitada) fueron reapuntadas al nuevo grupo de Gemini; los recordatorios de fin de semana del SSD siguen en Home Chat. No ejecutan cambios arbitrarios en el servidor; las alertas y propuestas pasan por Sophia y el dueño.
- **Nuphos (histórico):** eliminado el 2026-12-24 (contenedores y volúmenes borrados, igual que `/opt/nuphos-src` y `nuphos-webhooks.env`). La papelera de limpieza está en `/srv/datos/papelera` con vaciado automático a los 14 días.

## 2. Diagrama de red

```mermaid
flowchart TB
    INET["Internet"]
    ROUTER["Router HGU<br/>&lt;IP_ROUTER&gt; · DHCP/DNS"]
    TS["Tailscale tailnet<br/>rango 100.x · &lt;NOMBRE_TAILNET&gt;"]

    subgraph CASA["Casa · LAN &lt;RED_LAN&gt;"]
        ARCH["PC principal · Arch Linux / CachyOS<br/>usuario &lt;USUARIO_ARCH&gt; · &lt;IP_PC&gt;<br/>Tailscale &lt;IP_TAILSCALE_PC&gt;<br/>Hyprland + Quickshell · Yazi/Thunar/Rofi<br/>Tintero :8085 (qwen4-cyber) · Pi · Gwen/Orca local<br/>Cerebro en /home/&lt;USUARIO_ARCH&gt;/Cerebro<br/>Samba: pc (ro) · subidas/peliculas (rw)<br/>WoL (enp7s0) · GRUB"]
        IPAD["iPad / iPhone<br/>Orca Mobile · Caddy HTTPS · SMB"]
        UFW["UFW + nftables + Tailscale"]
        CADDY["Caddy HTTPS :443<br/>panel · Jellyfin · Immich · etc."]
        ORCA["Orca Remote Server 1.4.323 :6768<br/>orca-server.service · usuario orca"]
        SAMBA["Samba SMB :445<br/>pc (ro) · subidas (rw) · peliculas (rw)"]
        SSH["SSH :22<br/>solo sshusers · clave + TOTP"]
        SNAP["homelab-estado-snapshot.timer<br/>cada 5 min · generar-snapshot.py"]
        AVISOS["homelab-avisos<br/>Telegram / Discord local"]
    end

    subgraph SERVER["Servidor homelab · Debian 13 · &lt;IP_SERVIDOR&gt; · Tailscale &lt;IP_TAILSCALE_SERVIDOR&gt;"]
        subgraph DOCKER["Docker"]
            WEB["Web e infra<br/>panel · Vaultwarden · LiveSync · Homepage"]
            MEDIA["Multimedia<br/>Jellyfin · Seerr · Radarr · Sonarr · Prowlarr · qBittorrent"]
            IMMICH["Immich<br/>server · ML · postgres · redis · albumes"]
            SEG["Seguridad y monitorización<br/>Wazuh · Suricata · Beszel · Dozzle · ClamAV"]
            DATA["Datos / red<br/>Syncthing · AdGuard · Caddy · etc."]
        end
        DISKS["Discos<br/>/ NVMe · /srv/datos Btrfs<br/>cerebro · pc · Videos · immich · snapshots · papelera"]
        ESTADO["/var/lib/homelab-estado/snapshot.json"]
        CEREBRO["/srv/datos/archivos/cerebro<br/>wiki/ · raw/ · agentes/"]
        ORCAPATHS["Accesos de orca<br/>/home/orca/proyectos (git)<br/>Cerebro lectura + raw/t3 escritura<br/>snapshot.json solo lectura<br/>/home/orca/bin/orca-update.py"]
        TIMERS["Timers de actualización<br/>orca-update-check 15 min<br/>orca-update-nightly 04:00<br/>homelab-apt-nightly 04:30<br/>homelab-actualizador 06:45"]
    end

    INET --> ROUTER
    INET --> TS
    ROUTER --> ARCH
    ROUTER --> IPAD
    TS --> ARCH
    TS --> IPAD
    ARCH --> UFW
    IPAD --> UFW
    UFW --> CADDY
    UFW --> ORCA
    UFW --> SAMBA
    UFW --> SSH
    ARCH -->|"SMB3 :445"| SAMBA
    ARCH -->|"Syncthing cerebro"| DATA
    ORCA -->|"Tintero por LAN :8085"| ARCH
    CADDY --> WEB
    CADDY --> MEDIA
    CADDY --> IMMICH
    CADDY --> SEG
    CADDY --> DATA
    SNAP --> ESTADO
    SNAP --> AVISOS
    ESTADO --> ORCA
    ORCA --> ORCAPATHS
    TIMERS --> ORCAPATHS
    ORCAPATHS --> CEREBRO
    ORCAPATHS --> DISKS
```

## 3. Flujograma de trabajo

```mermaid
flowchart TD
    INICIO["¿Qué quiero hacer?"]

    INICIO -->|"Tocar código de un repo"| PROY["Elegir host homelab<br/>Proyecto: homelab-debian-server"]
    PROY --> WT["Crear worktree<br/>desde origin/main<br/>Nueva rama (no main)"]
    WT --> AGENTE["Elegir agente: OpenCode 2<br/>Abrir como Chat"]
    AGENTE --> PROMPT["Escribir la tarea en la pestaña del agente"]
    PROMPT --> LEER["El agente lee:<br/>AGENTS.md del repo<br/>docs/agentes/metodo.md<br/>docs/HOT.md<br/>Cerebro: wiki/hot.md -> index.md"]
    LEER --> EDITAR["Editar en el worktree<br/>(rama aislada)"]
    EDITAR --> DIFF["Revisar diff / archivos"]
    DIFF --> OK{"¿Convence?"}
    OK -->|"No"| EDITAR
    OK -->|"Sí"| COMMIT["Commit / push / PR<br/>(git SSH + gh)"]
    COMMIT --> FIN1["FIN · cerrar o eliminar worktree"]

    INICIO -->|"Preguntar estado o contexto"| BOT["Bot Asistente / Sophia<br/>o @mención en Homelab HQ"]
    BOT --> CEREBRO["Leer Cerebro<br/>wiki/hot.md -> index.md<br/>páginas necesarias"]
    CEREBRO --> RESP["Respuesta corta<br/>propuesta sin tocar el servidor"]
    RESP --> FIN2["FIN"]

    INICIO -->|"Vigilancia automática"| SNAP["generar-snapshot.py<br/>cada 5 min · 0 tokens"]
    SNAP --> PRECHECK{"Precheck<br/>¿anomalía NUEVA?"}
    PRECHECK -->|"No"| SKIP["skipped_precheck<br/>0 tokens"]
    PRECHECK -->|"Sí"| BOT2["Despierta Pulse o Aegis"]
    BOT2 --> HANDOFF["Handoff SIEMPRE a Sophia<br/>evidencia + opciones<br/>sin cerrar en silencio"]
    HANDOFF --> INFORME["Diagnóstico + aviso en Homelab HQ<br/>y nota nueva en raw/t3"]
    INFORME --> FIN3["FIN"]

    INICIO -->|"Trabajo programado"| AUTO["Automatizaciones Orca<br/>Pulse diario 09:00<br/>Aegis semanal domingo 20:00<br/>Sophia estado updates 08:10"]
    AUTO --> INFORME

    INICIO -->|"Actualizaciones"| UPD["orca-update.py check 15 min<br/>avisos Sophia con precheck<br/>Orca 04:00 · APT 04:30 · Docker 06:45<br/>estado diario 08:10"]
    UPD --> CEREBRO
```

## 4. Bots y automatizaciones

- **Grupo `Homelab HQ`:** `Sophia` coordina; `Aegis` vigila seguridad; `Pulse` vigila rendimiento; `Kino` multimedia; `rym` y `Gwen` completan el equipo. En grupo solo responde el mencionado y, sin mención, Sophia; sin ping-pong.
- **Alertas de Pulse y Aegis:** cada 5 minutos, con precheck `~/bin/precheck-anomalias.py` (`rendimiento` y `seguridad`). Si no hay anomalía nueva, sale con 1 y Orca se salta la ejecución (`skipped_precheck`, 0 tokens).
- **Precheck ampliado (actualizado el 2026-12-24):** además de las anomalías del snapshot, añade umbrales de rendimiento: RAM disponible < 3500 MiB, RAM usada >= 12000 MiB, swap >= 6144 MiB, temperatura >= 80 °C, GPU >= 75 °C, load >= 8 y disco >= 85 %. Escribe el detalle en `~/.local/state/pulse-alertas-activas.json`.
- **Handoff siempre a Sophia:** las automatizaciones `Pulse: alertas rendimiento` y `Aegis: alertas seguridad` leen la evidencia y pasan SIEMPRE handoff a Sophia para que coordine y avise en `Homelab HQ`; no cierran en silencio ni dejan la alerta solo en su chat.
- **Informes:** `Pulse: informe diario` a las 09:00 y `Aegis: informe semanal` los domingos a las 20:00 (Europe/Madrid). `Sophia: estado de actualizaciones` se publica a diario a las 08:10 con el resumen de Orca, APT, Docker y Arch.
- **Avisos locales:** `stacks/estado/generar-snapshot.py` sigue avisando por Telegram/Discord sin depender de los bots; el precheck de Orca solo decide si despierta a un bot.

## 5. Autoactualizaciones y avisos

- **`/home/orca/bin/orca-update.py`:**
  - `check` consulta GitHub (`stablyai/orca`), guarda el estado en `/home/orca/.local/state/orca-update-state.json` y amplía los pendientes de APT, Docker (resultado del actualizador) y Arch por SSH (`pacman -Qu` si el alias `arch` responde).
  - `update` descarga el release con verificación SHA-256, hace copia de `/opt/orca-server`, para el servicio, instala, arranca, verifica la versión y vuelve atrás si falla.
  - `status` resume pendientes de Orca, APT, Docker y Arch.
- **Timers del sistema:**
  - `orca-update-check.timer`: cada 15 minutos (`orca-update.py check`).
  - `orca-update-nightly.timer`: diario a las 04:00 Europe/Madrid (`orca-update.py update`).
  - `homelab-apt-nightly.timer`: diario a las 04:30 Europe/Madrid (`/usr/local/sbin/homelab-apt-nightly.sh`, `apt-get update` + `dist-upgrade` + `autoremove`/`autoclean`, log en `/var/log/homelab-apt-nightly.log`). Si cambian paquetes de Docker o Dozzle no da 200 en `http://127.0.0.1:8080/healthcheck`, reinicia `dozzle_proxy` y, si hace falta, `dozzle`; aplicado y validado el 2026-12-24 (PR #3, `3edaa24`).
  - `homelab-actualizador.timer`: diario a las 06:45 (Docker). En el servidor y en el repo `DIAS_MINIMOS = 0` desde el 2026-12-23; solo actualiza los servicios listados en `SERVICIOS` (ver [guía del actualizador](../05-servicios/02-actualizador.md)).
- **Avisos de actualizaciones en Orca:** `Sophia: aviso actualizacion Orca` cada 15 minutos con precheck `~/bin/precheck-orca-update.py`; avisa una vez por versión nueva o cambio en el conjunto de pendientes y, si es Orca, pregunta si actualizar ahora o a las 04:00. El SOUL de Sophia está actualizado para vigilar las actualizaciones.
- **Estado al 2026-12-27:** Orca al día en `1.4.323` (auto 2026-12-26 04:00); bots migrados a Gemini (`5` en `antigravity` + `Gwen` en `pi`) y nuevo grupo `Homelab HQ` en Gemini. Homepage en `v2.11.0`, Immich en `v4.0.1` (`immich-albumes 3.0.0`, PG 14.19 con migración a PG 19 recomendada antes de v5), `actualizador.py` con `ImagenNoPublicada` → `sin cambios`, Suricata con `2018918` desactivado (`53683` reglas) y endurecimiento CIS conservador aplicado. Detalle en Cerebro `raw/t3/2026-12-27-homelab-swarm-updates-fixes.md`.

## 6. Arch Linux, Tintero y Cerebro

El PC principal es un nodo más del flujo: corre Arch Linux/CachyOS con Hyprland y Quickshell, Tintero (`qwen4-cyber`) en `:8085`, Pi y Gwen/Orca local, Syncthing de Cerebro en `/home/<USUARIO_ARCH>/Cerebro`, Samba (pc en solo lectura; subidas y peliculas con escritura) y SSH en ambos sentidos. Desde el homelab, `opencode.json` y `models.json` usan Tintero por LAN en `http://<IP_PC>:8085/v1`. Detalles, credenciales sin secretos y pendientes reales (Arch -> Windows, SSH por Tailscale `arch-ts`, Gwen local, WoL móvil/IA y docs de Cerebro) en la [guía de Arch](04-arch-pc-y-ecosistema.md).

**Cerebro es la fuente de verdad:** `wiki/hot.md` -> `wiki/index.md` -> páginas concretas. No se edita `raw/` antiguo; las notas nuevas van a `raw/t3/`. Los detalles de esta actualización están en:

- `raw/t3/2026-12-27-homelab-swarm-updates-fixes.md`
- `raw/t3/2026-12-24-orca-update-1.4.322.md`
- `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md`
- `raw/t3/2026-12-24-homelab-umbrales-y-cerebro-limpieza.md`
- `raw/t3/2026-12-24-dozzle-validacion-wazuh-revision.md`
- `raw/t3/2026-12-23-orca-update-1.4.321.md`
- `raw/t3/2026-12-23-orca-auto-updates.md`
- `raw/t3/2026-12-23-bots-autonomia-y-updates.md`
- `raw/t3/2026-12-23-arch-ecosistema-ia.md`
- `raw/t3/2026-12-23-tintero-lan-arch.md`
- `raw/t3/2026-12-22-cachyos-dotfiles-setup.md`
- `raw/t3/2026-12-19-sudo-completo-orca.md` y `raw/t3/2026-12-19-cierre-ssh-temporal-hecho.md`
- `raw/t3/2026-12-21-mantener-sudo-homelab-agent.md`

## 7. Seguridad de permisos

- `orca` tiene `sudo` completo desde el 2026-12-19 (`/etc/sudoers.d/orca`, validado con `visudo -c` y `sudo -u orca sudo -n id` = root); el dueño aceptó el riesgo. `orca-update.py` lo usa para copiar, parar y arrancar `/opt/orca-server`.
- `homelab-agent` conserva `/etc/sudoers.d/99-homelab-agent-temp` (`sudo` temporal sin fecha de fin, mantenido el 2026-12-21 para un posible uso de `agy` en el servidor). El SSH temporal `99-qwen-temp.conf` está cerrado y verificado desde el 2026-12-19 (`sshd -T`: `publickey,keyboard-interactive`, sin contraseña y sin root).
- Con `sudo`, esas cuentas se saltan el filtro de salida de la [ADR 0007](../decisiones/0007-filtro-de-salida-del-agente.md) y pueden leer `.env` y el journal; las confirmaciones expresas de `AGENTS.md` siguen siendo obligatorias. Decisión completa en la [ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md).

## 8. Reglas de oro

1. **Código -> worktree + OpenCode 2 en Chat**, nunca `main` directo. Un worktree por tarea, desde `origin/main` con rama nueva.
2. **Conversación -> bots** (`Asistente`/Sophia) o mención en `Homelab HQ`; los bots no tocan el servidor por iniciativa propia.
3. **En grupo:** solo responde el mencionado; si el dueño escribe sin mención, solo Sophia; sin ping-pong.
4. **Cerebro es la fuente de verdad:** `wiki/hot.md` -> `wiki/index.md` -> páginas concretas. No editar `raw/` antiguo; notas nuevas en `raw/t3/`.
5. **Permisos claros:** `orca` tiene `sudo` completo y `homelab-agent` un `sudo` temporal ([ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md)); no hay grupo `docker`. Los cambios de riesgo siguen pidiendo confirmación expresa al dueño.
6. **Automatizaciones con precheck:** sin anomalía nueva no se lanza el modelo (0 tokens); si hay anomalía, el handoff va siempre a Sophia. Los avisos locales siguen por Telegram/Discord.
7. **Actualizaciones con red de seguridad:** Orca con checksum, copia y rollback; APT con log diario; Docker solo los servicios de `SERVICIOS`, con copia y vuelta atrás.
8. **El repo es público:** IPs, usuarios y nombres reales de la casa van con marcadores de [`docs/glosario.md`](../glosario.md); sin secretos ni emojis.
9. **Aprobación por TOTP/ayudante root descartada (2026-12-24):** no se usa para la Fase 7 ni para `despertar-pc`; el TOTP queda para SSH y el login del panel.
