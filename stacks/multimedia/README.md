# Multimedia: catálogo y descargas para Jellyfin

> **Versión usada:** qBittorrent 5.3.1, Prowlarr 3.1.0, Radarr 7.0.3, Sonarr 4.0.20, Seerr 3.5.2, Jackett v0.25.118 y FlareSolverr 3.5.2, imágenes fijadas por digest (linuxserver.io, `ghcr.io/seerr-team/seerr` y `flaresolverr/flaresolverr`). Docker Engine 29.10.1, Compose 5.8.1.

La guía completa, con el porqué, está en [`docs/05-servicios/10-multimedia.md`](../../docs/05-servicios/10-multimedia.md). Aquí, solo los archivos del stack.

## Retomado el 2026-12-09

Estuvo en pausa desde el 2026-12-06. Se retomó con cinco contenedores (se
añadió **Seerr**, sucesor de Jellyseerr, que quedó obsoleto el 2026-02-14)
y con el pipeline anti-malware [`stacks/cuarentena/`](../cuarentena/), que analiza cada
carpeta nueva de la biblioteca antes de que Jellyfin la muestre.

El 2026-12-09 se cerró además la **búsqueda en trackers españoles**: se
añadieron **Jackett** (trae la definición nativa de MejorTorrent, que Prowlarr
no tiene), **FlareSolverr** (resuelve el reto anti-bot de Cloudflare) y el
proxy **[`quicproxy/`](quicproxy/)** (Mejortorrent solo responde por QUIC y el
.NET de Jackett no habla QUIC). Y el **drop automático** de torrents con
[`torrent-drop/`](torrent-drop/). La cadena queda así:

```
Seerr / Radarr / Sonarr  →  Prowlarr  →  Jackett  →  quicproxy  →  FlareSolverr
                                                              ↘  Mejortorrent
         (búsqueda)         (Torznab)     (TLS→QUIC)    (reto CF)
```

Prowlarr da de alta a Jackett como **indexador Torznab** (su `indexerProxy`
solo cubre FlareSolverr/Http/Socks, no hay «proxy Jackett»), y Radarr/Sonarr
se siguen sincronizando solo con Prowlarr.

- **Quitado:** los cuatro contenedores, su red y sus imágenes (`docker compose down --rmi all`), y el grupo Descargas de Homepage y del panel propio.
- **Guardado, sin tocar:**
  - la configuración de cada uno en `/srv/multimedia/<servicio>/` y el `.env`;
  - el compose, como `/srv/multimedia/compose.yaml.en-pausa`. Sin `compose.yaml`, el actualizador se los salta;
  - el usuario `multimedia`, las carpetas de descargas y la ACL de `Películas`.
- **La película de prueba** se borró el 2026-12-06, con el dueño: sus dos copias y su torrent en qBittorrent. Radarr aún la tiene en su lista; al retomarlo, quítala de ahí.
- **Quitada (2026-12-06, a petición del dueño)** `homelab-multimedia-lan.service`: puertos sin uso. Su copia está en `/var/backups/homelab-puertos-<fecha>/`. Para retomar el catálogo, se vuelve a crear como dice el apartado de abajo, antes de `docker compose up -d`.
- **Suricata** sigue sin el grupo `emerging-p2p`. Si el catálogo no vuelve, se puede reactivar.

**Para retomarlo:**

1. Quita el compose apartado: `sudo rm /srv/multimedia/compose.yaml.en-pausa`.
2. Reinstala: `sudo bash /opt/homelab/stacks/multimedia/instalar.sh`. Vuelve a poner el compose y descarga las imágenes; la configuración guardada se respeta.
3. Devuelve el grupo Descargas a Homepage y al panel. Está en el commit «feat(paneles): Wazuh, Prowlarr, Radarr y Sonarr en la LAN y la tailnet».

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/multimedia/`. Cinco contenedores con el usuario `multimedia` (modo non-root de linuxserver), sin capacidades y con `no-new-privileges`. Publica los paneles de Prowlarr, Radarr, Sonarr y Seerr, limitados a la LAN y la tailnet; qBittorrent, no.
- [`../cuarentena/`](../cuarentena/): pipeline anti-malware del host (análisis
  estructural + ClamAV + veredicto con IA local vía Ollama). Vive en su propio
  stack; vigila la biblioteca con un `.path` de systemd y mueve a cuarentena lo
  sospechoso (nunca borra).
- [`quicproxy/`](quicproxy/): proxy TLS→QUIC. Termina TLS con una CA local y
  reenvía cada petición con `curl --http3`, para que los trackers que
  reinician TLS sobre TCP (como MejorTorrent) respondan por QUIC. Se genera
  con `quicproxy/generar-certificados.sh` y se construye con `docker compose
  build quicproxy`. Sin puertos publicados.
- [`torrent-drop/`](torrent-drop/): drop automático de torrents. Un `.path` de
  systemd vigila `/srv/datos/archivos/subidas` (share Samba `[subidas]`) y
  carga en qBittorrent los `.torrent` que el dueño suelte desde su PC; los
  consume y los archiva en `procesados/`. Se instala con
  `sudo bash torrent-drop/instalar-torrent-drop.sh`.
- [`.env.example`](.env.example): `/srv/multimedia/.env` (root, `600`) con el UID y GID de `multimedia` y las claves de API. Lo crea `instalar.sh`.
- [`qBittorrent.conf`](qBittorrent.conf): configuración inicial: sin UPnP ni NAT-PMP, y sin contraseña solo desde la red interna `multimedia`.
- [`instalar.sh`](instalar.sh): usuario, carpetas, `.env`, arranque y conexión.
- [`configurar.py`](configurar.py): conecta las piezas por sus API (lo llama `instalar.sh`; se puede repetir).
- `qbittorrent/`, `prowlarr/`, `radarr/`, `sonarr/` y `seerr/` (de `multimedia`, `700`): configuración y bases de datos. **No van al repositorio.**

## Rutas

| En el servidor | En el contenedor | Quién | Qué |
|---|---|---|---|
| `/srv/datos/Videos` | `/data` | Radarr y Sonarr | Descargas y biblioteca en un solo montaje, para enlazar en vez de copiar |
| `/srv/datos/Videos/descargas` | `/data/descargas` | qBittorrent | `peliculas/`, `series/` e `incompletas/` |
| `/srv/datos/Videos/Películas` | `/data/Películas` | Radarr | La biblioteca de películas (del dueño, con una ACL para `multimedia`) |
| `/srv/datos/Videos/Series` | `/data/Series` | Sonarr | La biblioteca de series |

## Red

Red `multimedia` (172.30.0.0/24), con salida a internet. qBittorrent descarga en modo pasivo: nadie de fuera puede conectarse a él.

## Puertos (desde el 2026-12-06, con el dueño)

| Fuera (servidor) | Qué | Quién llega |
|---|---|---|
| 9696 TCP | Prowlarr | `<RED_LAN>` y la tailnet por `tailscale0` |
| 7878 TCP | Radarr | `<RED_LAN>` y la tailnet por `tailscale0` |
| 8989 TCP | Sonarr | `<RED_LAN>` y la tailnet por `tailscale0` |
| 5055 TCP | Seerr | `<RED_LAN>` y la tailnet por `tailscale0` |

qBittorrent no se publica: su panel, desde el servidor en `http://172.30.0.13:8080` (el 8080 de fuera es de Dozzle).

**Primera entrada desde el PC:** Prowlarr, Radarr y Sonarr piden crear un usuario y una contraseña. Elige **Forms (página de inicio de sesión)** y **Enabled** (también en la red de casa), y guárdalos en Bitwarden. Seerr, en cambio, tiene un asistente propio en `http://<IP>:5055/setup` (Jellyfin, Radarr y Sonarr).

El filtro está en `DOCKER-USER`, con `/etc/systemd/system/homelab-multimedia-lan.service` (cambia `<RED_LAN>` por la red de casa, de `docs/glosario.md` y `~/privado/casa.md`):

```ini
[Unit]
Description=Homelab: Prowlarr, Radarr y Sonarr (9696, 7878, 8989) solo desde la LAN y la tailnet, en DOCKER-USER
After=docker.service
Requires=docker.service
PartOf=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 9696 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 9696 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 7878 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 7878 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8989 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8989 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 5055 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 5055 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 9696 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 9696 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 7878 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 7878 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8989 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8989 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 5055 --ctdir ORIGINAL -i tailscale0 -s 100.64.0.0/10 -j RETURN
ExecStop=-/usr/sbin/iptables -D DOCKER-USER -p tcp -m conntrack --ctstate DNAT --ctorigdstport 5055 --ctdir ORIGINAL ! -s <RED_LAN> -j DROP

[Install]
WantedBy=docker.service
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now homelab-multimedia-lan.service
```
**Primero la unidad y después `docker compose up -d`:** así los puertos nunca están abiertos sin filtro. Para cerrarlo: quita los `ports:` del `compose.yaml`, `up -d` y `sudo systemctl disable --now homelab-multimedia-lan.service`.

Desde fuera de casa, por la tailnet, además hay que añadir `"tcp:9696"`, `"tcp:7878"`, `"tcp:8989"` y `"tcp:5055"` a la política de Tailscale, como los otros paneles.
