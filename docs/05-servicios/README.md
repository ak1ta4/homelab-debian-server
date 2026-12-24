# Fase 5: servicios

Los servicios del día a día sobre la base de las fases anteriores. Nada se expone a internet: se llega desde la red de casa o desde la tailnet.

| Paso | Guía | Estado |
|---|---|---|
| 0. Dominio y Caddy (HTTPS con DNS-01) | [`00-caddy-y-dominio.md`](00-caddy-y-dominio.md) | Hecho (2026-12-09): Caddy `2.11` con certificado comodín `*.<DOMINIO>` por DNS-01 de Cloudflare, panel y todos los servicios por HTTPS |
| 1. Monitorización y panel (Beszel, Dozzle, Homepage) | [`01-panel.md`](01-panel.md) y [`01-monitorizacion.md`](01-monitorizacion.md); filtros en la [Fase 4](../04-dns.md#48-filtros-de-amenazas) | Hecho. Dozzle validado tras la limpieza del 2026-12-24 (HTTP 200, 30/30 contenedores). Falta la prueba de reinicio y Beszel y Dozzle desde fuera |
| 2. Avisos por Telegram | [`02-alertas.md`](02-alertas.md) | Instaladas A-G: bot, Beszel, Healthchecks, avisos del sistema, consultas, informe diario y [contenedores que se actualizan solos](02-actualizador.md). El 2026-12-10 el bot ganó `/descargas` y preguntas en lenguaje natural con la IA local (ver [15](15-bot-telegram.md)). Falta probar que el bot no contesta a otra cuenta |
| 3. Nube: Syncthing del PC al servidor y Samba | [`03-nube.md`](03-nube.md) | Hecho. Falta la prueba de reinicio |
| 4. Traer archivos del PC (Wake-on-LAN) | — | Pendiente |
| 5. Obsidian con LiveSync | [`05-obsidian.md`](05-obsidian.md) | Servidor instalado y probado (2026-12-07). Falta, el dueño: el puerto en Tailscale y el plugin en cada equipo |
| 6. Fotos con Immich | [`06-fotos.md`](06-fotos.md) | Hecho, con álbumes por carpeta y vídeos con la AMD. Falta la prueba de reinicio |
| 7. Antivirus con ClamAV (archivos del PC, Immich y descargas) | [`07-antivirus.md`](07-antivirus.md) | Hecho |
| 8. Auditoría: integridad con AIDE (sin logwatch ni rkhunter) | [`08-auditoria.md`](08-auditoria.md) | Hecho. Alerta benigna del 2026-12-24 (actualización de `sudo` y login TOTP del dueño) resuelta; `criticos: []` |
| 9. Detección: Suricata (solo IDS) y Wazuh, con ClamAV y AIDE en su panel | [`09-deteccion.md`](09-deteccion.md) | Hecho: Suricata, Wazuh con su agente, ClamAV y AIDE en el panel, retención de 30 días y panel en la LAN y la tailnet. Telegram de Wazuh activo; afinado de ruido aplicado el 2026-12-24. Falco, descartado |
| 10. Catálogo y descargas para Jellyfin (Prowlarr, Radarr, Sonarr y qBittorrent) | [`10-multimedia.md`](10-multimedia.md) | En pausa (2026-12-06): el dueño lo replantea. Contenedores quitados; su configuración, guardada |
| 11. Panel propio: gráficas, temperaturas, contenedores, tareas, seguridad y copias, con acciones | [`11-panel-propio.md`](11-panel-propio.md) | Pedido y aprobado por el dueño (2026-12-06). Instalado y probado. Falta que el dueño cree su usuario y, cuando lo dé por bueno, pasarlo al 80 |
| 12. Gestor de contraseñas: Vaultwarden, solo por la tailnet | [`12-vaultwarden.md`](12-vaultwarden.md) | Elegido por el dueño (2026-12-06). Contenedor instalado y probado; falta activar HTTPS en Tailscale, crear la cuenta y pasar el almacén |
| 13. EDR con Velociraptor (el PC y el servidor, todo en casa) | [`13-edr-velociraptor.md`](13-edr-velociraptor.md) | Plan, sin instalar (2026-12-07). Lo decide el dueño |
| 14. Contrato de API para la app de catálogo (Neon) | [`14-app-neon.md`](14-app-neon.md) | Contrato escrito (2026-12-10): Radarr + Jellyfin + qBittorrent. La app la construye el dueño |
| 15. Bot de Telegram: descargas e IA local | [`15-bot-telegram.md`](15-bot-telegram.md) | Integrado en el bot de avisos (2026-12-10): `/descargas` y preguntas libres con gemma3:4b |

**Orden:** el dueño adelantó la nube y después Immich, antes del dominio. La numeración sigue el plan original.
