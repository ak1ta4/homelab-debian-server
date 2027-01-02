# Homelab en un portátil con Debian

![Debian 13.7](https://img.shields.io/badge/Debian-13.7-A81D33?logo=debian&logoColor=white)
![Docker Engine 29.10.2](https://img.shields.io/badge/Docker%20Engine-29.10.2-2496ED?logo=docker&logoColor=white)
![Compose 5.8.1](https://img.shields.io/badge/Compose-5.8.1-2496ED?logo=docker&logoColor=white)
![Tailscale 1.106.4](https://img.shields.io/badge/Tailscale-1.106.4-242424?logo=tailscale&logoColor=white)

![AdGuard Home v1.0.1](https://img.shields.io/badge/AdGuard%20Home-v1.0.1-68BC71?logo=adguard&logoColor=white)
![Jellyfin 12.4](https://img.shields.io/badge/Jellyfin-12.4-00A4DC?logo=jellyfin&logoColor=white)
![Syncthing 2.1.7](https://img.shields.io/badge/Syncthing-2.1.7-0891D1?logo=syncthing&logoColor=white)
![Samba 4.22.11](https://img.shields.io/badge/Samba-4.22.11-555555)
![Immich v4.0.1](https://img.shields.io/badge/Immich-v4.0.1-4250AF?logo=immich&logoColor=white)
![Homepage v2.11.0](https://img.shields.io/badge/Homepage-v2.11.0-FE8019)
![Beszel 0.21.2](https://img.shields.io/badge/Beszel-0.21.2-0EA5E9)
![Dozzle v11.6.0](https://img.shields.io/badge/Dozzle-v11.6.0-F59E0B)
![Vaultwarden 1.37.5](https://img.shields.io/badge/Vaultwarden-1.37.5-175DDC?logo=vaultwarden&logoColor=white)
![CouchDB 3.5.3](https://img.shields.io/badge/CouchDB-3.5.3-E42528?logo=apachecouchdb&logoColor=white)
![restic 0.18.0](https://img.shields.io/badge/restic-0.18.0-555555)
![AIDE 0.19.1](https://img.shields.io/badge/AIDE-0.19.1-555555)
![ClamAV 1.4.6](https://img.shields.io/badge/ClamAV-1.4.6-555555)
![Suricata 8.0.8](https://img.shields.io/badge/Suricata-8.0.8-EF7D00)
![Wazuh 4.14.11](https://img.shields.io/badge/Wazuh-4.14.11-3595F9)
![btrbk 0.32.6](https://img.shields.io/badge/btrbk-0.32.6-555555)
![smartmontools 7.4](https://img.shields.io/badge/smartmontools-7.4-555555)
![Starlette 0.46.1](https://img.shields.io/badge/Starlette-0.46.1-555555)
![Uvicorn 0.32.0](https://img.shields.io/badge/Uvicorn-0.32.0-555555)
![uPlot 1.6.32](https://img.shields.io/badge/uPlot-1.6.32-555555)
![Orca Remote Server 1.4.323](https://img.shields.io/badge/Orca%20Remote%20Server-1.4.323-6B46C1)
![Arch Linux / CachyOS](https://img.shields.io/badge/PC%20principal-Arch%20Linux%20%2F%20CachyOS-1793D1?logo=archlinux&logoColor=white)

![Expuesto a internet: nada](https://img.shields.io/badge/expuesto%20a%20internet-nada-2E7D32)
![Secretos: gitleaks 8.30.1](https://img.shields.io/badge/secretos-gitleaks%208.30.1-2E7D32)
![Fase 5 en curso](https://img.shields.io/badge/fase-5%20en%20curso-F0A30A)

Servidor doméstico privado montado sobre un portátil con Debian 13 y GNOME: sincronización de archivos, notas de Obsidian, fotos, DNS con filtrado para toda la casa y acceso remoto seguro. Todo funciona con Docker y **nada se expone a internet**: se accede desde la red de casa o desde una tailnet.

El repositorio documenta **lo que se hizo de verdad**, paso a paso. Así se puede reconstruir a mano, un principiante puede seguirlo y se entiende el porqué de cada decisión.

**Arquitectura de red**

```mermaid
flowchart TB
    INET["Internet"]
    ROUTER["Router HGU<br/>&lt;IP_ROUTER&gt; · DHCP/DNS"]
    TS["Tailscale tailnet<br/>rango 100.x"]

    subgraph CASA["Casa · LAN &lt;RED_LAN&gt;"]
        ARCH["PC principal · Arch Linux / CachyOS<br/>usuario &lt;USUARIO_ARCH&gt; · &lt;IP_PC&gt; · Tailscale &lt;IP_TAILSCALE_PC&gt;<br/>Hyprland + Quickshell · Yazi/Thunar/Rofi<br/>Tintero :8085 (qwen4-cyber) · Pi · Gwen/Orca local<br/>Cerebro en /home/&lt;USUARIO_ARCH&gt;/Cerebro<br/>Samba: pc (ro) · subidas/peliculas (rw)<br/>WoL (enp7s0) · GRUB"]
        IPAD["iPad / iPhone<br/>Orca Mobile · Caddy HTTPS · SMB"]
    end

    subgraph SERVER["Servidor homelab · Debian 13 · &lt;IP_SERVIDOR&gt; · Tailscale &lt;IP_TAILSCALE_SERVIDOR&gt;"]
        UFW["UFW + nftables + Tailscale"]
        ORCA["Orca Remote Server 1.4.323 :6768<br/>orca-server.service · usuario orca"]
        CADDY["Caddy HTTPS :443<br/>panel · Jellyfin · Immich · etc."]
        SAMBA["Samba SMB :445<br/>pc (ro) · subidas (rw) · peliculas (rw)"]
        SSH["SSH :22<br/>solo sshusers · clave + TOTP"]

        DOCKER["Docker<br/>Web: panel · Vaultwarden · LiveSync · Homepage<br/>Multimedia: Jellyfin · Seerr · Radarr · Sonarr · Prowlarr · qBittorrent<br/>Fotos: Immich · Seguridad: Wazuh · Suricata · Beszel · Dozzle · ClamAV<br/>Datos/red: Syncthing · AdGuard · Caddy"]

        SNAP["Snapshot cada 5 min<br/>generar-snapshot.py"]
        AVISOS["homelab-avisos<br/>Telegram / Discord local"]
        ESTADO["/var/lib/homelab-estado/snapshot.json"]
        ORCAPATHS["Accesos de orca<br/>/home/orca/proyectos (git)<br/>Cerebro lectura + raw/t3 escritura<br/>snapshot.json solo lectura<br/>/home/orca/bin/orca-update.py"]
        CEREBRO["Cerebro<br/>/srv/datos/archivos/cerebro<br/>wiki/ · raw/ · agentes/"]
        DISKS["Discos<br/>NVMe · /srv/datos Btrfs<br/>cerebro · pc · Videos · immich · snapshots · papelera"]
        TIMERS["Actualizaciones automáticas<br/>Orca check 15 min · nightly 04:00<br/>APT 04:30 · Docker 06:45 · estado 08:10"]
    end

    INET --> ROUTER
    INET --> TS
    ROUTER --> ARCH
    ROUTER --> IPAD
    TS --> ARCH
    TS --> IPAD
    ARCH --> UFW
    IPAD --> UFW
    UFW --> ORCA
    UFW --> CADDY
    UFW --> SAMBA
    UFW --> SSH
    ARCH -->|"SMB3 :445"| SAMBA
    ARCH -->|"Syncthing cerebro"| DOCKER
    ORCA -->|"Tintero por LAN :8085"| ARCH
    CADDY --> DOCKER
    SNAP --> ESTADO
    SNAP --> AVISOS
    ESTADO --> ORCA
    ORCA --> ORCAPATHS
    TIMERS --> ORCAPATHS
    ORCAPATHS --> CEREBRO
    ORCAPATHS --> DISKS
```

**Flujo de trabajo**

```mermaid
flowchart TD
    INICIO{"¿Qué quiero hacer?"}

    INICIO -->|"Tocar código de un repo"| PROY["Elegir host homelab<br/>Proyecto: homelab-debian-server"]
    PROY --> WT["Crear worktree<br/>desde origin/main<br/>Nueva rama (no main)"]
    WT --> AGENTE["Elegir agente: OpenCode 2<br/>Abrir como Chat"]
    AGENTE --> PROMPT["Escribir la tarea en la pestaña del agente"]
    PROMPT --> LEER["El agente lee:<br/>AGENTS.md del repo<br/>docs/agentes/metodo.md · docs/HOT.md<br/>Cerebro: wiki/hot.md -> index.md"]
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
    BOT2 --> HANDOFF["Handoff SIEMPRE a Sophia<br/>evidencia + opciones<br/>sin cerrar en silencio"]
    HANDOFF --> INFORME["Diagnóstico + aviso en Homelab HQ<br/>y nota nueva en raw/t3"]
    INFORME --> FIN3["FIN"]

    INICIO -->|"Trabajo programado"| AUTO["Automatizaciones Orca<br/>Pulse diario 09:00 · Aegis domingo 20:00<br/>Sophia estado de actualizaciones 08:10"]
    AUTO --> INFORME

    INICIO -->|"Actualizaciones"| UPD["orca-update.py check 15 min<br/>avisos Sophia con precheck<br/>Orca 04:00 · APT 04:30 · Docker 06:45<br/>estado diario 08:10"]
    UPD --> CEREBRO
```

## Estado

Ver [`docs/PROGRESO.md`](docs/PROGRESO.md).

## Arquitectura (prevista)

| Área | Pieza |
|---|---|
| Acceso remoto | Tailscale en el host, con ACL de mínimo privilegio |
| Acceso de emergencia | SSH solo desde la LAN, clave + TOTP, Fail2ban |
| Contenedores | Docker Engine oficial y Compose, un stack por servicio |
| HTTPS | Caddy con certificado comodín por DNS-01 |
| DNS | AdGuard Home para la casa y la tailnet |
| Archivos | Syncthing del PC al servidor + Samba |
| Notas | Obsidian con Self-hosted LiveSync (CouchDB, cifrado de extremo a extremo) |
| Fotos | Immich, con álbumes por carpeta y vídeos convertidos con la AMD |
| Películas y series | Jellyfin. Pedir y descargar (Prowlarr, Radarr, Sonarr y qBittorrent): en pausa, el dueño lo replantea |
| Copias | restic: cada disco guarda la copia del otro; fuera de casa, pendiente (de solo añadir) |
| Panel | Panel propio (gráficas, temperaturas, contenedores y acciones de lista cerrada), Homepage, Beszel y Dozzle |
| Avisos | Bot propio de Telegram: avisos, consultas e informe diario |
| Integridad y detección | AIDE cada día, ClamAV, Suricata (solo IDS) y Wazuh |
| Escritorio remoto | Sunshine bajo demanda, cliente Moonlight |
| IA y orquestación | **Orca Remote Server 1.4.323** como cockpit principal (`orca` con `sudo` desde el 2026-12-19, sin grupo `docker`, LAN/tailnet `:6768`, proyectos por SSH con `gh`, 6 bots en `Homelab HQ` — 5 en `antigravity` y `Gwen` en `pi` —, automatizaciones con precheck y handoff a Sophia) y Ollama local en RTX 3050 (CDI, [ADR 0029](docs/decisiones/0029-nvidia-solo-para-computo.md)). **Nuphos se eliminó el 2026-12-24** (solo queda documentación histórica). Guía: [`docs/07-ia-local/03-orca-servidor-y-flujo.md`](docs/07-ia-local/03-orca-servidor-y-flujo.md) |
| PC principal | **Arch Linux / CachyOS** con Hyprland y Quickshell (`<USUARIO_ARCH>`, LAN `<IP_PC>`, Tailscale `<IP_TAILSCALE_PC>`), Tintero (`qwen4-cyber` en `:8085`), Pi y Gwen/Orca local, Cerebro por Syncthing y Samba (`pc` en solo lectura; `subidas` y `peliculas` con escritura), WoL y GRUB. Guía: [`docs/07-ia-local/04-arch-pc-y-ecosistema.md`](docs/07-ia-local/04-arch-pc-y-ecosistema.md) |
| Actualizaciones automáticas | Orca (`orca-update.py`: check cada 15 min, nightly 04:00, aviso por Sophia y estado diario 08:10), APT nocturno 04:30 con log y recuperación de Dozzle tras actualizar Docker, y contenedores a las 06:45 con `DIAS_MINIMOS=0` solo para los servicios de `SERVICIOS` |
| Voz local (Jarvis) | `stacks/voz-local` aparcado como proyecto aparte: `faster-whisper` en RTX 3050 + `piper-tts` en CPU (`127.0.0.1:8120`) y puente de canal de voz para Discord, conservado para cuando se reactive |

## Orquestación de IA, Arch y Voz Local (Fase 7)

El cockpit principal actual es **Orca Remote Server 1.4.323** ([guía](docs/07-ia-local/03-orca-servidor-y-flujo.md)): usuario `orca` con `sudo` completo desde el 2026-12-19 ([ADR 0030](docs/decisiones/0030-sudo-para-orca-y-homelab-agent.md)) y sin grupo `docker`, escucha en `:6768` por LAN y tailnet, tareas de código en worktrees con OpenCode 2 y 6 bots (`Sophia`, `Aegis`, `Pulse`, `Kino`, `rym` en `antigravity` y `Gwen` en `pi`) en el grupo `Homelab HQ` de Gemini. Las automatizaciones solo despiertan al modelo si el precheck detecta una anomalía nueva; si la hay, Pulse o Aegis pasan siempre handoff a Sophia, que coordina y avisa. Los umbrales de rendimiento se actualizaron el 2026-12-24 (RAM disponible < 3500 MiB, RAM usada >= 12000 MiB, swap >= 6144 MiB, temperatura >= 80 °C, GPU >= 75 °C, load >= 8 y disco >= 85 %).

- **Autoactualizaciones:** `/home/orca/bin/orca-update.py` (`check`, `update`, `status`), timers `orca-update-check` (15 min) y `orca-update-nightly` (04:00), `homelab-apt-nightly` (04:30 con `apt dist-upgrade`, log y recuperación de Dozzle tras actualizar Docker) y `homelab-actualizador` (06:45; `DIAS_MINIMOS=0` en el repo y en el instalado, solo servicios de `SERVICIOS`). Aviso de cambios pendientes y estado diario a las 08:10 en `Homelab HQ`.
- **PC principal en Arch Linux / CachyOS:** Hyprland + Quickshell con dotfiles `akit4-dotfiles` (antes `cachyos-dotfiles`), Tintero local (`qwen4-cyber`) consumido por LAN desde el homelab, Pi y Gwen/Orca local, Samba montado (`pc` solo lectura; `subidas` y `peliculas` lectura/escritura), Syncthing de Cerebro en `/home/<USUARIO_ARCH>/Cerebro`, SSH en ambos sentidos y WoL/GRUB. Pendientes reales y detalles: [guía de Arch](docs/07-ia-local/04-arch-pc-y-ecosistema.md) y Cerebro `raw/t3/2026-12-23-*.md` y `raw/t3/2026-12-24-*.md`.
- **Nuphos (eliminado el 2026-12-24):** borrados contenedores, volúmenes, imágenes, `/opt/nuphos-src` y `nuphos-webhooks.env`; solo se conserva [documentación histórica breve](docs/07-ia-local/02-orquestacion-nuphos-y-voz.md).
- **Permisos:** `homelab-agent` conserva un `sudo` temporal sin fecha de fin (mantenido el 2026-12-21); el SSH temporal `99-qwen-temp.conf` está cerrado y verificado desde el 2026-12-19. Ver [ADR 0030](docs/decisiones/0030-sudo-para-orca-y-homelab-agent.md).
- **Fase 7:** la aprobación externa por TOTP con ayudante root y el flujo `despertar-pc` por esa vía quedaron **descartados** el 2026-12-24; el homelab va con bots de Orca. Se conserva el TOTP de SSH y del login.
- **Voz local ([`stacks/voz-local/`](stacks/voz-local/)):** aparcada como proyecto aparte; el código y su endurecimiento se conservan.
- **Motor local:** Ollama en la RTX 3050 (CDI, [ADR 0029](docs/decisiones/0029-nvidia-solo-para-computo.md)) sigue disponible para tareas locales como la cuarentena.

## Cómo leerlo

1. [`docs/glosario.md`](docs/glosario.md): términos y marcadores como `<IP_SERVIDOR>`.
2. [`docs/00-conceptos.md`](docs/00-conceptos.md): las ideas básicas, explicadas desde cero.
3. Las guías, en orden:
   - [Fase 0: auditoría](docs/00-auditoria.md)
   - [Fase 1: base y endurecimiento](docs/01-base-y-endurecimiento/README.md)
   - [Fase 2: escritorio remoto](docs/02-escritorio-remoto.md)
   - [Fase 3: acceso desde fuera](docs/03-acceso-remoto.md)
   - [Fase 4: DNS con bloqueo de anuncios](docs/04-dns.md)
   - [Fase 5: servicios](docs/05-servicios/README.md) (en curso)
   - [Fase 6: copias de seguridad](docs/06-copias/README.md) (en curso)
   - [Fase 7: IA local, Orca Remote Server, Arch y documentación histórica de Nuphos y voz](docs/07-ia-local/03-orca-servidor-y-flujo.md) (en curso — [motor local](docs/07-ia-local/01-motor-local.md), [Orca](docs/07-ia-local/03-orca-servidor-y-flujo.md), [Arch/CachyOS](docs/07-ia-local/04-arch-pc-y-ecosistema.md) y [histórico de Nuphos y voz local](docs/07-ia-local/02-orquestacion-nuphos-y-voz.md))
   - Las siguientes fases (`docs/08-…`) a medida que se hagan.
4. [`docs/decisiones/`](docs/decisiones/README.md): un ADR por decisión, con las alternativas descartadas.
5. [`docs/guia-securizacion.md`](docs/guia-securizacion.md): qué se aplicó, adaptó o descartó de la guía de referencia.
6. [`docs/lecciones-aprendidas.md`](docs/lecciones-aprendidas.md)<!-- y [`docs/entrevista.md`](docs/entrevista.md) -->.
7. `stacks/<servicio>/`: `compose.yaml`, `.env.example` y su README.
8. `scripts/`: scripts comentados, cada uno con su equivalente manual en la guía.

Cada guía tiene las mismas secciones:
1. Qué y por qué.
2. Conceptos.
3. Requisitos.
4. Pasos con cada comando explicado.
5. Verificación.
6. Errores frecuentes.
7. Cómo revertirlo.
8. Seguridad.
<!-- 9. Para la entrevista. -->

## Seguridad del repositorio

- No contiene secretos ni datos identificativos: los valores reales viven fuera de Git, en el servidor.
- gitleaks revisa cada commit, cada parche aplicado y cada subida, con una configuración local que también bloquea datos de la red de casa. En GitHub lo repite un workflow.

## Aviso legal y finalidad educativa

Este repositorio documenta un laboratorio doméstico con fines estrictamente educativos, de administración de sistemas, automatización y ciberseguridad. La automatización multimedia documentada está concebida exclusivamente para la gestión de bibliotecas personales, material con licencia libre o contenido de dominio público. No se incluyen, configuran ni recomiendan indexadores externos ni fuentes de contenido protegido por derechos de autor.

## Fuentes

La securización se basa en [How To Secure A Linux Server](https://github.com/imthenachoman/How-To-Secure-A-Linux-Server), de imthenachoman, bajo licencia [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Las guías están escritas con palabras propias y la citan como fuente.
