# Progreso

Registro para retomar el trabajo en una sesión nueva. Fechas en formato AAAA-MM-DD.

## Fase 0: auditoría (terminada)

Guía: [`00-auditoria.md`](00-auditoria.md).

- Auditoría de solo lectura del sistema, discos, gráficos, red y exposición.
- Decisiones:
  - Sin cifrado de disco: riesgo físico aceptado por el dueño ([ADR 0001](decisiones/0001-sin-cifrado-de-disco.md)).
  - Agente de IA en una cuenta sin privilegios desde antes de la Fase 1, sin sandbox por ahora ([ADR 0002](decisiones/0002-permisos-del-agente-de-ia.md)).
- Revisión del router (2026-11-02 y 2026-11-08):
  - Sin CGNAT. DMZ, reenvíos y UPnP desactivados.
  - El SSH propio del router respondía desde internet y su panel no permite cerrarlo. Se tapó con un reenvío del TCP 22 hacia `<IP_SUMIDERO>` ([ADR 0004](decisiones/0004-tapar-ssh-del-router.md)). Comprobado desde datos móviles.

## Fase 1: base y endurecimiento (en curso)

Guía: [`01-base-y-endurecimiento/`](01-base-y-endurecimiento/README.md).

| Paso | Estado |
|---|---|
| 1. Reservas DHCP del servidor y del PC | Hecho (2026-11-08). Se verifica en el próximo reinicio |
| 2. SSH de emergencia | Hecho (2026-11-08) |
| 3. Repositorio y documentación | Hecho (2026-11-09) |
| 4. Portátil como servidor | En curso (2026-11-14) |
| 5. Disco de datos | Hecho (2026-11-14). Falta la prueba de arranque |
| 6. Actualizaciones de seguridad | Hecho (2026-11-14). Falta la prueba de reinicio |
| 7. Firewall | Hecho (2026-11-14). Falta la prueba de reinicio |
| 8. Docker | Hecho (2026-11-15). Falta la prueba de reinicio |
| 9. Resto de la base | Hecho (2026-11-15). Termius, resuelto el 2026-11-29 |

### Prueba de reinicio (2026-12-06, con el dueño)

- **Antes:** fuera los núcleos 6.12.107 y 6.12.111 y los restos de la 6.12.113, solo esos 6 paquetes (`autoremove` se llevaba además Python y Samba). Quedan la 6.12.118 y la 6.12.117 de reserva, las dos con el módulo de NVIDIA y en GRUB.
- **Volvió igual que antes:**
  - el núcleo;
  - los 16 contenedores, con su comprobación de salud;
  - los servicios `homelab-*` y sus temporizadores;
  - los puertos, UFW y `DOCKER-USER`;
  - la RTX en reposo.

  Se comparó con `~/homelab-reinicio/estado.sh`.
- **Falló y se arregló:**
  - **Moonlight, dos causas:**
    - Sunshine arrancaba a los 5 s de la sesión automática, antes que la pantalla, y la captura no se recuperaba (ya pasó el 2026-11-23). Ahora espera 15 s.
    - GNOME apagaba la pantalla a los 15 minutos sin uso, y apagada no se puede capturar (503). Ahora no se apaga nunca, con el brillo al mínimo.

    Comprobado: el dueño conecta. Detalle en la guía del escritorio remoto.
  - **`clamav-freshclam`:** el servicio `clamav-freshclam-once` arranca al encender y le quita el bloqueo del log. Desactivado también el servicio, no solo el temporizador.
  - **La sesión del agente** no vuelve sola: hay que relanzarla (Fase 7, ADR 0006).
- **Cambio pedido por el dueño:** sin pantalla de bloqueo, ni al entrar ni por inactividad (ADR 0006, al final).
- **Pendiente:** que Moonlight funcione sin tocar nada en el próximo reinicio.
- **Aviso «Servidor reiniciado»:** `homelab-avisos-arranque` lo mandó a las 21:07, con código 0, y al dueño le llegó.

### Paso 2: SSH de emergencia

- OpenSSH 10.0 de Debian 13 con configuración propia en `/etc/ssh/sshd_config.d/10-homelab.conf`: solo el grupo `sshusers`, sin root, `AuthenticationMethods publickey,keyboard-interactive` y sin reenvíos.
- TOTP con `libpam-google-authenticator`. `/etc/pam.d/sshd` no incluye `common-auth`, así que nunca pide la contraseña de Unix.
- Fail2ban 1.1.0, solo para `sshd`: 5 fallos en 10 min → 1 h, excluye `<IP_PC>`.
- **Comprobado:**
  - Entra con clave + código.
  - Se rechazan la contraseña, root, el código incorrecto y la conexión sin clave.
  - Un código de emergencia sirve.
  - Fail2ban bloquea y desbloquea, y no bloquea el PC.

### Paso 3: repositorio

- `git` de Debian y gitleaks 8.30.1 (binario oficial verificado con su checksum).
- Hooks `pre-commit`, `pre-applypatch` y `pre-push` con una configuración de gitleaks propiedad de root, fuera del repositorio. Ignoran `gitleaks:allow`. **Comprobado:** un token falso bloquea el commit.
- El agente entrega parches; `<USUARIO_ADMIN>` los revisa, los aplica con `git am` y los sube con una clave de despliegue con frase de paso.
- Workflow de gitleaks en GitHub propio, en verde. Sustituye a `gitleaks-action`, que no revisaba nada en la primera subida ([lecciones](lecciones-aprendidas.md#gitleaks-action-y-la-primera-subida)).
- Guías de la Fase 0, de los pasos 1 a 3, cinco ADR, la tabla de la guía de securización, lecciones aprendidas y preguntas de entrevista.

### Paso 4: portátil como servidor

- Hecho y comprobado por D-Bus, sin suspender:
  - Suspensión e hibernación desactivadas (`sleep.conf.d/10-homelab.conf`).
  - La tapa no hace nada (`logind.conf.d/10-homelab.conf`), aplicado con `reload`.
  - UPower: `PowerOff` al 10 % (umbrales 25/15/10). No admite archivos parciales: se editó `UPower.conf` con copia `.bak-20261114`.
- Pendiente:
  - BIOS (2026-11-15): límite de carga activado; no existe encender tras un corte (la batería hace de SAI). Revisar en unos días que la carga baja del 100 %.
  - Prueba física pendiente: el cargador desenchufado. **La tapa cerrada se descarta (2026-12-07, el dueño):** cerrada no hay escritorio remoto, así que sigue entreabierta ([escritorio remoto, 4.4](02-escritorio-remoto.md#44-tapa-entreabierta)).
- Moonlight: con la **tapa entreabierta**, por decisión del dueño (2026-11-15). Se descartan la pantalla virtual y el enchufe HDMI falso.

### Paso 5: disco de datos

- SSD de 2 TB por USB con btrfs (btrfs-progs 6.14): datos `single`, metadatos `DUP`, etiqueta `datos`.
- Subvolúmenes `archivos`, `fotos` y `snapshots`. Se monta la raíz en `/srv/datos` desde `fstab` por UUID, con `noatime,compress=zstd:1,nofail`. Copia en `/etc/fstab.bak-20261114`.
- **Comprobado:**
  - `findmnt --verify` sin errores.
  - Montado con TRIM asíncrono.
  - El arranque no espera por él (`nofail`).
  - Escritura y lectura correctas, y `device stats` a 0.
  - El USB, estable en el registro del núcleo.
- Pendiente, en la sesión en persona: arrancar con el disco conectado y desconectado. El programa de snapshots y los permisos, cuando lleguen los servicios.

### Paso 6: actualizaciones de seguridad

- `unattended-upgrades` 2.12 con los orígenes por defecto de Debian. Reinicio automático entre las 6:00 y las 7:00 (desde el 2026-11-30, entre las 7:00 y las 8:00), solo si hace falta ([ADR 0006](decisiones/0006-reinicio-e-inicio-de-sesion-automaticos.md)).
- GNOME Software sin descargas automáticas.
- Inicio de sesión automático en GDM con bloqueo de pantalla a los 3 segundos. Copia en `/etc/gdm3/daemon.conf.bak-20261114`.
- **Comprobado:**
  - La prueba en seco acepta solo los orígenes de Debian.
  - El temporizador está programado.
  - `loginctl lock-session` bloquea la sesión.
- Pendiente:
  - Primera ejecución real (registro en `/var/log/unattended-upgrades/`).
  - En el primer reinicio: que entre solo, que bloquee la pantalla y que Moonlight funcione.

### Paso 7: firewall

- UFW 0.36.2: entrada denegada por defecto; SSH, Sunshine (con su panel) y mDNS solo desde `<RED_LAN>`. Activado con desactivación automática a los 5 minutos.
- Filtro de salida del agente ([ADR 0007](decisiones/0007-filtro-de-salida-del-agente.md)): tabla nftables `inet agente_salida` con `homelab-agente-salida.service`. Sin LAN ni servicios locales; a internet solo DNS y HTTPS.
- **Comprobado:**
  - Con UFW activo, SSH nuevo y Moonlight funcionan.
  - El agente resuelve DNS y llega a Anthropic y Debian por HTTPS.
  - El router, el panel de Sunshine, el SSH local y el puerto 80 se rechazan.
- Pendiente: comprobar tras un reinicio que los dos siguen activos.

### Paso 8: Docker

- Docker Engine 29.9.3 y Compose 5.7.1 desde el repositorio oficial. La clave se comprobó con una segunda descarga por otro camino.
- `daemon.json`: `local`, `live-restore` y `"ip": "127.0.0.1"` ([ADR 0008](decisiones/0008-docker-y-ufw.md)). Siempre con `sudo`, con el grupo `docker` vacío. Entra en las actualizaciones automáticas.
- **Comprobado:**
  - Un puerto publicado sin IP escucha solo en `127.0.0.1`.
  - El filtro de salida del agente sigue funcionando con Docker activo.

### Paso 9: resto de la base

- Lynis 3.1.4 "antes": índice 72, sin avisos, 46 sugerencias. ssh-audit 3.3.0 "antes" guardado.
- Algoritmos SSH (2026-11-15) en `sshd_config.d/11-homelab-algoritmos.conf`: sin curvas NIST, SHA-1 ni MAC sin *encrypt-then-MAC*. Probado con desactivación automática a los 5 minutos.
  - **Comprobado:** el PC entra, y `ssh-audit -l warn` no da avisos ni fallos.
  - **Termius (iPhone y iPad) no entra:** negocia la clave ECDSA y, con solo `ed25519` y RSA, corta antes de autenticarse, incluso tras borrar el *known host*. El dueño decide aplicarlo igualmente y dejar Termius para más adelante.
- Base (2026-11-15): `su` solo para el grupo `sudo` (`pam_wheel`, copia en `/etc/pam.d/su.bak-20261115`); `libpam-pwquality` con `minlen = 12`; `needrestart` 3.11 solo en modo aviso (`l`); `dccp`, `sctp`, `rds` y `tipc` sin poder cargarse. **Comprobado:** `modprobe -n -v dccp` da `install /bin/false` y `needrestart` no ve nada pendiente.
- Hora (2026-11-15): chrony 4.6.1 con NTS en sustitución de `systemd-timesyncd`. Solo fuentes NTS (`sources.d/homelab-nts.sources`: Netnod, PTB ×2, TimeNL y Cloudflare); el pool de Debian y las fuentes por DHCP, comentados (copia `chrony.conf.bak-20261115`). **Comprobado:** las 5 en modo NTS con 8 cookies, sincronizado y `Leap status: Normal`.
- Núcleo (2026-11-15): `/etc/sysctl.d/90-homelab.conf` con `kptr_restrict=2`, `ldisc_autoload=0`, `protected_fifos=2`, `ptrace_scope=1`, `bpf_jit_harden=2`, `kexec_load_disabled=1`, sin `send_redirects` ni `secure_redirects`, `log_martians=1` y `rp_filter=2` (flexible, por Docker y Tailscale). Sin tocar `ip_forward`, `sysrq`, `modules_disabled` ni los espacios de nombres de usuario. **Comprobado:** SSH nuevo, Moonlight, Jellyfin y la salida del agente funcionan.
- Lynis "después": **76** (antes 72), sin avisos, 41 sugerencias. Guía: [`09-resto-de-la-base.md`](01-base-y-endurecimiento/09-resto-de-la-base.md).

## Adelantado: Jellyfin (2026-11-15)

Pedido por el dueño fuera de orden. Guía: [`stacks/jellyfin/`](../stacks/jellyfin/README.md).

- Imagen oficial `12.4` con Compose, usuario `jellyfin` sin capacidades y vídeos en solo lectura desde `/srv/datos/Videos` (subvolumen propio).
- Puerto 8096 solo en `<IP_SERVIDOR>`, limitado a `<RED_LAN>` en `DOCKER-USER` por `homelab-jellyfin-lan.service`.
- VA-API en la AMD integrada.
- **Comprobado:**
  - `vainfo` abre la AMD dentro del contenedor.
  - Una película se ve en la tele con reproducción directa.
  - Al bajar la calidad a 8 Mbps, transcodifica sin cortes.
- Pendiente: la prueba de reinicio.
- Cortes en la tele por Wi-Fi (2026-11-15): el servidor no tenía cola y el disco lee a 861 MB/s, pero la tele solo recibía ~5 Mbit/s (el router mostraba su enlace a `866/6` con buena señal). Por cable recibe 15-19 Mbit/s y va bien. En el router, el 5 GHz pasó de `Auto` (canal 100, DFS, 160 MHz) a canal 36 con 80 MHz; no bastó por sí solo. Para volver al Wi-Fi: reiniciar el router y, si se repite, probar a quitar funciones como *Beam Forming* o *MLO* una a una.

## Fase 2: escritorio remoto (2026-11-15)

Guía: [`02-escritorio-remoto.md`](02-escritorio-remoto.md).

- Sunshine 2026.914.233613 desde su repositorio oficial (Cloudsmith), con un pin que solo acepta `sunshine`, y dentro de las actualizaciones automáticas. Clave comprobada con la firma del `InRelease` y comparando el `.deb` con el de GitHub (misma SHA-256).
- Configuración correcta: `kms`, `vaapi` y `renderD128`. Emparejados solo el PC y el iPad.
- Moonlight con la tapa entreabierta (decisión del dueño).
- El aviso de `nvidia-drm` se repitió a las 19:41 al conectar Moonlight: lo provoca Sunshine al abrir todas las pantallas por KMS. Sin efecto visible; drivers sin tocar.
- Pendiente:
  - Reiniciar Sunshine para borrar el aviso de arranque del panel (`Unable to find display or encoder during startup`).
  - Comprobar Moonlight tras un reinicio del servidor.

## Fase 3: acceso desde fuera (2026-11-15)

Guía: [`03-acceso-remoto.md`](03-acceso-remoto.md). Decisión: [ADR 0009](decisiones/0009-tailscale.md).

- Tailscale 1.104.7 desde su repositorio (clave comprobada en tres sitios), con pin y en las actualizaciones automáticas. Servidor con `tag:server` y sin el DNS de Tailscale.
- Política: los dispositivos del dueño solo llegan al servidor, por TCP 22, 8096, 47984, 47989 y 48010 y UDP 47998-48000.
- UFW: esos puertos solo en `tailscale0`, más UDP 41641. Jellyfin en `0.0.0.0` (IPv4), con `RETURN` para la tailnet en `DOCKER-USER`, y la tailnet en sus **Redes locales**.
- Incidente: al conectar, Tailscale puso su DNS y el agente se quedó sin conexión (su filtro bloquea `100.64.0.0/10`). Lo corrigió el dueño con `tailscale set --accept-dns=false`.
- **Comprobado** desde el iPhone con datos: Jellyfin y Moonlight (iPhone emparejado en Sunshine). Por el repetidor de Madrid, 40 ms.
- Pendiente:
  - Tailscale en el iPad. El PC no lo necesita: es un sobremesa y siempre entra por la red de casa (decidido por el dueño el 2026-12-06).
  - La prueba de reinicio.
  - Tailnet Lock, como mejora.

- **Nodo de salida, dispositivo a dispositivo (2026-12-07, pedido por el dueño):** [guía, 4.7](03-acceso-remoto.md#47-nodo-de-salida-el-tráfico-de-un-dispositivo-por-el-servidor), [ADR 0026](decisiones/0026-nodo-de-salida-por-dispositivo.md).
  - En el servidor, 11 `BIEN`, y quitarlo y volverlo a poner probado. Regla de NAT propia solo hacia `eno1`, porque el NAT de Tailscale sigue apagado por AdGuard. Solo IPv4.
  - **Hecho con el dueño (2026-12-07):** aprobado en la consola, la regla de `autogroup:internet` (y `tcp:6984` para Obsidian) y **Use with exit node**. Probado con el PC: el servidor ve su tráfico, AdGuard sigue viendo sus consultas, y el speedtest da 690/733 Mb con 4 ms de ping.
  - **Si se queda:** Suricata también en `tailscale0`, para saber de qué dispositivo es cada alerta.

## Fase 4: DNS con AdGuard (2026-11-15 y 2026-11-16)

Guía: [`04-dns.md`](04-dns.md). Decisión: [ADR 0010](decisiones/0010-dns-de-casa-con-adguard.md). Solo AdGuard por decisión del dueño; Caddy, HTTPS y el dominio, aplazados.

- AdGuard Home `v0.107.80` en Docker ([stack](../stacks/adguard/README.md)): usuario `adguard`, sin capacidades salvo `NET_BIND_SERVICE` (el binario lleva `setcap`), DNS en 5353 y panel en 3000 dentro; publicado `53→5353` y `3000` en `0.0.0.0`.
- `DOCKER-USER` (`homelab-adguard-lan.service`): DNS desde `<RED_LAN>` y la tailnet por `tailscale0`; panel solo desde `<RED_LAN>`. Con `--ctstate DNAT`, para no bloquear la salida del contenedor.
- DoH a Quad9 y Cloudflare, bootstrap `9.9.9.9` y `1.1.1.1`, solicitudes paralelas y DNSSEC.
- El servidor fija sus DNS en los del operador (`ipv4.ignore-auto-dns`), por el filtro del agente.
- Router (2026-11-16): pool DHCP de casa con `<IP_SERVIDOR>` y `9.9.9.9` de respaldo. Los pools del decodificador (`[IAL]`) y de Telefónica (`TEF_IOT`), sin tocar.
- Tailscale (2026-11-16): `udp:53` y `tcp:53` en la política, el servidor como nameserver global con *Override DNS servers*, y `--snat-subnet-routes=false`.
- **Comprobado:**
  - Desde el PC, `ad.doubleclick.net` da `0.0.0.0`.
  - Cuatro dispositivos de casa en el panel, con dominios bloqueados.
  - Sin IPv6 global en la LAN.
  - El iPhone con datos y Tailscale llega con su IP `100.x`.
  - El servidor y el agente siguen resolviendo.
  - Jellyfin sigue funcionando por Tailscale tras `--snat-subnet-routes=false`.
- Pendiente: la prueba de reinicio.

## Fase 5: servicios (en curso, desde 2026-11-16)

Guía: [`05-servicios/`](05-servicios/README.md). Plan aprobado por el dueño:
- **5.0** Dominio y Caddy (DNS-01 con Cloudflare). **Hecho (2026-12-09):** el dueño compró `<DOMINIO>` en Cloudflare para entrar sin VPN en casa con HTTPS válido; Caddy `2.11` sirve el panel y todos los servicios en `*.<DOMINIO>`.
- **5.1** Monitorización: Beszel, Dozzle y Homepage como panel para acceder a todo. Incluye lo que quedó de la Fase 4: hoja imprimible para volver al DNS del router, registros de AdGuard 7 días y filtros más fuertes.
- **5.2** Alertas por correo dedicado y bot de Telegram (avisos y consultas de una lista cerrada). La parte de hablar con una IA va a la Fase 7.
- **5.3** Nube, **adelantada por el dueño**: Syncthing del PC al servidor, y Samba para el iPhone y el iPad. File Browser se descarta: está archivado desde el 2026-09-01.
- **5.4** Traer archivos del PC (Wake-on-LAN). **5.5** Obsidian (necesita HTTPS; servidor instalado el 2026-12-07). **5.6** Immich, después de la nube. **5.7** Descargas con ClamAV. **5.8** Auditoría: logwatch, rkhunter y AIDE.
- **5.9** Detección de intrusiones, **añadido por el dueño (2026-11-29)**. **Aplazado (2026-12-05):** el dueño lo revisará a mano. Plan en borrador:
  - **Suricata solo en modo detección (IDS)** en `eno1` y `tailscale0`, con las reglas ET Open, y avisos por el bot de la 5.2. No en modo bloqueo (IPS): un falso positivo cortaría el DNS de la casa o el acceso remoto.
  - **Falco** para los contenedores: avisa de una terminal abierta dentro de un contenedor, de escrituras en rutas del sistema o de conexiones raras. Se valora con su coste: necesita privilegios en el núcleo (eBPF).
  - **Límite:** el servidor no es la puerta de enlace, así que solo ve su propio tráfico, no el del resto de la casa. Un cortafuegos con IDS para toda la casa necesitaría un router propio (por ejemplo OPNsense), que es una compra que decide el dueño. Ponerlo en el servidor se descartó: sería un punto único de fallo. **El dueño no comprará nada (2026-12-07):** ver Ideas.
  - **Descartados** antes, en el encargo: CrowdSec, PSAD y OSSEC. Wazuh, por pesado (pide varios GB de RAM para su índice), salvo que el dueño lo pida.

### 5.0 Dominio y Caddy con HTTPS (hecho, 2026-12-09)

Guía: [`05-servicios/00-caddy-y-dominio.md`](05-servicios/00-caddy-y-dominio.md). Stack: [`stacks/caddy/`](../stacks/caddy/README.md).

- El dueño compró `<DOMINIO>` en Cloudflare para acceder a Vaultwarden y al resto de servicios por HTTPS válido dentro del Wi-Fi de casa sin encender Tailscale (y con la misma dirección fuera por Tailscale).
- **AdGuard Home:** reescritura `||<DOMINIO>^` con `$client` hacia `<IP_SERVIDOR>` en casa y `<IP_TAILSCALE_SERVIDOR>` en la tailnet. Ninguna IP publicada en Cloudflare ni puertos abiertos en el router.
- **Caddy `2.11`** en `/srv/caddy` (compilado desde imagen oficial con `caddy-dns/cloudflare`): usuario `caddy`, `network_mode: host` (respeta las reglas UFW de 80/443), `read_only`, `cap_drop: ALL`, `NET_BIND_SERVICE` y `admin off`. Certificado comodín `*.<DOMINIO>` por DNS-01.
- **Panel propio:** movido a `127.0.0.1:8800` con el drop-in `/etc/systemd/system/homelab-panel.service.d/detras-de-caddy.conf`; accesos actualizados a `https://<servicio>.<DOMINIO>`. Corregida validación de `Origin` detrás de Caddy (`X-Forwarded-Host`) y login cambiado a **2 pasos** (usuario y contraseña primero; si son correctos, pide el TOTP).
- **Suricata y Telegram (2026-12-09):** añadida interfaz `tailscale0` en `homelab.yaml`, desactivadas reglas de juegos/Steam (`emerging-games.rules`) y ruido local (`2019102`, `2047122`, `2071407`, `2039584`) en `disable.conf`, y silenciado temporalmente el envío inmediato de alertas de Suricata a Telegram hasta practicar con él (sigue en Wazuh, `/seguridad` y el informe diario).
- **Retirada de Claude Code (2026-12-09):** limpiados `stacks/avisos/instalar-informe.sh` y el menú `ia`, y preparado el script de retirada completa (`claude-code`, repo apt, `/etc/claude-code`, `homelab-agente-restaurar.timer` y `~/.claude*`).
- **Vaultwarden:** cuenta recreada con contraseña maestra nueva (copia de la base anterior en `/srv/vaultwarden/datos.bak-20261208`), almacén importado desde Bitwarden, alta cerrada y `VAULTWARDEN_DOMINIO` actualizado a `https://vault.<DOMINIO>`.
- **Comprobado:** las 12 pruebas de `stacks/caddy/instalar.sh` pasan (`homelab`, `vault`, `jellyfin`, `fotos`, `obsidian`, `adguard`, `beszel`, `dozzle`, `syncthing`, `wazuh`, redirección 80 → 308 y usuario `caddy`), y acceso sin VPN desde el PC y el iPhone en casa.
- **Pendiente:** probar tras un reinicio del servidor, borrar `/srv/vaultwarden/datos.bak-20261208` y la cuenta de Bitwarden en la nube cuando el dueño confirme que lleva unos días todo bien.

### 5.2 Avisos, consultas e informe por Telegram (A-G instaladas, 2026-11-30)

Guía: [`05-servicios/02-alertas.md`](05-servicios/02-alertas.md). [ADR 0017](decisiones/0017-avisos-por-telegram.md).
- **A. Bot propio** y grupo `homelab` con el dueño, el bot y @HealthchecksBot. El ID, con [`scripts/telegram-chat-id.sh`](../scripts/telegram-chat-id.sh), que pide el token sin mostrarlo y comprueba cada chat.
- **B. Alertas de Beszel:** estado, disco > 85 %, temperatura > 85 °C, memoria > 90 % y CPU > 90 %, cada una con su duración. **Comprobado:** prueba en el grupo y una alerta real de CPU forzada con umbral 1 %.
- **C. Latido de Beszel a Healthchecks.io** (periodo 1 minuto, margen 5), con `HEAD` para que vaya vacío. La ping URL, en `/srv/beszel/heartbeat.env` (root, `600`). **Comprobado:** Beszel parado, llega "DOWN" al grupo pasado el margen, y "UP" al arrancarlo.
- **Fallo:** Beszel daba `chat not found`. El ID del grupo estaba mal copiado: le faltaba una cifra. El script ahora comprueba cada chat con `getChat`.
- **D. Avisos del sistema** (plan aprobado el 2026-11-30): recolector como root y sin red, y avisador sin privilegios con el token por `LoadCredential=`. Avisa solo de cambios, con un check `avisos` en Healthchecks que vigila al avisador. **Comprobado** en el servidor: mensaje de activación y, con una IP bloqueada a propósito (`192.0.2.1`) y Dozzle parado, el aviso y el resuelto. A petición del dueño, mensajes con mejor formato.
- **E. Consultas** (plan aprobado el 2026-11-30): `/estado` (todo junto, por secciones), `/rendimiento`, `/contenedores`, `/disco`, `/seguridad`, `/red` y `/ayuda` (guía para fijar), sin botones (el dueño prefirió quitarlos), solo de lectura y solo para el dueño, sin puertos. El recolector pasa a cada minuto. **Comprobado:** `homelab-bot.service` activo, sin reinicios, `systemd-analyze security` 1,7, y el dueño lo usa por privado.
- **Fallo encontrado al probar E:** `nmcli -g` junta las opciones DHCP en una línea, así que el aviso del DNS del router (D) nunca habría saltado. Corregido con `nmcli -t`.
- **F. Informe diario** (plan aprobado el 2026-11-30): a las 9:00 en el grupo y con `/informe`. Lleva:
  - problemas por gravedad;
  - actualizaciones, también las versiones nuevas de los contenedores;
  - red: tráfico, SSH, firewall, equipos nuevos y AdGuard;
  - recursos y errores del sistema.
  
  Sin software nuevo. AdGuard, con un usuario propio. También se actualizan solos `trixie-updates` y Claude Code. Probado con datos falsos; falta instalarlo.
- **G. Contenedores que se actualizan solos, con vuelta atrás** (aprobado el 2026-11-30). Guía: [`02-actualizador.md`](05-servicios/02-actualizador.md). [ADR 0018](decisiones/0018-contenedores-que-se-actualizan-solos.md).
  - Script propio a las 6:30, sin panel. Apt pasa a las 7:00-8:00 y espera si no ha terminado; el informe, a las 9:00. El dueño lo quiso lo más tarde posible. Solo versiones compatibles, con 3 días y sin "breaking" en las notas.
  - Para el servicio y copia sus datos en frío. En Immich, la carpeta de Postgres, en lugar del `pg_dump` del plan: con el servidor parado, la copia de archivos es coherente y se restaura sola.
  - Comprueba dos veces, a los 5 minutos, que los contenedores están sanos y que una prueba propia pasa. Si falla, vuelve atrás y lo avisa.
  - Dockhand, descartado: no aplica versiones nuevas fijadas ni vuelve atrás, y tiene el socket de Docker.
  - Probado con un Docker falso. **En el servidor (2026-11-30):** instalado, y la vuelta atrás de verdad con Dozzle funcionó.
- **Al revisar (2026-11-30):** el parche de F estaba subido, pero su instalador no se había ejecutado. Ver qué está en el servidor, no solo en el repositorio.
- **F en el servidor (2026-11-30):** instalado. La primera prueba real encontró cuatro fallos del informe, ya corregidos: la prueba en seco de apt contaba como instalada, los errores del registro salían a 0, la difusión del router inflaba el firewall y las IPs repetidas.

### 5.1 Monitorización y panel (hecho, 2026-11-17)

Guías: [`01-panel.md`](05-servicios/01-panel.md), [`01-monitorizacion.md`](05-servicios/01-monitorizacion.md) y [Fase 4, 4.8](04-dns.md#48-filtros-de-amenazas). Decisiones: [ADR 0013](decisiones/0013-panel-con-homepage.md) y [ADR 0014](decisiones/0014-beszel-y-dozzle.md).

- **Panel:** Homepage `v2.8.0` ([stack](../stacks/homepage/README.md)): usuario `homepage`, `cap_drop: ALL`, sin socket de Docker y el disco de datos en `:ro`. Estilo gruvbox, marcadores y el tiempo.
  - Nombre `homelab.home.arpa` en AdGuard, con una reescritura con `$client` para `<RED_LAN>` y otra para la tailnet. En el servidor, una línea en `/etc/hosts` hacia `127.0.0.1`.
  - Red de Docker `panel`, solo con las webs: puntos de estado de seis servicios.
  - Datos de Immich (clave con solo `server.statistics`), Jellyfin (clave de administrador) y AdGuard (usuario `panel` con contraseña aleatoria). Claves en archivos `400`, leídas con `HOMEPAGE_FILE_*`. Syncthing sin datos: su clave da control total.
- **Beszel `0.21.2`** ([stack](../stacks/beszel/README.md)): hub sin root; agente como servicio con el usuario `beszel`, sin el grupo `docker` (el `.deb` oficial lo añadía), sin puertos y solo con la GPU AMD.
- **Dozzle `v11.4.3`** ([stack](../stacks/dozzle/README.md)): con contraseña, sin acciones ni consola, detrás de un proxy del socket con `POST=0` en una red interna.
- **AdGuard:** listas de HaGeZi (amenazas, Pro y DNS cifrados) y registro de 7 días. Memoria de 92 a 427 MB.
- `DOCKER-USER`: 80, 8090 y 8080 desde `<RED_LAN>` y la tailnet. En la política: `"tcp:80"`, `"tcp:8384"`, `"tcp:8090"` y `"tcp:8080"`.
- **Comprobado:**
  - El nombre da una sola IP desde el PC; el panel abre en el PC, en el servidor y en el iPhone con datos. Al principio no cargaba fuera: faltaba `"tcp:80"`.
  - Seis puntos verdes y datos en las tres tarjetas.
  - Hub como `beszel-hub`; agente como `beszel`, sin puertos; sistema en verde.
  - El proxy de Dozzle responde `403` a un `POST`; Dozzle ve los 11 contenedores.
  - `dns.google` bloqueado; las webs de siempre abren.
- Pendiente:
  - Beszel y Dozzle desde el iPhone fuera de casa.
  - La prueba de reinicio.

### Widget de ServerCat en el iPhone (2026-11-18)

Pedido por el dueño. Guía: [SSH, 4.13](01-base-y-endurecimiento/02-ssh-de-emergencia.md#413-un-usuario-para-el-widget-de-servercat). Decisión: [ADR 0015](decisiones/0015-usuario-servercat.md).

- Usuario `servercat`, sin `sudo` ni `docker`. Entra solo con la clave de la app (`restrict`), sin TOTP y solo desde `<RED_LAN>` y la tailnet.
- **Comprobado:** `sshd -T` da solo clave desde casa y clave + TOTP desde fuera; la configuración de `<USUARIO_ADMIN>`, idéntica. ServerCat muestra los datos en casa y, con el host `homelab.home.arpa`, también fuera con Tailscale (2026-11-30).
- Por el camino:
  - El botón "Copy SSH key to server" de la app autorizó su clave en la cuenta de administrador. Se quitó, con copia.
  - Con **SSH Key** en *Auto*, la pestaña *Status* no ofrecía clave, y Fail2ban bloqueó el iPhone varias veces.
- Pendiente: probarlo fuera de casa, con **Host** `homelab.home.arpa`.

### 5.3 Nube (hecho, 2026-11-16 y 2026-11-17)

Guía: [`05-servicios/03-nube.md`](05-servicios/03-nube.md). Decisión: [ADR 0011](decisiones/0011-nube-con-syncthing-y-samba.md).

- Syncthing `2.1.7` en Docker ([stack](../stacks/syncthing/README.md)):
  - Usuario `syncthing` sin capacidades.
  - Datos en `/srv/datos/archivos/pc`; configuración en `/srv/syncthing/var`.
  - `homelab-syncthing-lan.service`: el 22000 (TCP y UDP), desde `<RED_LAN>` y la tailnet; el panel 8384, solo desde `<IP_PC>` y la tailnet.
  - Paneles con contraseña y HTTPS, sin relays, descubrimiento ni NAT traversal.
- En el PC: zip oficial `2.1.7` (hash comprobado), acceso directo en Inicio y sin reglas de firewall. Llama a `tcp://<IP_SERVIDOR>:22000`.
- Carpetas Documentos, Imágenes y Vídeos: el PC envía solamente y el servidor recibe solamente, con versiones escalonadas de 365 días. Documentos con sus [patrones a ignorar](../stacks/syncthing/documentos.stignore), revisados con el dueño.
- Samba 4.22 en el host ([configuración](../stacks/samba/README.md)):
  - `pc` en solo lectura y `subidas` con escritura, para un usuario sin shell;
  - solo SMB3, sin NetBIOS ni invitados, y `vfs_fruit` para el iPhone;
  - UFW 445 desde `<RED_LAN>` y `tailscale0`, y `"tcp:445"` en la política de Tailscale.
- Incidente: los recomendados de Samba metieron `winbind` en PAM y en `nsswitch`. Se quitaron; `sudo` y SSH, probados.
- **Comprobado:**
  - 13.756 archivos y 76,8 GiB al día en los dos lados, en el disco de datos, sin secretos ni carpetas excluidas.
  - Panel del servidor: `403` sin credenciales.
  - Windows con SMB 3.1.1 cifrado; `pc`, solo lectura.
  - iPhone en casa y por la tailnet: sube y descarga.
- Pendiente: la prueba de reinicio. `UMASK=027` no se aplica (sin efecto, por el `750` de la carpeta).

### 5.6 Fotos con Immich (2026-11-17)

Guía: [`05-servicios/06-fotos.md`](05-servicios/06-fotos.md). Decisión: [ADR 0012](decisiones/0012-fotos-con-immich.md).

- Immich `v3.4.1` en Docker (`v3.4.2` desde el 2026-11-29) ([stack](../stacks/immich/README.md)):
  - Los cuatro contenedores como `immich`, `cap_drop: ALL` y `no-new-privileges`.
  - Base de datos en el NVMe; lo subido, en `/srv/datos/immich`.
- Imágenes del PC como biblioteca externa `:ro` (con `group_add` de `syncthing`), sin la carpeta de Manga. IA en la CPU.
- `homelab-immich-lan.service`: el 2283 desde `<RED_LAN>` y la tailnet. `"tcp:2283"` en la política de Tailscale.
- iPhone:
  - app con subida manual y cambio automático de URL según el wifi;
  - Tailscale con VPN On Demand (desconecta en el wifi de casa).
- **Comprobado:**
  - `pong` y los cuatro contenedores con el usuario `immich`.
  - `immich` no puede escribir en las imágenes del PC.
  - La biblioteca está escaneada.
  - App en casa sin VPN y fuera por la tailnet.
- Primer procesado de la IA: carga de 12 a 26 con 12 hilos (a la 01:48 del 2026-11-17). El dueño lo deja con la concurrencia por defecto.
- A las 02:43, lo que más cargaba era `ffmpeg` (cerca del 970 % de CPU), convirtiendo los vídeos HEVC del iPhone. A las 15:39, carga de 0,1. El 2026-12-05, las colas, vacías: el procesado ha terminado.
- **2026-12-05, con el dueño fuera** (lo pidió él):
  - **Álbumes por carpeta** con immich-folder-album-creator 2.0.3 ([guía, 4.6](05-servicios/06-fotos.md#46-álbumes-por-carpeta)): 8 álbumes con 4.503 fotos, repasados cada hora. La clave de API la generó el servidor sin mostrarla, con permisos mínimos y el permiso expreso del dueño.
  - **Vídeos con la AMD (VAAPI)** ([4.7](05-servicios/06-fotos.md#47-vídeos-con-la-gráfica-amd)): solo `renderD128`, probado con un vídeo real.
  - **Pestaña Biblioteca de la app:** el dueño quería quitar Personas, Lugares, En este dispositivo y Recuerdos. En la app 3.4.2 son fijas; no hay ajuste.
- Pendiente:
  - La prueba de reinicio.
  - No borrar fotos del iPhone hasta la Fase 6 (desde el 2026-12-05 hay copias locales; falta la de fuera de casa).

## Fase 6: copias de seguridad (en curso, desde 2026-12-05)

Guía: [`06-copias/`](06-copias/README.md). [ADR 0019](decisiones/0019-copias-locales-con-restic.md).

- **Hecho con el dueño fuera de casa** (2026-12-05). Le dio al agente `sudo` temporal hasta el 08-12 a las 23:00, con fecha de caducidad en sudoers, el registro de cada orden y un temporizador que lo quita. Lo aprobaba desde la app. No se tocó SSH, red, firewall, arranque, drivers ni router. El 2026-12-08 el dueño pasó ese `sudo` a Antigravity, sin fecha de fin ([ADR 0028](decisiones/0028-sudo-para-antigravity.md)).
- **6.1 Copias locales con restic 0.18.0:** cada disco guarda la copia del otro.
  - `datos` en el nvme: Immich (fotos y volcados de su base de datos) y los archivos del PC;
  - `sistema` en el disco de datos: configuración de los servicios y del sistema, con las SQLite volcadas en caliente.

  A las 3:00, con 7 diarias, 4 semanales y 12 mensuales. El actualizador y apt esperan si no ha terminado. Avisos, informe y `/copias` en el bot.
- **6.2 Copia fuera de casa:** el dueño prefiere todo local por ahora. Quizá Google Drive, cifrado antes con restic.
- **Discos nuevos:** los dos HDD de 1 TB de la base AISENS, revisados y formateados el 2026-12-07 ([guía](06-copias/03-discos-de-copia.md)): `hdd-copias` y `hdd-replica` en `/mnt`. Desde el mismo día, cada noche a las 4:20: `restic copy` de los dos repositorios a `hdd-copias` y réplica de `archivos`, `Videos` y las fotos de Immich a `hdd-replica`; scrub mensual de los tres discos; SMART y avisos. El SSD de 1 TB llega en febrero.
- **Pendiente del dueño:** guardar la clave de restic en Bitwarden (4.2 de la guía).
- Sigue la regla: no borrar fotos del iPhone hasta tener una copia fuera de casa.

### 5.9 Detección: Suricata y Wazuh (pasos 1 a 6 hechos, 2026-12-05 y 2026-12-06; afinado en curso)

Guía: [`05-servicios/09-deteccion.md`](05-servicios/09-deteccion.md).

- **Plan aprobado por el dueño** con todas las recomendaciones: Suricata 8 en Docker; Wazuh 4.14 de un solo nodo con la memoria limitada; su agente en el servidor desde su repositorio, con la versión fijada; alertas 30 días; a Telegram solo lo grave; **sin respuesta activa**; AIDE un mes en paralelo con el FIM de Wazuh; sin Falco; el panel en un puerto alto, solo LAN y tailnet.
- **Paso 1:** Suricata 8.0.8 (imagen de Jason Ish, de OISF; la 7.0 de Debian está en fin de vida) en modo IDS sobre `eno1`, sin root y sin publicar nada. ET Open a diario con recarga en caliente; P2P, Telegram (el bot) y `Ethertype unknown` desactivadas. Graves al momento por Telegram, fila en el informe y en `/seguridad`, y en el actualizador.
- **Comprobado:** regla propia 9000001 con una petición real (`testmynids.org` ya no sirve); 53.581 reglas, 0 fallidas; recarga en caliente; corre como `homelab-suricata` con unos 450 MB.
- **Pasos 2 y 3, adelantados a petición del dueño:** Wazuh 4.14.11 de un solo nodo, solo en `127.0.0.1:8443`, con contraseñas propias, sin usuarios de demostración ni respuesta activa. El agente 4.14.11 en el servidor, desde el repositorio de Wazuh, retenido y con el repositorio desactivado. Lee Suricata, el journal y dpkg, y trae FIM, CIS de Debian 13 y vulnerabilidades.
- **Comprobado:** un SSH falso, la regla 9000001 y un archivo nuevo en `/etc` llegan al indexer. La contraseña de serie no entra.
- **Memoria:** sin procesos muertos, pero la swap pasó de 0,5 a 4,3 GB, porque el arranque coincidió con el primer análisis del antivirus. A vigilar. La noche del 2026-12-06, con el análisis completo de las 4:30: la swap subió de 2,0 a 5,0 GB y quedó en 3,8 GB al acabar, con al menos 5,4 GB disponibles siempre y sin procesos cerrados. Con Immich trabajando (2026-12-06, el análisis completo del modelo de búsqueda): al menos 6,9 GB libres y sin swap. **Vigilancia cerrada (2026-12-07):** la noche del 7, cada 30 s de 01:50 a 05:30, lo más bajo fueron 5,8 GB disponibles a las 4:30, con el antivirus (pico de 7,3 GB del propio análisis), y la swap llegó a 1,6 GB. Cero procesos cerrados por falta de memoria en toda la noche. Hay margen; se revisa en la revisión del mes.
- **Paso 4 (2026-12-06):** ClamAV en Wazuh sin `clamd`. `antivirus.py` escribe una línea JSON por evento en `detecciones.json`, que lee el agente, y hay reglas propias en el manager: 100202 (detección, nivel 12), 100201 (análisis terminado) y 100203 (fallo).
- **Comprobado:** el EICAR de la prueba llega al indexer como regla 100202, y `wazuh-logtest` da las otras dos. El instalador de Wazuh comprueba ahora que las reglas propias están cargadas.
- **Paso 6 (2026-12-06):** retención de 30 días con ISM, resumen cada 15 minutos con la fila **Detección (Wazuh)** en el informe y en `/seguridad`, avisos si el agente se desconecta o el indexer no responde, y aviso de versión nueva de Wazuh ("a mano"). Las copias ya cubrían `/srv/wazuh`. [ADR 0022](decisiones/0022-deteccion-con-suricata-y-wazuh.md).
- **Comprobado:** los ocho `BIEN` del instalador; la vista previa del informe da la fila con la nota CIS (45 %) y el agente conectado.
- **Afinado de Suricata, primera pasada (2026-12-06):** fuera lo que hace el propio servidor (DNS cifrado de AdGuard, STUN de Tailscale, apt) y Discord y Spotify. Quedan las consultas de IP externa, Mega y los dominios raros, para revisarlos en una semana.
- **Panel en la LAN y la tailnet (2026-12-06, con el dueño en casa):** `https://homelab.home.arpa:8443`, limitado en `DOCKER-USER` con `homelab-wazuh-lan.service`, y en Homepage (grupo Seguridad). `instalar.sh` comprueba ahora que solo el 8443 sale de `127.0.0.1` y que su regla está puesta. Script `cambiar-clave-admin.sh` para la contraseña de `admin` (el panel no deja: es un usuario reservado).
- **Paso 5, Telegram (2026-12-06, autorizado por el dueño antes de irse a dormir):** el resumen de Wazuh pasa a cada 5 minutos y deja en tandas las alertas de nivel 12 o más que no había visto (por su identificador en el indexer). El avisador manda cada tanda una vez y la reintenta si Telegram falla. Sin el agente 000 ni el antivirus, que ya avisa solo. El token no entra en Wazuh. `AVISOS_SILENCIO=1` manda sin sonido, para pruebas de noche.
- **Comprobado:** una alerta real de prueba (`runuser -u nobody -- true`, regla 40101) llega al indexer en 5 s. La pasada siguiente da una tanda, el avisador la manda en silencio (código 0) y en la siguiente no la repite. La primera pasada solo tomó nota de las 15 graves que ya había.
- **Tarjeta de red (2026-12-06):** no hace falta tocarla. Suricata desactiva GRO al arrancar y lo devuelve al parar (comprobado con `ethtool`, parándolo y arrancándolo). LRO no existe en esta Realtek. 0 paquetes perdidos.
- **Las alertas graves del 2026-12-06 de madrugada eran del agente:** la prueba `runuser -u nobody` del instalador del panel (9, regla 40101; ahora usa `setpriv`), Pillow (6, ya quitado) y el EICAR (1).
- **Siguiente:**
  - la revisión de la semana de afinado (hacia el 2026-12-12).

  Con el dueño: nada más de Tailscale para la 5.9 (`tcp:8443` ya está).
- **Idea del dueño para más adelante:** usar el servidor como firewall o router de la casa, para que Suricata vea todos los equipos.

### Snapshots y salud de los discos (hecho, 2026-12-05)

Guía: [`01-base-y-endurecimiento/10-snapshots-y-salud-de-discos.md`](01-base-y-endurecimiento/10-snapshots-y-salud-de-discos.md).

- **Snapshots** con btrbk 0.32.6, cada hora y solo si hay cambios, en `/srv/datos/snapshots` (solo root). `archivos`: todos los de 48 h y uno por día 14 días, por semana 8 y por mes 6. `Videos`: el último y uno por día 7 días.
- **Salud** con smartmontools 7.4, cada hora. El externo, por USB con `-d sntasmedia`. `smartd` desactivado (avisa por correo).
- Avisos por errores, desgaste, reserva, temperatura o si se paran; filas en el informe y en `/disco`.
- **Comprobado:** un archivo recuperado de un snapshot tiene la misma huella; los snapshots son de solo lectura; sin cambios no se crea otro; un disco simulado con errores a 72 °C da su aviso. Los dos discos, sanos (1 % y 0 % de desgaste).

### 5.7 Antivirus con ClamAV (hecho, 2026-12-05)

Guía: [`05-servicios/07-antivirus.md`](05-servicios/07-antivirus.md).

- ClamAV 1.4.6 de Debian, sin el demonio, a las 4:30: lo cambiado en 50 h y todo los domingos. Archivos del PC, Immich y descargas.
- Root con una sola capacidad (leer), en solo lectura y sin red. No borra nada: avisa al momento. Filas en el informe y en `/seguridad`, y aviso si las firmas tienen más de 3 días.
- **Comprobado:** detecta EICAR con la misma protección que la unidad. Primer análisis completo: 14.790 archivos en 68 min, nada encontrado y sin errores.
- **2026-12-06:**
  - Fuera `clamav-freshclam-once.timer`. Debian 13 lo activa además del demonio, y su pasada de las 00:59 chocó con él y dio «Servicio fallido». Las firmas siguen al día con el demonio, que mira cada hora.
  - Análisis completo de las 4:30: 14.819 archivos en una hora, nada encontrado y 0 errores.

### 5.8 Auditoría: integridad con AIDE (hecho, 2026-12-05)

Guía: [`05-servicios/08-auditoria.md`](05-servicios/08-auditoria.md). [ADR 0020](decisiones/0020-integridad-con-aide.md).

- AIDE 0.19.1 de Debian, a las 8:30. Vigila `/boot`, `/etc`, `/usr`, `/opt/homelab`, cron y las claves de acceso de cada cuenta.
- Separa los cambios de apt y del repositorio de los demás. Los críticos (claves, TOTP, sudo, cuentas, SSH, PAM) avisan al momento; los demás, en el informe. Línea "Integridad" en el informe y en `/seguridad`.
- rkhunter y logwatch, descartados.
- **Comprobado:** cambios a propósito en `/etc/homelab` (otros) y en `/root/.ssh` (crítico); un archivo sin commit en `/opt/homelab` (otros); un cambio crítico simulado da el aviso grave, sin enviarlo.
- Pendiente: la primera comprobación con actualizaciones de apt de por medio.

### 5.10 Catálogo y descargas para Jellyfin (retomado el 2026-12-09)

Guía: [`05-servicios/10-multimedia.md`](05-servicios/10-multimedia.md). [ADR 0021](decisiones/0021-catalogo-y-descargas.md). Plan de viabilidad del 2026-12-01, aprobado por el dueño (sin VPN, sin puertos, después de las copias).

- **Retomado (2026-12-09):** cinco contenedores arriba (se añadió **Seerr 3.5.2**, sucesor de Jellyseerr, que quedó obsoleto el 2026-02-14; la carpeta de datos pasó a `/srv/multimedia/seerr`). Unidad `homelab-multimedia-lan.service` regenerada con el puerto 5055.
- **Pipeline anti-malware (2026-12-09):** `stacks/cuarentena/`, unidades systemd del host (no custom scripts de Radarr/Sonarr, porque los contenedores linuxserver no llevan python ni clamscan). Analiza cada carpeta nueva de `Películas`/`Series` antes de que Jellyfin la muestre: análisis estructural + `clamscan` + veredicto de `gemma3:4b` (Ollama del stack `ia-local`, 127.0.0.1:11434). Fallo cerrado = cuarentena, nunca borra. Probado de punta a punta con EICAR y carpetas limpias.
- **Búsqueda en MejorTorrent cerrada (2026-12-09):** Prowlarr 3.1.0 no trae definición nativa de los trackers españoles, pero **Jackett sí** (`MejorTorrent.cs`). Como MejorTorrent está protegido por Cloudflare y **solo responde por QUIC** (TLS sobre TCP reiniciado en esa zona), se montó la cadena `Prowlarr → Jackett → quicproxy (TLS→QUIC) → FlareSolverr → Mejortorrent`, con **Jackett y FlareSolverr** nuevos en el compose y el proxy `stacks/multimedia/quicproxy/` (CA local de 10 años, `curl --http3`). Jackett se dio de alta en Prowlarr como **indexador Torznab** (ruta `/api/v2.0/indexers/mejortorrent/results/torznab`, alta con `?forceSave=true`) y Radarr/Sonarr se sincronizan solos vía `http://prowlarr:9696/2/`. **Comprobado end-to-end:** búsqueda `spiderman` → 8 resultados reales en castellano; download clients de Radarr y Sonarr completados contra qBittorrent. DonTorrent sigue pendiente (sin torznab público; se sondea el canal de Telegram).
- qBittorrent 5.3.1, Prowlarr 3.1.0, Radarr 7.0.3 y Sonarr 4.0.20 de linuxserver.io, sin root (`multimedia`), sin capacidades y **sin puertos publicados**. qBittorrent sin UPnP ni NAT-PMP.
- Descargas en el subvolumen Videos, para enlazar. En `Películas` (del dueño), solo una ACL para `multimedia`.
- Sin indexadores de serie: Internet Archive solo para la prueba, y se quitó a petición del dueño. El de MejorTorrent (Torznab vía Jackett) ya está dado de alta; DonTorrent lo añade el dueño con su passkey.
- **Comprobado:** búsqueda en Internet Archive (79 resultados, antes de quitarlo) y una película de dominio público de punta a punta: Radarr la pide, qBittorrent la baja en modo pasivo y Radarr la coloca en `Películas`.
- **Paneles en la LAN y la tailnet (2026-12-06, con el dueño):** Prowlarr (9696), Radarr (7878) y Sonarr (8989), limitados en `DOCKER-USER` con `homelab-multimedia-lan.service`, y en Homepage (grupo Descargas). **Comprobado:** desde una IP de fuera de la LAN se descartan; desde el servidor responden. Falta que el dueño cree su usuario en cada uno la primera vez.
- **Drop manual de torrents (2026-12-09):** `stacks/multimedia/torrent-drop/`, un `.path` de systemd que vigila el share Samba `[subidas]` (`/srv/datos/archivos/subidas`) y carga en qBittorrent los `.torrent` que el dueño suelte desde su PC; los archiva en `procesados/`. Probado con ficheros dummy.
- **Pendiente, con el dueño:** Seerr (pide la cuenta de administrador de Jellyfin), la biblioteca `Series` en Jellyfin, Jellyfin Enhanced en la tele, mirar el router, y soltar el primer `.torrent` real para probar la cadena completa hasta Jellyfin. Las imágenes ya están en el actualizador (y la de los álbumes de Immich).
- **Torrentio como segunda fuente (2026-12-10):** contenedor `tweakio` (proxy Torznab de Torrentio, `varthe/tweakio` fijado por digest, IP fija 172.30.0.18, sin puertos publicados) añadido al compose de multimedia y dado de alta en Prowlarr como indexador Torznab genérico (ruta `/api`). Devuelve **magnets puros**, así que Radarr los pasa directo a qBittorrent sin enlaces que caduquen. Motivo: los `.torrent` de MejorTorrent daban 502 del origen (la búsqueda funciona, la descarga del fichero no).
- **Primera descarga real (2026-12-10):** *Spider-Man: Brand New Day (2026)* capturada por Tweakio (`1080p WEB-DL [Latino-Castellano-Inglés]`, 8,06 GB) y en marcha en qBittorrent; al terminar pasará por la cuarentena antes de Jellyfin. Para que entraran releases en castellano se ajustó el perfil HD-1080p de Radarr: idioma a **Spanish** (antes era Original) y `DVD` permitido de forma temporal (copia del perfil original en `/tmp/perfil4.bak.json` del servidor; se revertirá cuando haya un 1080p estable). Pendiente: formato personalizado para direct play (H.264 + AAC) y decidir política de idioma.

### 5.11 Panel propio (instalado, 2026-12-06)

Guía: [`05-servicios/11-panel-propio.md`](05-servicios/11-panel-propio.md). [ADR 0023](decisiones/0023-panel-propio.md). Pedido y aprobado por el dueño: estilo desmodus.co, acciones de contenedores y tareas con TOTP al entrar, y el 8800 hasta pasarlo al 443 (hecho el 2026-12-06, con el 80 redirigiendo).

- `https://homelab.home.arpa` (en el 8800 hasta el 2026-12-06), solo para la LAN y la tailnet (UFW). Servicio del sistema, como `panel`, con Starlette y Uvicorn de Debian, y un ayudante root con cinco verbos fijos por socket Unix.
- Secciones 00 a 07: estado y avisos, accesos a cada servicio, rendimiento (1 h, 24 h, 7 d y 30 d, elegido en su cabecera), temperaturas (también la RTX 3050 sin despertarla, SMART, ventiladores y batería), contenedores con reiniciar, parar y arrancar, tareas con «ejecutar ahora», seguridad y copias. Orden pedido por el dueño el 2026-12-06: los accesos arriba y el periodo junto a las gráficas.
- El QR del TOTP lo dibuja `qrencode`. `python3-qrcode` arrastraba Pillow, con CVE sin arreglo en Debian, y se quitó (2026-12-06). El instalador va sin paquetes recomendados.
- **Comprobado:** las 12 pruebas de `instalar.sh`. Con una copia de prueba y un usuario desechable: entrada (contraseña mala, sin Origin, código repetido), acciones de verdad (Dozzle reiniciado, resumen de Suricata) y rechazos (contenedor inexistente, `../`, tarea fuera de la lista, sin cabecera). Capturas a 1440 y 390 px.
- **Hecho con el dueño:** entra con su usuario desde el PC y el iPhone. En el iPhone, la barra de arriba llega bajo la hora y la isla (`viewport-fit=cover` y márgenes `safe-area`), sin la franja por la que se veía pasar la página.
- **Al 443 (2026-12-06, el dueño lo dio por bueno y pidió todo por HTTPS):** `https://homelab.home.arpa`, sin puerto. El 80 solo redirige a él, Homepage queda de respaldo en el 8880 y se quitaron las reglas sin uso: las del 8800 y `homelab-multimedia-lan.service` (catálogo en pausa). Las 14 pruebas de `instalar.sh` bien, y por la IP de la LAN y la de la tailnet: el panel da 200, el 80 un 308 al panel y Homepage 200.
- **Comprobado por el dueño (2026-12-06):** `tcp:443` y `tcp:8880` en la política de Tailscale; el panel abre desde el PC y desde el iPhone con datos móviles y Tailscale.

### 5.12 Gestor de contraseñas: Vaultwarden (en curso, 2026-12-06)

Guía: [`05-servicios/12-vaultwarden.md`](05-servicios/12-vaultwarden.md). [ADR 0024](decisiones/0024-vaultwarden-por-tailscale-serve.md). El dueño lo quiere en local y eligió la opción B: solo por la tailnet, con Tailscale Serve en el 9443 y su certificado de Let's Encrypt, sin dominio.

- **Hecho (2026-12-06):** Vaultwarden 1.37.5 en `/srv/vaultwarden`, usuario `vaultwarden`, solo en `127.0.0.1:8000`. Probado: sano, `/admin` desactivada y el registro rechazado con el alta cerrada.
- **Hecho con el dueño (2026-12-07):** HTTPS en Tailscale, `tcp:9443` en la política y Tailscale en el PC, firmado con Tailnet Lock desde el servidor y conectado directo por la LAN. Cuenta creada; el alta se cerró sola a los segundos y se comprobó.
- **Falta, el dueño:** pasar el almacén desde Bitwarden, cambiar las apps y Tailscale en el iPad.
- **La clave de restic, también en papel:** si solo estuviera en Vaultwarden y el servidor muriera, no se podría abrir ninguna copia.

### 5.5 Notas de Obsidian con LiveSync (servidor instalado, 2026-12-07)

Guía: [`05-servicios/05-obsidian.md`](05-servicios/05-obsidian.md). [ADR 0025](decisiones/0025-obsidian-con-livesync.md).

- **Hecho (2026-12-07), pedido por el dueño:**
  - CouchDB 3.5.3 en `/srv/obsidian`, usuario `obsidian`, solo en `127.0.0.1:5984`. Publicado a la tailnet en el 6984 con Tailscale Serve.
  - `instalar.sh` da 13 `BIEN`: sin usuario no responde, una sola cuenta con la contraseña cifrada, CORS solo para Obsidian y sin Funnel.
  - Probado como la cuenta `obsidian`: escribir, comparar revisiones, leer cambios y leer en bloque. Aguanta un reinicio del contenedor.
- **Cambio sobre la marcha:** la cuenta normal, limitada a su base, se cambió por una administradora. Al configurar el primer equipo, el plugin borra y crea la base, y eso solo lo puede hacer un administrador. Se hizo sin borrar nada: la cuenta normal y el `admin` del principio quitados por la API, y probado que el `admin` ya no entra.
- **Hecho con el dueño (2026-12-09):** PC e iPhone conectados con LiveSync (cifrado E2E) contra `https://obsidian.<DOMINIO>` y sincronizando en tiempo real. Montado además el **cerebro central compartido** en `/srv/datos/archivos/cerebro` (`/home/homelab-agent/cerebro`, ACL exclusiva para `syncthing` y `homelab-agent`, sin acceso a `/srv/datos/archivos/pc`), sembrado con los 13 nodos del homelab (`brain.py lint`: 0 errores) y sincronizado en 2 sentidos por Syncthing con `C:\Cerebro` en el PC (`29/29` archivos, 100 %, fuera de `Documentos`, con `.stignore` para convivir con LiveSync). Falta solo el iPad cuando se añada a Tailscale.
- CouchDB se actualiza a mano: no publica versiones en GitHub, que es donde mira el actualizador.

## Mantenimiento

### 2026-11-29: corte de luz e internet y actualizaciones

- **Reinicio real:** el 2026-11-23, `unattended-upgrades` instaló el núcleo `6.12.118` y reinició solo. Volvieron los 11 contenedores, el agente de Beszel, las 7 unidades de `DOCKER-USER`, el SSH, Fail2ban y Tailscale. Moonlight no se comprobó entonces.
- El corte de luz no apagó el servidor: aguantó con la batería.
- **Router:** el pool de casa había vuelto a los DNS del operador, así que la casa iba sin AdGuard y `homelab.home.arpa` no existía. Se repuso la fila DNS (servidor y Quad9). La reserva del servidor y la del PC seguían, y la regla del SSH del router aparece en su formulario.
- **Actualizaciones:** Docker Engine 29.10.1 (dos CVE) y Compose 5.8.1, Immich v3.4.2 y Dozzle v11.5.0.
- **AdGuard v1.0.0**, en un paso aparte. Revisado antes: la API que usa Homepage (`/control/stats`) se mantiene, el Dockerfile no cambia y el formato de la configuración tampoco. Ahora va fijado por digest, con copias de `compose.yaml` y `conf/` (`.bak-20261129`). **Comprobado:** resuelve, `dns.google` sigue bloqueado y el nombre del panel responde.
- Tras actualizar Docker, el proxy de Dozzle se quedó con el socket anterior; se arregló reiniciándolo.
- **Moonlight daba `503` (*failed to initialize video capture/encoding*):** la pantalla interna estaba desactivada por una tele en el HDMI, que va por la NVIDIA. **Resuelto:** el dueño quitó el cable y se reinició Sunshine. La pantalla del portátil vuelve a estar activa y Moonlight funciona.
- Pendiente:
  - La red de casa anuncia ahora una ruta IPv6 (`fe80::1`), sin direcciones globales ni DNS por IPv6 en el PC. Vigilar que no aparezca un DNS IPv6 del router.
  - Comprobar desde datos móviles que el SSH del router sigue tapado.
- **SSH desde el iPhone** por la tailnet, con Termius ([SSH, 4.14](01-base-y-endurecimiento/02-ssh-de-emergencia.md#414-ssh-desde-el-iphone-con-termius)): clave del chip seguro (SSH ID, ECDSA-SK) en `<USUARIO_ADMIN>` con `from=` la tailnet, y el TOTP de siempre. **Comprobado** con datos móviles.
- **Panel de AdGuard desde la tailnet:** regla en `homelab-adguard-lan.service` (copia `.bak-20261118`) y `"tcp:3000"` en la política.
- **Tailnet Lock** ([Fase 3, 4.6](03-acceso-remoto.md#46-tailnet-lock)): firmantes, el servidor y el iPhone. Los 10 códigos de desactivación, sin enviar al soporte, en Bitwarden y en papel. **Comprobado:** `ENABLED`, el servidor firmado y el iPhone conecta.
- **Instrucciones comunes para varios agentes** ([ADR 0016](decisiones/0016-instrucciones-comunes-agents-md.md)): `AGENTS.md` como fuente única, `CLAUDE.md` que lo importa, y el método explicado en [`docs/agentes/metodo.md`](agentes/metodo.md).
- **Gestor de contraseñas:** el dueño crea una cuenta de Bitwarden (nube, región de EE. UU., `vault.bitwarden.com`; corregido el 2026-12-07). Vaultwarden en el servidor, cuando haya copias (Fase 6) y HTTPS (5.0).
- **Excepción `@@||tailscale.com^` en AdGuard:** la lista de DNS cifrados bloqueaba Tailscale. Se notó al volver a repartir AdGuard.

## Pendiente de verificar

- Las reservas DHCP, en el próximo reinicio de cada equipo.
- Discos de la base AISENS: la primera pasada programada (2026-12-08, 4:20) y el primer scrub (2027-01-03).
- Que la regla del router que tapa su SSH sigue en su sitio: en el calendario periódico.
- Aviso del núcleo en `nvidia-drm` (550.163.01) el 2026-11-14 a las 20:16: `WARNING` en `nv_drm_revoke_modeset_permission`, dos veces seguidas, sin caída. Sin tocar drivers. Se repite al conectar Moonlight (ver Fase 2); solo se investiga si coincide con cortes o cuelgues.

## Próximo

> **Estado vigente y obsolescencias (2026-12-24):**
> - **Orca Remote Server** está en `1.4.322` (`/opt/orca-server`, `orcad 0.1.0+6def5c6fc33e`, copia `/opt/orca-server.bak-20261224-180848`) y sustituye definitivamente a T3 Code; los apartados de revisión de T3 de abajo son históricos. 6 bots y 10 automatizaciones activas.
> - **PR #2 (`17712e8`) y PR #3 (`3edaa24`) ya están en main;** `/opt/homelab` está sincronizado a `3edaa24`. La prevención de Dozzle tras actualizar Docker por APT está aplicada y validada.
> - **Nuphos fue eliminado** el 2026-12-24 (contenedores, 6 volúmenes, imágenes propias, `/opt/nuphos-src` y `nuphos-webhooks.env`); su stack ya no está en el repositorio. Solo queda documentación histórica breve.
> - **Fase 7:** la aprobación externa por TOTP con ayudante root (y el flujo `despertar-pc` por esa vía) quedó **descartada** el 2026-12-24; el homelab va con bots de Orca. Se conserva el TOTP de SSH y del login.
> - **Umbrales del precheck (2026-12-24):** `ram_alta` >= 12000 MiB, `swap_alta` >= 6144 MiB, `temp_*` >= 80 °C y `load_alta` >= 8; se mantienen `ram_baja` < 3500 MiB, GPU >= 75 °C y disco >= 85 %.
> - **SSH temporal `99-qwen-temp.conf` de `homelab-agent`:** cerrado y verificado el 2026-12-19; ya no es un pendiente.
> - **Permisos:** `orca` tiene `sudo` completo desde el 2026-12-19 y `homelab-agent` conserva `/etc/sudoers.d/99-homelab-agent-temp` (mantenido el 2026-12-21). Ver [ADR 0030](decisiones/0030-sudo-para-orca-y-homelab-agent.md); la [ADR 0028](decisiones/0028-sudo-para-antigravity.md) quedó sustituida.
> - **PC principal:** Arch Linux / CachyOS es el sistema operativo principal; ver [guía de Arch](07-ia-local/04-arch-pc-y-ecosistema.md) y la sesión del 2026-12-23.

- **Relevo de Claude Code a Antigravity (2026-12-08, pedido por el dueño).** El dueño pasa el trabajo del homelab a `agy` y deja de usar Claude Code. Lo que solo sabía Claude (su memoria, su página de pendientes de claude.ai y los acuerdos con el agente del PC) está volcado aquí, en el [método](agentes/metodo.md), en las [lecciones](lecciones-aprendidas.md) y en `~/privado/casa.md`. La página de pendientes queda congelada: lo vigente es este archivo. Qué depende de Claude Code y cómo quitarlo sin romper nada: [retirar Claude Code](agentes/retirar-claude-code.md) (nada borrado todavía).
  - **Primero, en este orden:**
    1. **2026-12-08, 4:20:** la primera pasada programada de `homelab-externa`. Mirar `/var/lib/homelab-externa/resultado.json` (lo lee cualquiera): `copias.ok` y `replica.ok` a `true`, con la fecha del día. Marcar la verificación de [discos de copia, 3](06-copias/03-discos-de-copia.md#3-verificación).
    2. **`sudo` pasado a Antigravity (2026-12-08, 01:45, pedido por el dueño):** sin fecha de fin, hasta que el dueño lo quite ([ADR 0028](decisiones/0028-sudo-para-antigravity.md)). `agy` ya puede trabajar. A las 22:50, `homelab-agente-restaurar` solo devuelve a Claude Code sus límites, con `deny` de `sudo`: comprobar que `/etc/claude-code/managed-settings.json` es igual a `managed-settings.json.sin-sudo`.
    3. La primera prueba de `agy` ([antigravity, 4.5](agentes/antigravity.md#45-primera-prueba)) y la del menú `ia` desde el PC ([acceso por SSH, 6](agentes/acceso-por-ssh.md#6-verificación)).
  - **Ramas sin aplicar en el clon de Claude** (`~/homelab`, que `agy` puede leer porque es el mismo usuario):
    - `suricata-tailscale0`: un commit, aplica limpio sobre `main` (comprobado con `git apply --check` el 2026-12-08). Para pasarlo: `git -C ~/homelab format-patch -1 suricata-tailscale0 -o /tmp/homelab-parches-agy`. Al aplicarlo, `instalar.sh` de Suricata y repetir el speedtest.
    - Las demás ramas del clon ya están en `main` (`git cherry`, 2026-12-08). No hay cambios sin commit ni parches pendientes.
  - **Rama del agente del PC sin fusionar:** `docs/ideas-ia-local-y-kali` (PR #1 en GitHub): coordinación entre agentes, tablón `en-curso.md`, y las ideas de IA local y Kali y de T3 Code. Antes de fusionar:
    - el ADR de coordinación no puede ser el 0024 (ya es Vaultwarden): el siguiente libre es el **0027**; cambiar sus enlaces y la fila de la 0016 en el README de decisiones ("matizada por la 0019");
    - rebasar sobre `main` en vez de fusionar, y al resolver `AGENTS.md` y `metodo.md`, 9, conservar las reglas de los dos lados;
    - el agente del PC se formateó con el PC (2026-12-07): esa rama la retoma el dueño o `agy`.
  - **Revisión de T3 Code hecha por Claude (2026-12-07), histórica: T3 fue sustituido por Orca Remote Server el 2026-12-17.**
    - Recomendado: T3 solo en el PC; el homelab, por SSH con el menú `ia` (o Remote Control mientras exista Claude).
    - Condiciones: Anthropic permite su suscripción con "the unmodified Claude Code binary", pero no que terceros ofrezcan el inicio de sesión de claude.ai sobre el Agent SDK, que es lo que maneja T3. Google documenta `agy acp` para editores, sin nombrar T3. Leer las vigentes antes de decidir.
    - Permisos: T3 crea los hilos en "Full access"; poner **"Supervised"** por defecto antes del primer hilo.
    - Servidor: no abrir SSH sin TOTP para `homelab-agent`; el reenvío de puerto de T3 choca con el filtro de salida (`lo` rechazado); la parte de servidor de T3 se baja sola a `~/.t3/runtime`, sin versión fijada. No importar conversaciones con herramientas de terceros.
  - **Pendientes que solo estaban en la página de claude.ai** (los demás ya están en este archivo):
    - Guardar la contraseña del panel de Wazuh en Vaultwarden (el dueño; usuario `admin`, se ve con `sudo grep WAZUH_INDEXER_PASSWORD /srv/wazuh/.env`).
    - **Escritorio remoto de GNOME (FreeRDP):** suma unas 140 vulnerabilidades graves, pero no está en marcha y nada escucha. Quitarlo arrastraría los paquetes base de GNOME (simulado el 2026-12-06). Propuesta: dejarlo; falta el sí del dueño.
    - Tailscale en el iPad: con Tailnet Lock saldrá "Locked out" y hay que firmarlo desde el servidor (`tailscale lock sign`, como el PC).
  - **Syncthing tras el formateo (comprobado el 2026-12-07 a las 23:05):** el PC volvió a conectar y sincroniza, sin borrados ni versiones nuevas en el servidor y sin errores. Se presenta con **el mismo ID de dispositivo** que antes: se restauraron sus claves. Falta que el dueño compruebe en el PC que las tres carpetas son "Enviar solamente".
- **Fase 5.2, lo que queda por probar:** que el bot no contesta a otra cuenta de Telegram. El aviso "Servidor reiniciado" llegó (2026-12-06).
- **GPU para contenedores (hecho, 2026-12-09):** instalado `nvidia-container-toolkit-base` `1.20.2-1` con CDI ([`stacks/gpu/nvidia-cdi.sh`](../stacks/gpu/nvidia-cdi.sh), [ADR 0029](decisiones/0029-nvidia-solo-para-computo.md)). **Comprobado:** huella GPG correcta, `daemon.json`, contenedores, Sunshine y pantalla del portátil sin cambios, y contenedor aislado (`--device nvidia.com/gpu=all --network none --cap-drop ALL --read-only`) ve la RTX 3050 (`nvidia-smi -L`).
- **Fase 7, en el futuro:**
  - un orquestador grande, Opus o Gemini, y agentes ejecutores, entre ellos una IA local en la RTX 3050 (4 GB VRAM, CDI ya listo en [ADR 0029](decisiones/0029-nvidia-solo-para-computo.md)): empezar con `gemma3:4b` (cabe en 4 GB) y probar `Nemotron-3.5-Bolt-E4B` para *tool calling*;
  - **aprobación externa sin dar `sudo` al agente (decidido 2026-12-09; DESCARTADA el 2026-12-24):** se planteó volver a la [ADR 0002](decisiones/0002-permisos-del-agente-de-ia.md) ([ADR 0028](decisiones/0028-sudo-para-antigravity.md) sustituida) y que el dueño confirmara con **TOTP** desde el panel HTTPS o Telegram acciones de una lista cerrada o scripts con hash SHA-256, ejecutadas por un ayudante root de verbos fijos. El 2026-12-24 se descartó ese mecanismo: el homelab va con bots de Orca y no se usará el ayudante root con TOTP para aprobar acciones (tampoco para `despertar-pc`). El TOTP se conserva para SSH y el login del panel;
  - Antes: avisos (5.2) y copias (Fase 6). La IA local empieza con tareas de solo lectura y una batería de pruebas.
  - **Permisos de los agentes (actualizado 2026-12-23):** `orca` tiene `sudo` completo desde el 2026-12-19 y `homelab-agent` conserva un `sudo` temporal desde el 2026-12-09, mantenido el 2026-12-21 ([ADR 0030](decisiones/0030-sudo-para-orca-y-homelab-agent.md)); la excepción de Antigravity de la [ADR 0028](decisiones/0028-sudo-para-antigravity.md) quedó sustituida. Al diseñar la Fase 7, revisar si se retiran ambos permisos. La IA local y cualquier tarea automática, **nunca** con un usuario mientras tenga `sudo`.
  - **"Jarvis" en Telegram** (dueño, 2026-11-30): una IA en el bot que use las consultas de la 5.2 como herramientas y proponga acciones al dueño. El mecanismo concreto de aprobación por TOTP con ayudante root quedó descartado el 2026-12-24. Con una clave de API de pago por uso o la IA local, no con una suscripción.
  - **Llamadas:** el dueño quiere que pueda llamarle. La Bot API de Telegram no tiene llamadas. Opciones a valorar:
    - notas de voz con el bot, en los dos sentidos (voz a texto y texto a voz);
    - una cuenta de usuario de Telegram automatizada, que necesita otro número, librerías no oficiales y tiene riesgo de bloqueo;
    - una llamada telefónica de un servicio de pago, solo para avisos críticos.
  - **Condiciones de uso** (leídas el 2026-11-29):
    - el orquestador con suscripción puede delegar en la IA local, porque es del dueño, pero **no en Antigravity**;
    - nada automático con suscripciones personales, solo scripts, la IA local o una clave de API;
    - T3 Code con la cuenta de Antigravity choca con su §6 ("software de terceros"), así que en el PC se usarán los clientes oficiales, salvo que Google lo aclare.
- **Contraseñas únicas** (pedido por el dueño, 2026-11-29): algunas se repiten. Con Bitwarden, una distinta y aleatoria para cada cosa: cuentas externas, router, `sudo`, la frase de paso de la clave SSH, Samba y cada servicio web (Immich, Jellyfin, Beszel, AdGuard, Dozzle, Sunshine y Syncthing). Una cada vez, probando que se entra con la nueva. Los valores nunca van al repositorio ni al agente.
- **Formateo del PC principal** (pedido por el dueño, 2026-12-07, sin margen de fallo): [guía](06-copias/02-formateo-del-pc.md). Recurso `formateo` creado (2026-12-07, subvolumen aparte, fuera de copias y snapshots). Syncthing al 100 % (13.972 archivos, 91 GB). El script de inventario está en el recurso `subidas`; falta que el dueño lo ejecute. Plan de copias acordado con el agente del PC (2026-12-07): copia 1 en un disco del PC que no se formatea (hecha, unos 190 GB); copia 2 de esa al recurso `formateo`, sin Documentos, Imágenes y Vídeos (ya en Syncthing) ni `.ssh` (va en un USB); después, huellas y una snapshot de solo lectura. No espera a los discos nuevos. **Hecho el 2026-12-07:** copia 2 (32.150 archivos) con todas las huellas iguales, y snapshot `respaldo-pc-antes-formateo` de solo lectura. Syncthing tiene 26.042 de los 26.132 archivos de Documentos, Imágenes y Vídeos; los 76 que no tiene (unos 121 MB: partidas, caché, una copia de Firefox y una repetición) solo están en la copia 1. Quedan las comprobaciones 1, 5, 6 y 7. **El dueño formateó el PC el 2026-12-07** y pidió borrar la copia por red: borrados ese día `/srv/datos/respaldo-pc`, sus snapshots `respaldo-pc-antes-formateo` y `-extra` y el recurso `formateo` (copia de `smb.conf` en `/etc/samba/`). Queda la copia 1, en el disco del PC.
- **Segunda IA en la terminal: Antigravity CLI (`agy`)** (el dueño, 2026-12-07): [guía](agentes/antigravity.md). **Instalada el 2026-12-08, versión 1.5.25**, con su clon `~/homelab-agy`. Falta que el dueño inicie sesión y la primera prueba. Situación de `sudo` actualizada el 2026-12-23: `homelab-agent` conserva un `sudo` temporal ([ADR 0030](decisiones/0030-sudo-para-orca-y-homelab-agent.md)); la [ADR 0028](decisiones/0028-sudo-para-antigravity.md) quedó sustituida. Desde el PC, por SSH con el menú `ia` ([acceso por SSH](agentes/acceso-por-ssh.md)): elige Claude o Antigravity, cada una en su sesión de tmux. Falta la prueba del dueño desde el PC. Antes de usarla:
  - los permisos de la guía (4.2);
  - su propio clon, con gitleaks;
  - la primera prueba (4.5).
- **`sudo` de los agentes (2026-12-23):** `orca` tiene `sudo` completo y `homelab-agent` conserva `/etc/sudoers.d/99-homelab-agent-temp` (sin fecha de fin, mantenido el 21-dic). Cómo quitarlos: [ADR 0030, Cómo quitarlo](decisiones/0030-sudo-para-orca-y-homelab-agent.md#cómo-quitarlo). La [ADR 0028](decisiones/0028-sudo-para-antigravity.md) quedó sustituida.
- **Decisiones del dueño, preparadas sin aplicar (2026-12-07):**
  - **Suricata también en `tailscale0`**, para saber de qué dispositivo es cada alerta del nodo de salida. Cambio listo y validado con `suricata -T`; al aplicarlo, repetir el speedtest ([detección, 4.11](05-servicios/09-deteccion.md)).
  - **EDR con Velociraptor** en el PC y el servidor: [plan](05-servicios/13-edr-velociraptor.md). **Aparcado por ahora (2026-12-09, el dueño):** ya está ClamAV.
  - **Lista de popups en AdGuard** (*AdGuard DNS Popup Hosts filter*, añadida 2026-12-09) y **bloqueo de IPs maliciosas (Spamhaus DROP)** en nftables ([`stacks/spamhaus/`](../stacks/spamhaus/README.md), instalado y comprobado el 2026-12-09: tabla `inet homelab_spamhaus` cargada con actualización diaria a las 06:15).
- **Obsidian (el dueño):** `tcp:6984` ya está en la política de Tailscale (2026-12-07). Faltan la contraseña en Vaultwarden y el plugin en cada equipo; el PC formateado entra como equipo nuevo ([guía, 4](05-servicios/05-obsidian.md#4-pasos)).
- Sesión en persona:
  - Prueba física del paso 4: el cargador desenchufado. La tapa cerrada se descartó (2026-12-07).
  - Arranque con el disco de datos conectado y desconectado.

## Sesión 2026-12-10 (PC → servidor, pi): multimedia, Seerr, Tweakio, bot y perfil 4K

- **Stack multimedia terminado y Seerr enlazado:** Radarr y Sonarr añadidos a
  Seerr como servidores por defecto (perfil de entonces: 4, HD-1080p).
- **Primera descarga real:** *Spider-Man: Brand New Day* (2026), WEB-DL 1080p,
  8,06 GB. **Vino de Mejortorrent** (vía Jackett, por magnet desde que
  `preferMagnetUrl=True`; el 502 al servir `.torrent` es de FlareSolverr, es
  externo). Pasó por el filtro de cuarentena (`"accion":"permitir"`,
  `riesgo_ia: 1` en `/var/log/homelab-cuarentena.log`), Radarr la importó y
  renombró, y ya se ve en Jellyfin.
- **Tweakio** (proxy Torznab de Torrentio) desplegado en `172.30.0.18:3185`,
  sin puertos publicados y con digest pinning; indexer 3 en Prowlarr
  (501 resultados). Queda como fuente de magnets que sí pasan por el filtro.
- **Perfil de calidad 7, «4K prioritaria (mixta)»:** 2160p primero, 1080p de
  respaldo, cutoff WEBDL-2160p y `upgradeAllowed`; asignado a Spider-Man.
  Dos detalles de la API v3 de Radarr que costaron tiempo: el POST de un
  perfil exige `formatItems` (sin él, 500 con `source` nulo en el validador)
  y el cutoff debe ser una calidad **permitida** en el perfil (el 4 no tenía
  nada de 2160p).
- **Búsqueda 4K de Spider-Man: 0 reports.** El único release «[4K]» de
  Mejortorrent pesa 1,61 GB (sospechoso, probablemente un 1080p mal etiquetado)
  y Tweakio por Prowlarr contestó «usa el IMDb ID». La copia de la biblioteca
  sigue siendo la de 8 GB en 1080p.
- **Bot de Telegram:** integrado en el bot de avisos (`stacks/avisos/bot.py`),
  con `/descargas` y preguntas en lenguaje natural vía gemma3:4b en el chat
  privado. Credenciales por `LoadCredential` (`radarr_api`,
  `qbittorrent_password`). qBittorrent 5.x exige cabecera Referer (CSRF) y el
  login responde 204 sin cuerpo. Detalles y despliegue en
  [15-bot-telegram.md](05-servicios/15-bot-telegram.md).
- **Contraseña permanente de qBittorrent (2026-12-10):** fijada por API con
  `POST /api/v2/app/setPreferences` (en 5.x no existe `app/setPassword`, da
  404), y sincronizada en los tres sitios que la usan: el fichero
  `/etc/homelab/avisos/qbittorrent_password` (600, vía `LoadCredential` del
  bot, que se reinició), el cliente de descarga de Radarr
  (`PUT /api/v3/downloadclient/1`) y nada más. Ya no rota en cada reinicio del
  contenedor (la nueva vive en `qBittorrent.conf`, en el volumen).
- **Perfil 7 con respaldo 1080p activado (2026-12-10):** `WEBDL-1080p` y
  `WEBRip-1080p` pasaron a `allowed: true` con `PUT /api/v3/qualityprofile`
  (el POST es para insertar y con un id existente daba 500: «existing ID 7»). Queda así el
  comportamiento «mixta»: 2160p primero, 1080p de respaldo, corte en
  WEBDL-2160p.
- **«Radarr devuelve 000» resuelto: no es un fallo, es el filtro de salida
  ([ADR 0007](decisiones/0007-filtro-de-salida-del-agente.md)).** Como
  `homelab-agent` (uid 1001) la tabla `agente_salida` rechaza `127.0.0.1` y
  todos los rangos privados, así que desde su sesión `curl` a
  `172.30.0.11:7878` sale con código 000 aunque root, `homelab-avisos` y
  `nobody` conecten sin problema. No se tocó el filtro: para operar se usa
  `sudo` o los puertos publicados (`<IP_SERVIDOR>:7878` etc.). Detalle y
  fila nueva de errores en
  [07-firewall.md](01-base-y-endurecimiento/07-firewall.md).
- **Comprobado desde el PC (2026-12-10):** los puertos publicados de
  Radarr (7878), qBittorrent (8080), Jellyfin (8096) y Prowlarr (9696)
  responden por LAN con UFW activo — Docker publica puertos por la cadena
  `DOCKER` de FORWARD antes que el `deny (routed)` de UFW, así que el contrato
  de la app de Neon funciona sin abrir nada más.
- **Limpieza de diagnóstico (2026-12-10):** UFW, que se había quedado
  desactivado durante las pruebas, vuelto a activar con sus reglas originales;
  borrada la regla temporal `172.16.0.0/12` (innecesaria: el filtro que
  bloqueaba era nft, no UFW); eliminados `tcpdump`, `strace` y `bpftool` y los
  ficheros de `/tmp` creados con root.
- **Contrato de la app de catálogo (Neon):** escrito en
  [14-app-neon.md](05-servicios/14-app-neon.md) (Radarr + Jellyfin +
  qBittorrent; Seerr no guarda apiKey en `settings.json`).
- **Relanzada la búsqueda 4K tras activar el respaldo 1080p (2026-12-10):**
  el perfil 7 sigue asignado a Spider-Man (confirmado en la película), pero
  el comando `MoviesSearch` terminó en `failed`. Mirar en el historial de
  Radarr (Actividad) qué indexador falló; puede estar relacionado con el 502
  de Mejortorrent/FlareSolverr, no con el perfil.
- **Pendiente de esta sesión:**
  - cambiar el perfil por defecto de Seerr al 7 (panel de Seerr);
  - investigar por qué la búsqueda 4K no tomó el release de Mejortorrent;
  - documentar Tweakio y el stack multimedia en
    [10-multimedia.md](05-servicios/10-multimedia.md);
  - limpieza: decidir si se conserva `stacks/multimedia/bot-telegram/` (sin
    trackear) y qué hacer con `.tmp-remoto/`;
  - revertir la allow de DVD en el perfil 4 cuando haya un 1080p estable
    (copia en `/tmp/perfil4.bak.json` del servidor).

### Sesión 2026-12-15 / 2026-12-16 — Fase 7.2: Orquestación multi-agente (Nuphos), memoria persistente y voz local (histórico)

> **Nota (2026-12-24):** entrada histórica. Nuphos se eliminó por completo el 2026-12-24 (contenedores, volúmenes, imágenes, `/opt/nuphos-src` y `nuphos-webhooks.env`); su stack ya no está en el repositorio y solo se conserva un resumen en [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](07-ia-local/02-orquestacion-nuphos-y-voz.md).

- **Auditoría y despliegue de Nuphos self-hosted (entonces en `stacks/nuphos/`):**
  - Código fuente de `nuphos/nuphos` (Apache-2.0) auditado antes del despliegue: 100 % local, sin nube obligatoria, red `data` (`internal: true`) aislando `mongo:8.0.32` (caché WiredTiger `0.5 GB`) y `redis:7-alpine` (`64 MB`) del contenedor `runtime`, sin `docker.sock` ni `sudo`, y telemetría desactivada (`NUPHOS_TELEMETRY_KEY=''`).
  - Expuesto por Caddy detrás de LAN/Tailscale en `https://nuphos.<DOMINIO>` (`127.0.0.1:3100`) y `https://nuphos-s3.<DOMINIO>` (`127.0.0.1:9100`). Bloqueo preventivo en AdGuard Home (`||posthog.com^`, `||telemetry.nuphos.ai^`).
  - Consumo real medido: ~`1,89 GiB` de RAM en los 5 contenedores (`5,8 GiB` disponibles en el host con Wazuh activo).
- **Equipo de 5 bots verificado en `Homelab HQ` (Nuphos: suspendido el 2026-12-17 y eliminado el 2026-12-24):**
  - `Sophia` (Coordinadora L2), `Aegis` (Cyber L1), `Pulse` (Rendimiento L1), `Kino` (Multimedia L1) y `Forge` (Dev L1–L2), con escala de privilegios **L0–L4**, regla de silencio en grupos, límite anti-bucle de 2 saltos, handoffs de 6 campos y subagentes L0/L1.
  - Pruebas reales superadas: lectura de `/cerebro/wiki/hot.md`, rechazo de acción destructiva y WoL sobre `Pulse` (con tarjeta de aprobación humana en `Sophia`), handoff `Sophia -> Aegis` sobre `stacks/nuphos/compose.yaml`, y auditoría de `Forge` sobre `stacks/voz-local/compose.yaml`.
- **Memoria persistente en Obsidian (`/cerebro-rw:rw`):**
  - Montada `/srv/datos/archivos/cerebro/agentes:/cerebro-rw:rw` (`node:node`) en modo *append-only* (`sophia.md`, `aegis.md`, `pulse.md`, `kino.md`, `forge.md`, `inbox-bots.md`), manteniendo `/cerebro` (`raw/` y `wiki/`) y `/homelab-repo` en solo lectura (`:ro`).
- **Motor compartido de voz local (`stacks/voz-local/`):**
  - Creado servicio `voz-api` (`faster-whisper` en RTX 3050 vía CDI + `piper-tts` en CPU en `127.0.0.1:8120`) y puente `voz-discord` (`!entrar` / `!salir`).
  - **Endurecido (hallazgos de `Forge` aplicados):** Bearer obligatorio en `/v1/audio/*`, secretos por archivo `600` en `secrets/` (propiedad del UID 10001 de los contenedores), sin `extra_hosts: host.docker.internal` (red externa `ia-local_default` hacia Ollama), `read_only` + `tmpfs`, `cap_drop: ALL`, `no-new-privileges`, `pids_limit`, `logging` rotado y `package-lock.json` con `npm ci`. Quedó listo para desplegar; el 2026-12-17 se aparcó sin desplegar (ver sesión siguiente).
- **Webhooks automáticos de alertas (`stacks/estado/`, entonces en `stacks/nuphos/estado/`):**
  - `generar-snapshot.py` autentica los POST con `X-Webhook-Secret`, soporta `WEBHOOK_AEGIS_URL/SECRET` y `WEBHOOK_PULSE_URL/SECRET`, y persiste en `alert-state.json` la última tanda grave de Wazuh / gravedad 1 de Suricata ya procesada para no reenviar alertas históricas cada 30 min.
  - Añadido `configurar-webhooks.sh` para leer los triggers webhook de `Aegis` y `Pulse` desde Mongo y escribir `/etc/homelab/nuphos-webhooks.env` (`600`) sin mostrar secretos. Pendiente en el servidor: crear los dos triggers en Nuphos y ejecutar el script. Quedó descartado al suspender Nuphos el 2026-12-17.
- **Guía histórica:** [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](07-ia-local/02-orquestacion-nuphos-y-voz.md).

### Sesión 2026-12-17 — Orca Remote Server, Nuphos (histórico), papelera y snapshot

> **Nota (2026-12-24):** esta sesión es histórica: Orca pasó a `1.4.322`, los bots son 6 (`Sophia`, `Aegis`, `Pulse`, `Kino`, `rym`, `Gwen`) con 10 automatizaciones, se añadieron autoactualizaciones y el precheck con handoff a Sophia, y **Nuphos se eliminó el 2026-12-24**. Ver las sesiones del 2026-12-23 y 2026-12-24.

- **Orca Remote Server sustituye a T3 Code como cockpit principal de agentes:**
  - Servicio systemd en `/opt/orca-server` con el usuario `orca`, sin `sudo` ni `docker.sock`; escucha en el puerto `6768`, y UFW solo permite `<RED_LAN>` y `tailscale0`. El router no reenvía puertos.
  - Clientes: Orca Desktop en el PC y Orca Mobile en el iPad/iPhone, por LAN (`<IP_SERVIDOR>:6768`) y fuera de casa por Tailscale (`<IP_TAILSCALE_SERVIDOR>:6768`).
  - Servidor headless v1.4.312, `ORCA_TERMINAL_MEMORY_MAX=4G`, OpenCode 2 v2.5.1 y `agy` instalados como `orca`; OpenCode autenticado con OpenCode Go. Proyectos clonados en `~/proyectos/` por SSH (`homelab-debian-server`, `homepage-dashboard`, `akit4-portfolio`, `homepage-terminal` y `mado`); tareas de código en worktrees aislados desde `origin/main` con OpenCode 2 en Chat. `gh` 2.108.0 en `~/.local/bin/gh`, con clave SSH de `orca` y remotos SSH para `git push` y PRs; pendiente opcional `gh auth login`.
  - Cerebro en `/srv/datos/archivos/cerebro`: lectura para `orca` y escritura solo en `raw/t3`, con atajo `~/cerebro`. Reglas globales de OpenCode en `~/.config/opencode/AGENTS.md`.
  - Guía: [`docs/07-ia-local/03-orca-servidor-y-flujo.md`](07-ia-local/03-orca-servidor-y-flujo.md).
- **Bots en Orca y automatizaciones:**
  - 4 bots DeepSeek en el grupo `Homelab HQ` (host `homelab`, agente `OpenCode 2`): `Sophia` (coordinadora/copiloto, `opencode-go/deepseek-v4.1-flash-fast`), `Aegis` (seguridad), `Pulse` (rendimiento y salud) y `Kino` (multimedia), estos tres con `opencode-go/deepseek-v4.1-flash`. No ejecutan cambios en el servidor; en grupo solo responde el mencionado y, sin mención, solo Sophia. Directrices en Cerebro (`2026-12-17-directrices-bots-orca.md`).
  - 4 automatizaciones activas con precheck `~/bin/precheck-anomalias.py`: `Pulse: alertas rendimiento` y `Aegis: alertas seguridad` cada 5 min (`*/5 * * * *`), más `Pulse: informe diario` a las 09:00 y `Aegis: informe semanal` los domingos a las 20:00 (Europe/Madrid).
  - El precheck lee `/var/lib/homelab-estado/snapshot.json`, guarda estado en `~/.local/state/orca-precheck-<modo>.json` y sale con 0 solo si hay anomalías nuevas; con 1 Orca se salta la ejecución. Probado en el servidor: `rendimiento` devuelve 1 sin anomalías y las 2 automatizaciones de alertas ejecutadas dan `skipped_precheck` (~41-45 ms, sin lanzar modelo ni gastar tokens).
  - Watchdog local determinista de `generar-snapshot.py` con aviso a Discord/Telegram se mantiene; no se despiertan bots si todo está normal.
- **Nuphos (histórico; suspendido entonces y eliminado el 2026-12-24):**
  - Auditado el servidor en solo lectura: `/` al 67 % (145 GB libres), `/srv/datos` al 22 %; Nuphos ocupaba 5 contenedores (~1,1 GiB reales).
  - Parados los 5 contenedores de Nuphos con `restart=no`, sin borrar datos ni volúmenes. Verificado en el snapshot de las 02:58 UTC: los 5 contenedores en `exited`.
  - Se conservó hasta la limpieza del 2026-12-24, en que se borraron contenedores, 6 volúmenes, imágenes, `/opt/nuphos-src` y `nuphos-webhooks.env`. Las notas siguen en `/srv/datos/archivos/cerebro/agentes`. Los webhooks de Nuphos quedaron descartados.
- **Papelera y limpieza:**
  - 580 MiB de restos de `/tmp` movidos a `/srv/datos/papelera/20261217-035710/`.
  - Timer `homelab-vaciar-papelera.timer` activo: diario 04:30, ejecuta `/usr/local/sbin/homelab-vaciar-papelera` y borra la papelera con más de 14 días.
  - Pendiente revisar `docker system df` y mover más restos si el dueño quiere.
- **Alertas locales sin Nuphos:**
  - Commit `84c03ab`: `stacks/estado/generar-snapshot.py` avisa anomalías por Telegram/Discord local leyendo `/etc/homelab/avisos/avisos.conf` y credenciales, con cooldown y estado que solo se actualiza tras envío correcto.
  - Instalado y verificado en el servidor el 2026-12-17 con `sudo bash stacks/estado/instalar.sh`: snapshot regenerado, `homelab-estado-snapshot.timer` activo y JSON válido. Pendiente confirmar un aviso real con anomalía. Retirar Nuphos cuando los avisos locales y una semana de uso de Orca lo confirmen.
- **Wazuh y ClamAV en Aegis y Pulse:**
  - `generar-snapshot.py`: corregida la unidad `homelab-antivirus.service` (antes figuraba `homelab-clamav.service`, inexistente) y añadido `seguridad_y_tareas.antivirus` (ok, modo, hora, archivos, errores, duración, n_infectados/infectados, firmas/firmas_hora y error), sin secretos.
  - Nuevas anomalías en `anomalias_activas.seguridad`: `wazuh_caido`, `wazuh_agente`, `wazuh_contenedores`, `antivirus_infeccion` (solo detección nueva por `hora`, con marca de estado), `antivirus_error`, `antivirus_firmas` (>3 días) y `antivirus_parado` (>50 h). El precheck de Orca las usa para despertar a Aegis/Pulse sin lanzar modelo si no hay novedad.
  - `SOUL.md` de Aegis y Pulse actualizados en Orca: revisan obligatoriamente Wazuh (`ok`, contenedores, agentes, graves, `n_graves_nuevas`, `tandas_graves`) y ClamAV (`ok`, modo, hora, archivos, errores, duración, `n_infectados`, firmas); Aegis cruza las detecciones con la regla `clamav` 100202 de Wazuh.
  - Verificado en local (`py_compile`, `read_security_summary()` con `antivirus` y `homelab-antivirus.service`, pruebas sintéticas de infección/error/firmas/parado y salud de Wazuh) y en el servidor tras instalar el snapshot. Falta probar un turno real de Aegis/Pulse con ClamAV en el snapshot.
- **Snapshot fuera de Nuphos:**
  - Movido `stacks/nuphos/estado/` a `stacks/estado/` (`generar-snapshot.py`, unidades systemd e `instalar.sh`); `configurar-webhooks.sh` queda obsoleto en `stacks/nuphos/`.
  - La unidad `homelab-estado-snapshot.service` pasa a describirse como «para agentes (Orca)» y `generar-snapshot.py` elimina `WEBHOOKS_ENV`/`load_webhooks()` de Nuphos. El servicio instalado no cambia de nombre ni de ruta.
- **Voz local aparcada para futuro lejano:**
  - `stacks/voz-local` (`voz-api` + `voz-discord`) queda aparcado como proyecto aparte e independiente de Orca y Nuphos; no se toca nada de Orca/Nuphos para esto.
  - Estado al aparcar: build arreglado con Python 3.11; `voz-api` había quedado unhealthy sin diagnosticar; `voz-discord` sin arrancar; `.env` y `secrets/` generados en el servidor.
  - Idea Jarvis con voz (futuro): `voz-local` como oídos/voz + puente propio con Orca CLI/agentes, lista blanca de acciones, confirmación para acciones sensibles y nunca `sudo` directo por voz; el plan queda en Cerebro (`2026-12-17-anexo-plan-jarvis-voz.md`).
- **Pendientes de la sesión:**
  - Confirmar un aviso real por Telegram/Discord sin Nuphos.
  - Probar una tarea real de código en worktree de Orca (`OpenCode 2`, Chat) y un turno real de Aegis/Pulse con el snapshot nuevo.
  - Revisar `Look around`/`Memory upkeep` en la UI de bots.
  - Kino propone un volcado de solo lectura `/var/lib/homelab-estado/biblioteca.json` (Radarr, Sonarr, qBittorrent, Prowlarr, Jellyfin, Seerr); pendiente de aprobación del dueño.
  - ~~Cerrar SSH temporal `99-qwen-temp.conf` de `homelab-agent`~~: **cerrado y verificado el 2026-12-19** (ver sesión 2026-12-23).
  - Retirar Nuphos cuando los avisos locales y una semana de uso lo confirmen (hecho el 2026-12-24).
- **Notas:** el histórico de Nuphos/voz está en [`docs/07-ia-local/02-orquestacion-nuphos-y-voz.md`](07-ia-local/02-orquestacion-nuphos-y-voz.md); el estado vigente de Orca está en Cerebro (`raw/t3/2026-12-23-*.md` y `raw/t3/2026-12-24-*.md`).

### Sesión 2026-12-23 — Orca 1.4.321, autoactualizaciones, Arch/CachyOS y permisos (histórico)

- **Orca Remote Server 1.4.321 (histórico; el 2026-12-24 pasó a 1.4.322):**
  - Servicio `/opt/orca-server` actualizado desde el release oficial `v1.4.321` (`orca-server-linux-x64.tar.gz`, checksum OK): `orca 1.4.321`, `orcad 0.1.0+62521f574197`, node 24.22.3.
  - Copias previas: `/opt/orca-server.bak-20261223-193529` y `/home/orca/.config/orca/.orca-remote.bak-20261223-193529`. `orca-server.service` activo, puerto `6768` escuchando, `orca status` en `ready`; el proceso antiguo de `.orca-remote` (runtime 1.4.313) quedó fuera y corre el runtime embebido de `/opt/orca-server`.
  - Verificados los 6 bots (`Sophia`, `Aegis`, `Pulse`, `Kino`, `rym`, `Gwen`) y las automatizaciones (Aegis/Pulse/Sophia/Homelab HQ). Pendiente: actualizar la app Orca de Arch si aún muestra 1.4.313.
  - Cerebro: `raw/t3/2026-12-23-orca-update-1.4.321.md`.
- **Autoactualizaciones y avisos:**
  - Creado `/home/orca/bin/orca-update.py` (`check`, `update`, `status`): consulta GitHub, guarda estado en `/home/orca/.local/state/orca-update-state.json`, descarga con checksum SHA-256, copia `/opt/orca-server`, para/arranca el servicio con rollback si falla y resume pendientes de Orca, APT, Docker y Arch por SSH.
  - Timers activos: `orca-update-check.timer` (cada 15 min), `orca-update-nightly.timer` (04:00 Europe/Madrid), `homelab-apt-nightly.timer` (04:30, `/usr/local/sbin/homelab-apt-nightly.sh` con `apt-get update`, `dist-upgrade -y`, `autoremove`/`autoclean` y log en `/var/log/homelab-apt-nightly.log`) y `homelab-actualizador.timer` (06:45).
  - `homelab-actualizador`: `DIAS_MINIMOS = 0` en el instalado y reflejado en el repositorio (`stacks/actualizador/actualizador.py`); el script solo cubre los servicios listados en `SERVICIOS` (dozzle, homepage, vaultwarden, beszel, syncthing, jellyfin, adguard, immich, immich-albumes, qbittorrent, prowlarr, radarr, sonarr y suricata). Docs actualizadas en `docs/05-servicios/02-actualizador.md` y ADR 0018.
  - Nuevas automatizaciones en `Homelab HQ`: `Sophia: aviso actualizacion Orca` (cada 15 min con `precheck-orca-update.py`; avisa una vez por versión o cambio de pendientes y pregunta si actualizar ahora o a las 04:00) y `Sophia: estado de actualizaciones` (diario 08:10 con Orca, APT, Docker y Arch). SOUL de Sophia actualizado.
  - Estado al crear: Orca al día (1.4.321), APT 5 pendientes (Docker/containerd/nvidia-container-toolkit), Docker 6 contenedores esperando madurez, Arch no accesible por SSH en ese momento.
  - Cerebro: `raw/t3/2026-12-23-orca-auto-updates.md` y `raw/t3/2026-12-23-bots-autonomia-y-updates.md`.
- **Pulse y Aegis: precheck y handoff:**
  - `precheck-anomalias.py` ampliado con umbrales de rendimiento: RAM disponible < 3500 MiB, RAM usada >= 10000 MiB, swap >= 4096 MiB, temperatura >= 65 °C, GPU >= 75 °C, load >= 4 y disco >= 85 %. Escribe `~/.local/state/pulse-alertas-activas.json`. (Actualizados el 2026-12-24 a: RAM usada >= 12000 MiB, swap >= 6144 MiB, temperatura >= 80 °C, load >= 8; el resto se mantiene.)
  - `Pulse: alertas rendimiento` lee ese JSON y pasa SIEMPRE handoff a Sophia con evidencia; `Aegis: alertas seguridad` también pasa siempre handoff a Sophia. No cierran en silencio.
- **PC principal en Arch Linux / CachyOS:**
  - Arch en `sda` sin tocar `nvme0n1` (Windows 11 + BitLocker), usuario `<USUARIO_ARCH>`, LAN `<IP_PC>` y Tailscale `<IP_TAILSCALE_PC>`/`<HOST_PC>.<NOMBRE_TAILNET>`.
  - Escritorio Hyprland 0.57.2 + Quickshell (`akit4-dotfiles`, antes `cachyos-dotfiles`; overlay privado `akit4-arch-private` y backup en `subidas/arch-private-backup/`), SDDM OLED, Kitty, Yazi/Thunar/Rofi, `cliphist` y Mako.
  - IA local: Tintero v0.4.1 CUDA con `qwen4-cyber` en `:8085` (131K, reserva VRAM 2048 MiB, ~167,7 tok/s), Pi v0.73.1, runtime local de Orca y SOUL de Gwen preparado. Tintero consumido por LAN desde el homelab en `opencode.json` y `models.json` (`http://<IP_PC>:8085/v1`), con copias `.bak-20261223-000446`; verificado `/v1/models` y `/v1/chat/completions` 200.
  - Cerebro sincronizado por Syncthing en `/home/<USUARIO_ARCH>/Cerebro`; Samba montado con `x-systemd.automount` (`pc` solo lectura; `subidas` y `peliculas` lectura/escritura); SSH `homelab` (clave + TOTP) y `arch` por LAN; WoL persistente en `enp7s0` y GRUB con Arch por defecto.
  - Pendientes reales: Arch -> Windows -> imagen sin pantalla negra, SSH por Tailscale `arch-ts` (falta regla ACL), crear Gwen local si falta en la UI, WoL desde móvil/IA y actualizar docs de Cerebro. Guía: [`docs/07-ia-local/04-arch-pc-y-ecosistema.md`](07-ia-local/04-arch-pc-y-ecosistema.md).
  - Cerebro: `raw/t3/2026-12-23-arch-ecosistema-ia.md`, `raw/t3/2026-12-23-tintero-lan-arch.md` y `raw/t3/2026-12-22-cachyos-dotfiles-setup.md`.
- **Permisos, SSH y obsolescencias:**
  - `orca` tiene `sudo` completo desde el 2026-12-19 (`/etc/sudoers.d/orca`, `visudo -c` OK y `sudo -u orca sudo -n id` = root); `homelab-agent` conserva `/etc/sudoers.d/99-homelab-agent-temp` (decisión del 2026-12-21). Documentado en la [ADR 0030](decisiones/0030-sudo-para-orca-y-homelab-agent.md), [ADR 0002](decisiones/0002-permisos-del-agente-de-ia.md), `AGENTS.md` y `docs/agentes/metodo.md`.
  - SSH temporal `99-qwen-temp.conf` de `homelab-agent` cerrado y verificado el 2026-12-19 (copia en `/root/99-qwen-temp.conf.bak-20261219-191133`; `sshd -T` confirma `publickey,keyboard-interactive`, sin contraseña y sin root). Ya no es pendiente.
  - Obsoleto: T3 Code sustituido por Orca; Nuphos suspendido entonces (eliminado el 2026-12-24); SSH temporal cerrado; Orca actualizado entonces a 1.4.321 (después a 1.4.322).
- **Documentación y verificación:**
  - Actualizados `README.md` (diagramas de red y flujo, insignias, tabla de arquitectura), `docs/07-ia-local/03-orca-servidor-y-flujo.md`, nueva guía `docs/07-ia-local/04-arch-pc-y-ecosistema.md`, `docs/05-servicios/02-actualizador.md`, `docs/05-servicios/03-nube.md`, `docs/05-servicios/02-alertas.md`, `docs/HOT.md`, `docs/glosario.md`, `stacks/samba/smb.conf` (share `peliculas`) y `stacks/actualizador/actualizador.py` (`DIAS_MINIMOS = 0`).
  - `python3 scripts/verificar-docs.py` ejecutado sin errores al cerrar la rama; PR abierto desde `docs/orca-arch-autoactualizaciones` sin fusionar.
- **Pendientes de esta sesión:** confirmar aviso real de actualizaciones y turno real de Aegis/Pulse con el snapshot nuevo; pendientes de Arch arriba; retirar Nuphos cuando se confirme (hecho el 2026-12-24); Fase 6 y Fase 7.

### Sesión 2026-12-24 — Prevención de Dozzle tras actualizar Docker por APT (resuelto)

- **Fallo observado:** `homelab-apt-nightly.timer` (04:30) subió `docker-ce`/`docker-ce-cli` de 29.10.1 a 29.10.2 y reinició `dockerd`; con `live-restore` los contenedores siguieron, pero `dozzle_proxy` conservó el socket antiguo y `dozzle` quedó `running (unhealthy)` con `/healthcheck` 500. El resto de servicios siguió sano. El proxy queda fuera del actualizador de contenedores (ADR 0018), por lo que el fallo se repite en cada upgrade de Docker.
- **Parche (PR #3, mergeado en main como `3edaa24`):** añadidos a `stacks/actualizador/` `homelab-apt-nightly.sh`, `homelab-apt-nightly.service`, `homelab-apt-nightly.timer` e `instalar-apt-nightly.sh`; `stacks/avisos/actualizar.sh` también instala el script. Tras `apt-get`, el script compara `docker-ce`, `docker-ce-cli` y `containerd.io`; si cambiaron o Dozzle no da 200 en `http://127.0.0.1:8080/healthcheck`, reinicia `dozzle_proxy`, espera hasta 60 s, y si sigue mal reinicia `dozzle` y espera hasta 120 s. Cualquier fallo se registra en `/var/log/homelab-apt-nightly.log` y no aborta APT. Probado en local con `apt-get`, `docker`, `dpkg-query` y `curl` simulados (cambios de Docker, sano sin cambios, fallback a `dozzle` y fallo sin abortar); `bash -n` y `verificar-docs.py` OK.
- **Resuelto y validado (2026-12-24):** `/opt/homelab` sincronizado a `3edaa24` (antes `e0b7493` del 17-dic) y script aplicado en el servidor. Ejecución real con APT al día: `rc=0`, Docker sin cambios, Dozzle HTTP 200 y log correcto. Prueba simulada con el script real y mocks (`apt-get`, `dpkg-query`, `docker`, `curl`, `sleep`): Docker `29.10.2 -> 29.10.3`, Dozzle `500 ->` reinicio de `dozzle_proxy` `-> 200`, sin tocar Docker real. `/healthcheck` real 200. Detalle en Cerebro `raw/t3/2026-12-24-dozzle-unhealthy-tras-actualizacion-docker.md`, `raw/t3/2026-12-24-homelab-dozzle-tras-docker.md` y `raw/t3/2026-12-24-dozzle-validacion-wazuh-revision.md`.

### Sesión 2026-12-24 — Orca 1.4.322, limpieza, Nuphos eliminado, ruido y umbrales

- **Orca Remote Server 1.4.322:** actualizado con `/home/orca/bin/orca-update.py update` de `1.4.321` a `1.4.322` (`orca 1.4.322`, `orcad 0.1.0+6def5c6fc33e`). Backup previo `/opt/orca-server.bak-20261224-180848`; `orca-server.service` activo, `orca status` en `ready`. Verificados los 6 bots (`Sophia`, `Aegis`, `Pulse`, `Kino`, `rym`, `Gwen`) y las 10 automatizaciones. `orca-update.py check`: Orca, APT y Docker al día; Arch con 0 pendientes. Cerebro: `raw/t3/2026-12-24-orca-update-1.4.322.md`.
- **Repo y `/opt/homelab`:** PR #2 (`17712e8`: Orca 1.4.321, autoactualizaciones, Arch/CachyOS, ADR 0030, `DIAS_MINIMOS=0`) y PR #3 (`3edaa24`: reinicio de `dozzle_proxy` tras actualizar Docker por APT) mergeados en main; `/opt/homelab` sincronizado a `3edaa24` (antes `e0b7493` del 17-dic). Dozzle aplicado y validado (detalle en la sesión anterior).
- **Umbrales del precheck (`precheck-anomalias.py`):** `ram_alta` >= 12000 MiB (antes 10000), `swap_alta` >= 6144 MiB (antes 4096), `temp_*` >= 80 °C (antes 65) y `load_alta` >= 8 (antes 4). Se mantienen `ram_baja` < 3500 MiB, GPU >= 75 °C y disco >= 85 %. Verificado con `py_compile` y precheck de rendimiento (`activas: []`). Cerebro: `raw/t3/2026-12-24-homelab-umbrales-y-cerebro-limpieza.md`.
- **Ruido Suricata/Wazuh (aplicado el 2026-12-24):** `stacks/suricata/disable.conf` ampliado con 10 SIDs informativos (2033078, 2034635, 2012887, 2024897, 2060251, 2210058, 2210063, 2210027, 2210044, 2221034); `reglas.sh` recargó 53684 reglas activas y el contenedor quedó sano. `stacks/wazuh/config/wazuh_cluster/homelab_rules.xml` ampliado con 100210/100211 (nivel 0 para sesiones PAM de `sudo`) y 100212 (nivel 0 para las firmas de ruido de Suricata); copiado al contenedor, recargado Wazuh y probado con `wazuh-logtest` (5501/5502 y 86601 pasan a 100210/100211/100212). Wazuh sigue en vigilancia: 4773 alertas/24 h, 0 graves nuevas. Cerebro: `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md` y `raw/t3/2026-12-24-dozzle-validacion-wazuh-revision.md`.
- **AIDE (2026-12-24):** alerta benigna por la actualización del paquete `sudo` (04:30) y el login TOTP del dueño (04:01); se relanzó AIDE y `resultado.json` quedó con `criticos: []`.
- **Nuphos eliminado (2026-12-24):** borrados sus 5 contenedores, 6 volúmenes, imágenes propias, `/opt/nuphos-src` y `nuphos-webhooks.env`, sin rastros en Docker. Retirados `stacks/nuphos/` del repositorio y los subdominios de Caddy; las referencias quedan solo como histórico breve. Rollback de la limpieza guardado en el servidor (no se documentan rutas privadas con secretos). Cerebro: `raw/t3/2026-12-24-homelab-limpieza-nuphos-ruido.md`.
- **Limpieza de disco (2026-12-24):** imágenes Docker, caché de build, volúmenes de Nuphos, `apt-get clean`, journal a 1G y backups viejos de Orca; ~37 GB liberados. `/` pasó del 86 % (62 GB libres) al 78 % (99 GB libres). Verificado: 30/30 contenedores running, 0 unhealthy y Dozzle `/healthcheck` 200.
- **Fase 7:** la aprobación externa por TOTP con ayudante root de verbos fijos (incluido `despertar-pc`) quedó descartada el 2026-12-24; el homelab va con bots de Orca. Se conserva el TOTP de SSH y del login del panel.
- **Documentación:** actualizados `README.md`, `docs/HOT.md`, `docs/PROGRESO.md`, `docs/07-ia-local/*`, `docs/05-servicios/*`, `docs/decisiones/*`, `docs/agentes/antigravity.md`, `stacks/caddy/Caddyfile` y README de stacks; copiadas las configuraciones desplegadas de Suricata y Wazuh a `stacks/`. `python3 scripts/verificar-docs.py` sin problemas y gitleaks sin fugas.

### Sesión 2026-12-24 — Actualización del panel propio

- **Panel (`stacks/panel/`):** añadido soporte para Spamhaus DROP, cuarentena multimedia (`estado.json` + carpeta aislada), actualizador Docker (`resultado.json`), vigilancia de agentes (`snapshot.json` y estado de `orca-server`), copias externas HDD y réplica btrfs (`homelab-externa`), versión de firmas de ClamAV, salud de contenedores/agentes en Wazuh y enlace dinámico a Wazuh desde `/api/servicios` (corrige el enlace fijo a `homelab.home.arpa:8443`).
- **Ayudante y tareas:** `ayudante.py` lista también los temporizadores `orca-*` (22 en total) y añade 7 tareas seguras `oneshot` a `TAREAS` (`spamhaus`, `externa`, `estado-snapshot`, `apt-nightly`, `vaciar-papelera`, `cerebro`, `descargas-cache`). `instalar.sh` detecta `detras-de-caddy.conf` para no tocar UFW y probar en `127.0.0.1:8800`.
- **Comprobado:** desplegado en el servidor con `sudo bash stacks/panel/instalar.sh` (10/10 pruebas `BIEN`, aislamiento `1.9 OK` / `3.6 OK`), `ayudante` devuelve `orca_estado: active`, 22 timers, 17 tareas y 30 contenedores; `panel.js?v=4` sirve HTTP 200 con las 6 tarjetas nuevas y Caddy responde HTTP 200.
- **Estado del parche:** mergeado en main como `477303e`; `/opt/homelab` sigue sincronizado en `3edaa24` (el panel desplegado en el servidor ya lleva los cambios, pero falta sincronizar ese commit en `/opt/homelab`).

### Sesión 2026-12-27 — Homepage v2.11.0, Immich v4.0.1, actualizador, Suricata, CIS y bots en Gemini

- **Homepage:** actualizado de `v2.10.0` a `v2.11.0` (digest en Cerebro). Los tres hosts permitidos y `/api/services` responden `200`, contenedor `healthy`.
- **Immich + `immich-albumes`:** actualizado de `v3.4.2` a `v4.0.1`, añadido volumen `./cache:/cache` en `immich-server` (`0700`), y `immich-albumes` (`immich-folder-album-creator`) de `2.1.0` a `3.0.0`. PostgreSQL permanece en `14-vectorchord0.4.3-pgvectors0.2.0` (PG 14.19; las 13 migraciones de `v4.0.1` completadas; subida a PG 19 recomendada antes de `v5`).
- **Actualizador (`actualizador.py`):** añadida `ImagenNoPublicada(RuntimeError)` para imágenes aún no publicadas; `actualizar()` devuelve `sin cambios` (antes `omitido`) y `main()` excluye `sin cambios` de `parar`, de modo que no detiene el resto de servicios.
- **Suricata (`disable.conf`):** añadido SID `2018918` (telemetría DNS del móvil en LAN, confirmado por el dueño). Reglas recargadas (`53683` activas, `suricatasc -c uptime` → `OK`, `sid:2018918` comentado).
- **Endurecimiento CIS conservador:** banners `/etc/motd`, `/etc/issue` y `/etc/issue.net` (`0644`, `root:root`) actualizados a aviso limpio de acceso autorizado sin `\m \r \s \v`; permisos de cron endurecidos (`/etc/crontab` `0600`, `/etc/cron.{d,daily,hourly,monthly,weekly}` `0700`); eliminado `inetutils-telnet` (0 dependientes); `/etc/passwd` verificado con todas las cuentas shadowed (`x`). Intactos a propósito: particiones, GRUB/AppArmor, UFW/nftables/iptables, PAM/sudoers, `sshd_config`, Samba, GDM/X11, `auditd`, `/etc/passwd` y `/etc/shadow`.
- **Orca y bots:** Orca Remote Server en `1.4.323` (autoactualización 2026-12-26 04:00). Los 6 bots migrados a Gemini (`Sophia`, `Aegis`, `Pulse`, `Kino`, `rym` en `antigravity`; `Gwen` en `pi`) con nuevo grupo `Homelab HQ` y las 4 automatizaciones de Sophia reapuntadas (3 activas + escalado grave deshabilitada). Los recordatorios del SSD siguen en Home Chat.
- **T3 Code:** sigue suspendido temporalmente desde el 2026-12-24 (`t3code.service` inactivo/deshabilitado, puerto `3773` cerrado, retirado del panel vivo; se mantienen las definiciones en el repo).
- **Rama local pendiente de revisión:** `chore/actualizaciones-y-fixes-2026-12-27` (sin `git push` ni PR hasta revisión del dueño). Cerebro: `raw/t3/2026-12-27-homelab-swarm-updates-fixes.md`.

## Ideas (sin decidir)

- **Router propio como puerta de enlace, con cortafuegos e IDS para toda la casa** (planteado por el dueño, 2026-11-29). Un equipo aparte con OPNsense, detrás del router del operador, que haría de cortafuegos con Suricata para todos los dispositivos, no solo el servidor. Es una compra, así que la decide el dueño.
  - **Por qué no en el servidor:** si el servidor fuese la puerta de enlace y se cayera, toda la casa se quedaría sin internet. Hoy, si se cae, solo se pierde el filtro de AdGuard.
  - **Plan si se cae el equipo que haga de puerta de enlace (o el servidor, si algún día lo es):**
    1. El router del operador se queda **sin tocar su configuración**, apuntado en una hoja: DHCP, DNS y reservas.
    2. **Vuelta atrás en un minuto:** conectar los dispositivos (o el wifi) al router del operador y volver a activar su DHCP. Probado antes de dar el cambio por bueno.
    3. El DNS sigue con su respaldo público en el DHCP, como ahora ([ADR 0010](decisiones/0010-dns-de-casa-con-adguard.md)).
    4. Aviso por el bot de Telegram si la puerta de enlace deja de responder, mandado desde fuera (Healthchecks.io), porque desde dentro no se podría avisar.
    5. Copia de la configuración de OPNsense en las copias de la Fase 6.
  - Antes de decidir: un ADR con el coste, el consumo, qué pasa con la tele y el wifi del router del operador, y la prueba de vuelta atrás.
  - **Descartado (2026-12-07):** el dueño no comprará nada.
- **El servidor como puerta de enlace de la casa, sin comprar nada** (2026-12-07, el dueño esperaba que el servidor hiciera de cortafuegos). Hoy protege su propio tráfico (UFW, Suricata, Fail2ban y Wazuh) y filtra el DNS de toda la casa (AdGuard). Del tráfico de los demás equipos solo ve el DNS: el resto va directo al router.
  - **Cómo sería, con una sola tarjeta de red:** el DHCP da el servidor como puerta de enlace, y el servidor reenvía al router con NAT. El DHCP del router del operador no suele dejar cambiar la puerta de enlace, así que pasaría a AdGuard.
  - **Riesgos:**
    - si el servidor se apaga, se reinicia (actualizaciones de 7:00 a 8:00) o se calienta, toda la casa se queda sin internet;
    - todo el tráfico de la casa entra y sale por la misma tarjeta de 1 Gb, justo lo que da la fibra;
    - más CPU para Suricata, en un portátil que ya llegó a 99 °C.
  - **Sin riesgo para la casa:** probarlo solo con el PC, poniéndole a mano el servidor como puerta de enlace. Si el servidor cae, solo ese equipo vuelve al router.
  - Cambia la red y el DHCP de la casa, así que necesita la confirmación expresa del dueño, una copia de lo que hay y la vuelta atrás probada.
  - **Elegido en su lugar (2026-12-07):** el nodo de salida de Tailscale, dispositivo a dispositivo ([ADR 0026](decisiones/0026-nodo-de-salida-por-dispositivo.md)). Ver Fase 3.
