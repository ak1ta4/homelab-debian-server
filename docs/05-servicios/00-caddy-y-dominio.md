# Fase 5, paso 0: dominio propio y HTTPS con Caddy (DNS-01)

> **Versiones usadas:** Caddy `2.11` (imágenes oficiales `caddy:2.11-builder-alpine` y `caddy:2.11-alpine`) con `github.com/caddy-dns/cloudflare`, AdGuard Home v1.0.0, Docker Engine 29.10.1, Compose 5.8.1.

## 1. Qué vamos a hacer y por qué

**En sencillo:** todos los servicios del servidor pasan a tener direcciones limpias por HTTPS con certificado válido (`https://homelab.<DOMINIO>`, `https://vault.<DOMINIO>`, `https://fotos.<DOMINIO>`, etc.), funcionando **sin VPN dentro del Wi-Fi de casa** y con la misma dirección desde fuera mediante Tailscale, **sin abrir ningún puerto a internet**.

**Técnicamente:**
- **Certificado comodín (`*.<DOMINIO>`):** Caddy solicita y renueva un único certificado de Let's Encrypt usando el reto **DNS-01** contra la API de Cloudflare. No necesita exponer el puerto 80/443 a internet ni publica los nombres de cada servicio en los registros públicos de certificados (*Certificate Transparency*).
- **Split-horizon DNS en AdGuard Home:** `||<DOMINIO>^` devuelve `<IP_SERVIDOR>` para `<RED_LAN>` y `<IP_TAILSCALE_SERVIDOR>` para la tailnet (`100.64.0.0/10`). En el DNS público de Cloudflare no se publica ninguna IP de casa.
- **Caddy en Docker con `network_mode: host`:** respeta las reglas de UFW de los puertos 80 y 443 (solo `<RED_LAN>` y `tailscale0`), sin saltarse UFW y llegando directamente a los servicios que escuchan en `127.0.0.1`.
- **Panel propio detrás de Caddy:** un drop-in de systemd (`/etc/systemd/system/homelab-panel.service.d/detras-de-caddy.conf`) mueve `homelab-panel` a `127.0.0.1:8800` sin tocar su código.

## 2. Requisitos y estado inicial

- Dominio propio `<DOMINIO>` con DNS gestionado en Cloudflare.
- AdGuard Home funcionando como DNS de casa y de la tailnet ([Fase 4](../04-dns.md)).
- Reglas de UFW para los puertos 80 y 443 desde `<RED_LAN>` y `tailscale0` (ya puestas en el [paso 5.11](11-panel-propio.md)).

## 3. Pasos

### 3.1 Token de API en Cloudflare (el dueño)

En el panel de Cloudflare (**My Profile → API Tokens → Create Token**):
1. Permisos mínimos:
   - `Zone` → `DNS` → `Edit`
   - `Zone` → `Zone` → `Read`
2. Recurso: **Include → Specific zone → `<DOMINIO>`**.
3. Sin caducidad (para renovaciones automáticas cada 60 días) y sin filtro de IP (la IP pública de casa puede cambiar).
4. Guardar el token en Vaultwarden. Nunca va al repositorio ni al chat.

### 3.2 Reescrituras DNS en AdGuard Home (el dueño)

En AdGuard (`http://<IP_SERVIDOR>:3000`), **Filtros → Reglas de filtrado personalizadas**, añadir al final:
```text
||<DOMINIO>^$client=<RED_LAN>,dnsrewrite=NOERROR;A;<IP_SERVIDOR>
||<DOMINIO>^$client=100.64.0.0/10,dnsrewrite=NOERROR;A;<IP_TAILSCALE_SERVIDOR>
```
**Aplicar.** La regla cubre `<DOMINIO>` y todos sus subdominios `*.<DOMINIO>`.

### 3.3 Instalar Caddy y mover el panel detrás (el dueño, como root)

```bash
sudo bash /opt/homelab/stacks/caddy/instalar.sh
```
La primera vez pide el dominio y el token de Cloudflare sin mostrarlo en pantalla, guarda `/srv/caddy/.env` (`600`), compila Caddy con `caddy-dns/cloudflare`, mueve `homelab-panel` a `127.0.0.1:8800`, arranca Caddy, actualiza `VAULTWARDEN_DOMINIO` y los enlaces del panel, y ejecuta 12 pruebas reales. Si falla la emisión del certificado, revierte automáticamente el panel al 443.

**Resultado:** 12 líneas `BIEN` y `HECHO: todos los servicios activos por HTTPS en *.<DOMINIO>.`

### 3.4 Actualizar las apps (el dueño)

- **Bitwarden** (PC, extensión e iPhone): cerrar sesión y entrar en **Autoalojado** con `https://vault.<DOMINIO>`.
- **Immich:** `https://fotos.<DOMINIO>`.
- **Jellyfin:** `https://jellyfin.<DOMINIO>`.
- **Obsidian LiveSync:** `https://obsidian.<DOMINIO>`.

## 4. Verificación

- [x] Caddy corre como usuario `caddy` (sin root) y solo en IPv4 (2026-12-09).
- [x] Certificado comodín `*.<DOMINIO>` emitido por Let's Encrypt mediante DNS-01 (2026-12-09).
- [x] Las 12 pruebas de `instalar.sh` pasan (`homelab`, `vault`, `jellyfin`, `fotos`, `obsidian`, `adguard`, `beszel`, `dozzle`, `syncthing`, `wazuh` y redirección HTTP 80 → 308) (2026-12-09).
- [x] Acceso desde el PC y el iPhone en el Wi-Fi de casa **sin VPN** a `https://homelab.<DOMINIO>` y `https://vault.<DOMINIO>` (2026-12-09).
- [ ] Tras un reinicio del servidor: Caddy arranca solo y el panel vuelve en `127.0.0.1:8800`.

## 5. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| Falla la verificación DNS-01 al pedir el certificado | Token sin permiso `Zone:Read` o `DNS:Edit`, o propagación lenta | Revisar `sudo docker logs caddy` y los permisos del token en Cloudflare |
| Un subdominio no resuelve en casa | Falta la regla en AdGuard o el dispositivo usa un DNS público | Comprobar `nslookup homelab.<DOMINIO> <IP_SERVIDOR>` |
| Syncthing rechaza la conexión (`Host check error`) | Cabecera `Host` distinta a `localhost:8384` | Ya resuelto en `Caddyfile` con `header_up Host localhost:8384` |

## 6. Cómo revertirlo

```bash
sudo docker compose -f /srv/caddy/compose.yaml down
sudo rm -f /etc/systemd/system/homelab-panel.service.d/detras-de-caddy.conf
sudo systemctl daemon-reload
sudo systemctl restart homelab-panel.service
```
El panel propio vuelve al 443/80 con su certificado interno y Vaultwarden sigue accesible por Tailscale Serve (9443) restaurando `/srv/vaultwarden/.env.bak-AAAAMMDD`.

## 7. Seguridad

- **Cero exposición a internet:** no se abre ningún puerto en el router ni se publica ninguna IP privada en Cloudflare.
- **Certificado comodín:** evita filtrar nombres internos de servicios en *Certificate Transparency*.
- **Mínimo privilegio:** contenedor como usuario `caddy`, `read_only: true`, `cap_drop: ALL`, solo `NET_BIND_SERVICE`, `no-new-privileges: true` y `admin off`.
- **Token acotado:** `/srv/caddy/.env` solo legible por `root` (`600`), limitado a una sola zona DNS en Cloudflare y excluido del repositorio.
- **Copias:** `/srv/caddy` entra en el repositorio `sistema` de las copias nocturnas con restic.

<!--
## 8. Para la entrevista

**En 30 segundos:** "Para tener HTTPS válido en casa sin abrir puertos a internet ni depender de una VPN en el Wi-Fi local, monté Caddy en Docker con el módulo DNS-01 de Cloudflare pidiendo un único certificado comodín. AdGuard resuelve el dominio a la IP local dentro de casa y a la de Tailscale fuera, mientras que en el DNS público no hay registros de casa. Caddy corre sin root con `network_mode: host` para respetar UFW, y el panel propio se movió a `127.0.0.1:8800` mediante un drop-in de systemd con vuelta atrás automática."
-->

## Fuentes

- Caddy: [Automatic HTTPS](https://caddyserver.com/docs/automatic-https), [Docker Hub oficial](https://hub.docker.com/_/caddy) y [caddy-dns/cloudflare](https://github.com/caddy-dns/cloudflare). Leídas el 2026-12-09.
