# Homelab en un portátil con Debian

![Debian 13.7](https://img.shields.io/badge/Debian-13.7-A81D33?logo=debian&logoColor=white)
![Docker Engine 29.10.1](https://img.shields.io/badge/Docker%20Engine-29.10.1-2496ED?logo=docker&logoColor=white)
![Compose 5.8.1](https://img.shields.io/badge/Compose-5.8.1-2496ED?logo=docker&logoColor=white)
![Tailscale 1.106.4](https://img.shields.io/badge/Tailscale-1.106.4-242424?logo=tailscale&logoColor=white)

![AdGuard Home v1.0.1](https://img.shields.io/badge/AdGuard%20Home-v1.0.1-68BC71?logo=adguard&logoColor=white)
![Jellyfin 12.4](https://img.shields.io/badge/Jellyfin-12.4-00A4DC?logo=jellyfin&logoColor=white)
![Syncthing 2.1.7](https://img.shields.io/badge/Syncthing-2.1.7-0891D1?logo=syncthing&logoColor=white)
![Samba 4.22.11](https://img.shields.io/badge/Samba-4.22.11-555555)
![Immich v3.4.2](https://img.shields.io/badge/Immich-v3.4.2-4250AF?logo=immich&logoColor=white)
![Homepage v2.9.1](https://img.shields.io/badge/Homepage-v2.9.1-FE8019)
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

![Expuesto a internet: nada](https://img.shields.io/badge/expuesto%20a%20internet-nada-2E7D32)
![Secretos: gitleaks 8.30.1](https://img.shields.io/badge/secretos-gitleaks%208.30.1-2E7D32)
![Fase 5 en curso](https://img.shields.io/badge/fase-5%20en%20curso-F0A30A)

Servidor doméstico privado montado sobre un portátil con Debian 13 y GNOME: sincronización de archivos, notas de Obsidian, fotos, DNS con filtrado para toda la casa y acceso remoto seguro. Todo funciona con Docker y **nada se expone a internet**: se accede desde la red de casa o desde una tailnet.

El repositorio documenta **lo que se hizo de verdad**, paso a paso. Así se puede reconstruir a mano, un principiante puede seguirlo y se entiende el porqué de cada decisión.

**Arquitectura de red**

```mermaid
flowchart TB
    INET(["Internet"])
    ROUTER["Router HGU<br/>&lt;IP_ROUTER&gt; · DHCP/DNS"]
    TS["Tailscale tailnet<br/>rango 100.x"]

    subgraph CASA["Casa · LAN &lt;RED_LAN&gt;"]
        PC["PC Windows<br/>Orca Desktop"]
        IPAD["iPad / iPhone<br/>Orca Mobile · Caddy HTTPS · SMB"]
    end

    subgraph SERVER["Servidor homelab · Debian 13 · &lt;IP_SERVIDOR&gt; · Tailscale &lt;IP_TAILSCALE_SERVIDOR&gt;"]
        UFW["UFW + nftables + Tailscale"]
        ORCA["Orca Remote Server :6768<br/>orca-server.service · usuario orca"]
        CADDY["Caddy HTTPS :443<br/>panel · Jellyfin · Immich · etc."]
        SAMBA["Samba SMB :445<br/>pc (ro) · subidas"]
        SSH["SSH :22<br/>solo sshusers · clave + TOTP"]

        DOCKER["Docker<br/>Web: panel · Vaultwarden · LiveSync · Homepage<br/>Multimedia: Jellyfin · Seerr · Radarr · Sonarr · Prowlarr · qBittorrent<br/>Fotos: Immich · Seguridad: Wazuh · Suricata · Beszel · Dozzle · ClamAV<br/>Datos/red: Syncthing · AdGuard · Caddy"]
        NUPHOS["Nuphos (SUSPENDIDO)<br/>5 contenedores parados · datos conservados"]

        SNAP["Snapshot cada 5 min<br/>generar-snapshot.py"]
        AVISOS["homelab-avisos<br/>Telegram / Discord local"]
        ESTADO["/var/lib/homelab-estado/snapshot.json"]
        ORCAPATHS["Accesos de orca<br/>/home/orca/proyectos (git)<br/>Cerebro lectura + raw/t3 escritura<br/>snapshot.json solo lectura"]
        CEREBRO["Cerebro<br/>/srv/datos/archivos/cerebro<br/>wiki/ · raw/ · agentes/"]
        DISKS["Discos<br/>NVMe (67 %) · /srv/datos Btrfs (22 %)<br/>cerebro · pc · Videos · immich · snapshots · papelera"]
    end

    INET --> ROUTER
    INET --> TS
    ROUTER --> PC
    ROUTER --> IPAD
    TS --> IPAD
    PC --> UFW
    IPAD --> UFW
    UFW --> ORCA
    UFW --> CADDY
    UFW --> SAMBA
    UFW --> SSH
    CADDY --> DOCKER
    SNAP --> ESTADO
    SNAP --> AVISOS
    ESTADO --> ORCA
    ORCA --> ORCAPATHS
    ORCAPATHS --> CEREBRO
    ORCAPATHS --> DISKS
    NUPHOS -. "suspendido" .-> DISKS

    classDef net fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef lan fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20
    classDef srv fill:#fff8e1,stroke:#ef6c00,color:#e65100
    classDef data fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c
    classDef alert fill:#fce4ec,stroke:#ad1457,color:#880e4f
    classDef off fill:#eceff1,stroke:#607d8b,stroke-dasharray:5 5,color:#37474f

    class INET,ROUTER,TS net
    class PC,IPAD,UFW,CADDY,ORCA,SAMBA,SSH lan
    class DOCKER,ESTADO srv
    class DISKS,CEREBRO,ORCAPATHS data
    class SNAP,AVISOS alert
    class NUPHOS off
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
    BOT2 --> INFORME["Diagnóstico + propuesta<br/>y nota nueva en raw/t3"]
    INFORME --> FIN3["FIN"]

    INICIO -->|"Trabajo programado"| AUTO["Automatización Orca<br/>Pulse 09:00 diario<br/>Aegis domingo 20:00"]
    AUTO --> INFORME

    classDef question fill:#ede7f6,stroke:#5e35b1,color:#311b92
    classDef code fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef chat fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20
    classDef auto fill:#fff3e0,stroke:#ef6c00,color:#e65100
    classDef skip fill:#eceff1,stroke:#607d8b,color:#37474f
    classDef finish fill:#f5f5f5,stroke:#616161,color:#212121

    class INICIO,OK,PRECHECK question
    class PROY,WT,AGENTE,PROMPT,LEER,EDITAR,DIFF,COMMIT code
    class BOT,CEREBRO,RESP chat
    class SNAP,BOT2,INFORME,AUTO auto
    class SKIP skip
    class FIN1,FIN2,FIN3 finish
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
| IA y orquestación | **Nuphos self-hosted** (`https://nuphos.<DOMINIO>`, red `data` interna aislada del runtime) con 5 bots jerárquicos (`Sophia`, `Aegis`, `Pulse`, `Kino`, `Forge`), memoria persistente *append-only* en Obsidian (`/cerebro-rw`), Ollama local en RTX 3050 (CDI, [ADR 0029](docs/decisiones/0029-nvidia-solo-para-computo.md)) y agentes con [ADR 0002](docs/decisiones/0002-permisos-del-agente-de-ia.md) sin `sudo` |
| Voz local (Jarvis) | `stacks/voz-local`: `faster-whisper` en RTX 3050 + `piper-tts` en CPU (`127.0.0.1:8120`, API OpenAI-compatible) y puente de canal de voz para Discord |

## Orquestación de IA y Voz Local (Fase 7)

El homelab integra una arquitectura de agentes **100 % privada y self-hosted** con separación estricta de privilegios (**L0 a L4**), sin `docker.sock` ni `sudo`, y con cuatro capas de cómputo:

- **Workspace multi-agente ([`stacks/nuphos/`](stacks/nuphos/)):** 5 bots con un único dueño por dominio (`Sophia` coordina, `Aegis` audita seguridad, `Pulse` vigila rendimiento, `Kino` gestiona multimedia/cuarentena y `Forge` desarrolla/investiga), comunicándose con handoffs estructurados de 6 campos y subagentes efímeros de solo lectura (`L_subagente <= L_padre`).
- **Memoria persistente en Obsidian:** `/cerebro` y `/homelab-repo` montados en solo lectura (`:ro`) + `/cerebro-rw` (`:rw`, *append-only*) sincronizado en tiempo real con el PC y respaldado en las copias 3-2-1.
- **Voz local compartida ([`stacks/voz-local/`](stacks/voz-local/)):** oído (`faster-whisper small int8` en RTX 3050) y voz (`piper-tts` en español en CPU) para Discord VC y el plan de asistente de voz doméstico.
- **Guía completa con diagramas y verificación:** [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](docs/07-ia-local/02-orquestacion-nuphos-y-voz.md).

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
   - [Fase 7: IA local, orquestación multi-agente y voz](docs/07-ia-local/02-orquestacion-nuphos-y-voz.md) (en curso — [motor local](docs/07-ia-local/01-motor-local.md) y [orquestación Nuphos + voz](docs/07-ia-local/02-orquestacion-nuphos-y-voz.md))
   - Las siguientes fases (`docs/08-…`) a medida que se hagan.
4. [`docs/decisiones/`](docs/decisiones/README.md): un ADR por decisión, con las alternativas descartadas.
5. [`docs/guia-securizacion.md`](docs/guia-securizacion.md): qué se aplicó, adaptó o descartó de la guía de referencia.
6. [`docs/lecciones-aprendidas.md`](docs/lecciones-aprendidas.md) y [`docs/entrevista.md`](docs/entrevista.md).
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
9. Para la entrevista.

## Seguridad del repositorio

- No contiene secretos ni datos identificativos: los valores reales viven fuera de Git, en el servidor.
- gitleaks revisa cada commit, cada parche aplicado y cada subida, con una configuración local que también bloquea datos de la red de casa. En GitHub lo repite un workflow.

## Aviso legal y finalidad educativa

Este repositorio documenta un laboratorio doméstico con fines estrictamente educativos, de administración de sistemas, automatización y ciberseguridad. La automatización multimedia documentada está concebida exclusivamente para la gestión de bibliotecas personales, material con licencia libre o contenido de dominio público. No se incluyen, configuran ni recomiendan indexadores externos ni fuentes de contenido protegido por derechos de autor.

## Fuentes

La securización se basa en [How To Secure A Linux Server](https://github.com/imthenachoman/How-To-Secure-A-Linux-Server), de imthenachoman, bajo licencia [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Las guías están escritas con palabras propias y la citan como fuente.
