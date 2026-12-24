# ADR 0017: avisos por Telegram, con Beszel y Healthchecks.io

- **Estado:** aceptada (2026-11-18 el plan, 2026-11-30 las partes A, B y C).
- **Decide:** el dueño.

## Contexto

El servidor tiene que avisar al móvil cuando algo va mal, sin exponer nada a internet. Beszel ya mide disco, temperatura, memoria y CPU, pero no puede avisar si el servidor entero se cae o se queda sin internet. El dueño preguntó por WhatsApp y por un bot con IA autohospedada (Hermes).

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| WhatsApp | Lo usa todo el mundo | Su API es para empresas, con alta, plantillas y coste; las vías no oficiales pueden acabar en bloqueo |
| Correo | Sin terceros nuevos | Llega tarde, o se pierde entre otros correos; necesita una cuenta con contraseña de aplicación |
| ntfy | Autohospedable | Solo avisos, sin consultas; en el iPhone pasa por su servidor público |
| **Telegram con un bot propio** | API oficial y gratuita, sin abrir puertos (el servidor sale a `api.telegram.org`), avisos y consultas | Telegram ve los avisos |
| Bot con IA (Hermes) para todo | Consultas en lenguaje natural | Si la IA falla o se queda sin saldo, no hay avisos; una IA con terminal y acceso desde Telegram es una superficie grande |

Para la caída total: un VPS propio (coste y otro equipo que mantener) o **Healthchecks.io** (gratis, de código abierto y alojado en Alemania).

## Decisión

- **Telegram, con un bot propio**, en un grupo `homelab` con el dueño, el bot y @HealthchecksBot.
- **Avisos sin IA:** las alertas de Beszel, el latido y, en la parte D, scripts. La IA (Hermes u otra) queda para las consultas y para la Fase 7, como pieza aparte.
- **Latido de Beszel a Healthchecks.io** con `HEAD`, para que vaya vacío. La ping URL, en un archivo de root `600` fuera del repositorio.
- Sin @shoutrrrbot ni otros bots de terceros para sacar IDs: un script propio que solo lee.

## Consecuencias

- Sin puertos abiertos ni reenvíos en el router.
- El token del bot queda en la base de datos de Beszel: las copias de la Fase 6, cifradas.
- Healthchecks ve la IP pública de casa cada minuto. Un corte de internet también da "DOWN".
- Si Telegram cae, no hay avisos. El check de Healthchecks avisa también por correo, como segundo canal.
- **D** (2026-11-30): un recolector como root y sin red, y un avisador sin privilegios con el token. Avisa solo de cambios. Un check de Healthchecks vigila al avisador.
- **E** (2026-11-30): consultas de solo lectura, con una lista cerrada, solo para el usuario del dueño y sin puertos (long polling). El bot ganó después `/descargas` y preguntas libres con la IA local; los bots de Orca cubren las alertas de la Fase 7. El plan concreto de aprobación por TOTP con ayudante root quedó descartado el 2026-12-24.
- **F** (2026-11-30): informe diario a las 9:00 (al principio, a las 8:00) con problemas por gravedad, actualizaciones, red y recursos. Sin software nuevo: muestras del avisador cada 5 minutos y un modo diario del recolector. Las estadísticas de AdGuard, con un usuario propio (AdGuard no tiene usuarios de solo lectura). El dueño pidió además actualizar solos `trixie-updates`, Claude Code y los contenedores. Para los contenedores, con comprobación y vuelta atrás, descartó Dockhand: no aplica versiones nuevas fijadas, no vuelve atrás y tiene el socket de Docker. Se hará con un script propio (parte G).
