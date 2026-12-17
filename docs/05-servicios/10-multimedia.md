# Fase 5, paso 10: catálogo y descargas para Jellyfin

> **Versiones usadas:** qBittorrent 5.3.1, Prowlarr 3.1.0, Radarr 7.0.3, Sonarr 4.0.20 y Seerr 3.5.2 (imágenes fijadas por digest), más Jackett v0.25.118, FlareSolverr 3.5.2 y el proxy `quicproxy` para los trackers españoles (2026-12-09). Docker Engine 29.10.1, Compose 5.8.1. Jellyfin 12.4.

> **En pausa desde el 2026-12-06.** El dueño quiere replantear el plan. Los cuatro contenedores y sus imágenes están quitados; la configuración sigue en `/srv/multimedia`. Qué se guardó y cómo retomarlo: [README del stack](../../stacks/multimedia/README.md#en-pausa).

## 1. Qué vamos a hacer y por qué

**En sencillo:** pedir una película o una serie y que el servidor la busque, la descargue, le ponga nombre y la coloque en la biblioteca de Jellyfin, sin tocar nada a mano. La idea final es pedirla desde la app de Jellyfin de la tele (pendiente: 4.4).

**Técnicamente:**
- **Prowlarr** reúne los sitios de búsqueda (indexadores) y se los da a Radarr y Sonarr. **No trae ninguno de serie:** los añade el dueño (4.2).
- **Radarr** (películas) y **Sonarr** (series) buscan, eligen la versión, la mandan a **qBittorrent** y, al terminar, la enlazan en la biblioteca con el nombre que espera Jellyfin.
- Todo en Docker, sin VPN y sin abrir nada en el router (lo decidió el dueño):
  - qBittorrent **sin UPnP ni NAT-PMP**, así que no abre puertos en el router por su cuenta. Descarga en modo pasivo;
  - los paneles de Prowlarr, Radarr y Sonarr, abiertos a la LAN y la tailnet el 2026-12-06, con el dueño (puertos 9696, 7878 y 8989, limitados en `DOCKER-USER`; ver el [README del stack](../../stacks/multimedia/README.md#puertos-desde-el-2026-12-06-con-el-dueño)). qBittorrent, solo desde el servidor.
- Contenedores con el usuario `multimedia`, sin capacidades y con `no-new-privileges`.
- Decisión y alternativas: [ADR 0021](../decisiones/0021-catalogo-y-descargas.md).

## 2. Conceptos previos

- **Indexador:** un buscador de torrents. Prowlarr habla con ellos y los demás preguntan a Prowlarr.
- **Enlace duro (hardlink):** el mismo archivo con dos nombres. La película descargada aparece en la biblioteca sin ocupar el doble y sin copiarse. Solo funciona dentro del mismo sistema de archivos (en btrfs, del mismo subvolumen) y del mismo montaje del contenedor.
- **Ratio:** lo subido entre lo bajado. Con ratio 1 se devuelve lo mismo que se ha recibido.
- **Modo pasivo:** sin un puerto abierto en el router, el cliente solo conecta hacia fuera. Funciona, a veces más lento.

## 3. Requisitos y estado inicial

- Jellyfin ([Fase 2](../02-escritorio-remoto.md) y su [stack](../../stacks/jellyfin/README.md)), con la biblioteca `Películas` en `/srv/datos/Videos/Películas`.
- `/srv/datos/Videos` es un subvolumen de btrfs. Las descargas van **dentro** (`/srv/datos/Videos/descargas`) para poder enlazar.

## 4. Pasos

### 4.1 Instalar y conectar

```bash
sudo bash /opt/homelab/stacks/multimedia/instalar.sh
```
1. Crea el usuario de sistema `multimedia` y las carpetas:
   - `/srv/datos/Videos/descargas/{peliculas,series,incompletas}` y `/srv/datos/Videos/Series`, de `multimedia`;
   - en `Películas`, que es del dueño, **solo una ACL** para que `multimedia` pueda crear carpetas. No cambia el dueño ni los permisos de lo que ya hay.
2. Crea `/srv/multimedia/.env` (root, `600`) con las claves de API, generadas allí y sin mostrarlas, y copia la configuración inicial de qBittorrent (sin UPnP ni NAT-PMP, y sin contraseña solo desde la red interna `multimedia`).
3. Arranca los cuatro contenedores y los conecta con `configurar.py`:
   - **qBittorrent:** descargas en `/data/descargas/peliculas` y `/data/descargas/series` (por categoría), comparte hasta ratio 1 o 7 días y después para, y subida máxima de 2 MiB/s;
   - **Radarr:** carpeta `/data/Películas`, descarga con qBittorrent, renombra al importar y títulos y sinopsis en castellano;
   - **Sonarr:** carpeta `/data/Series`, descarga con qBittorrent y renombra al importar;
   - **Prowlarr:** conectado a Radarr y Sonarr, sin indexadores.

   **Resultado:** cada pieza con su versión, y `Prowlarr llega a Radarr` y `Prowlarr llega a Sonarr`.
4. Comprueba que los cuatro corren como `multimedia` y que no publican puertos.

### 4.2 Indexadores (el dueño)

En Prowlarr, **Indexers → Add Indexer**. Cada uno que se añade pasa solo a Radarr y Sonarr. Qué fuentes se usan es decisión y responsabilidad del dueño, y no se recogen en el repositorio.

Para pedir: desde la web de Radarr y Sonarr (4.3); con Seerr (4.5), desde el móvil o la tele.

### 4.3 Entrar en los paneles desde el escritorio del servidor

Sin tocar el firewall ni SSH (que tiene los túneles desactivados): con Moonlight al escritorio del servidor y su navegador.

| Panel | Dirección |
|---|---|
| Prowlarr | `http://172.30.0.10:9696` |
| Radarr | `http://172.30.0.11:7878` |
| Sonarr | `http://172.30.0.12:8989` |
| qBittorrent | `http://172.30.0.13:8080` (sin contraseña desde el propio servidor) |

**La primera vez**, Prowlarr, Radarr y Sonarr enseñan **Authentication Required**: elegir **Forms (Login Page)**, poner usuario y contraseña y guardarlos en Bitwarden. Hasta ese momento, el panel está abierto para quien llegue a él, que solo es el propio servidor.

### 4.4 Paneles para la LAN y la tailnet (con el dueño)

**Pendiente:** es firewall, así que se hace con el dueño delante. Igual que con el resto de servicios:
1. Publicar cada panel y abrirlo solo para `<RED_LAN>` y la tailnet en `DOCKER-USER`, y añadirlo a la política de Tailscale.
2. Si no se hizo en 4.3, crear el usuario y la contraseña de cada panel. En qBittorrent, en **Herramientas → Opciones → Web UI**: desde fuera de la red `multimedia` pide contraseña.
3. Tarjetas en Homepage.

### 4.5 Seerr y la tele (con el dueño)

**Pendiente:**
1. Seerr (v3.5.2) conectado a Jellyfin. Su asistente pide entrar con la cuenta de administrador de Jellyfin, así que lo hace el dueño.
2. Biblioteca `Series` en Jellyfin (`/media/Series`).
3. Jellyfin Enhanced, para pedir desde la app de la tele. Prueba en la LG con el mando.

### 4.6 Trackers españoles (MejorTorrent), añadido el 2026-12-09

Prowlarr no trae definición nativa de los trackers españoles; Jackett sí (trae
`MejorTorrent.cs`). Pero MejorTorrent está protegido por Cloudflare y, además,
**solo responde por QUIC**: Cloudflare reinicia TLS sobre TCP (1.2 y 1.3) en
esa zona, y el .NET de Jackett no habla QUIC. Por eso hacen falta dos piezas
más, ambas en la red interna `multimedia` y sin puertos publicados:

- **`quicproxy/`**: termina TLS con una CA local (que Jackett confía vía
  `SSL_CERT_FILE`) y reenvía cada petición con `curl --http3`. Así la conexión
  «directa» de Jackett *devuelve* el 403 del reto de Cloudflare y
  `FlareSolverrSharp` activa su flujo de navegador.
- **`flaresolverr/`**: navegador headless que resuelve el reto
  «Just a moment...». Se le quita el ancla `*endurecido` a propósito: necesita
  escribir su caché y parchear su propio chromedriver en `/app`.

Jackett se da de alta en Prowlarr como **indexador Torznab** (su `indexerProxy`
solo cubre FlareSolverr/Http/Socks, no hay «proxy Jackett»). La ruta torznab de
Jackett es `/api/v2.0/indexers/mejortorrent/results/torznab` (el `/results`
pelado devuelve JSON para la UI web, no RSS).

```
Seerr / Radarr / Sonarr  →  Prowlarr  →  Jackett  →  quicproxy  →  FlareSolverr
                                                              ↘  Mejortorrent
```

El drop manual de torrents (soltar un `.torrent` en `\\<IP>\subidas` y que el
servidor lo cargue solo) es [`torrent-drop/`](../../stacks/multimedia/torrent-drop/):
un `.path` de systemd vigila la carpeta y la carga en qBittorrent.

## 5. Verificación

- [x] Instalado el 2026-12-05 por el agente, con `sudo` temporal y el dueño fuera. Sin cambios en el firewall, el router ni Jellyfin.
- [x] Los cuatro contenedores como `multimedia`, sin puertos publicados (`docker port` vacío y nada nuevo en `ss -tulnp`). Desde el 2026-12-06, Prowlarr, Radarr y Sonarr publican su panel, con el origen limitado a la LAN y la tailnet: desde una IP de fuera de la LAN se descarta.
- [x] qBittorrent: `upnp: false` y límites de compartir activos (leído de su API).
- [x] Prowlarr, con Internet Archive para la prueba: una búsqueda de "Night of the Living Dead 1968" da 79 resultados.
- [x] Prueba completa (2026-12-05) con *Night of the Living Dead* (1968), de dominio público:
  - Radarr pidió una versión de 1,1 GB de Internet Archive;
  - qBittorrent la bajó en modo pasivo, a unos 30 MB/s;
  - Radarr la colocó en `Películas/Night of the Living Dead (1968)/` como **enlace duro**: el mismo inodo que la descarga, con 2 enlaces;
  - el archivo es de `multimedia`, con permisos `644`: Jellyfin lo puede leer.
- Después de la prueba, Internet Archive se quitó a petición del dueño: Prowlarr queda sin indexadores.
- [x] **Búsqueda en MejorTorrent (2026-12-09), end-to-end:** Jackett con la definición nativa + quicproxy + FlareSolverr; indexador dado de alta en Prowlarr como Torznab (`HTTP 201`) y sincronizado a Radarr y Sonarr (fullSync, vía `http://prowlarr:9696/2/`). Una búsqueda `GET /api/v1/search?query=spiderman&indexerIds=2` desde Prowlarr devuelve **8 resultados reales en castellano** (Spider-Man 2002/2004/2007 SPANISH BDRip/4K, etc.) con seeders. Download clients de Radarr y Sonarr completados contra qBittorrent (`PUT /api/v3/downloadclient/{id}` → `HTTP 202`, `/api/v3/health` sin avisos).
- **Ajustes que sacó la prueba, ya hechos:** el renombrado al importar estaba desactivado, y qBittorrent guardaba en `descargas/` en vez de en la carpeta de cada categoría (faltaba la gestión automática).
- [ ] Que Jellyfin la muestre (el dueño, en la tele).
- [ ] Los paneles desde la LAN (4.4), Seerr y la tele (4.5).
- [ ] Mirar en el router que no hay puertos nuevos: UPnP está desactivado en qBittorrent, pero se confirma con el dueño.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| El panel pide usuario y no hay ninguno | `__AUTH__METHOD: Forms` en el compose se salta el asistente que lo crea | Solo `__AUTH__REQUIRED: Enabled`; el método y el usuario, en el asistente |
| Al arrancar: "read-only and as a non-root user: not supported" | linuxserver no da soporte a los dos modos a la vez | Solo non-root (`user:`), sin `read_only` |
| Radarr o Sonarr sin un indexador recién añadido | Prowlarr sincroniza unos segundos después | Esperar, o **System → Tasks → Application Indexer Sync** en Prowlarr |
| Prowlarr: `409 Conflict` al sincronizar con Radarr | El indexador ya estaba (sincronización repetida) | Nada |
| Radarr rechaza casi todo con "Unknown is not wanted" | El indexador no pone la calidad en el título (pasó con Internet Archive) | Normal; acepta las que sí la ponen. No conviene aceptar "Unknown": entran tráileres |
| Las versiones más pequeñas que acepta son tráileres | Títulos como "1080p Trailer" | Elegir a mano por tamaño, o un tamaño mínimo en **Ajustes → Calidad** |
| "Import failed: hardlink" o se copia en vez de enlazar | Descargas fuera del subvolumen Videos o en otro montaje | Que Radarr y Sonarr monten `/srv/datos/Videos` entero en `/data` |
| Radarr importa el `.ogv` y no el `.mp4` | El torrent trae varios formatos del mismo vídeo (pasó con Internet Archive) | Da igual para verlo (Jellyfin convierte si hace falta). Para elegir, en Radarr: **Interactive Search** o importar a mano |
| Radarr no puede crear la carpeta de la película | Falta la ACL de `Películas` | `getfacl -p /srv/datos/Videos/Películas`: tiene que salir `user:multimedia:rwx` |
| Jackett/FlareSolverr contra MejorTorrent: «connection reset» o un 403 sin resolver | Cloudflare solo acepta QUIC en esa zona y el .NET de Jackett no habla QUIC | Pasar el tráfico por `quicproxy` (TLS→QUIC) y dejar que `FlareSolverrSharp` detecte el 403 y resuelva el reto; verificar con `curl --http3` desde el servidor |
| Prowlarr da `HTTP 400` al crear el indexador Torznab con warnings `isWarning: true` | La validación rechaza avisos (semilla mínima, ratio…) | Añadir `?forceSave=true` al `POST /api/v1/indexer` (ProviderControllerBase los ignora) y poner valores > 0 razonables |

## 7. Cómo revertirlo

```bash
sudo docker compose -f /srv/multimedia/compose.yaml down
```
```bash
sudo setfacl -x u:multimedia -x d:u:multimedia /srv/datos/Videos/Películas
```
Las películas y series descargadas se quedan en la biblioteca. `/srv/multimedia` (configuración y claves), `/srv/datos/Videos/descargas` y el usuario `multimedia` se borran a mano, **con confirmación**: es borrar datos.

## 8. Seguridad

**Mitiga:**
- Nada expuesto a internet: sin puertos en el router (UPnP y NAT-PMP desactivados). Los paneles, solo para la LAN y la tailnet, y con usuario y contraseña que crea el dueño la primera vez.
- Contenedores sin root, sin capacidades y con `no-new-privileges`. Imágenes fijadas por digest.
- `multimedia` solo escribe en las descargas, en `Series` y en `Películas` (por la ACL). No ve los archivos del PC, las fotos ni las copias.
- Las claves de API se generan en el servidor y viven en un `.env` de root; nadie las ha visto.

**Queda:**
- **Sin VPN** (decisión del dueño): las demás personas del torrent y el proveedor de internet ven la IP de casa y qué se descarga.
- **qBittorrent sin contraseña desde la red `multimedia`**: un contenedor comprometido de esa red lo controla. Solo están las cuatro piezas.
- **Sin `read_only`:** un contenedor comprometido puede escribir en su propio sistema de archivos (se pierde al recrearlo).
- Radarr, Sonarr y qBittorrent han tenido fallos de seguridad: por eso nada expuesto. Están en el [actualizador automático](02-actualizador.md) desde el 2026-12-05.
- **Fuentes:** sin indexadores de serie. Los que se añadan son decisión y responsabilidad del dueño; el repositorio no los recoge.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Monté la cadena típica de Prowlarr, Radarr y Sonarr con qBittorrent: se pide una película y llega sola a Jellyfin. Todo sin root y sin puertos abiertos, ni en Docker ni en el router. Las descargas están en el mismo subvolumen de btrfs que la biblioteca, así que se enlazan en vez de copiarse. Lo probé de punta a punta con una película de dominio público."

**Preguntas posibles:**
- *¿Por qué un solo montaje `/data`?* Un enlace duro no cruza sistemas de archivos, subvolúmenes de btrfs ni montajes distintos del contenedor.
- *¿Por qué no read-only?* La imagen no lo soporta junto con non-root, y entre los dos, no ser root protege más.
-->

## Fuentes

- linuxserver.io: [non-root](https://docs.linuxserver.io/misc/non-root/), [read-only](https://docs.linuxserver.io/misc/read-only/) y las páginas de [Radarr](https://docs.linuxserver.io/images/docker-radarr/), [Sonarr](https://docs.linuxserver.io/images/docker-sonarr/), [Prowlarr](https://docs.linuxserver.io/images/docker-prowlarr/) y [qBittorrent](https://docs.linuxserver.io/images/docker-qbittorrent/).
- Servarr: [variables de entorno](https://wiki.servarr.com/sonarr/environment-variables).
- TRaSH Guides: [enlaces duros](https://trash-guides.info/File-and-Folder-Structure/Hardlinks-and-Instant-Moves/) y [estructura en Docker](https://trash-guides.info/File-and-Folder-Structure/How-to-set-up/Docker/).
- qBittorrent: [preferencias](https://github.com/qbittorrent/qBittorrent/blob/master/src/base/preferences.cpp) y [reenvío de puertos](https://github.com/qbittorrent/qBittorrent/blob/master/src/base/bittorrent/portforwarderimpl.cpp).
