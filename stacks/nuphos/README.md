# Stack Nuphos (self-hosted + OpenCode Go)

> **Estado (2026-12-17): proyecto suspendido.** Los 5 contenedores están parados (`restart=no`) y sus datos y volúmenes se conservan. El cockpit principal activo es Orca Remote Server ([guía](../../docs/07-ia-local/03-orca-servidor-y-flujo.md)). Esta guía se mantiene como referencia para reactivar el stack.

Despliegue 100% local de [nuphos/nuphos](https://github.com/nuphos/nuphos) (Apache-2.0) detrás de Caddy y accesible solo desde `<RED_LAN>` y la tailnet.

## Decisiones de seguridad y recursos

- **Red `data` interna (`internal: true`):** `mongo` y `redis` solo hablan con `backend`. El contenedor `runtime` (donde corren los agentes) no tiene acceso a la base de datos ni monta `docker.sock`.
- **Puertos solo en loopback:** `backend` en `127.0.0.1:3100` (el `3000` es de AdGuard) y `rustfs` en `127.0.0.1:9100`.
- **Telemetría desactivada:** `NUPHOS_TELEMETRY_KEY` queda vacía; no contacta con `telemetry.nuphos.ai`.
- **RAM acotada:** Mongo capado a `0.5 GB` de caché WiredTiger (`mem_limit: 900m`), Redis a `64 MB` (`mem_limit: 96m`) para habilitar crons y colas en segundo plano.

## Despliegue en el servidor

1. Clonar el código fuente de Nuphos (necesario para compilar `backend`):
   ```bash
   sudo git clone --depth 1 https://github.com/nuphos/nuphos.git /opt/nuphos-src
   ```

2. Generar `.env` con secretos aleatorios:
   ```bash
   cd /opt/homelab/stacks/nuphos
   sudo bash init-env.sh
   ```

3. Levantar el stack:
   ```bash
   sudo docker compose up -d --build
   sudo docker compose ps
   ```
   **Resultado:** `nuphos-mongo`, `nuphos-redis`, `nuphos-rustfs` y `nuphos-backend` en estado `healthy`.

4. Crear usuario y equipo inicial (sin SMTP externo):
   ```bash
   sudo docker compose exec backend nuphos-admin bootstrap --email admin@<DOMINIO> --team Homelab
   ```
   Anota el `team_id`, el código de inicio de sesión de 6 dígitos y añade `ATLAS_ADMIN_TEAM_ID=<team_id>` en `.env`.

5. Unir el contenedor `runtime` al equipo:
   ```bash
   sudo docker compose exec backend nuphos-admin join-token --team <team_id> --label homelab-opencode
   ```
   Pega el token `nbj_...` en `NUPHOS_JOIN_TOKEN=` dentro de `.env` y reinicia `backend` y `runtime`:
   ```bash
   sudo docker compose up -d backend runtime
   ```

6. Conectar **OpenCode Go** dentro del `runtime` (se guarda en el volumen `runtime-home`):
   ```bash
   sudo docker compose exec -it runtime opencode auth login
   ```
   Selecciona OpenCode / OpenCode Go y pega tu clave de suscripción de OpenCode Console.

7. Recargar Caddy para exponer `https://nuphos.<DOMINIO>` y `https://nuphos-s3.<DOMINIO>`:
   ```bash
   cd /opt/homelab/stacks/caddy
   sudo docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile
   ```

8. En **Nuphos Desktop** o **Nuphos iOS**: pulsa **Self-hosted? Set API endpoint**, introduce `https://nuphos.<DOMINIO>` e inicia sesión con el email y el código de 6 dígitos.
