# AdGuard Home: DNS con bloqueo de anuncios

> **Versión usada:** imagen `adguard/adguardhome:v1.0.1`, fijada por digest (la puso el actualizador el 2026-12-06; antes, `v1.0.0`). Docker Engine 29.10.1, Compose 5.8.1.

La guía completa, con el porqué, está en la [Fase 4](../../docs/04-dns.md). Aquí, solo los archivos del stack.

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/adguard/`. Usuario `adguard` sin privilegios, sin capacidades salvo `NET_BIND_SERVICE` y con `no-new-privileges`.
- [`.env.example`](.env.example): cópialo como `.env` junto a `compose.yaml`, con el UID y el GID de `adguard`.
- `work/` y `conf/` (propiedad de `adguard`, permisos `700`): datos y configuración. **No van al repositorio**: `conf/AdGuardHome.yaml` guarda el hash de la contraseña del panel.

## Puertos

| Fuera (servidor) | Dentro (contenedor) | Para qué | Quién llega |
|---|---|---|---|
| 53 UDP y TCP | 5353 | DNS | `<RED_LAN>` y la tailnet por `tailscale0` |
| 3000 TCP | 3000 | Panel web | Solo `<RED_LAN>` |

El filtro está en `DOCKER-USER`, con `homelab-adguard-lan.service` ([Fase 4, apartado 4.2](../../docs/04-dns.md#42-reglas-en-docker-user)).

## Actualizar

Desde la Fase 5.2 G, **se actualiza solo** cada noche si la versión es compatible, con copia, comprobación y vuelta atrás ([guía](../../docs/05-servicios/02-actualizador.md)). A mano, solo las versiones grandes o con cambios que rompen.

La imagen está fijada. Para cambiar de versión, consulta las [notas de la versión](https://github.com/AdGuardTeam/AdGuardHome/releases) y cambia la etiqueta en `compose.yaml`. Después:
```bash
sudo docker compose -f /srv/adguard/compose.yaml pull
```
```bash
sudo docker compose -f /srv/adguard/compose.yaml up -d
```

## Actualizar

1. Lee las [notas de la versión](https://github.com/AdguardTeam/AdGuardHome/releases) y comprueba que la API que usa Homepage (`/control/stats`) sigue en ellas.
2. Saca el digest de la versión nueva y cambia la línea `image:`.
3. Copia `compose.yaml` y `conf/` con la fecha. Después:
   ```bash
   sudo docker compose -f /srv/adguard/compose.yaml pull
   ```
   ```bash
   sudo docker compose -f /srv/adguard/compose.yaml up -d
   ```
4. Comprueba que resuelve con `dig @<IP_SERVIDOR> example.com` y que `dns.google` sigue bloqueado. Si no, vuelve a las copias.

Durante el cambio, la casa usa el DNS de respaldo. Windows puede quedarse con él un rato: desactiva y activa la red.
