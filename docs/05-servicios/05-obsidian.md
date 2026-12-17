# Fase 5, paso 5: notas de Obsidian sincronizadas por el servidor

> **Versiones usadas:** CouchDB 3.5.3 (fijada por digest), plugin Self-hosted LiveSync 1.0.54 (pide Obsidian 1.7.2 o posterior), Tailscale 1.106.4, Docker Engine 29.10.1, Compose 5.8.1.
>
> **Estado (2026-12-09):** servidor instalado y probado (13 `BIEN`), publicado en **`https://obsidian.<DOMINIO>`** por Caddy (funciona sin VPN en casa y con Tailscale fuera; Tailscale Serve `:6984` queda como respaldo). **PC e iPhone configurados y sincronizando en tiempo real con LiveSync (2026-12-09).** Falta el iPad cuando se conecte.

![Vista gráfica del vault de Obsidian del homelab](../imagenes/grafo-vault-obsidian.png)

## 1. Qué vamos a hacer y por qué

**En sencillo:** las notas de Obsidian del PC, el iPhone y el iPad se sincronizan entre sí a través del servidor, al momento y sin pagar Obsidian Sync ni usar iCloud.

- **Self-hosted LiveSync** es un plugin de Obsidian que guarda las notas en una base de datos **CouchDB** y las sincroniza en tiempo real.
- CouchDB corre en el servidor y solo se llega a él **por Tailscale**, en `https://homelab.<NOMBRE_TAILNET>:6984`, con un certificado de verdad: igual que Vaultwarden ([ADR 0024](../decisiones/0024-vaultwarden-por-tailscale-serve.md)). Sin dominio.
- Las notas van **cifradas desde el propio dispositivo** con una frase de paso. El servidor solo guarda datos cifrados.
- Decisión y alternativas: [ADR 0025](../decisiones/0025-obsidian-con-livesync.md).

## 2. Conceptos previos

- **CouchDB:** una base de datos que se sincroniza con otras por HTTP. El plugin lleva una copia en cada dispositivo y la sincroniza con la del servidor.
- **Por qué hace falta HTTPS de verdad:** Obsidian en el móvil solo conecta con HTTPS y un certificado válido. Tailscale Serve lo da, como en Vaultwarden.
- **Cifrado de extremo a extremo:** la frase de paso solo la conocen los dispositivos. Si se pierde y no queda ningún dispositivo con las notas, la copia del servidor no se puede leer.
- **Setup URI:** un texto que lleva la configuración del primer equipo, cifrado con una contraseña aparte. Sirve para añadir los demás equipos pegando una sola cosa.

## 3. Requisitos y estado inicial

- Certificados HTTPS de Tailscale activados (desde el 2026-12-07, por Vaultwarden).
- Tailscale en cada dispositivo: el PC y el iPhone ya lo tienen. **Falta el iPad**, que hay que firmar con Tailnet Lock ([Vaultwarden, 3](12-vaultwarden.md)).
- **No usar a la vez otra sincronización en la misma bóveda:** ni iCloud ni Obsidian Sync ni OneDrive. Lo dice el propio plugin. Que la bóveda del PC esté dentro de una carpeta que Syncthing copia al servidor sí vale: esa copia va en un solo sentido.
- Una copia de la bóveda antes de empezar.

## 4. Pasos

### 4.1 Tailscale: el puerto 6984 (el dueño)

En la consola de Tailscale, **Access controls**, añade `tcp:6984` donde ya están `tcp:443`, `tcp:8880` y `tcp:9443` para el servidor.

### 4.2 Instalar (hecho el 2026-12-07)

```bash
sudo bash /opt/homelab/stacks/obsidian/instalar.sh
```
- Crea el usuario de sistema `obsidian`, `/srv/obsidian` y la contraseña de la cuenta en `/etc/homelab/obsidian/clave`.
- Arranca CouchDB y crea la base `obsidian`.
- Publica el 6984 a la tailnet con Tailscale Serve.
- Se puede repetir: no borra nada. Si cambia `livesync.ini`, reinicia el contenedor.

**Resultado:** 13 líneas `BIEN` y `HECHO: servidor de LiveSync en https://homelab.<NOMBRE_TAILNET>:6984`.

### 4.3 La contraseña, a Vaultwarden (el dueño)

```bash
sudo cat /etc/homelab/obsidian/clave
```
Crea en Vaultwarden un elemento "Obsidian LiveSync" con:
- usuario `obsidian`;
- esa contraseña;
- la dirección `https://homelab.<NOMBRE_TAILNET>:6984`;
- la base `obsidian`.

### 4.4 El primer equipo (el dueño, en el que tenga las notas)

1. En Obsidian: **Ajustes → Complementos de la comunidad**. Activa los complementos, busca **Self-hosted LiveSync**, instálalo y actívalo.
2. Aparece el aviso **"Welcome to Self-hosted LiveSync"**. Elige **"I am setting this up for the first time"**.
3. **Connection Method:** **"Configure a remote manually"** y **"Proceed with manual configuration"**.
4. **End-to-End Encryption:** actívalo y escribe una frase de paso nueva y larga. Guárdala en Vaultwarden, en el elemento del paso 4.3, y en papel con la clave de restic.
5. **Choose a synchronisation remote:** **"CouchDB"** y **"Continue to CouchDB setup"**. Rellena:
   - URL: `https://homelab.<NOMBRE_TAILNET>:6984`;
   - usuario `obsidian` y su contraseña;
   - base de datos `obsidian`.
6. **"Check server requirements"** es opcional: el servidor ya está preparado. Si propone cambios, no hace falta aceptarlos.
7. **"Create or connect to database and continue"**. La prueba de conexión tiene que pasar.
8. **"Restart and Initialise Server"** y, en el aviso, **"I Understand, Overwrite Server"**. La base está vacía, así que no se pierde nada.
9. Si sale **"No Synchronisation Settings Found"**: **"Use this device's settings"**.
10. Deja Obsidian abierto hasta que termine de subir.

**Resultado:** en **Ajustes → Self-hosted LiveSync** no hay errores. Una nota nueva se sube al momento.

### 4.5 Los demás equipos (el dueño)

1. **En el primer equipo:** paleta de comandos (`Ctrl+P`) → **"Self-hosted LiveSync: Copy settings as a new Setup URI"**. Pon una contraseña para la URI y copia el texto. Pásalo al otro equipo, por ejemplo en una nota segura de Vaultwarden, y bórralo al terminar.
2. **En el iPhone o el iPad,** con Tailscale activado:
   1. Crea una bóveda nueva, **sin iCloud** (desactiva "Guardar en iCloud").
   2. Activa los complementos de la comunidad e instala y activa **Self-hosted LiveSync**.
3. En el aviso de bienvenida, elige **"I am adding a device to an existing synchronisation setup"**.
4. **"Use a Setup URI (Recommended)"**. Pega la URI, escribe su contraseña y pulsa **"Test Settings and Continue"**.
5. **"Next"** y **"Restart and Fetch Data"**. En una bóveda vacía: **"Overwrite all with remote files"**.
6. Al terminar, la sincronización queda apagada. Actívala en **Ajustes → Self-hosted LiveSync → Sync Settings → Synchronization Method**: en **Sync Mode**, **"LiveSync"**.

**Resultado:** una nota escrita en el iPhone aparece en el PC en unos segundos, y al revés.

## 5. Verificación

- [x] El contenedor está sano y solo escucha en `127.0.0.1:5984` (2026-12-07).
- [x] Sin usuario, o con una contraseña falsa, responde 401. Solo `/_up` responde sin usuario, para la comprobación de salud (2026-12-07).
- [x] Una sola cuenta, `obsidian`, y su contraseña solo está cifrada en la configuración (2026-12-07).
- [x] CORS solo para la app de Obsidian (2026-12-07).
- [x] Como la cuenta `obsidian`, funciona lo que usa la sincronización: escribir, comparar revisiones, leer cambios y leer en bloque (2026-12-07).
- [x] Tras reiniciar el contenedor, vuelve sano y sin avisos (2026-12-07).
- [x] `tailscale serve status` muestra el 6984 "(tailnet only)", sin Funnel (2026-12-07).
- [x] La prueba de conexión del plugin pasa desde el PC y desde el iPhone por `https://obsidian.<DOMINIO>` (2026-12-09).
- [x] Una nota va del iPhone al PC y del PC al iPhone en tiempo real con LiveSync (2026-12-09).
- [x] La copia de las 3:00 incluye `/srv/obsidian`, la configuración y la contraseña de `/etc/homelab/obsidian` (2026-12-07, instantánea `095b2ded`).

## 6. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| El plugin no conecta, o tarda y falla | Tailscale apagado en ese dispositivo, o falta `tcp:6984` en la política | Activarlo; paso 4.1 |
| 401 o "Unauthorized" | Usuario o contraseña mal copiados | Usuario `obsidian` y la contraseña del paso 4.3 |
| En el móvil, error de certificado o de red | Se escribió `http://` o la IP | Siempre `https://homelab.<NOMBRE_TAILNET>:6984` |
| "Check server requirements" pide cambios | Algunas comprobaciones son orientativas | No hace falta: `instalar.sh` ya deja lo necesario |
| Notas duplicadas o conflictos | Otra sincronización en la misma bóveda (iCloud, OneDrive) | Quitarla: solo LiveSync |
| Tras formatear el PC, el plugin pide configurarse | La base local del plugin está en el perfil de Obsidian, no en la bóveda | Añadirlo como otro equipo (4.5), con **"Keep local files even if not on remote"** si la bóveda ya está restaurada |
| En el navegador del propio servidor no abre | Lo que sale del servidor hacia su IP de Tailscale no pasa por `tailscaled` | Normal, como en Vaultwarden |

## 7. Cómo revertirlo

```bash
sudo tailscale serve --https=6984 off
sudo docker compose -f /srv/obsidian/compose.yaml down
```
Las notas siguen en cada dispositivo, sin cifrar. La base cifrada queda en `/srv/obsidian/datos` hasta borrarla, con confirmación del dueño.

## 8. Seguridad

- Sin puertos en la LAN ni en internet: solo `127.0.0.1` y la tailnet, filtrada por la política de Tailscale.
- Contenedor con usuario propio, sin capacidades, `no-new-privileges` y solo lectura salvo `datos/` y `config/`.
- **La cuenta `obsidian` es administradora de CouchDB.** Lo pide el plugin: el primer equipo borra y crea la base al inicializar el servidor. Por eso es la única cuenta, y la protegen Tailscale y el cifrado de las notas ([ADR 0025](../decisiones/0025-obsidian-con-livesync.md)).
- CORS solo para `app://obsidian.md`, `capacitor://localhost` y `http://localhost`, que es como se presentan las apps de Obsidian.
- **Copias:** `/srv/obsidian` entra en la copia nocturna del repositorio `sistema`. Según la documentación de CouchDB, sus archivos se pueden copiar en marcha porque solo se escriben al final, y hay que guardar también la configuración. Las dos cosas están en `/srv/obsidian`.
- **Actualizaciones, a mano:** CouchDB no publica sus versiones en GitHub, que es donde mira el actualizador nocturno. Se cambian la versión y el digest en `compose.yaml` y se repite `instalar.sh`.

<!--
## 9. Para la entrevista

- Cómo se publica a la tailnet un servicio que exige HTTPS válido, sin dominio y sin abrir nada a internet.
- Por qué la cuenta de las apps tiene que ser administradora, y qué compensa ese riesgo.
- Cifrado de extremo a extremo: el servidor guarda las notas sin poder leerlas.
-->

## Fuentes

- Self-hosted LiveSync: [README](https://github.com/vrtmrz/obsidian-livesync), [setup_own_server.md](https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/setup_own_server.md), [quick_setup.md](https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/quick_setup.md), [docker/config/livesync.ini](https://github.com/vrtmrz/obsidian-livesync/blob/main/docker/config/livesync.ini), [versiones](https://github.com/vrtmrz/obsidian-livesync/releases). Leídas el 2026-12-07.
- CouchDB: [imagen oficial](https://hub.docker.com/_/couchdb), [copias](https://docs.couchdb.org/en/stable/maintenance/backups.html), [autenticación](https://docs.couchdb.org/en/stable/config/auth.html), [HTTP](https://docs.couchdb.org/en/stable/config/http.html). Leídas el 2026-12-07. El script de arranque de la imagen, leído en la propia imagen.
