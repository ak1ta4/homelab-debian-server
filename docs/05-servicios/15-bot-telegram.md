# 15 — Bot de Telegram: descargas e IA local

El bot **no es un servicio aparte**: vive dentro del bot de avisos de la
[Fase 5.2](02-alertas.md), en [`stacks/avisos/bot.py`](../../stacks/avisos/bot.py),
servicio `homelab-bot.service` (usuario `homelab-avisos`, sin privilegios,
long polling, sin puertos). El 2026-12-10 se le añadieron las consultas de
descargas y las preguntas en lenguaje natural contestadas por la **IA local**
(gemma3:4b en Ollama, `127.0.0.1:11434`), sin nube.

Había existido un bot paralelo en `stacks/multimedia/bot-telegram/`; se
borró el 2026-12-10 porque el de avisos ya estaba desplegado y endurecido.

## Qué hace

**A demanda (órdenes cerradas, en chat propio o grupo):** `/estado`,
`/rendimiento`, `/contenedores`, `/disco`, `/seguridad`, `/red`, `/copias`,
**`/descargas`** (nueva), `/informe`, `/menu`, `/ayuda`.

`/descargas` junta, de solo lectura:

- la cola de **Radarr** (título, estado, tamaño, espacio restante, ETA);
- el estado vivo de **qBittorrent** (porcentaje, seeds, MB/s, ETA) si hay
  credencial `qbittorrent_password`; sin ella solo sale la cola de Radarr.

**Preguntas libres (solo chat privado):** cualquier texto que no sea orden se
junta con un contexto vivo (cola, qBittorrent, últimos análisis de cuarentena)
y se lo pasa a gemma3:4b, que responde en español. En el grupo siguen
funcionando solo las órdenes cerradas. Preguntas típicas: «¿cuánto tarda
Spider-Man?», «¿cuántos seeds tiene?», «¿qué se ha puesto en cuarentena?».

## Credenciales

Igual que el resto del avisador, vía `LoadCredential` en la unidad systemd
(ficheros en `/etc/homelab/avisos/`, `600 root`):

| Fichero | Contenido | Si falta |
|---|---|---|
| `radarr_api` | clave de la API de Radarr | `/descargas` avisa que falta |
| `qbittorrent_password` | contraseña de la WebUI de qBittorrent | solo cola de Radarr |

**qBittorrent y la contraseña:** el contenedor arranca sin contraseña fija y
da una **temporal por sesión** (se ve en `sudo docker logs qbittorrent`), que
rotaba en cada reinicio. El 2026-12-10 se fijó una contraseña permanente por
API —`POST /api/v2/app/setPreferences` con `webui_username` y
`webui_password`; en 5.x no existe `app/setPassword` (da 404)— y quedó
escrita en `/etc/homelab/avisos/qbittorrent_password` y en el cliente de
descarga de Radarr (`PUT /api/v3/downloadclient/1`). La nueva vive en
`qBittorrent.conf` (volumen), así que sobrevive a reinicios. Si algún día se
rota a mano, hay que actualizar los dos sitios y reiniciar `homelab-bot`,
sino Radarr deja de comunicarse con qBittorrent.

Detalles de la API de qBittorrent 5.x que costaron tiempo:

- el login (`POST /api/v2/auth/login`) exige cabecera **Referer** (CSRF) y
  responde **204 sin cuerpo**; un `json.load` del cuerpo revienta;
- las llamadas posteriores con cookie también necesitan Referer.

## Cómo se despliega

1. Editar `stacks/avisos/bot.py` (y la unidad si cambia).
2. Copiar al servidor y **quitar los `\r`** (el repo tiene
   `core.autocrlf=true` en el PC y un shebang con CRLF da `status=2/INVALIDARGUMENT`):

   ```
   sudo cp bot.py /usr/local/lib/homelab-avisos/bot.py
   sudo cp homelab-bot.service /etc/systemd/system/homelab-bot.service
   sudo sed -i 's/\r$//' /usr/local/lib/homelab-avisos/bot.py /etc/systemd/system/homelab-bot.service
   sudo systemctl daemon-reload && sudo systemctl restart homelab-bot
   ```

3. Probar sin Telegram:

   ```
   sudo -u homelab-avisos env CREDENTIALS_DIRECTORY=/tmp/credtest \
     /usr/bin/python3 -I /usr/local/lib/homelab-avisos/bot.py --prueba descargas
   ```

   (`/tmp/credtest` con copias `600` de los ficheros de credenciales, con
   dueño `homelab-avisos`.)

## Detalles de diseño

- Solo stdlib de Python; corre como `homelab-avisos`, sin `sudo` ni Docker.
- Habla con los contenedores por las **IPs fijas** de la red docker
  (`172.30.0.11` Radarr, `172.30.0.13` qBittorrent): el bot corre en el host
  y los nombres de contenedor no resuelven fuera del bridge. Como
  `homelab-avisos` no pasa por el filtro de salida del agente, esas IPs le
  responden; el filtro solo bloquea a otros usuarios.
- Solo lectura: nada de lo que pregunta se ejecuta ni reconfigura.