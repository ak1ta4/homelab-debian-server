# Fase 5, paso 2: avisos por Telegram

> **Versiones usadas:** Beszel `0.21.2`, Docker Engine 29.10.1, Compose 5.8.1, Healthchecks.io (servicio, plan gratuito).

## 1. Qué vamos a hacer y por qué

**En sencillo:** que el servidor avise al móvil cuando algo va mal: disco lleno, temperatura alta o el servidor caído. Los avisos llegan a un grupo de Telegram, `homelab`, donde están el dueño y dos bots: el propio y el de Healthchecks.

**Técnicamente:**
- **A. El bot:** creado con @BotFather. El servidor solo hace conexiones de **salida** a `api.telegram.org`. No se abre ningún puerto.
- **B. Alertas de Beszel:** estado, CPU, memoria, disco y temperatura, con umbral y duración.
- **C. "El servidor no responde":** Beszel no puede avisar si el servidor entero se cae. Manda un **latido** cada minuto a Healthchecks.io, que avisa por su propio bot si deja de llegar.
- Los avisos van con **scripts y servicios sencillos, sin IA**, para que lleguen aunque falle cualquier IA.

Decisión y alternativas: [ADR 0017](../decisiones/0017-avisos-por-telegram.md). Lo que falta: **D**, avisos del sistema que Beszel no ve (Fail2ban, actualizaciones, contenedores), y **E**, consultas desde Telegram.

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

## 5. Verificación

- [x] El script del ID: chat privado y grupo con `el bot puede escribir` (2026-11-30).
- [x] Prueba de Beszel en el grupo, y una alerta real de CPU (umbral 1 %) que llega y se resuelve.
- [x] Prueba de Healthchecks en el grupo.
- [x] Latido: el hub arranca `healthy` con `HEARTBEAT_METHOD=HEAD` y el check se pone en verde.
- [x] **Caída simulada:** `sudo docker stop beszel`. El check pasa a naranja y, pasado el margen, a rojo, y llega "DOWN" al grupo. Con `sudo docker start beszel`, llega "UP".

## 6. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| BotFather no acepta el nombre | El **usuario** ya está cogido en Telegram | El nombre visible es libre; al usuario se le añade algo para que sea único |
| El script dice `Sin mensajes` | El bot aún no ha recibido nada | Abrir el bot desde `t.me/…`, **Iniciar** y escribirle |
| Beszel: `400 Bad Request: chat not found` | ID mal copiado (pasó con una cifra de menos), o el grupo pasó a supergrupo y tiene un ID nuevo (`-100…`) | Volver a ejecutar el script: comprueba cada chat y da el ID nuevo si cambió |
| Healthchecks manda "The check TEST is DOWN" | Es la prueba de **Test!**, con un check inventado | Nada |
| El check está naranja y no avisa | Está dentro del margen (5 minutos) | Esperar: avisa al pasar a rojo |
| La página **Latido** de Beszel no deja escribir | En la 0.21.2 solo se configura con variables | 4.5 |

## 7. Cómo revertirlo

- Latido: `sudo cp -a /srv/beszel/compose.yaml.bak-<FECHA> /srv/beszel/compose.yaml`, `sudo rm /srv/beszel/heartbeat.env` y `sudo docker compose -f /srv/beszel/compose.yaml up -d`. Después, borra el check en Healthchecks.
- Alertas de Beszel: desactívalas en la campana y borra la URL en **Notificaciones**.
- El bot: en BotFather, `/revoke` invalida el token, y `/deletebot` lo borra.

## 8. Seguridad

**Mitiga:**
- No se abre ningún puerto: el servidor solo sale a `api.telegram.org` y a `hc-ping.com`.
- El token y la ping URL nunca pasan por el chat ni por la línea de comandos: se escriben en la web o se leen sin mostrarlos. `heartbeat.env` es de root y `600`.
- El latido va vacío (`HEAD`): Healthchecks no ve nombres, IPs internas ni estados.
- Avisos sin IA: llegan aunque falle cualquier IA.

**Queda:**
- **El token está en la base de datos de Beszel** (`/srv/beszel/datos`, de `beszel-hub` y `700`). Las copias de la Fase 6 lo incluirán, así que deben ir cifradas.
- **Telegram ve los avisos:** los chats de bots no tienen cifrado de extremo a extremo. Los avisos no llevan secretos.
- **Healthchecks.io ve la IP pública de casa** cada minuto, y guarda los últimos 100 latidos. Servidores en Alemania (RGPD).
- Si se cae internet en casa, también llega "DOWN": es lo esperado, porque desde fuera no se distingue.
- Quien entre en el Telegram del dueño ve los avisos. Telegram, con verificación en dos pasos.

## 9. Para la entrevista

**En 30 segundos:** "Los avisos van a un grupo de Telegram sin abrir puertos: el servidor solo hace conexiones de salida. Beszel avisa de disco, temperatura, memoria y CPU con umbral y duración, para no avisar por picos. Como Beszel no puede avisar de su propia caída, manda un latido a Healthchecks.io, que avisa si deja de llegar. Lo mandé con `HEAD` para que no lleve los nombres ni las IPs de los equipos. Lo probé de verdad: forzando una alerta de CPU y parando Beszel hasta recibir el DOWN y el UP."

**Preguntas posibles:**
- *¿Por qué no un servicio propio de monitorización externa?* Tendría que estar fuera de casa: o un VPS, que es un coste y otro equipo que mantener, o un servicio de terceros. Healthchecks es gratis, tiene código abierto y solo recibe una señal vacía.
- *¿Por qué no IA para los avisos?* Si falla o se queda sin saldo, no llegarían. Los avisos tienen que ser lo más simple y fiable del sistema.

## Fuentes

- Telegram: [Bot API](https://core.telegram.org/bots/api) (`getUpdates`, `getChat`) y [BotFather](https://core.telegram.org/bots/features#botfather).
- Beszel: [notificaciones](https://beszel.dev/guide/notifications), [Telegram](https://beszel.dev/guide/notifications/telegram), [latido](https://beszel.dev/guide/heartbeat) y [variables](https://beszel.dev/guide/environment-variables).
- Healthchecks.io: [documentación](https://healthchecks.io/docs/), [checks](https://healthchecks.io/docs/configuring_checks/), [Telegram](https://healthchecks.io/integrations/telegram/), [precios](https://healthchecks.io/pricing/) y [privacidad](https://healthchecks.io/privacy/).
