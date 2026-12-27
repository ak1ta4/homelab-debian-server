# Immich: fotos

> **Versión usada:** Immich `v4.0.1`, immich-folder-album-creator `3.0.0`, Valkey 9 y Postgres 14 con VectorChord 0.4.3 (las imágenes de la versión, con su digest; subida PG 14 -> 19 recomendada antes de v5). Docker Engine 29.10.2, Compose 5.8.1.

La guía completa, con el porqué, está en la [Fase 5, paso 6](../../docs/05-servicios/06-fotos.md). Aquí, solo los archivos del stack.

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/immich/`. Los cuatro contenedores con el usuario `immich`, sin capacidades y con `no-new-privileges`. Parte del `docker-compose.yml` de la versión y de `docker-compose.rootless.yml`.
- [`.env.example`](.env.example): cópialo como `.env` (permisos `600`) con los UID y GID, y una contraseña aleatoria para la base de datos.
- [`albumes.sh`](albumes.sh): crea la clave de API de los álbumes por carpeta (sin mostrarla) y los álbumes. Servicio `albumes` del compose, immich-folder-album-creator `3.0.0` fijado por digest ([guía, 4.6](../../docs/05-servicios/06-fotos.md#46-álbumes-por-carpeta)).
- [`aceleracion.sh`](aceleracion.sh): convierte los vídeos con la AMD (VAAPI, solo `renderD128`), con prueba y vuelta a la CPU si falla ([guía, 4.7](../../docs/05-servicios/06-fotos.md#47-vídeos-con-la-gráfica-amd)).
- `albumes.clave` (de `immich`, `400`): la clave de API de los álbumes. **No va al repositorio.**
- `postgres/`, `redis/`, `cache/` y `ml-model-cache/` (de `immich`, permisos `700`): base de datos, caché de Redis/Valkey, caché de servidor (`/cache`, añadido en `v4.0.1`) y modelos de IA. **No van al repositorio.**

## Rutas

| En el servidor | En el contenedor | Qué |
|---|---|---|
| `/srv/datos/immich` | `/data` | Lo subido a Immich, miniaturas, vídeos convertidos y volcados de la base de datos (`backups/`) |
| `/srv/immich/cache` | `/cache` | Caché del servidor (`immich-server`, añadido en `v4.0.1`) |
| `/srv/immich/postgres` | `/var/lib/postgresql/data` | Base de datos, en el NVMe: Immich la quiere en disco local y rápido |
| `/srv/datos/archivos/pc/imagenes` | `/mnt/pc-imagenes` (`:ro`) | Imágenes del PC, como biblioteca externa en solo lectura |

## Puertos

| Fuera (servidor) | Dentro | Para qué | Quién llega |
|---|---|---|---|
| 2283 TCP | 2283 | Web y app | `<RED_LAN>` y la tailnet por `tailscale0` |

El filtro está en `DOCKER-USER`, con `homelab-immich-lan.service` ([guía, apartado 4.2](../../docs/05-servicios/06-fotos.md#42-reglas-en-docker-user)). Postgres y Valkey no publican nada.

## Actualizar

Desde la Fase 5.2 G, **se actualiza solo** cada noche si la versión es compatible, con copia, comprobación y vuelta atrás ([guía](../../docs/05-servicios/02-actualizador.md)). A mano, solo las versiones grandes o con cambios que rompen.

La versión está fijada en `.env` y las imágenes de Valkey y Postgres, por digest. **Antes de actualizar**, lee las [notas de la versión](https://github.com/immich-app/immich/releases) y compara el `docker-compose.yml` nuevo con este: a veces cambian las imágenes de la base de datos. A mano no se puede volver a una versión anterior; el actualizador sí, porque copia la base de datos en frío antes. Después:
```bash
sudo docker compose -f /srv/immich/compose.yaml pull
```
```bash
sudo docker compose -f /srv/immich/compose.yaml up -d
```
La app del móvil tiene que ser de la misma versión mayor (`v4`) que el servidor.
