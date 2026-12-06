# ADR 0021: catálogo y descargas con Prowlarr, Radarr, Sonarr y qBittorrent, sin VPN ni puertos

- **Estado:** en pausa (2026-12-06): el dueño quiere replantearlo. Se aceptó el 2026-12-05 y las piezas internas se hicieron y probaron. Ahora los contenedores están quitados y su configuración, guardada ([README del stack](../../stacks/multimedia/README.md#en-pausa)).
- **Decide:** el dueño: pedir desde la app de Jellyfin de la tele, sin VPN y sin abrir puertos, después de las copias.

## Contexto

El dueño quiere un catálogo amplio y pedir desde la tele que el servidor descargue y coloque la película o la serie en Jellyfin. El servidor no es la puerta de enlace, no hay VPN contratada y no se abre nada en el router.

## Opciones

| Pieza | Elegida | Alternativas | Por qué |
|---|---|---|---|
| Buscar y colocar | Radarr y Sonarr | Medusa, CouchPotato | Los estándar, mantenidos, con API y con Seerr |
| Indexadores | Prowlarr | Jackett | Sincroniza solo con Radarr y Sonarr |
| Descarga | qBittorrent | Transmission, Deluge | El que más usan Radarr y Sonarr; WebUI y API completas |
| Imágenes | linuxserver.io | hotio, oficiales | Documentan el modo sin root; qBittorrent también tiene imagen oficial, pero así son todas iguales |
| Peticiones | Seerr (pendiente) | Jellyseerr, Overseerr | Seerr es la unión de los dos, estable desde 2026 |

## Decisión

- **Sin root** (modo non-root de linuxserver, usuario `multimedia`), sin capacidades y con `no-new-privileges`. **Sin `read_only`:** linuxserver no da soporte a los dos modos a la vez.
- **Sin puertos publicados** y qBittorrent **sin UPnP ni NAT-PMP**: descarga en modo pasivo. Los paneles de Prowlarr, Radarr y Sonarr, abiertos a la LAN y la tailnet el 2026-12-06, con el dueño (`DOCKER-USER`).
- **Descargas dentro del subvolumen Videos**, y Radarr y Sonarr con un solo montaje `/data`, para enlazar en vez de copiar.
- **Compartir hasta ratio 1 o 7 días**, y subida limitada a 2 MiB/s.
- **Fuentes:** sin indexadores de serie. Se probó con Internet Archive y se quitó a petición del dueño. El agente no busca, recomienda ni configura sitios que repartan copias sin permiso. Los que añada el dueño son su decisión y su responsabilidad, y no se recogen en el repositorio.

## Consecuencias

- Funciona de punta a punta con fuentes legales (probado con una película de dominio público).
- Las piezas funcionan igual con cualquier fuente que añada el dueño.
- **Sin VPN**, la IP de casa es visible para el resto del torrent y para el proveedor.
- Cuatro servicios más con historial de fallos de seguridad: sin exponer y en el actualizador automático.
- Lo que se descarga no va en las copias: se puede volver a conseguir. La configuración de `/srv/multimedia` sí.
