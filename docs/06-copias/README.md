# Fase 6: copias de seguridad

Que ningún fallo de un disco, error o borrado se lleve las fotos, los archivos ni la configuración.

| Paso | Guía | Estado |
|---|---|---|
| 1. Copias locales: cada disco guarda la del otro, con restic | [`01-copias-locales.md`](01-copias-locales.md) | Hecho (2026-12-05) |
| 2. Copia fuera de casa | — | Aplazado por el dueño: por ahora, todo local. Opciones: Google Drive con restic (cifrado antes de salir), Hetzner o un disco en otra casa |
| 3. Discos nuevos: dos HDD de 1 TB en la base AISENS (uno con la copia de restic y otro con la réplica de `/srv/datos`) y un SSD de 1 TB en febrero | [`03-discos-de-copia.md`](03-discos-de-copia.md) | Hecho (2026-12-07): copia de restic y réplica cada noche, scrub mensual y avisos |
| Formatear el PC principal sin perder nada: inventario, dos copias comprobadas por huellas y vuelta a Syncthing como equipo nuevo | [`02-formateo-del-pc.md`](02-formateo-del-pc.md) | Formateado (2026-12-07). Copia 2 y recurso `formateo` borrados el mismo día; queda la copia 1 en el PC |

Decisión: [ADR 0019](../decisiones/0019-copias-locales-con-restic.md).
