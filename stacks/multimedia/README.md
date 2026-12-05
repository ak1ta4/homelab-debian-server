# Multimedia: catálogo y descargas para Jellyfin

> **Versión usada:** qBittorrent 5.3.1, Prowlarr 3.1.0, Radarr 7.0.3 y Sonarr 4.0.20, imágenes de linuxserver.io fijadas por digest. Docker Engine 29.10.1, Compose 5.8.1.

La guía completa, con el porqué, está en [`docs/05-servicios/10-multimedia.md`](../../docs/05-servicios/10-multimedia.md). Aquí, solo los archivos del stack.

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/multimedia/`. Cuatro contenedores con el usuario `multimedia` (modo non-root de linuxserver), sin capacidades y con `no-new-privileges`. **Sin puertos publicados.**
- [`.env.example`](.env.example): `/srv/multimedia/.env` (root, `600`) con el UID y GID de `multimedia` y las claves de API. Lo crea `instalar.sh`.
- [`qBittorrent.conf`](qBittorrent.conf): configuración inicial: sin UPnP ni NAT-PMP, y sin contraseña solo desde la red interna `multimedia`.
- [`instalar.sh`](instalar.sh): usuario, carpetas, `.env`, arranque y conexión.
- [`configurar.py`](configurar.py): conecta las piezas por sus API (lo llama `instalar.sh`; se puede repetir).
- `qbittorrent/`, `prowlarr/`, `radarr/` y `sonarr/` (de `multimedia`, `700`): configuración y bases de datos. **No van al repositorio.**

## Rutas

| En el servidor | En el contenedor | Quién | Qué |
|---|---|---|---|
| `/srv/datos/Videos` | `/data` | Radarr y Sonarr | Descargas y biblioteca en un solo montaje, para enlazar en vez de copiar |
| `/srv/datos/Videos/descargas` | `/data/descargas` | qBittorrent | `peliculas/`, `series/` e `incompletas/` |
| `/srv/datos/Videos/Películas` | `/data/Películas` | Radarr | La biblioteca de películas (del dueño, con una ACL para `multimedia`) |
| `/srv/datos/Videos/Series` | `/data/Series` | Sonarr | La biblioteca de series |

## Red

Red `multimedia` (172.30.0.0/24), con salida a internet y sin puertos publicados. qBittorrent descarga en modo pasivo: nadie de fuera puede conectarse a él.
