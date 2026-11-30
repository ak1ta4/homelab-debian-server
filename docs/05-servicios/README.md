# Fase 5: servicios

Los servicios del día a día sobre la base de las fases anteriores. Nada se expone a internet: se llega desde la red de casa o desde la tailnet.

| Paso | Guía | Estado |
|---|---|---|
| 0. Dominio y Caddy (HTTPS con DNS-01) | — | Aplazado hasta comprar el dominio |
| 1. Monitorización y panel (Beszel, Dozzle, Homepage) | [`01-panel.md`](01-panel.md) y [`01-monitorizacion.md`](01-monitorizacion.md); filtros en la [Fase 4](../04-dns.md#48-filtros-de-amenazas) | Hecho. Falta la prueba de reinicio y Beszel y Dozzle desde fuera |
| 2. Avisos por Telegram | [`02-alertas.md`](02-alertas.md) | A, B y C hechas (bot, Beszel y Healthchecks). D (avisos del sistema) y E (consultas) hechas; F (informe diario) y G ([contenedores que se actualizan solos](02-actualizador.md)) preparadas, sin instalar |
| 3. Nube: Syncthing del PC al servidor y Samba | [`03-nube.md`](03-nube.md) | Hecho. Falta la prueba de reinicio |
| 4. Traer archivos del PC (Wake-on-LAN) | — | Pendiente |
| 5. Obsidian con LiveSync | — | Pendiente (necesita HTTPS) |
| 6. Fotos con Immich | [`06-fotos.md`](06-fotos.md) | Hecho. Falta que termine el primer procesado y la prueba de reinicio |
| 7. Descargas con ClamAV | — | Pendiente |
| 8. Auditoría: logwatch, rkhunter y AIDE | — | Pendiente |
| 9. Detección de intrusiones: Suricata (solo IDS) y Falco | — | Pendiente, plan por aprobar |

**Orden:** el dueño adelantó la nube y después Immich, antes del dominio. La numeración sigue el plan original.
