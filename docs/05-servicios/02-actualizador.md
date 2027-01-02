# Fase 5, paso 2 G: contenedores que se actualizan solos

> **Versiones usadas:** Docker Engine 29.10.2, Compose 5.8.1, Orca Remote Server 1.4.323. Versiones de los contenedores: las de cada stack. Estado de autoactualizaciones: 2026-12-27.

## 1. Qué vamos a hacer y por qué

**En sencillo:** cada día a las 06:45, el servidor mira si hay versiones nuevas de los servicios listados en `SERVICIOS`. Si la versión es compatible y no avisa de que rompe nada, la instala; desde el 2026-12-23 no espera días (`DIAS_MINIMOS=0` en el instalado y en el repositorio). Antes copia los datos, y después comprueba que el servicio funciona de verdad. Si no funciona, lo deja como estaba. Por la mañana, el informe dice qué se actualizó. Además, Orca se comprueba cada 15 minutos y se actualiza a las 04:00, APT se actualiza a las 04:30 (y, si Docker cambia, reinicia el proxy de Dozzle y comprueba su salud) y Sophia avisa de los cambios pendientes y publica el estado diario a las 08:10.

**Técnicamente:**
- `actualizador.py`, como root, con `homelab-actualizador.timer` a las 06:45 (`OnCalendar=*-*-* 06:45:00`). Va antes de apt y del informe (9:00). Apt pasa a las 7:00-8:00 y, si el actualizador no ha terminado, espera (`After=` en `apt-daily-upgrade.service`). Una actualización de Docker o un reinicio a mitad le impedirían volver atrás. Antes era a las 4:00 y después a las 6:30; el dueño lo quiso lo más tarde posible (2026-11-30) y el 2026-12-23 quedó en 06:45.
- **Solo cubre los servicios listados en `SERVICIOS`:** `dozzle`, `homepage`, `vaultwarden`, `beszel`, `syncthing`, `jellyfin`, `adguard`, `immich`, `immich-albumes`, `qbittorrent`, `prowlarr`, `radarr`, `sonarr` y `suricata`. Lo que no esté ahí (por ejemplo Caddy, Wazuh, el agente de Beszel o las dependencias de Immich) no se actualiza por este script.
- **`DIAS_MINIMOS`:** el 2026-12-23 el instalado en `/usr/local/lib/homelab-actualizador/actualizador.py` tiene `DIAS_MINIMOS = 0` y el repositorio se ha actualizado igual para que coincida. Sigue exigiendo versión compatible (misma versión grande o misma `0.x`) y que las notas no digan "breaking".
- Por cada servicio: la última versión de GitHub, las reglas para seguir, la descarga sin parar nada, la copia de los datos con el servicio parado, el cambio de versión y la comprobación doble. Si falla, vuelve atrás.
- El resultado, sin secretos, en `/var/lib/homelab-actualizador/resultado.json`. Lo leen el avisador (aviso a los 5 minutos si algo volvió atrás), el informe y `orca-update.py status`.
- Decisión, y por qué no Dockhand: [ADR 0018](../decisiones/0018-contenedores-que-se-actualizan-solos.md).

## 2. Conceptos previos

- **Etiqueta y digest:** `amir20/dozzle:v11.5.0` es la etiqueta, y el autor puede moverla. `@sha256:…` es el digest: identifica la imagen exacta. Donde el compose fija el digest, el actualizador escribe el de la versión nueva.
- **Versión compatible:** la misma primera cifra (v3.4.2 a v3.5.0). Si la primera es 0, la segunda (0.21.2 a 0.21.3). Lo demás suele traer cambios que rompen.
- **Copia en frío:** los archivos de una base de datos solo son una copia válida con el servidor parado. Por eso el servicio se para antes de copiar.

## 3. Requisitos y estado inicial

- El informe diario (F) instalado: el actualizador escribe y el informe lee.
- Servicios en `/srv/<servicio>/compose.yaml`. Los que no existan se saltan.
- Espacio en `/`: los datos del servicio más 5 GB. Si no hay, no actualiza y lo dice.

## 4. Pasos

### 4.1 Qué servicios y cómo se comprueba cada uno

| Servicio | Versión en | Datos que se copian | Prueba propia | Espera máxima |
|---|---|---|---|---|
| Dozzle | `compose.yaml` (con digest) | `datos/` | HTTP en `:8080` | 3 min |
| Homepage | `compose.yaml` | `config/` | HTTP en `:80` | 3 min |
| Beszel (hub) | `compose.yaml` (con digest) | `datos/` | `/api/health` | 3 min |
| Vaultwarden (desde el 2026-12-07) | `compose.yaml` (con digest) | `datos/`, con el contenedor parado: la base SQLite queda coherente | `/alive` en `127.0.0.1:8000` | 3 min |
| Syncthing | `compose.yaml` | `var/` | `/rest/noauth/health` dice `OK` | 5 min |
| Jellyfin | `compose.yaml` (`12.4`) | `config/` | `/health` dice `Healthy` | 20 min |
| AdGuard | `compose.yaml` (con digest) | `conf/` y `work/` | resuelve `example.com` y HTTP en `:3000` | 3 min |
| Immich | `IMMICH_VERSION` en `.env` | la carpeta de Postgres | `/api/server/ping` dice `pong` | 15 min |
| Álbumes de Immich (desde el 2026-12-05) | `compose.yaml` de Immich (con digest) | ninguno | Immich sigue diciendo `pong` | 2 min |
| qBittorrent (del 2026-12-05; en pausa desde el 2026-12-06, se lo salta) | `compose.yaml` de multimedia (con digest) | `qbittorrent/` | `/api/v2/app/version` por su IP interna | 3 min |
| Prowlarr, Radarr y Sonarr (del 2026-12-05; en pausa desde el 2026-12-06, se los salta) | `compose.yaml` de multimedia (con digest) | su carpeta | `/ping` dice `OK`, por su IP interna | 5 min |
| Suricata | `compose.yaml` (con digest) | `etc/` y `lib/` | `suricatasc -c uptime` dice `"return":"OK"` | 5 min |

**Varias entradas en un mismo compose** (2026-12-05):
- cada entrada dice su carpeta (`carpeta`) y qué contenedores para y arranca (`servicios`). Así, actualizar los álbumes no para Immich, y cada pieza de multimedia va por separado;
- las que no publican puertos se prueban por la IP interna del contenedor (`{ip:radarr}`);
- la versión sale del proyecto (Radarr, Sonarr, Prowlarr, qBittorrent) y la imagen, de linuxserver.io con la etiqueta `X.Y.Z`. qBittorrent publica `release-X.Y.Z`: se quita el prefijo.

Además, todos los contenedores del servicio tienen que estar en marcha y, si tienen comprobación de salud, `healthy`. Vale cualquier respuesta HTTP por debajo de 500: una página de acceso también demuestra que el servicio está vivo. A los 5 minutos se repite todo y se mira que ningún contenedor se haya reiniciado.

**Sigue a mano:**
- las versiones grandes;
- las versiones cuyas notas digan "breaking";
- Postgres y Valkey de Immich;
- el proxy de Dozzle;
- el agente de Beszel.

### 4.2 Instalar

```bash
sudo bash /opt/homelab/stacks/actualizador/instalar.sh
```
1. Instala el actualizador y pone al día el avisador y el informe.
2. **Prueba sin cambiar nada:** por cada servicio, qué haría y si su comprobación pasa ahora.

   **Resultado:** cada servicio dice `funciona`. Si alguno no, la prueba de ese servicio está mal definida, y el actualizador nunca lo actualizaría ("ya fallaba antes").
3. Con `si`, **una vuelta atrás de verdad con Dozzle**. Lo "actualiza" a su misma versión, simula que la comprobación falla y vuelve atrás. Tarda unos 12 minutos.

   **Resultado:** `"resultado": "vuelta-atras"` y Dozzle en marcha. A los 5 minutos llega al grupo el aviso, marcado como prueba.
4. Con `si`, activa el temporizador de las 06:45 y pasa apt a las 7:00-8:00.

### 4.3 A mano

```bash
sudo DOCKER_CONFIG=/var/lib/homelab-actualizador/docker /usr/local/lib/homelab-actualizador/actualizador.py --prueba
```
```bash
sudo DOCKER_CONFIG=/var/lib/homelab-actualizador/docker /usr/local/lib/homelab-actualizador/actualizador.py --forzar dozzle v11.4.3
```
`--forzar` cambia a esa versión sin mirar los días ni las notas, con la misma copia, comprobación y vuelta atrás. Sirve para volver a una versión anterior, o para probar una actualización real. Por ejemplo, poner Dozzle en la versión anterior y dejar que la noche lo devuelva a la última.

### 4.4 Orca, APT y avisos de actualizaciones (2026-12-23)

- **Orca (`/home/orca/bin/orca-update.py`):**
  - `check` consulta GitHub (`stablyai/orca`), guarda el estado en `/home/orca/.local/state/orca-update-state.json` y completa los pendientes de APT, Docker y Arch (`pacman -Qu` por SSH si responde).
  - `update` descarga el release con checksum SHA-256, copia `/opt/orca-server` a `.bak-AAAAMMDD-HHMMSS`, para el servicio, instala, arranca, verifica la versión y hace rollback si falla.
  - `status` resume los pendientes de Orca, APT, Docker y Arch.
  - Timers: `orca-update-check.timer` cada 15 minutos y `orca-update-nightly.timer` diario a las 04:00 Europe/Madrid.
- **APT nocturno:** `homelab-apt-nightly.timer` ejecuta `/usr/local/sbin/homelab-apt-nightly.sh` a las 04:30 Europe/Madrid (`apt-get update`, `dist-upgrade -y` con `--force-confdef --force-confold`, `autoremove` y `autoclean`), con salida en `/var/log/homelab-apt-nightly.log`. El apt diario de Debian sigue en la ventana de 7:00-8:00.
  - **Prevención de Dozzle tras actualizar Docker (aplicado el 2026-12-24, PR #3 `3edaa24`):** con `live-restore`, al reiniciar `dockerd` los contenedores siguen, pero `dozzle_proxy` conserva el socket antiguo y Dozzle queda `unhealthy` con `/healthcheck` 500 (pasó al subir `docker-ce`/`docker-ce-cli` de 29.10.1 a 29.10.2). El proxy sigue fuera del actualizador de contenedores ([ADR 0018](../decisiones/0018-contenedores-que-se-actualizan-solos.md)). Por eso el script APT compara antes y después las versiones de `docker-ce`, `docker-ce-cli` y `containerd.io`; si alguna cambió, o si `http://127.0.0.1:8080/healthcheck` no da 200, reinicia `dozzle_proxy`, espera hasta 60 s a que Dozzle dé 200 y, si sigue mal, reinicia `dozzle` y espera hasta 120 s. Todo queda en el log; si Dozzle sigue fallando, el script termina igualmente y no aborta la actualización APT. Script y unidades en `stacks/actualizador/`; ya está aplicado en el servidor y validado con una ejecución real y una simulación con mocks (`500 -> 200`; detalle en Cerebro `raw/t3/2026-12-24-dozzle-validacion-wazuh-revision.md`). Repetir a mano `sudo docker restart dozzle_proxy` solo si se actualiza Docker fuera de las 04:30 y el script no estaba activo.
- **Avisos en Orca:** `precheck-orca-update.py` y la automatización `Sophia: aviso actualizacion Orca` (cada 15 minutos) avisan una vez por versión nueva de Orca o por cambio en el conjunto de pendientes; si es Orca, preguntan si actualizar ahora o a las 04:00. `Sophia: estado de actualizaciones` publica el resumen diario a las 08:10 en `Homelab HQ`. El detalle del flujo está en la [guía de Orca](../07-ia-local/03-orca-servidor-y-flujo.md).

## 5. Verificación

- [x] Sin instalar (2026-11-30), con un Docker falso y carpetas de prueba:
  - una actualización buena (compose con el digest nuevo);
  - una mala: la versión cambia los datos y falla. Vuelven el compose y los datos de antes, y lo que falló queda aparte;
  - un servicio que ya fallaba: no se toca;
  - Immich, con la versión en `.env` y la copia de Postgres;
  - las reglas: versión grande, 0 días, "breaking" y al día;
  - una pasada entera con una vuelta atrás: los demás esperan.

  La prueba encontró un fallo (el tiempo de espera de `docker compose`), ya corregido. El aviso y el informe, con un resultado falso.
- [ ] En el servidor: `--prueba` con todo `funciona` y el aviso de la vuelta atrás en el grupo (sin ver todavía).
- [x] En el servidor (2026-11-30): la vuelta atrás con Dozzle. `resultado.json` dice `vuelta-atras`, sin error al volver, y lo que falló queda en `copias/dozzle-fallida-<FECHA>`.
- [x] Los horarios: `systemd-analyze calendar` da las 6:30, las 7:00 y las 9:00. El manual de systemd confirma que `After=` hace esperar a apt mientras el actualizador (`oneshot`) no haya terminado.
- [x] En el servidor (2026-11-30): `list-timers` da las 6:30, las 7:00 (más el retraso aleatorio) y las 9:00, y `apt-daily-upgrade.service` va `After=homelab-actualizador.service`.
- **Efecto que no esperaba:** al reiniciar el temporizador de apt, se ejecutó en ese momento (4:49). Con `Persistent=true`, su última ejecución era la del domingo a las 6:04. La siguiente con la hora nueva (domingo a las 7:00) ya había pasado, así que se puso al día. Solo instaló Claude Code y no hizo falta reiniciar. Pasa una vez, al mover la hora más tarde: `actualizar.sh` ya solo reinicia ese temporizador si cambia el horario, y lo avisa.
- [ ] Una actualización real de madrugada, en el informe de las 9:00.
- [x] En el servidor (2026-12-23): `DIAS_MINIMOS = 0` en `/usr/local/lib/homelab-actualizador/actualizador.py` y en el repo; `homelab-actualizador.timer` a las 06:45; `orca-update-check.timer` cada 15 min, `orca-update-nightly.timer` a las 04:00 y `homelab-apt-nightly.timer` a las 04:30, los cuatro `enabled`; Orca `1.4.321` al día y estado con APT 5 pendientes, Docker 6 esperando madurez y Arch no accesible por SSH en ese momento.
- [x] En el servidor (2026-12-24, 04:30): `homelab-apt-nightly.timer` subió `docker-ce`/`docker-ce-cli` de 29.10.1 a 29.10.2 y reinició `dockerd`; `dozzle_proxy` se quedó con el socket antiguo y `dozzle` quedó `running (unhealthy)` con `/healthcheck` 500. El resto de servicios siguió sano. Es el fallo que corrige el script APT actualizado.
- [x] Prevención de Dozzle (2026-12-24): probada en local con `apt-get`, `docker`, `dpkg-query` y `curl` simulados (Docker cambia y Dozzle se recupera con el proxy; sin cambios y sano no reinicia nada; fallback a `dozzle`; fallo persistente sin abortar APT) y `bash -n` OK. PR #3 (`3edaa24`) mergeado en main y aplicado en el servidor; ejecución real del script con APT al día (`rc=0`, Docker sin cambios, Dozzle 200) y simulación con mocks de Docker `29.10.2 -> 29.10.3` y Dozzle `500 -> 200`, sin tocar Docker real.
- [x] En el servidor (2026-12-27): `actualizador.py` distingue imágenes aún no publicadas mediante `ImagenNoPublicada` y devuelve `sin cambios` (antes `omitido`) sin poner `parar = True`, evitando detener el resto de servicios de la pasada.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `--prueba` dice que un servicio no funciona | La prueba de ese servicio no encaja (puerto, ruta) o el servicio ya falla | Revisar el servicio; si funciona, ajustar su prueba en `SERVICIOS` |
| Un servicio no se actualiza nunca | No está en `SERVICIOS`, o su versión está fuera de la compatibilidad | Añadirlo a `SERVICIOS` con su prueba, o actualizarlo a mano |
| "la imagen … aún no está publicada" | GitHub publicó la versión antes que Docker Hub o GHCR | Nada: devuelve `sin cambios` (`ImagenNoPublicada`), sigue con los demás servicios y lo intenta la noche siguiente |
| "versión grande: a mano" | Cambia la primera cifra | Leer las notas y usar `--forzar` |
| "no hay espacio para la copia" | Faltan los datos más 5 GB libres en `/` | Liberar espacio |
| Vuelve atrás cada noche | La versión nueva falla de verdad, o la prueba es demasiado estricta | Mirar `journalctl -u homelab-actualizador` y la carpeta `…-fallida-<FECHA>` |
| apt se ejecuta justo al instalar o cambiar el horario | `Persistent=true`: la ejecución de la hora nueva ya había pasado y se pone al día | Nada; pasa una vez. Si hay núcleo nuevo, reinicia |
| El repositorio no coincide con `/srv` | El actualizador cambió la versión | El agente prepara el parche con el resultado |
| Tras actualizar Docker por APT, Dozzle sigue `unhealthy` y `/healthcheck` da 500 | El proxy conserva el socket antiguo; el script APT no se ejecutó o falló su reinicio | Mirar `/var/log/homelab-apt-nightly.log`; `sudo docker restart dozzle_proxy` (y `sudo docker restart dozzle` si sigue mal); comprobar que `/usr/local/sbin/homelab-apt-nightly.sh` es el del repo y, si no, ejecutar `sudo bash /opt/homelab/stacks/actualizador/instalar-apt-nightly.sh` |

## 7. Cómo revertirlo

- Una versión: `--forzar <servicio> <versión anterior>`. O a mano, con la copia de `/var/lib/homelab-actualizador/copias/<servicio>/`: `compose.yaml` y `.env`, y los datos en `datos/`.
- El horario de apt: `sudo rm -r /etc/systemd/system/apt-daily-upgrade.timer.d /etc/systemd/system/apt-daily-upgrade.service.d`, `sudo systemctl daemon-reload` y `sudo systemctl restart apt-daily-upgrade.timer`. Vuelve a las 6:00-7:00 de Debian.
- Todo: `sudo systemctl disable --now homelab-actualizador.timer`, `sudo rm /etc/systemd/system/homelab-actualizador.*`, el horario de apt como arriba, `sudo systemctl daemon-reload` y `sudo rm -r /usr/local/lib/homelab-actualizador`. Las copias de `/var/lib/homelab-actualizador`, solo después de mirarlas.
- Orca y APT nocturnos: `sudo systemctl disable --now orca-update-check.timer orca-update-nightly.timer homelab-apt-nightly.timer`, borrar sus unidades en `/etc/systemd/system/`, `/usr/local/sbin/homelab-apt-nightly.sh` y, si se quiere, `/home/orca/bin/orca-update.py` y `/home/orca/.local/state/orca-update-state.json`. El historial de Orca se puede restaurar desde `/opt/orca-server.bak-*`.

## 8. Seguridad

**Mitiga:**
- Sin panel ni puertos: nada nuevo que atacar desde la red. No guarda secretos.
- Solo versiones publicadas como estables en GitHub; desde el 2026-12-23 `DIAS_MINIMOS = 0` (antes 3 días), así que se instala la primera versión compatible publicada. La copia y la vuelta atrás son la red de seguridad.
- Imágenes fijadas por digest donde ya lo estaban: queda escrito qué imagen exacta corre.
- Orca se actualiza con checksum SHA-256, copia previa y rollback; APT escribe log en `/var/log/homelab-apt-nightly.log` y, tras actualizar Docker, solo reinicia `dozzle_proxy` o `dozzle` si su healthcheck no da 200.
- Copia antes y vuelta atrás si falla. Lo que falló no se borra.

**Queda:**
- Corre como root y maneja Docker. Es código del repositorio, revisado y sin entradas de fuera, salvo las versiones de GitHub, que solo se comparan como números.
- Confía en GitHub y en el registro de cada imagen. Una versión maliciosa publicada por el proyecto se instalaría en la siguiente pasada nocturna, igual que a mano sin leer el código.
- `orca-update.py` se ejecuta como `orca`, que tiene `sudo` completo ([ADR 0030](../decisiones/0030-sudo-para-orca-y-homelab-agent.md)); el riesgo se aceptó el 2026-12-19.
- Una función rota que las pruebas no ven se queda puesta hasta que alguien la note.
- `/var/lib/homelab-actualizador/copias` tiene copias de los datos (base de datos de Immich, configuración de AdGuard) en `700`, de root.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Los contenedores se actualizan solos de madrugada, pero con red de seguridad. Solo cogen versiones compatibles, con unos días publicadas y sin cambios que rompen. Antes copian los datos con el servicio parado y después comprueban que funciona de verdad, dos veces. Si no, vuelven a la versión y los datos de antes, y lo avisan. Probé Dockhand: no pasaba a versiones nuevas fijadas ni volvía atrás, y ponía el socket de Docker detrás de un panel."

**Preguntas posibles:**
- *¿Por qué copiar con el servicio parado?* Los archivos de una base de datos en marcha no son una copia coherente. Parado, sí.
- *¿Y si la versión nueva migra la base de datos?* Se restaura la carpeta de antes de la migración. Lo nuevo queda aparte para revisarlo.
-->

## Fuentes

- systemd: [`After=`](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html#Before=) (una unidad `oneshot` termina de arrancar cuando acaba su orden) y [`OnCalendar=`](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html#OnCalendar=) (vacío borra el de Debian).

- GitHub: [última versión publicada](https://docs.github.com/en/rest/releases/releases#get-the-latest-release) (sin borradores ni prereleases).
- PostgreSQL: [copia a nivel de archivos](https://www.postgresql.org/docs/current/backup-file.html), solo con el servidor parado.
- Docker: [`docker compose`](https://docs.docker.com/reference/cli/docker/compose/) y [`docker image inspect`](https://docs.docker.com/reference/cli/docker/image/inspect/) (`RepoDigests`).
- Dockhand: [manual](https://dockhand.pro/manual) y [avisos de seguridad](https://github.com/Finsys/dockhand/security), leídos el 2026-11-30.
