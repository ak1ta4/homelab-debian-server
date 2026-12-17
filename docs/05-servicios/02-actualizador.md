# Fase 5, paso 2 G: contenedores que se actualizan solos

> **Versiones usadas:** Docker Engine 29.10.1, Compose 5.8.1. Versiones de los contenedores: las de cada stack.

## 1. Qué vamos a hacer y por qué

**En sencillo:** cada día a las 6:30, el servidor mira si hay versiones nuevas de sus servicios. Si una lleva unos días publicada y no avisa de que rompe nada, la instala. Antes copia los datos, y después comprueba que el servicio funciona de verdad. Si no funciona, lo deja como estaba. Por la mañana, el informe dice qué se actualizó.

**Técnicamente:**
- `actualizador.py`, como root, con `homelab-actualizador.timer` a las 6:30. Va antes de apt y del informe (9:00). Apt pasa a las 7:00-8:00 y, si el actualizador no ha terminado, espera (`After=` en `apt-daily-upgrade.service`). Una actualización de Docker o un reinicio a mitad le impedirían volver atrás. Antes era a las 4:00; el dueño lo prefirió lo más tarde posible (2026-11-30).
- Por cada servicio: la última versión de GitHub, las reglas para seguir, la descarga sin parar nada, la copia de los datos con el servicio parado, el cambio de versión y la comprobación doble. Si falla, vuelve atrás.
- El resultado, sin secretos, en `/var/lib/homelab-actualizador/resultado.json`. Lo leen el avisador (aviso a los 5 minutos si algo volvió atrás) y el informe.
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
4. Con `si`, activa el temporizador de las 6:30 y pasa apt a las 7:00-8:00.

### 4.3 A mano

```bash
sudo DOCKER_CONFIG=/var/lib/homelab-actualizador/docker /usr/local/lib/homelab-actualizador/actualizador.py --prueba
```
```bash
sudo DOCKER_CONFIG=/var/lib/homelab-actualizador/docker /usr/local/lib/homelab-actualizador/actualizador.py --forzar dozzle v11.4.3
```
`--forzar` cambia a esa versión sin mirar los días ni las notas, con la misma copia, comprobación y vuelta atrás. Sirve para volver a una versión anterior, o para probar una actualización real. Por ejemplo, poner Dozzle en la versión anterior y dejar que la noche lo devuelva a la última.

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

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `--prueba` dice que un servicio no funciona | La prueba de ese servicio no encaja (puerto, ruta) o el servicio ya falla | Revisar el servicio; si funciona, ajustar su prueba en `SERVICIOS` |
| "la imagen … aún no está publicada" | GitHub publicó la versión antes que Docker Hub o GHCR | Nada: lo intenta la noche siguiente |
| "versión grande: a mano" | Cambia la primera cifra | Leer las notas y usar `--forzar` |
| "no hay espacio para la copia" | Faltan los datos más 5 GB libres en `/` | Liberar espacio |
| Vuelve atrás cada noche | La versión nueva falla de verdad, o la prueba es demasiado estricta | Mirar `journalctl -u homelab-actualizador` y la carpeta `…-fallida-<FECHA>` |
| apt se ejecuta justo al instalar o cambiar el horario | `Persistent=true`: la ejecución de la hora nueva ya había pasado y se pone al día | Nada; pasa una vez. Si hay núcleo nuevo, reinicia |
| El repositorio no coincide con `/srv` | El actualizador cambió la versión | El agente prepara el parche con el resultado |

## 7. Cómo revertirlo

- Una versión: `--forzar <servicio> <versión anterior>`. O a mano, con la copia de `/var/lib/homelab-actualizador/copias/<servicio>/`: `compose.yaml` y `.env`, y los datos en `datos/`.
- El horario de apt: `sudo rm -r /etc/systemd/system/apt-daily-upgrade.timer.d /etc/systemd/system/apt-daily-upgrade.service.d`, `sudo systemctl daemon-reload` y `sudo systemctl restart apt-daily-upgrade.timer`. Vuelve a las 6:00-7:00 de Debian.
- Todo: `sudo systemctl disable --now homelab-actualizador.timer`, `sudo rm /etc/systemd/system/homelab-actualizador.*`, el horario de apt como arriba, `sudo systemctl daemon-reload` y `sudo rm -r /usr/local/lib/homelab-actualizador`. Las copias de `/var/lib/homelab-actualizador`, solo después de mirarlas.

## 8. Seguridad

**Mitiga:**
- Sin panel ni puertos: nada nuevo que atacar desde la red. No guarda secretos.
- Solo versiones publicadas como estables en GitHub, con 3 días: da tiempo a que otros encuentren los fallos.
- Imágenes fijadas por digest donde ya lo estaban: queda escrito qué imagen exacta corre.
- Copia antes y vuelta atrás si falla. Lo que falló no se borra.

**Queda:**
- Corre como root y maneja Docker. Es código del repositorio, revisado y sin entradas de fuera, salvo las versiones de GitHub, que solo se comparan como números.
- Confía en GitHub y en el registro de cada imagen. Una versión maliciosa publicada por el proyecto se instalaría a los 3 días, igual que a mano sin leer el código.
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
