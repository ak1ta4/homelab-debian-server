# Auditoría de seguridad posterior al despliegue (2026-12-10)

> Informe de **solo lectura** hecho por el agente de IA del servidor (usuario `homelab-agent`, sin `sudo`) más un único volcado con `sudo` ejecutado por `<USUARIO_ADMIN>`. No se cambió nada en el servidor. Sirve para revisar el estado de seguridad **después** de las fases 1–5 y decidir qué arreglar. La auditoría original de Fase 0 está en [`00-auditoria.md`](00-auditoria.md).

## 1. Cómo se hizo

- **Ronda 1 (sin root, como `homelab-agent`):** inventario del sistema, puertos, grupos, usuarios, unidades systemd, permisos de `/srv`, DNS, journal de errores y estado de `apt`/`chrony`.
- **Volcado root (un bloque de `<USUARIO_ADMIN>`):** ruleset completo de nft (ufw, Docker, `DOCKER-USER`, filtro de salida del agente, listas de Spamhaus), contenedores e imágenes con digest, fail2ban, `/etc/sudoers.d/`, Caddyfile, journal de errores, unidades fallidas y snapshots.
- **Ronda 2 (sin root):** sesiones y usuarios, todos los `sshd_config.d`, `daemon.json`, sysctl, chrony, permisos de `.env` y secretos, unidad de Hermes, cron, repos de `apt`, fail2ban, `authorized_keys`, pwquality y Samba.

Las salidas completas se guardaron en el PC del dueño (`%TEMP%\sshcm\`) el 2026-12-10.

## 2. Resumen

| # | Hallazgo | Severidad | Estado |
|---|---|---|---|
| A1 | `sudo` sin contraseña del agente sigue activo (`99-homelab-agent-temp`) | Alta | Pendiente del dueño |
| A2 | `99-qwen-temp.conf` sigue en `sshd_config.d` (SSH del agente sin TOTP) | Media | Pendiente del dueño |
| A3 | Seis `.env` con permisos 644 (secretos legibles por todos) | Media | Pendiente del dueño |
| A4 | `homelab-avisos` y `homelab-torrent-drop` caídos; avisos Telegram sin llegar | Media | Pendiente de diagnóstico |
| A5 | AIDE: no puede enviar mensajes al log de auditoría y 436 cambios en una pasada | Media | Pendiente de revisión |
| B1 | Puertos de contenedores aún publicados en `0.0.0.0` pese a estar detrás de Caddy | Baja | Decisión del dueño |
| B2 | Chrony: sesiones NTS con los servidores de la PTB caducan | Baja | Pendiente de mirar |
| B3 | Imágenes colgadas (`<none>`) y etiquetas `latest` sueltas | Higiene | Decisión del dueño |
| B4 | Samba admite `SMB3_00` como mínimo | Baja | Decisión del dueño |
| B5 | Wazuh dashboard con certificado autofirmado en el puerto 8443 | Baja | Asumido / decidir |
| B6 | Hermes intentó `sudo validate` (denegado, registrado en el journal) | Ruido | Mirar si se repite |

## 3. Hallazgos en detalle

### A1. `sudo` sin contraseña del agente sigue activo (Alta)

`/etc/sudoers.d/99-homelab-agent-temp` contiene:

```text
homelab-agent ALL=(ALL) NOPASSWD: ALL
```

La [ADR 0028](decisiones/0028-sudo-para-antigravity.md) se marcó como **sustituida el 2026-12-09** (vuelta a la [ADR 0002](decisiones/0002-permisos-del-agente-de-ia.md): el agente sin `sudo`), pero el fichero sigue en el sistema. Su procedimiento de retirada borra `/etc/sudoers.d/homelab-agent-agy`, un nombre distinto: o se borró otro fichero o no se borró ninguno.

**Por qué importa:** el filtro de salida ([ADR 0007](decisiones/0007-filtro-de-salida-del-agente.md)) filtra por uid, así que cualquier orden con `sudo` corre como root y se salta el filtro, puede leer los `.env`, el journal y la carpeta personal del dueño. La frontera real del sistema es la que sostiene las ADR 0002 y 0007.

**Arreglo** (`<USUARIO_ADMIN>`, un comando por bloque):

```bash
sudo ls -la /etc/sudoers.d/
```

Resultado: la lista completa. Si aparece `99-homelab-agent-temp` (y/o `homelab-agent-agy`), borrar:

```bash
sudo rm /etc/sudoers.d/99-homelab-agent-temp
```

```bash
sudo -iu homelab-agent sudo -n true
```

Resultado: `sudo: a password is required` (falla). **Reversión:** volver a crear el fichero con el mismo contenido; es una línea.

### A2. `99-qwen-temp.conf` sigue en `sshd_config.d` (Media)

`/etc/ssh/sshd_config.d/99-qwen-temp.conf` (creado el 2026-12-09, sin documentar en el repo):

```text
Match User homelab-agent Address <IP_PC>
    AuthenticationMethods publickey
    PubkeyAuthentication yes
    PasswordAuthentication no
    KbdInteractiveAuthentication no
```

Le permite al agente entrar por SSH **solo con clave, sin TOTP**, desde el PC. Sumado con A1: root completo desde la LAN sin segundo factor. No está mencionado en [`03-acceso-remoto.md`](03-acceso-remoto.md) ni en las guías.

**Arreglo** (dejar una sesión SSH abierta en otra ventana, por si acaso):

```bash
sudo cp /etc/ssh/sshd_config.d/99-qwen-temp.conf /root/99-qwen-temp.conf.bak-20261210
```

```bash
sudo rm /etc/ssh/sshd_config.d/99-qwen-temp.conf
```

```bash
sudo sshd -t
```

Resultado: sin salida (config válida). Solo entonces:

```bash
sudo systemctl reload ssh
```

**Reversión:** `sudo cp /root/99-qwen-temp.conf.bak-20261210 /etc/ssh/sshd_config.d/99-qwen-temp.conf` y recargar.

**Decisión aparte:** `homelab-agent` sigue en el grupo `sshusers`. Si el agente no debe entrar por SSH, sacarlo (`sudo deluser homelab-agent sshusers`) y actualizar [`agentes/acceso-por-ssh.md`](agentes/acceso-por-ssh.md). Si sí debe (p. ej. para `agy`), documentar el `Match` en el repo en vez de dejarlo como fichero "temp".

### A3. `.env` con permisos 644 (Media)

Legibles por **todos** los usuarios locales (incluidos `hermes`, uid 995, y `homelab-agent`, uid 1001):

```text
/srv/dozzle/.env
/srv/syncthing/.env
/srv/adguard/.env
/srv/homepage/.env  y  /srv/homepage/.env.bak-20261117-2154
/srv/jellyfin/.env
/srv/beszel/.env
```

El resto (`caddy`, `vaultwarden`, `immich`, `ia-local`, `suricata`, `multimedia`, `obsidian`) ya está en 600. Explotación limitada (acceso previo a la LAN), pero el arreglo cuesta un comando. Los `.env.bak-*` pueden contener secretos viejos: revisar y borrarlos si hacen falta.

**Arreglo:**

```bash
sudo chmod 600 /srv/dozzle/.env /srv/syncthing/.env /srv/adguard/.env /srv/homepage/.env /srv/jellyfin/.env /srv/beszel/.env
```

```bash
sudo ls -l /srv/*/.env*
```

Resultado: todo `-rw-------`. **Reversión:** `chmod 644` sobre los mismos ficheros.

### A4. Unidades caídas: avisos y drop de torrents (Media)

Del journal y del estado de systemd:

- `homelab-avisos.service`: **failed** desde el 2026-12-10 07:48. Es el avisador por Telegram ([ADR 0017](decisiones/0017-avisos-por-telegram.md)): si está caído, los avisos de SMART, snapshots o detección **no llegan al móvil**.
- `homelab-torrent-drop.service`: **failed** desde el 2026-12-09 21:48 (`exit 1`, disparado por su `.path`).
- En la ronda 1 apareció también una unidad fallida de `homelab-media-helper@…` asociada al usuario `hermes`.

**Diagnóstico** (`<USUARIO_ADMIN>`):

```bash
sudo journalctl -u homelab-avisos.service -n 40 --no-pager
```

```bash
sudo journalctl -u homelab-torrent-drop.service -n 40 --no-pager
```

```bash
sudo systemctl --failed
```

Con la salida en la mano se decide el arreglo (suele ser un entorno que falta, un token caducado o una ruta que cambió).

### A5. AIDE (Media)

Journal del 2026-12-10 08:30: `aide[…]: Failed sending audit message: added=16 removed=0 changed=436`. Dos cosas:

1. La comprobación diaria se ejecuta, pero **no puede enviar el informe al log de auditoría del kernel** (revisar la configuración de `auditd`/`audispd` y la guía de [ADR 0020](decisiones/0020-integridad-con-aide.md)).
2. **436 ficheros cambiados y 16 añadidos en una pasada**: puede ser legítimo (actualizaciones del 2026-12-09/10), pero conviene mirar el informe y actualizar la base de referencia si todo es esperable.

### B1. Puertos publicados en `0.0.0.0` pese a estar detrás de Caddy (Baja)

Caddy ya proxyfa todos los servicios con HTTPS y certificados de Cloudflare (DNS-01), pero varios contenedores siguen publicando sus puertos en todas las interfaces:

| Puerto | Contenedor | Notas |
|---|---|---|
| 8080 | dozzle | |
| 8384, 22000 | syncthing | 8384 ya restringido a `<IP_PC>` en `DOCKER-USER` |
| 53, 3000 | adguard | el DNS de la casa lo necesita sí o sí en la LAN |
| 8880 | homepage | |
| 8443 | wazuh-dashboard | |
| 8090 | beszel | |
| 8096 | jellyfin | |
| 2283 | immich | |
| 5055, 7878, 8989, 9696 | seerr, radarr, sonarr, prowlarr | ya limitados a LAN+tailnet |

**No es una fuga:** `DOCKER-USER` restringe todos ellos a `<RED_LAN>` + tailnet (`100.64.0.0/10`) y el router no reenvía nada ([ADR 0004](decisiones/0004-tapar-ssh-del-router.md)). Lo que queda es HTTP en claro para cualquier equipo de la LAN (y de IoT comprometedora dentro de la LAN).

**Opción (decide el dueño):** en los `compose.yaml`, cambiar los `ports` de `PUERTO:PUERTO` a `127.0.0.1:PUERTO:PUERTO` en los que Caddy ya proxyfa (Caddy usa red de host y llega por `127.0.0.1`). Excepción: AdGuard 53, que debe seguir escuchando en la LAN. Probar tras el cambio que el dominio sigue respondiendo y revertir el compose si algo falla.

### B2. Chrony / NTS (Baja)

`chronyd` registra timeouts NTS-KE contra `ptbtime1/3.ptb.de` (puerto 4460) varias veces al día. El reloj sigue sincronizado (NTP normal), pero la capa NTS no completa con esos servidores. Mirar `/etc/chrony/sources.d/` y, si los de la PTB no responden, dejar los que funcionen.

### B3. Imágenes Docker (higiene)

- Varias imágenes `<none>` colgadas (herencias de actualizaciones) y versiones antiguas (`dozzle` v11.5.0/v11.6.0, `homepage` v2.8.0, `immich` v3.4.1, `adguardhome` v0.107.80, `jellyseerr`, …).
- Etiquetas flotantes `latest` en uso: `jackett`, `flaresolverr`, `tweakio`, `immich-folder-album-creator`. Fijar versión cuando se toque cada stack ([ADR 0018](decisiones/0018-contenedores-que-se-actualizan-solos.md)).

```bash
sudo docker image prune -f
```

Resultado: borra solo las colgadas (`<none>` no usadas). **No** borra las versiones antiguas con etiqueta: esas se deciden una a una.

### B4. Samba (Baja)

`server min protocol = SMB3_00`. Se puede subir a `SMB3` para exigir SMB3 completo; comprobar antes que el iPhone (app Archivos) y el PC siguen conectando. Cambio reversible en `smb.conf` + `systemctl restart smbd`.

### B5. Wazuh dashboard (Baja, asumido)

Puerto 8443 con certificado autofirmado `CN=wazuh.dashboard`, caducidad 2036. También accesible vía Caddy (`wazuh.<DOMINIO>`, con `tls_insecure_skip_verify` interno). Aceptable para uso en LAN/tailnet; si se quisiera eliminar el aviso del navegador, usar solo la ruta de Caddy y cerrar el 8443 (ver B1).

### B6. Hermes y `sudo` (ruido)

Journal 2026-12-10 20:33: `hermes : command not allowed ; USER=root ; COMMAND=validate`. El bot intentó escalar y fue denegado (bien). Si se repite cada día, mirar la configuración de Hermes; no es urgente.

## 4. Lo que está verificado y bien

- **SSH:** solo clave + TOTP (`publickey,keyboard-interactive`), `PermitRootLogin no`, `AllowGroups sshusers`, `MaxAuthTries 3`, sin reenvíos ni túneles, algoritmos poscuánticos ([`11-homelab-algoritmos.conf`](#)), `servercat` solo clave desde LAN/tailnet ([ADR 0015](decisiones/0015-usuario-servercat.md)). `wtmpdb` solo muestra sesiones del dueño y del agente.
- **Firewall:** ufw con política `drop` en INPUT/FORWARD; `DOCKER-USER` limita **todos** los puertos publicados a LAN + tailnet (Syncthing 8384 solo a `<IP_PC>`); el router no reenvía puertos salvo la regla del SSH propio ([ADR 0004](decisiones/0004-tapar-ssh-del-router.md)).
- **Filtro de salida del agente:** tabla `inet agente_salida` activa; uid 1001 solo sale a 443/53 ([ADR 0007](decisiones/0007-filtro-de-salida-del-agente.md)). *(Lo debilita A1: con `sudo` se salta.)*
- **Listas de Spamhaus** cargadas y activas en input/output/forward.
- **Actualizaciones:** `apt` sin pendientes; `unattended-upgrades` con archivos por repositorio (docker, sunshine, tailscale, updates).
- **Núcleo:** sysctl de Fase 1 aplicados (`kptr_restrict=2`, `yama=1`, `rp_filter=2`, etc.); `pwquality` con mínimo 12.
- **fail2ban:** jail `sshd` en modo agresivo, `ignoreip` con el PC; 0 baneos acumulados (esperable con SSH solo en LAN).
- **Caddy:** `admin off`, certificado vía DNS-01 de Cloudflare, token en `.env` con permisos 600.
- **Hermes:** unidad bien sandboxada (`ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, rutas de solo lectura).
- **Docker:** `live-restore`, logs locales, API en `127.0.0.1`; red `raw` de Docker corta el tráfico entre contenedores hacia sus IPs.
- **Snapshots:** la configuración de btrbk está en `/etc/homelab/btrbk.conf` (la comprobación con `btrbk list snapshots` sin `-c` da error de configuración por defecto; no significa que falte). Pendiente confirmar el timer y los snapshots (sección 5).
- **Tailscale** presente y con reglas propias en nft.

## 5. Pendiente de comprobar (lo ejecuta `<USUARIO_ADMIN>` y pega la salida)

```bash
sudo ls -la /etc/sudoers.d/
```

```bash
sudo systemctl list-timers --all | grep -i homelab
```

```bash
sudo btrbk -c /etc/homelab/btrbk.conf list snapshots
```

```bash
sudo journalctl -u homelab-avisos.service -n 40 --no-pager
```

```bash
sudo journalctl -u homelab-torrent-drop.service -n 40 --no-pager
```

```bash
sudo systemctl --failed
```

```bash
sudo cat /etc/chrony/sources.d/*
```

Con esas salidas se cierran A4, B2 y la verificación de snapshots, y se decide el orden de los arreglos A1–A3.