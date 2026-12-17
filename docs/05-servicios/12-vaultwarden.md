# Fase 5, paso 12: gestor de contraseñas con Vaultwarden

> **Versiones usadas:** Vaultwarden 1.37.5 (fijada por digest), Tailscale 1.106.4, Docker Engine 29.10.1, Compose 5.8.1. Apps oficiales de Bitwarden en el PC, el iPhone y el iPad.

## 1. Qué vamos a hacer y por qué

**En sencillo:** las contraseñas pasan de la nube de Bitwarden al servidor. Se siguen usando las mismas apps de Bitwarden, pero apuntando a casa.

- **Vaultwarden** es un servidor compatible con Bitwarden, ligero y en un solo contenedor.
- Solo se llega a él **por Tailscale**, en `https://homelab.<NOMBRE_TAILNET>:9443`, con un certificado de verdad. Desde internet no existe, y desde la LAN sin Tailscale tampoco.
- El dueño eligió esta forma (la B) frente a comprar un dominio (la A), por ser la más segura: [ADR 0024](../decisiones/0024-vaultwarden-por-tailscale-serve.md).

## 2. Conceptos previos

- **Almacén:** las contraseñas van cifradas con la contraseña maestra en el propio dispositivo. El servidor solo guarda datos cifrados: ni Vaultwarden ni quien robe su base puede leerlas sin esa contraseña. Si se olvida, no hay forma de recuperarlas.
- **Por qué hace falta HTTPS de verdad:** la web y las apps de Bitwarden usan la Web Crypto API del navegador, que solo funciona en un contexto seguro. Un certificado propio, como el del panel, no les vale.
- **Tailscale Serve:** Tailscale publica un servicio local a la tailnet, con HTTPS y un certificado de Let's Encrypt para `homelab.<NOMBRE_TAILNET>` que pide y renueva él solo. Lo atiende `tailscaled`, antes que el sistema: por eso va en el 9443 y no en el 443, que es del panel.
- **Registros de certificados (Certificate Transparency):** todo certificado de Let's Encrypt se publica. Saldrán el nombre del servidor (`homelab`) y el de la tailnet, nada más.

## 3. Requisitos y estado inicial

- Copias nocturnas funcionando (Fase 6): `/srv/vaultwarden` entra en el repositorio `sistema`, con la base volcada en coherente.
- MagicDNS activado en la tailnet.
- Tailscale instalado en cada dispositivo que use el almacén: el iPhone y el PC (2026-12-07). **Falta el iPad.** Con Tailnet Lock, cada equipo nuevo sale como *Locked out* hasta que se firma en el servidor: `sudo tailscale lock status` da su `nodekey` y `sudo tailscale lock sign nodekey:…` lo firma ([acceso remoto, 4.6](../03-acceso-remoto.md)).
- La cuenta de Bitwarden en la nube, con el almacén que se va a pasar.

## 4. Pasos

### 4.1 Tailscale: HTTPS y el puerto 9443 (el dueño)

1. En la consola de Tailscale, **DNS → HTTPS Certificates → Enable HTTPS**. Acepta el aviso de que los nombres se publican.
2. En **Access controls**, añade `tcp:9443` donde ya están `tcp:443` y `tcp:8880` para el servidor.
3. Instala Tailscale en el PC y en el iPad, con la misma cuenta.

### 4.2 Instalar (el agente o el dueño, como root)

```bash
cd /opt/homelab/stacks/vaultwarden
sudo bash instalar.sh altas
```
**Resultado:** 7 líneas `BIEN`, una de ellas "alta de cuentas ABIERTA", y `HECHO: https://homelab.<NOMBRE_TAILNET>:9443`.

### 4.3 Crear la cuenta (el dueño)

1. Con Tailscale activado, abre `https://homelab.<NOMBRE_TAILNET>:9443` en el PC o el iPhone.
2. **Crear cuenta**, con tu correo y una contraseña maestra **nueva**, larga y que no uses en ningún otro sitio. Apúntala en papel y guárdala con los códigos de Tailscale.

### 4.4 Cerrar el alta (justo después)

```bash
sudo bash instalar.sh
```
**Resultado:** 7 `BIEN`, con "alta de cuentas cerrada". Desde aquí nadie más puede crear cuentas.

### 4.5 Pasar el almacén desde Bitwarden (el dueño)

1. En la web de Bitwarden (`vault.bitwarden.com`: la cuenta del dueño está en la región de EE. UU.; en la de la UE dice que la contraseña es incorrecta): **Herramientas → Exportar caja fuerte**, formato **.json (Cifrado)**, tipo **Protegido por contraseña**, con una contraseña de archivo.
2. En la web de Vaultwarden: **Herramientas → Importar datos**, formato **Bitwarden (json)**, el archivo y su contraseña.
3. Comprueba que están todas: el número de elementos debe coincidir.
4. Borra el archivo exportado y vacía la papelera.

### 4.6 Las apps, a casa (el dueño)

En cada app de Bitwarden (iPhone, iPad, extensión del navegador del PC):
1. Cierra la sesión de la cuenta de la nube.
2. En la pantalla de entrada, **Accediendo a → Autoalojado**, y como servidor `https://homelab.<NOMBRE_TAILNET>:9443`.
3. Entra con la cuenta nueva y activa el desbloqueo con Face ID o PIN.

Deja la cuenta de la nube unos días, por si acaso. Cuando todo vaya bien, bórrala desde su web.

### 4.7 La clave de restic, también en papel (el dueño)

El almacén vive en el servidor y su copia está cifrada con la clave de restic. Si esa clave solo estuviera en Vaultwarden y el servidor muriera, no se podría abrir la copia del almacén ni la de nada más. Por eso va también en papel ([copias, 4.2](../06-copias/01-copias-locales.md)):
```bash
sudo cat /etc/homelab/copias/clave
```
Cópiala a mano, guárdala con los códigos de Tailscale y luego, también, en el almacén.

## 5. Verificación

- [x] El contenedor está sano y solo escucha en `127.0.0.1:8000` (2026-12-06).
- [x] `/admin` responde "The admin panel is disabled" (2026-12-06).
- [x] Con el alta cerrada, un intento de registro da "Registration not allowed" (2026-12-06).
- [x] `tailscale serve status` muestra el 9443 "(tailnet only)", sin Funnel (2026-12-07).
- [x] La web abre por HTTPS válido desde el PC: el dueño creó su cuenta, lo que no funciona sin contexto seguro (2026-12-07).
- [x] Alta cerrada a los segundos de crear la cuenta, y el registro vuelve a rechazarse (2026-12-07).
- [x] El panel sigue abriendo por la tailnet en el 443, desde el iPhone (2026-12-07).
- [x] El PC llega directo por la LAN (`tailscale ping`, 3 ms), no por los servidores de Tailscale (2026-12-07).
- [ ] Sin Tailscale, la dirección no responde.
- [x] La copia de las 3:00 incluye `/srv/vaultwarden` y su base volcada (2026-12-07, instantánea `095b2ded`). El volcado pasa `integrity_check` y tiene los 9 elementos, la carpeta y el usuario importados.

## 6. Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| `instalar.sh`: "Faltan los certificados HTTPS" | No está activado en la consola | Paso 4.1 |
| La app dice que no encuentra el servidor | Tailscale apagado en ese dispositivo, o falta `tcp:9443` en la política | Activarlo; revisar la política |
| La web abre pero no deja crear la cuenta | El alta está cerrada | `sudo bash instalar.sh altas`, crearla y volver a cerrarla |
| Un equipo nuevo sale *Locked out* en la consola | Tailnet Lock: falta firmarlo | `sudo tailscale lock sign nodekey:…` en el servidor |
| Tras activar Tailscale en el PC, las webs tardan en abrir la primera vez | Fue pasajero el 2026-12-07 (caché de DNS de Windows y un speedtest a la vez); AdGuard respondía en 0,1-4 ms | Si vuelve: prueba A/B con **Use Tailscale DNS settings** apagado y con Tailscale desconectado |
| En el navegador del propio servidor (por Moonlight), "Problem loading page" | Lo que sale del servidor hacia su propia IP de Tailscale no pasa por `tailscaled`, que es quien atiende el 9443 | Normal: se usa desde los otros equipos de la tailnet |
| La web avisa de contexto inseguro | Se abrió por `http://` o por la IP | Usar siempre `https://homelab.<NOMBRE_TAILNET>:9443` |

## 7. Cómo revertirlo

```bash
sudo tailscale serve --https=9443 off
sudo docker compose -f /srv/vaultwarden/compose.yaml down
```
Los datos quedan en `/srv/vaultwarden/datos`. Para volver a la nube, exportar desde Vaultwarden (paso 4.5 al revés) y cambiar las apps a `bitwarden.com`.

## 8. Seguridad

- Sin puertos en la LAN ni en internet: solo `127.0.0.1` y la tailnet, filtrada por la política de Tailscale.
- Contenedor con usuario propio, sin capacidades, `no-new-privileges` y solo lectura salvo `datos/`.
- Alta e invitaciones cerradas, sin pistas de contraseña y sin página de administración.
- Sin notificaciones push: irían por los servidores de Bitwarden.
- Recomendado: verificación en dos pasos en la cuenta (**Ajustes → Seguridad → Inicio de sesión en dos pasos**), con el código de recuperación en papel.

<!--
## 9. Para la entrevista

- Por qué no basta un certificado propio (Web Crypto API) y cómo da Tailscale Serve uno válido sin abrir nada a internet.
- Por qué el 9443 y no el 443: Serve atiende sus puertos antes que el sistema.
- La dependencia circular entre el gestor de contraseñas y la clave de las copias, y cómo se rompe (papel).
-->

## Fuentes

- Vaultwarden, wiki: [Using Docker Compose](https://github.com/dani-garcia/vaultwarden/wiki/Using-Docker-Compose), [Enabling HTTPS](https://github.com/dani-garcia/vaultwarden/wiki/Enabling-HTTPS), [Disable registration of new users](https://github.com/dani-garcia/vaultwarden/wiki/Disable-registration-of-new-users), [Disable invitations](https://github.com/dani-garcia/vaultwarden/wiki/Disable-invitations), [Enabling admin page](https://github.com/dani-garcia/vaultwarden/wiki/Enabling-admin-page), [Running with a non-root user](https://github.com/dani-garcia/vaultwarden/wiki/Running-docker-container-with-non-root-user), [Backing up your vault](https://github.com/dani-garcia/vaultwarden/wiki/Backing-up-your-vault). Leídas el 2026-12-06.
- Tailscale: [Enabling HTTPS](https://tailscale.com/kb/1153/enabling-https), [Tailscale Serve](https://tailscale.com/kb/1312/serve), [tailscale serve](https://tailscale.com/kb/1242/tailscale-serve). Leídas el 2026-12-06.
