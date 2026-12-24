# Fase 5, paso 2: avisos por Telegram

> **Versiones usadas:** Beszel `0.21.2`, Docker Engine 29.10.1, Compose 5.8.1, Healthchecks.io (servicio, plan gratuito).

## 1. Qué vamos a hacer y por qué

**En sencillo:** que el servidor avise al móvil cuando algo va mal: disco lleno, temperatura alta o el servidor caído. Los avisos llegan a un grupo de Telegram, `homelab`, donde están el dueño y dos bots: el propio y el de Healthchecks.

**Técnicamente:**
- **A. El bot:** creado con @BotFather. El servidor solo hace conexiones de **salida** a `api.telegram.org`. No se abre ningún puerto.
- **B. Alertas de Beszel:** estado, CPU, memoria, disco y temperatura, con umbral y duración.
- **C. "El servidor no responde":** Beszel no puede avisar si el servidor entero se cae. Manda un **latido** cada minuto a Healthchecks.io, que avisa por su propio bot si deja de llegar.
- Los avisos van con **scripts y servicios sencillos, sin IA**, para que lleguen aunque falle cualquier IA.

- **D. Avisos del sistema** que Beszel no ve: Fail2ban, reinicio pendiente, errores de las actualizaciones, disco de datos, contenedores, servicios fallidos, AdGuard caído, el router sin AdGuard y "me he reiniciado".

- **E. Consultas:** `/estado` (todo junto), `/rendimiento`, `/contenedores`, `/disco`, `/seguridad`, `/red` y `/ayuda` (la guía, para fijarla). Solo leen y solo contestan al dueño.

- **G. Contenedores que se actualizan solos**, con copia, comprobación y vuelta atrás: guía aparte, [`02-actualizador.md`](02-actualizador.md).
- **F. Informe diario** a las 9:00 en el grupo: problemas por gravedad (grave, importante, leve), actualizaciones, red, recursos y errores del sistema de las últimas 24 h. También con `/informe`.

Decisión y alternativas: [ADR 0017](../decisiones/0017-avisos-por-telegram.md). El bot de Telegram también atiende `/descargas` y preguntas en lenguaje natural con la IA local (ver [15-bot-telegram.md](15-bot-telegram.md)); los bots de Orca cubren las consultas y alertas de la Fase 7.

## 2. Conceptos previos

- **Token del bot:** la contraseña del bot. Quien lo tenga puede escribir como él y leer lo que le manden. Va al gestor de contraseñas y nunca al chat ni al repositorio.
- **ID del chat:** el número de la conversación a la que escribe el bot. El de un grupo empieza por `-`, y el de un supergrupo, por `-100`. No es secreto: sin el token no sirve.
- **Modo privacidad:** por defecto, un bot en un grupo solo recibe los comandos dirigidos a él (`/start@usuario_del_bot`), no la conversación. Telegram lo muestra como "no tiene acceso a los mensajes".
- **Latido (*heartbeat*):** una señal periódica de "sigo vivo". Lo que avisa es su **ausencia**, por eso tiene que vigilarla alguien de fuera.
- **Periodo y margen (*grace time*):** cada cuánto se espera la señal y cuánto se espera de más antes de avisar. En naranja, dentro del margen; en rojo, avisado.

## 3. Requisitos y estado inicial

- Beszel funcionando ([paso 1](01-monitorizacion.md)).
- Telegram en el iPhone y en el PC.
- Gestor de contraseñas para el token, la ping URL y la cuenta de Healthchecks.

## 4. Pasos

### 4.1 El bot (en el iPhone)

1. En Telegram, **@BotFather**, el de la marca azul de verificado. `/newbot`.
2. **Nombre:** el que se quiera, con espacios y acentos; es lo que se ve en el chat. **Usuario:** único en todo Telegram, acabado en `bot`. Si el que se quiere está cogido, se le añade algo.
3. Guarda el **token** en el gestor de contraseñas.
4. Abre el bot desde el enlace `t.me/…` del mensaje de BotFather, pulsa **Iniciar** y escríbele algo.

### 4.2 El grupo y su ID

1. Telegram → **Nuevo grupo** `homelab`, con el bot propio y **@HealthchecksBot**. Sin nadie más y sin hacer administrador a ningún bot.
2. En el grupo, `/start@<usuario_del_bot>`, para que el bot reciba algo del grupo.
3. En el servidor, con [`scripts/telegram-chat-id.sh`](../../scripts/telegram-chat-id.sh). Pide el token sin mostrarlo, solo lee y no necesita `sudo`:
   ```bash
   bash telegram-chat-id.sh
   ```
   **Resultado:** una línea por chat, con su ID y `-> el bot puede escribir`. Guarda el del grupo (`<CHAT_ID_TELEGRAM>`) y el del chat privado (`<ID_USUARIO_TELEGRAM>`). Este último servirá en la parte E para que el bot solo obedezca al dueño.

### 4.3 Alertas de Beszel (B)

1. En Beszel, **Ajustes → Notificaciones → Añadir URL**. Escribe `telegram://`, pega el token y añade:
   ```
   @telegram?chats=<CHAT_ID_TELEGRAM>
   ```
2. **Probar URL**. **Resultado:** "Test Alert" del bot, en el grupo.
3. En la lista de sistemas, la **campana** de `homelab`:

   | Alerta | Umbral | Durante |
   |---|---|---|
   | Estado | — | 1–2 minutos |
   | Disco | 85 % | 10 minutos |
   | Temperatura | 85 °C | 5 minutos |
   | Memoria | 90 % | 10 minutos |
   | CPU | 90 % | 15 minutos |

   La duración evita avisos por picos breves, por ejemplo cuando Immich procesa fotos. En reposo, el servidor está a unos 40 °C y los discos, por debajo del 15 %.
4. **Prueba real:** CPU a 1 % y 1 minuto. **Resultado:** el aviso de CPU alta llega en un par de minutos. Después, CPU otra vez a 90 % y 15 minutos.

### 4.4 Healthchecks.io (C)

1. Cuenta gratuita en `healthchecks.io`, con una contraseña propia y verificación en dos pasos.
2. Check `homelab`: **Period** 1 minuto, **Grace** 5 minutos.
3. **Integrations → Telegram.** En el grupo, `/start@HealthchecksBot`, abrir el enlace que responde y **Connect Telegram**. Es su bot: no se le da el token del nuestro. **Test!** manda al grupo un aviso de un check inventado llamado "TEST".
4. Copia la **ping URL** (`https://hc-ping.com/…`) al gestor de contraseñas. Es secreta: con ella se pueden mandar latidos falsos y tapar una caída.

### 4.5 El latido en Beszel (C)

En esta versión, la página **Ajustes → Latido** solo informa: se configura con variables al arrancar el hub. Se hizo con un script que:
- pide la ping URL sin mostrarla y la guarda en `/srv/beszel/heartbeat.env`, de root y `600` (ejemplo: [`heartbeat.env.example`](../../stacks/beszel/heartbeat.env.example));
- copia `compose.yaml` y lo cambia por el del [repositorio](../../stacks/beszel/compose.yaml): `HEARTBEAT_METHOD: HEAD`, `HEARTBEAT_INTERVAL: "60"` y `env_file` con `heartbeat.env`;
- recrea el hub y, si no arranca, vuelve solo a la copia.

**Por qué `HEAD`:** con `POST`, el método que trae por defecto, el latido lleva un JSON con los nombres e IPs de los sistemas y las alertas activas. Con `HEAD` va vacío.

```bash
sudo docker compose -f /srv/beszel/compose.yaml up -d
```
**Resultado:** en Healthchecks, el check en verde y con un **Last Ping** de hace menos de un minuto.

### 4.6 Avisos del sistema (D)

**Dos piezas separadas**, para que quien tiene el token no tenga root y quien tiene root no salga a internet ([archivos](../../stacks/avisos/README.md)):
- **Recolector**, como root, **sin red** (`PrivateNetwork=yes`), sin capacidades y con el sistema en solo lectura. Lee lo que solo root puede leer: `fail2ban-client status sshd`, `docker inspect` (solo nombre, estado, salud y política de reinicio) y las líneas `ERROR` del registro de `unattended-upgrades`. Lo deja en `/run/homelab-avisos/estado.json`, legible para el grupo `homelab-avisos`.
- **Avisador**, como `homelab-avisos`, sin privilegios ni grupos extra. Añade lo que puede ver sin root:
  - `/run/reboot-required`;
  - `systemctl --failed`;
  - los contadores de errores de btrfs en `/sys/fs/btrfs`;
  - `dig @<IP_SERVIDOR> example.com`;
  - el DNS que reparte el router, en la concesión DHCP del propio servidor (`nmcli`). Se renueva cada unas 6 horas.
- **Solo avisa de cambios:** lo nuevo (**Aviso**) y lo resuelto (**Resuelto**, con su propio texto: "Fail2ban ha desbloqueado…", "vuelve a funcionar"), en un solo mensaje por pasada, con negrita y `<code>` (HTML de Telegram). Sin el nombre del equipo delante: solo hay uno. Los errores de las actualizaciones se avisan una vez. Si Telegram falla, no guarda el estado y lo reintenta en la siguiente pasada.
- **Vigilar al vigilante:** en cada pasada, ping a un segundo check de Healthchecks, `avisos` (periodo 5 minutos, margen 15). Si Telegram falla, manda `/fail`. Si el avisador deja de funcionar, llega "DOWN" por el bot de Healthchecks.
- El token y la ping URL, en archivos de root `600` que systemd le pasa con `LoadCredential=` solo mientras corre.
- Docker se lee con la CLI desde el recolector, sin publicar el socket ni el proxy de Dozzle.

1. En Healthchecks, crea el check `avisos`: **Period** 5 minutos, **Grace** 15, con la integración del grupo. Guarda su ping URL.
2. Aplica el parche en `/opt/homelab` y ejecuta el instalador desde allí, el código revisado:
   ```bash
   sudo bash /opt/homelab/stacks/avisos/instalar.sh
   ```
   Pide el ID del grupo, la IP (la propone), el token y la ping URL, estos dos sin mostrarlos. Hace una pasada de prueba que **solo imprime** y pide `si` antes de activar.

   **Resultado:** en el grupo, "Avisos del sistema activados", con lo que haya ahora mismo.

### 4.7 Consultas al bot (E)

- **El bot escucha preguntando a Telegram** (`getUpdates`, *long polling*): no abre ningún puerto. Corre como `homelab-avisos`, con el mismo aislamiento que el avisador (`homelab-bot.service`).
- **Solo contesta al dueño** (`USUARIO_DUENO` = `<ID_USUARIO_TELEGRAM>`), en su chat privado o en el grupo. A cualquier otro no le responde y lo anota en el registro. Como mucho 20 consultas por minuto, y descarta lo que llegó antes de arrancar.
- **Lista cerrada de órdenes de solo lectura**, sin parámetros: lo que se escribe nunca llega a un comando. Lo que no es una orden recibe "Todavía no entiendo frases".
- Los datos de root (contenedores, Fail2ban) salen del recolector, que pasa a cada minuto (`homelab-avisos-recolector.timer`). El resto lo lee el bot: `/proc`, `/sys`, `statvfs`, `apt list --upgradable`, `tailscale status --json`, `nmcli` y `dig`.
- **`/estado` lo junta todo**, por secciones: primero los problemas (o "Todo en orden"), y después sistema, discos, contenedores, seguridad y red. Las demás órdenes dan el detalle de una parte.
- **`/ayuda` es la guía**: cada orden con lo que da, cómo llegan los avisos y qué puede y qué no. Se fija en el chat (mantener pulsado el mensaje, **Fijar**).
- Registra las órdenes en el menú `/` de Telegram (`setMyCommands`). Sin botones bajo las respuestas: el dueño prefiere escribir las órdenes o usar el menú.
- **Teclado de órdenes (2026-12-05, lo pidió el dueño):** `/menu`, `/ayuda` y `/start` ponen un teclado fijo (`ReplyKeyboardMarkup` con `is_persistent`) con un botón por orden. Se muestra y se oculta con el icono de la caja de texto.
  - El botón "menú" de abajo a la izquierda (`setChatMenuButton`) solo existe en los chats privados con el bot, no en grupos.
  - Cada botón manda su orden sin el nombre del bot (`/estado`). Con el modo privacidad, el bot la recibe porque es el último bot que habló en el grupo: es el único.
  - El teclado lo ven todos los del grupo, pero el bot solo contesta al dueño.
- **En el grupo**, por el modo privacidad, el bot solo recibe seguro las órdenes con su nombre (`/estado@<usuario_del_bot>`), que el menú `/` añade solo. Lo cómodo es preguntarle **por privado**.

```bash
sudo bash /opt/homelab/stacks/avisos/instalar-consultas.sh
```
Pide el ID de usuario del dueño, actualiza los scripts, prueba `/estado`, `/contenedores` y `/red` sin Telegram, y pide `si` antes de activar.

**Resultado:** al bot, por privado, `/estado` responde con el resumen por secciones.

### 4.8 Informe diario (F)

A las 9:00 (antes, a las 8:00), después de las actualizaciones (06:45 los contenedores, 7:00-8:00 el sistema) y de un posible reinicio, llega al grupo un resumen de las últimas 24 h. `/informe` en el bot lo repite.

Las automatizaciones de Orca (`Pulse`, `Aegis` y `Sophia`) leen el snapshot y el estado de actualizaciones; si el precheck detecta una anomalía nueva, Pulse o Aegis pasan siempre handoff a Sophia y ella coordina el aviso en `Homelab HQ`. Detalle en la [guía de Orca](../07-ia-local/03-orca-servidor-y-flujo.md).

**Compacto (2026-12-05):** el primero era demasiado largo para leerlo en el móvil, así que se recortó:
- cabecera;
- lo grave y lo importante, en lista;
- lo leve, en una línea;
- una línea por parte (actualizaciones, copias, SSH, red, recursos y registro);
- al final, las órdenes para ver el detalle.

Fuera quedan el tráfico de la tailnet, los dominios más bloqueados, los equipos más activos, los orígenes y puertos del firewall, el estado de cada equipo de Tailscale y la carga. Para eso están `/red`, `/seguridad` y `/rendimiento`. Las líneas leves que repetían el resumen ("4 actualizaciones instaladas solas", "2 contenedores con versión nueva"), también fuera.

| Parte | Qué lleva | De dónde |
|---|---|---|
| Cabecera | "Todo bien" o cuántos problemas hay de cada gravedad | — |
| **Grave** | Contenedor o servicio caído, AdGuard sin responder, errores de btrfs, disco por encima del 90 %, CPU por encima de 90 °C, reinicio inesperado, error crítico en el registro, entrada por SSH desde fuera de casa y de la tailnet | Avisador, muestras y recolector |
| **Importante** | Disco por encima del 80 %, error en las actualizaciones, paquete que lleva 2 días sin instalarse, reinicio pendiente de más de un día, contenedor que se reinicia solo, 50 o más conexiones SSH fallidas, equipo nuevo en casa o en la tailnet, el router sin AdGuard, sin copias de seguridad | Igual |
| **Leve** | Reinicios ordenados, contenedores reiniciados, reinicio pendiente reciente | Igual |
| Actualizaciones | Del sistema: cuántas instaladas, a mano y pendientes. Contenedores actualizados esa noche, y versiones nuevas de Immich, AdGuard, Beszel, Dozzle, Homepage, Syncthing y Jellyfin, con enlace a sus notas y "(espera)" o "(a mano)" | `/var/log/apt/history.log`, `apt list --upgradable`, API de GitHub |
| Copias | La última copia, lo que ocupa cada repositorio y lo nuevo ([Fase 6](../06-copias/01-copias-locales.md)) | `/var/lib/homelab-copias/resultado.json` |
| SSH | Entradas por usuario, conexiones fallidas e IPs bloqueadas por Fail2ban | Registro |
| Red | Tráfico de casa, bloqueos del firewall, consultas de AdGuard y cuántas se bloquearon, equipos de casa | Muestras, registro, API de AdGuard |
| Recursos | CPU media y máxima, RAM y temperatura máximas, cuánto ha crecido cada disco | Muestras |
| Registro | Errores (prioridad 0 a 3) por servicio | Registro |

**Cómo, sin software nuevo** y con la separación de D:
- **Muestras:** cada pasada del avisador (5 minutos) guarda antes una muestra en `/var/lib/homelab-avisos/muestras.json` (25 h). Lleva los contadores de CPU y de red, la RAM, la temperatura y el disco usado. También apunta los equipos de la tabla ARP y de la tailnet en `conocidos.json`, con la primera vez que se vio cada uno. Como AdGuard es el DNS de la casa, casi todo equipo le habla y aparece. El primer día solo aprende y no avisa.
- **Registro del día:** `recolector.py --diario`, como root y sin red. Lee del registro SSH, Fail2ban, los bloqueos de UFW (`LOGLEVEL=low`), los errores y los arranques, y lo deja en `/run/homelab-avisos/diario.json`. Un arranque es "inesperado" si el anterior no terminó con las líneas de apagado de systemd. Es "por actualizaciones" si unattended-upgrades pidió el reinicio.
- **El informe:** `informe.py`, sin privilegios. Pregunta a GitHub por la última versión publicada de cada contenedor (sin token: 60 consultas por hora, usa 7). Lee las estadísticas de AdGuard con un usuario propio, `informe`. La contraseña la genera el instalador, va a `/etc/homelab/avisos/adguard` (root, `600`) y llega por `LoadCredential=`, como el token.
- **Actualizaciones:** pasan a instalarse solas también `trixie-updates` (los arreglos urgentes de Debian entre versiones) y **Claude Code**. Lo pidió el dueño. Ver la [Fase 1, paso 6](../01-base-y-endurecimiento/06-actualizaciones-de-seguridad.md).

```bash
sudo bash /opt/homelab/stacks/avisos/instalar-informe.sh
```
Añade los dos orígenes de actualizaciones y prueba en seco. Después crea el usuario de AdGuard: lo para unos segundos y pide `si` antes. Instala, imprime un informe de prueba sin enviarlo y pide `si` antes de activarlo y mandar el primero.

**Resultado:** llega al grupo "Informe diario" y `/informe` lo repite. El primer día dice que faltan muestras y que aún aprende los equipos.

## 5. Verificación

- [x] El script del ID: chat privado y grupo con `el bot puede escribir` (2026-11-30).
- [x] Prueba de Beszel en el grupo, y una alerta real de CPU (umbral 1 %) que llega y se resuelve.
- [x] Prueba de Healthchecks en el grupo.
- [x] Latido: el hub arranca `healthy` con `HEARTBEAT_METHOD=HEAD` y el check se pone en verde.
- [x] **Caída simulada:** `sudo docker stop beszel`. El check pasa a naranja y, pasado el margen, a rojo, y llega "DOWN" al grupo. Con `sudo docker start beszel`, llega "UP".
- [x] D, sin instalar: los dos scripts con entradas falsas (contenedores parados, `unhealthy` y en bucle, IPs bloqueadas, errores de actualización, datos viejos), los mensajes de AVISO y RESUELTO, y nada cuando no cambia nada. Así se encontró que `dig +short` escribe sus errores en la salida normal: ahora solo vale una IP.
- [x] D, en el servidor (2026-11-30): las dos unidades terminan en `success`, el temporizador cada 5 minutos y `systemd-analyze security` da 1,7 (avisador) y 2,0 (recolector). Llega "Avisos del sistema activados. Todo en orden."
- [x] D: `sudo fail2ban-client set sshd banip 192.0.2.1` (IP de documentación) y `sudo docker stop dozzle`, con una pasada a mano (`sudo systemctl start homelab-avisos.service`), dan un aviso con las dos cosas. `unbanip` y `docker start`, el resuelto.
- [x] D: el formato nuevo, con la misma prueba (2026-11-30).
- [ ] D: "me he reiniciado" en el próximo reinicio.
- [x] E, sin instalar: cada orden con datos falsos y con los del propio servidor. Así se vio que `nmcli -g` junta las opciones DHCP en una sola línea: el aviso del DNS del router (D) nunca habría saltado. Corregido con `nmcli -t` y probado con un DNS del operador falso.
- [x] E, en el servidor (2026-11-30): `homelab-bot.service` activo y sin reinicios, `systemd-analyze security` 1,7, y las órdenes por privado.
- [x] E: el registro muestra que ignora a quien no es `USUARIO_DUENO` (pasó con el dueño mismo, por un ID mal escrito).
- [ ] E: `/estado` por secciones y el teclado de órdenes (4.7), vistos por el dueño en el móvil.
- [ ] E: nada desde otra cuenta de Telegram.
- [x] F, sin instalar: el informe con un día de muestras falsas (con un reinicio a mitad), cada gravedad, versiones reales de GitHub y una muestra real del servidor. Y el registro del día con líneas de SSH, UFW, errores y arranques falsas. Así se vio que las IPs de documentación cuentan como privadas en Python: la entrada desde fuera se comprueba con `is_global`.
- [x] F, en el servidor (2026-11-30): la prueba en seco permite `Anthropic` y `trixie-updates`. El usuario `informe` está en AdGuard y sus estadísticas salen en el informe. El arranque anterior termina en `Journal stopped`, así que la detección de apagados funciona. `systemd-analyze security` da 1,7 y 2,0.
- **Fallos que encontró esa primera prueba**, corregidos con el actualizador (G):
  - `unattended-upgrade --dry-run` deja un bloque en el historial de apt sin instalar nada: el informe daba Claude Code como instalado y pendiente a la vez;
  - los errores del registro salían a 0: se descartaban las entradas sin `MESSAGE`, que no se pedía;
  - 4.272 de los 4.320 paquetes "bloqueados" eran consultas IGMP del router: la difusión se cuenta aparte, como ruido normal;
  - una IP bloqueada dos veces salía repetida.
- [ ] F: `/informe` y el informe de las 9:00 del día siguiente.

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| BotFather no acepta el nombre | El **usuario** ya está cogido en Telegram | El nombre visible es libre; al usuario se le añade algo para que sea único |
| El script dice `Sin mensajes` | El bot aún no ha recibido nada | Abrir el bot desde `t.me/…`, **Iniciar** y escribirle |
| Beszel: `400 Bad Request: chat not found` | ID mal copiado (pasó con una cifra de menos), o el grupo pasó a supergrupo y tiene un ID nuevo (`-100…`) | Volver a ejecutar el script: comprueba cada chat y da el ID nuevo si cambió |
| Healthchecks manda "The check TEST is DOWN" | Es la prueba de **Test!**, con un check inventado | Nada |
| El check está naranja y no avisa | Está dentro del margen (5 minutos) | Esperar: avisa al pasar a rojo |
| El check `avisos` pasa a DOWN | El avisador falla (o Telegram, si llega un `/fail`) | `systemctl status homelab-avisos.service` y `journalctl -u homelab-avisos.service` |
| El bot no contesta a nada, y en su registro sale `Ignorado: usuario <ID_USUARIO_TELEGRAM>` | `USUARIO_DUENO` mal escrito en `avisos.conf` (pasó al instalar; ahora el instalador lo pide dos veces) | `sudo sed -i 's/^USUARIO_DUENO=.*/USUARIO_DUENO=<ID_USUARIO_TELEGRAM>/' /etc/homelab/avisos/avisos.conf` y `sudo systemctl restart homelab-bot` |
| El bot no contesta en el grupo a `/estado` | Modo privacidad: en grupos solo recibe seguro las órdenes con su nombre | Elegir la orden en el menú `/`, o el chat privado |
| Una frase como "dime el estado" no hace nada | Solo entiende órdenes; las frases libres de ese bot usan la IA local para `/descargas` | `/estado` o el bot de Orca |
| El informe dice "Los datos del registro son de hace…" | `homelab-informe-recolector.service` falló | `systemctl status homelab-informe-recolector.service` y su registro |
| El informe no trae AdGuard, o dice "No se pudieron leer las estadísticas" | Falta `/etc/homelab/avisos/adguard`, o el usuario `informe` ya no está en AdGuard | Volver a crearlo con el instalador (borrando antes el archivo) |
| Avisa de un "equipo nuevo" que es tuyo | Es la primera vez que se ve: un móvil con MAC privada nueva, o un equipo que no se encendía | Nada. Ya queda como conocido |
| `telegram-chat-id.sh` dice `Sin mensajes` o falla con el bot en marcha | Telegram solo deja un lector de mensajes, y el bot ya los está leyendo | `sudo systemctl stop homelab-bot.service`, el script y `start` |
| La página **Latido** de Beszel no deja escribir | En la 0.21.2 solo se configura con variables | 4.5 |

## 7. Cómo revertirlo

- Latido: `sudo cp -a /srv/beszel/compose.yaml.bak-<FECHA> /srv/beszel/compose.yaml`, `sudo rm /srv/beszel/heartbeat.env` y `sudo docker compose -f /srv/beszel/compose.yaml up -d`. Después, borra el check en Healthchecks.
- Alertas de Beszel: desactívalas en la campana y borra la URL en **Notificaciones**.
- Avisos del sistema, consultas e informe: `sudo bash /opt/homelab/stacks/avisos/desinstalar.sh`.
- El usuario `informe` de AdGuard: con AdGuard parado, quitar sus dos líneas de `users:` en `/srv/adguard/conf/AdGuardHome.yaml` (hay copia `AdGuardHome.yaml.bak-<FECHA>`).
- Actualizaciones de F: `sudo rm /etc/apt/apt.conf.d/56homelab-unattended-upgrades-updates /etc/apt/apt.conf.d/57homelab-unattended-upgrades-claude-code`.
- El bot: en BotFather, `/revoke` invalida el token, y `/deletebot` lo borra.

## 8. Seguridad

**Mitiga:**
- No se abre ningún puerto: el servidor solo sale a `api.telegram.org` y a `hc-ping.com`.
- El token y la ping URL nunca pasan por el chat ni por la línea de comandos: se escriben en la web o se leen sin mostrarlos. `heartbeat.env` es de root y `600`.
- El latido va vacío (`HEAD`): Healthchecks no ve nombres, IPs internas ni estados.
- Avisos sin IA: llegan aunque falle cualquier IA.
- El bot solo obedece al usuario del dueño y solo a órdenes de una lista cerrada, sin parámetros: aunque alguien le escriba, no puede hacer que ejecute nada.
- El informe sale solo hacia Telegram, GitHub (sin token, solo lectura de versiones publicadas) y la API de AdGuard en el propio servidor.
- Separación de privilegios en D: el recolector tiene root pero no red; el avisador tiene red y el token, pero no privilegios. Docker no se expone a nadie más.

**Queda:**
- **El token también está en `/etc/homelab/avisos/telegram_token`** (root, `600`).
- **El token está en la base de datos de Beszel** (`/srv/beszel/datos`, de `beszel-hub` y `700`). Las copias de la Fase 6 lo incluirán, así que deben ir cifradas.
- **Telegram ve los avisos:** los chats de bots no tienen cifrado de extremo a extremo. Los avisos no llevan secretos.
- **Healthchecks.io ve la IP pública de casa** cada minuto, y guarda los últimos 100 latidos. Servidores en Alemania (RGPD).
- Si se cae internet en casa, también llega "DOWN": es lo esperado, porque desde fuera no se distingue.
- Quien entre en el Telegram del dueño ve los avisos y puede hacer las consultas (solo lectura). Telegram, con verificación en dos pasos.
- Las respuestas llevan datos de la casa (IPs bloqueadas, nombres de la tailnet, el DNS del router) y pasan por Telegram. El informe añade quién entra por SSH, MACs de equipos nuevos y los dominios más bloqueados.
- **AdGuard no tiene usuarios de solo lectura:** con la contraseña de `informe` se podría cambiar su configuración. Está en un archivo de root `600` y solo la recibe `homelab-informe.service`, no el bot.
- Claude Code se actualiza solo: el agente puede cambiar de comportamiento sin revisión. El informe dice qué versión se instaló.

<!--
## 9. Para la entrevista

**En 30 segundos:** "Los avisos van a un grupo de Telegram sin abrir puertos: el servidor solo hace conexiones de salida. Beszel avisa de disco, temperatura, memoria y CPU con umbral y duración, para no avisar por picos. Como Beszel no puede avisar de su propia caída, manda un latido a Healthchecks.io, que avisa si deja de llegar. Lo mandé con `HEAD` para que no lleve los nombres ni las IPs de los equipos. Lo probé de verdad: forzando una alerta de CPU y parando Beszel hasta recibir el DOWN y el UP."

**Preguntas posibles:**
- *¿Por qué no un servicio propio de monitorización externa?* Tendría que estar fuera de casa: o un VPS, que es un coste y otro equipo que mantener, o un servicio de terceros. Healthchecks es gratis, tiene código abierto y solo recibe una señal vacía.
- *¿Por qué no IA para los avisos?* Si falla o se queda sin saldo, no llegarían. Los avisos tienen que ser lo más simple y fiable del sistema.
-->

## Fuentes

- Telegram: [Bot API](https://core.telegram.org/bots/api) (`getUpdates`, `getChat`) y [BotFather](https://core.telegram.org/bots/features#botfather).
- Beszel: [notificaciones](https://beszel.dev/guide/notifications), [Telegram](https://beszel.dev/guide/notifications/telegram), [latido](https://beszel.dev/guide/heartbeat) y [variables](https://beszel.dev/guide/environment-variables).
- Healthchecks.io: [documentación](https://healthchecks.io/docs/), [checks](https://healthchecks.io/docs/configuring_checks/), [Telegram](https://healthchecks.io/integrations/telegram/), [precios](https://healthchecks.io/pricing/) y [privacidad](https://healthchecks.io/privacy/).
