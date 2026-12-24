# ADR 0018: contenedores que se actualizan solos, con comprobación y vuelta atrás

- **Estado:** aceptada (2026-11-30). Actualizada el 2026-12-23: horario a las 06:45 y `DIAS_MINIMOS = 0` en el instalado y en el repositorio; el actualizador solo cubre los servicios de `SERVICIOS`. Actualizada el 2026-12-24: el APT nocturno reinicia `dozzle_proxy` y comprueba Dozzle tras subir Docker.
- **Decide:** el dueño.

## Contexto

Los contenedores iban fijados por versión, y algunos también por digest, y se actualizaban a mano. El dueño pidió que se actualicen solos, que se compruebe que el servicio funciona y que, si no, vuelvan a la versión anterior. Propuso Dockhand.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| A mano, con aviso en el informe | Cada cambio revisado | Las versiones se acumulan y los arreglos de seguridad tardan |
| Watchtower o similares | Conocidos | Solo vuelven a descargar la misma etiqueta, y necesitan el socket de Docker |
| Dockhand v1.0.60 | Panel, horarios, escaneo de vulnerabilidades | Según su manual, las versiones nuevas "son siempre un aviso y nunca se aplican solas", y no documenta vuelta atrás. Socket de Docker en escritura detrás de un panel web. 28 avisos de seguridad entre junio y noviembre de 2026, 2 críticos sin autenticación. Licencia BSL |
| **Script propio** | Pasa a versiones nuevas fijadas, copia los datos, comprueba de verdad y vuelve atrás. Sin panel ni puertos | Código propio que mantener |

## Decisión

- Script propio (`stacks/actualizador`), como root, a las 6:45 (antes a las 6:30 y al principio a las 4:00), un servicio cada vez y solo los listados en `SERVICIOS`. Apt pasa a las 7:00-8:00 y espera si el actualizador no ha terminado.
- Solo versiones compatibles: la misma versión grande, o la misma `0.x`. Además, que sus notas no hablen de cambios que rompen. Desde el 2026-12-23 `DIAS_MINIMOS = 0` (antes 3) en el instalado y en el repositorio. Lo demás, a mano y con aviso.
- Antes de cambiar nada, **copia de los datos con el servicio parado**. Para Immich, la carpeta de Postgres en frío: con el servidor parado, la copia de los archivos es coherente. Con el servicio en marcha, no lo sería.
- **Comprobación real:** contenedores en marcha y sanos, más una prueba propia de cada servicio (DNS en AdGuard, `/api/server/ping` en Immich, `/health` en Jellyfin…). Se repite a los 5 minutos.
- Si falla, **vuelve atrás**: el compose y los datos de antes. Lo que falló se guarda aparte y no se borra. Si un servicio vuelve atrás, los demás esperan a la noche siguiente.
- Fuera quedan las dependencias que fija cada proyecto (Postgres y Valkey de Immich) y el proxy de Dozzle. El agente de Beszel no es un contenedor: sigue a mano.
- El proxy de Dozzle sigue fuera del actualizador de contenedores, pero el APT nocturno (`homelab-apt-nightly.sh`) corrige el fallo del 2026-12-24: con `live-restore`, al subir Docker por APT (`docker-ce`/`docker-ce-cli` 29.10.1 a 29.10.2) `dozzle_proxy` se quedó con el socket antiguo y Dozzle pasó a `unhealthy` con `/healthcheck` 500. Tras `apt-get`, el script compara las versiones de `docker-ce`, `docker-ce-cli` y `containerd.io`; si cambiaron, o si `http://127.0.0.1:8080/healthcheck` no da 200, reinicia `dozzle_proxy`, espera y comprueba; si sigue mal, reinicia `dozzle`. Un fallo de Dozzle se registra en `/var/log/homelab-apt-nightly.log` y no aborta APT.

## Consecuencias

- Cada servicio se corta unos minutos de madrugada cuando se actualiza. AdGuard, unos segundos: la casa usa el DNS de respaldo.
- `/srv/<servicio>/compose.yaml` (o `.env` en Immich) cambia en el servidor y deja de coincidir con el repositorio. El agente lee el resultado y prepara el parche.
- Solo se guarda la copia de la última actualización de cada servicio. No sustituye a las copias de la Fase 6.
- El avisador manda un aviso a los 5 minutos si algo volvió atrás. El informe de las 9:00 dice qué se actualizó.
- Una versión que rompe algo sin que lo detecten las pruebas (una función concreta, no el arranque) se queda puesta.
- Con `DIAS_MINIMOS = 0`, una versión recién publicada se instala en la siguiente pasada nocturna sin margen de espera; las copias, comprobaciones y vuelta atrás siguen siendo la red de seguridad.
- Tras una actualización de Docker por APT, Dozzle se corta unos segundos mientras se reinicia `dozzle_proxy` (y `dozzle` si hiciera falta). El resto de contenedores no se reinicia gracias a `live-restore`.
