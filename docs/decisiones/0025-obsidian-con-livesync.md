# ADR 0025: notas de Obsidian con LiveSync y CouchDB, solo por la tailnet

- **Estado:** aceptada (2026-12-07)
- **Decide:** el dueño ("prepara el obsidian"), sobre el plan de la Fase 5 (paso 5.5)

## Contexto

El paso 5.5 esperaba a tener HTTPS, porque Obsidian en el móvil solo conecta con un certificado válido. Desde el 2026-12-07, Tailscale Serve da ese certificado sin dominio, como en Vaultwarden ([ADR 0024](0024-vaultwarden-por-tailscale-serve.md)). El dueño aparca el dominio y no quiere pagar nada.

## Decisión

- **Self-hosted LiveSync** con **CouchDB 3.5.3** en un contenedor, en `/srv/obsidian`, escuchando solo en `127.0.0.1:5984`.
- **Tailscale Serve** lo publica a la tailnet en `https://<servidor>:6984`. No el 443, que es del panel, ni el 9443, que es de Vaultwarden.
- **Cifrado de extremo a extremo** activado en el plugin.
- **Una sola cuenta, `obsidian`, administradora de CouchDB.** Se probó primero una cuenta normal, limitada a su base. Pero al configurar el primer equipo, el plugin borra y vuelve a crear la base ("Overwrite Server"), y en CouchDB eso solo lo hace un administrador. Las instrucciones oficiales también usan la cuenta de administrador.
- Configuración fija en `livesync.ini`, en el repositorio, en vez del script `couchdb-init.sh` del proyecto, que se descarga y se ejecuta con `curl | bash`.

## Alternativas descartadas

- **Obsidian Sync:** es de pago.
- **iCloud:** el PC tiene Windows, y el plugin desaconseja mezclar sincronizaciones.
- **Almacenamiento de objetos (S3 o MinIO):** sincroniza cada cierto tiempo, no al momento, y sería otro servicio más.
- **Sincronización directa entre dispositivos (P2P):** solo funciona con los dos encendidos a la vez, y necesita un servidor de señalización.
- **Syncthing en el móvil:** en iOS no hay cliente oficial.

## Consecuencias

- **A favor:** sincronización al momento entre el PC, el iPhone y el iPad, sin pagar y sin nada expuesto a internet. El servidor solo guarda notas cifradas.
- **En contra:**
  - **La cuenta de las apps puede administrar CouchDB.** Lo compensan tres cosas: solo se llega por la tailnet, filtrada por su política; las notas van cifradas; y el contenedor no tiene capacidades, es de solo lectura y solo ve sus carpetas.
  - Cada dispositivo necesita Tailscale encendido para sincronizar. Sin él, sigue funcionando sin conexión y se pone al día al volver.
  - CouchDB se actualiza a mano: no publica versiones en GitHub, que es donde mira el actualizador.
- Guía: [`05-servicios/05-obsidian.md`](../05-servicios/05-obsidian.md).
