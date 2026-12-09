# Caddy: proxy inverso HTTPS con DNS-01

> **Versión usada:** Caddy `2.11` (imágenes oficiales `caddy:2.11-builder-alpine` y `caddy:2.11-alpine`) con `github.com/caddy-dns/cloudflare`.

La guía completa está en la [Fase 5, paso 0](../../docs/05-servicios/00-caddy-y-dominio.md).

## Archivos

- [`Dockerfile`](Dockerfile): compila Caddy oficial con el módulo DNS-01 de Cloudflare mediante `xcaddy`.
- [`compose.yaml`](compose.yaml): contenedor sin root (`caddy`), `network_mode: host` (respeta las reglas de UFW de 80/443 y llega a los servicios en `127.0.0.1`), solo lectura salvo `data/` y `config/`, sin capacidades salvo `NET_BIND_SERVICE`.
- [`Caddyfile`](Caddyfile): certificado comodín `*.<DOMINIO>` por DNS-01 de Cloudflare (resolvedores `1.1.1.1` y `1.0.0.1`), sin API de administración (`admin off`) y solo IPv4 (`default_bind 0.0.0.0`).
- [`.env.example`](.env.example): plantilla para `/srv/caddy/.env` (permisos `600`, solo root; nunca en Git).
- [`instalar.sh`](instalar.sh): crea el usuario `caddy`, pide dominio y token sin mostrarlo si no existe `.env`, compila la imagen, mueve el panel propio a `127.0.0.1:8800` con un drop-in de systemd, arranca Caddy, actualiza `VAULTWARDEN_DOMINIO` y los enlaces del panel, y ejecuta 12 pruebas. Si falla el certificado, revierte automáticamente el panel al 443.

## Puertos

| Dónde | Puerto | Para qué | Quién llega |
|---|---|---|---|
| Servidor (UFW) | 80 TCP | Redirección automática a HTTPS | `<RED_LAN>` y `tailscale0` |
| Servidor (UFW) | 443 TCP | Proxy inverso HTTPS (`*.<DOMINIO>`) | `<RED_LAN>` y `tailscale0` |

## Subdominios

- `homelab.<DOMINIO>` (y `<DOMINIO>`): panel propio (`127.0.0.1:8800`)
- `vault.<DOMINIO>`: Vaultwarden (`127.0.0.1:8000`)
- `jellyfin.<DOMINIO>`: Jellyfin (`127.0.0.1:8096`)
- `fotos.<DOMINIO>`: Immich (`127.0.0.1:2283`)
- `obsidian.<DOMINIO>`: Obsidian LiveSync / CouchDB (`127.0.0.1:5984`)
- `adguard.<DOMINIO>`: AdGuard Home (`127.0.0.1:3000`)
- `beszel.<DOMINIO>`: Beszel (`127.0.0.1:8090`)
- `dozzle.<DOMINIO>`: Dozzle (`127.0.0.1:8080`)
- `syncthing.<DOMINIO>`: Syncthing (`127.0.0.1:8384`)
- `wazuh.<DOMINIO>`: Wazuh Dashboard (`127.0.0.1:8443`)
