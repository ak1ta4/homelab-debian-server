# Orca en el homelab: red del servidor y flujo de trabajo

> **Estado:** 2026-12-17. Orca Remote Server sustituye a T3 Code como cockpit principal de agentes. Nuphos queda suspendido (contenedores parados, datos conservados) y `stacks/voz-local` aparcado.

## 1. Resumen

- **Orca** corre como servicio systemd en el servidor (`/opt/orca-server`, usuario `orca` sin `sudo` ni `docker.sock`) y escucha en el puerto `6768`. UFW solo permite `<RED_LAN>` y `tailscale0`; el router no reenvía puertos.
- **Clientes:** Orca Desktop en el PC y Orca Mobile en el iPad/iPhone por LAN (`<IP_SERVIDOR>:6768`); fuera de casa por Tailscale (`<IP_TAILSCALE_SERVIDOR>:6768`).
- **Proyectos:** repos clonados en `/home/orca/proyectos/` (por SSH) y tareas de código en worktrees aislados desde `origin/main` con agente OpenCode 2 en Chat.
- **Cerebro:** `/srv/datos/archivos/cerebro` (lectura para `orca`, escritura solo en `raw/t3`), sincronizado con Obsidian del PC e iPhone. Las reglas globales de OpenCode están en `/home/orca/.config/opencode/AGENTS.md`.
- **Bots de Orca en `Homelab HQ`:** `Sophia` (coordinadora), `Aegis` (seguridad), `Pulse` (rendimiento) y `Kino` (multimedia), todos en `homelab` con DeepSeek V4.1 Flash 1214 (Fast para Sophia). No ejecutan cambios en el servidor.
- **Automatizaciones:** snapshot cada 5 min (`generar-snapshot.py`) con avisos locales Telegram/Discord; en Orca, precheck `/home/orca/bin/precheck-anomalias.py` cada 5 min para despertar a Pulse/Aegis solo si hay anomalía nueva (si no, `skipped_precheck`, 0 tokens), más informe diario de Pulse (09:00) y semanal de Aegis (domingo 20:00).
- **Nuphos:** 5 contenedores parados (`restart=no`); datos y volúmenes intactos. La papelera de limpieza está en `/srv/datos/papelera` con vaciado automático a los 14 días.
- **Git/GitHub:** `gh` instalado en `/home/orca/.local/bin/gh`, clave SSH de `orca` y remotos SSH; `git push` y PRs disponibles.

## 2. Diagrama de red

```mermaid
flowchart TB
    INET["Internet"]
    ROUTER["Router HGU<br/>&lt;IP_ROUTER&gt; · DHCP/DNS"]
    TS["Tailscale tailnet<br/>rango 100.x"]

    subgraph CASA["Casa · LAN &lt;RED_LAN&gt;"]
        PC["PC Windows<br/>Orca Desktop · cliente"]
        IPAD["iPad / iPhone<br/>Orca Mobile · Caddy HTTPS · SMB"]
        UFW["UFW + nftables + Tailscale"]
        CADDY["Caddy HTTPS :443<br/>panel · Jellyfin · Immich · etc."]
        ORCA["Orca Remote Server :6768<br/>orca-server.service · usuario orca"]
        SAMBA["Samba SMB :445<br/>pc (ro) · subidas"]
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
            NUPHOS["Nuphos (SUSPENDIDO)<br/>5 contenedores parados · datos conservados"]
        end
        DISKS["Discos<br/>/ NVMe (67 %) · /srv/datos Btrfs (22 %)<br/>cerebro · pc · Videos · immich · snapshots · papelera"]
        ESTADO["/var/lib/homelab-estado/snapshot.json"]
        CEREBRO["/srv/datos/archivos/cerebro<br/>wiki/ · raw/ · agentes/"]
        ORCAPATHS["Accesos de orca<br/>/home/orca/proyectos (git)<br/>Cerebro lectura + raw/t3 escritura<br/>snapshot.json solo lectura"]
    end

    INET --> ROUTER
    INET --> TS
    ROUTER --> PC
    ROUTER --> IPAD
    TS --> IPAD
    PC --> UFW
    IPAD --> UFW
    UFW --> CADDY
    UFW --> ORCA
    UFW --> SAMBA
    UFW --> SSH
    CADDY --> WEB
    CADDY --> MEDIA
    CADDY --> IMMICH
    CADDY --> SEG
    CADDY --> DATA
    SNAP --> ESTADO
    SNAP --> AVISOS
    ESTADO --> ORCA
    ORCA --> ORCAPATHS
    ORCAPATHS --> CEREBRO
    ORCAPATHS --> DISKS
    NUPHOS -. "suspendido" .-> DISKS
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
    CEREBRO --> RESP["Respuesta corta<br/>sin tocar servidor"]
    RESP --> FIN2["FIN"]

    INICIO -->|"Vigilancia automática"| SNAP["generar-snapshot.py<br/>cada 5 min · 0 tokens"]
    SNAP --> PRECHECK{"Precheck<br/>¿anomalía NUEVA?"}
    PRECHECK -->|"No"| SKIP["skipped_precheck<br/>0 tokens"]
    PRECHECK -->|"Sí"| BOT2["Despierta Pulse o Aegis"]
    BOT2 --> INFORME["Diagnóstico + propuesta<br/>y nota nueva en raw/t3"]
    INFORME --> FIN3["FIN"]

    INICIO -->|"Trabajo programado"| AUTO["Automatización Orca<br/>Pulse 09:00 diario<br/>Aegis domingo 20:00"]
    AUTO --> INFORME
```

## 4. Reglas de oro

1. **Código → worktree + OpenCode 2 en Chat**, nunca `main` directo. Un worktree por tarea, desde `origin/main` con rama nueva.
2. **Conversación → bots** (`Asistente`/Sophia) o mención en `Homelab HQ`; los bots no tocan el servidor.
3. **En grupo:** solo responde el mencionado; si el dueño escribe sin mención, solo Sophia; sin ping-pong.
4. **Cerebro es la fuente de verdad:** `wiki/hot.md` → `wiki/index.md` → páginas concretas. No editar `raw/` antiguo; notas nuevas en `raw/t3/`.
5. **`orca` no tiene sudo ni `docker.sock`:** los cambios de servidor se proponen y los ejecuta `<USUARIO_ADMIN>`.
6. **Automatizaciones con precheck:** sin anomalía nueva no se lanza el modelo (0 tokens); los avisos locales siguen por Telegram/Discord.
