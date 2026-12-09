# ADR 0024: Vaultwarden en el servidor, solo por la tailnet con Tailscale Serve

- **Estado:** actualizada (2026-12-09): desde la [Fase 5, paso 0](../05-servicios/00-caddy-y-dominio.md), el dueño compró `<DOMINIO>` y Caddy sirve Vaultwarden en `https://vault.<DOMINIO>` (sin VPN en casa y con Tailscale fuera). Tailscale Serve (9443) queda como respaldo opcional.
- **Revisar cuando:** el dueño confirme que ya no usa el acceso de respaldo en el puerto 9443 y quiera apagarlo.
- **Decide:** el dueño. Quiere el gestor de contraseñas en local, sin la nube de Bitwarden. Entre las dos formas de tener HTTPS de verdad, eligió la más segura (la B).

## Contexto

Las apps de Bitwarden y su web solo funcionan con HTTPS y un certificado de confianza: la web usa la Web Crypto API del navegador, que pide un contexto seguro. El certificado propio del panel no les vale. El dominio propio (paso 5.0) sigue aplazado.

## Opciones

| | A. Dominio propio | B. Tailscale Serve (elegida) |
|---|---|---|
| Certificado | Let's Encrypt por DNS-01 con Cloudflare | Let's Encrypt para `homelab.<NOMBRE_TAILNET>`, lo pide y renueva Tailscale |
| Quién llega | La LAN y la tailnet | Solo la tailnet, y solo lo que permita su política |
| Secretos en el servidor | Un token de Cloudflare que puede cambiar el dominio | Ninguno nuevo |
| Coste | Unos 10 € al año | Gratis |
| Pega | Más piezas: dominio, Cloudflare, Caddy | Sin Tailscale no se sincroniza (las apps guardan copia y funcionan sin conexión). El nombre de la tailnet y del servidor quedan en los registros públicos de certificados |

## Decisión

B. Vaultwarden en Docker, escuchando solo en `127.0.0.1:8000`. Tailscale Serve lo publica en el 9443 de la tailnet con HTTPS. No va en el 443: Serve atiende ese puerto antes que el sistema y taparía el panel por la tailnet.

Endurecido: usuario propio, sin capacidades, sistema de archivos de solo lectura, alta e invitaciones cerradas (se abre una vez para la cuenta del dueño), sin pistas de contraseña y sin `/admin` (sin `ADMIN_TOKEN`). Sin notificaciones push: irían por los servidores de Bitwarden. Las apps sincronizan al abrirse.

## Consecuencias

- El PC, el iPhone y el iPad necesitan Tailscale para sincronizar.
- La copia nocturna la incluye (repositorio `sistema`, con la base volcada en coherente).
- **La clave de restic no puede depender solo de Vaultwarden:** si muere el servidor, muere el almacén, y su copia está cifrada con esa clave. Va también en papel.
- Si algún día hay dominio propio (5.0), se puede pasar a la A sin perder nada: solo cambia la dirección.
