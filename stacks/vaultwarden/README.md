# Vaultwarden: gestor de contraseñas

> **Versión usada:** Vaultwarden `1.37.5`, fijada por digest. Tailscale 1.106.4. Docker Engine 29.10.1, Compose 5.8.1.

La guía completa, con el porqué, está en la [Fase 5, paso 12](../../docs/05-servicios/12-vaultwarden.md). Aquí, solo los archivos.

## Archivos

- [`compose.yaml`](compose.yaml): va en `/srv/vaultwarden/`. Un contenedor, usuario `vaultwarden`, sin capacidades, de solo lectura salvo `datos/`. Alta de cuentas e invitaciones cerradas, sin pistas de contraseña y sin página `/admin`.
- [`.env.example`](.env.example): lo escribe `instalar.sh` (UID, GID, dirección y si el alta está abierta).
- [`instalar.sh`](instalar.sh): crea el usuario y las carpetas, arranca el contenedor, publica la web con Tailscale Serve y hace 7 pruebas. `bash instalar.sh altas` abre el alta solo para crear la cuenta del dueño; sin argumento, la cierra.
- `datos/` (de `vaultwarden`, `700`): la base de datos `db.sqlite3`, `rsa_key.pem` y los adjuntos. **No va al repositorio.** Entra en la copia nocturna (repositorio `sistema`), con la base volcada en coherente.

## Puertos

| Dónde | Puerto | Para qué | Quién llega |
|---|---|---|---|
| Servidor | 127.0.0.1:8000 | La web, sin cifrar | Solo el propio servidor |
| Tailnet | 9443 TCP (HTTPS) | Tailscale Serve, con certificado de Let's Encrypt | Los dispositivos de la tailnet que permita la política de Tailscale |

No hay regla de UFW ni de `DOCKER-USER`: nada escucha fuera de `127.0.0.1`. Tailscale atiende el 9443 de la tailnet él mismo, sin pasar por el sistema. No usa el 443 porque ahí está el panel.

## Actualizar

Desde el 2026-12-07, **se actualiza solo** cada noche si la versión es compatible: para el contenedor, copia `datos/`, cambia la versión, comprueba `/alive` dos veces y, si falla, vuelve atrás ([guía](../../docs/05-servicios/02-actualizador.md)).
