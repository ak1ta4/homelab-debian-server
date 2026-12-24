# Fase 5, paso 11: panel propio

> **Versiones usadas:** Python 3.13, Starlette 0.46.1 y Uvicorn 0.32.0 de Debian 13; pyotp 2.9.0, argon2-cffi 21.1.0 y qrencode 4.1.1; uPlot 1.6.32; Geist 1.9.2 e IBM Plex Sans 5.3.0. Docker Engine 29.10.1.

## 1. Qué vamos a hacer y por qué

**En sencillo:** una web propia en `https://homelab.home.arpa` (sin puerto) con todo el servidor en una página:

- los enlaces a cada servicio, nada más bajar;
- las gráficas;
- las temperaturas;
- los contenedores, con botones para reiniciarlos;
- las tareas programadas, con un botón para lanzarlas ya;
- la seguridad y las copias.

Solo se abre desde la red de casa y la tailnet, y se entra con usuario, contraseña y el código del móvil.

**Secciones:**

| N.º | Sección | Qué enseña |
|---|---|---|
| 00 | Estado | Si todo va bien o qué pide atención, con enlace a su sección. Anillos de CPU, RAM y temperatura, carga, batería y contenedores |
| 01 | Accesos | Cada servicio en una tarjeta que lo abre en otra pestaña, con un punto que dice si responde. En el móvil, solo el nombre y el punto |
| 02 | Rendimiento | CPU, memoria, red (entrada arriba, salida abajo) y disco. Periodo de 1 h (cada 2 s), 24 h, 7 d o 30 d, elegido en su cabecera |
| 03 | Temperaturas | CPU, RTX 3050, gráfica integrada, NVMe, placa, disco de datos (SMART), ventiladores y batería. Su selector de periodo va a la par que el de Rendimiento |
| 04 | Seguridad | Wazuh, Suricata, Spamhaus DROP, ClamAV, cuarentena multimedia, AIDE, Fail2ban, actualizaciones APT, actualizador Docker y vigilancia de agentes (snapshot/Orca) |
| 05 | Copias y discos | restic local y externo (HDD), réplica btrfs, snapshots, SMART y espacio libre |
| 06 | Contenedores | Estado, salud, imagen, CPU (100 % = un núcleo, como `docker stats`), RAM y tiempo en marcha. Reiniciar, parar y arrancar |
| 07 | Tareas | Los temporizadores `homelab-*` y `orca-*` con su resultado. «Ejecutar ahora» y el historial de acciones |

**Estilo:** inspirado en desmodus.co, sin copiar sus logos ni sus textos:

- casi negro con un tinte azul violeta y tinta blanca rota;
- reglas finísimas y etiquetas en Geist Mono;
- secciones numeradas y un anillo de luz.

Los colores verde, ámbar y rojo se reservan para los estados, siempre con su texto.

**Por qué propio:** ver la decisión en el [ADR 0023](../decisiones/0023-panel-propio.md).

## 2. Cómo está hecho

```text
PC (LAN o tailnet) --HTTPS 443--> homelab-panel (usuario panel, sin sudo)
                                     |  lee /proc, /sys, nvidia-smi, /var/lib/homelab-*/resultado.json
                                     |  SQLite: historial, sesiones, acciones
                                     '--socket Unix--> homelab-panel-ayudante (root, verbos fijos)
                                                          '--> API de Docker, smartctl, systemctl start homelab-*
```

- **El panel** no puede hacer nada por sí mismo con root. Para los contenedores, los SMART y las acciones pregunta al ayudante.
- **El ayudante** solo acepta al usuario `panel` (lo comprueba con `SO_PEERCRED`) y solo entiende sus cinco verbos. Una acción pide un contenedor que exista o una tarea de su lista; cualquier otra cosa se rechaza.
- **La RTX 3050** se apaga sola cuando nadie la usa (estado `suspended`). `nvidia-smi` la despertaría, así que el panel solo le pregunta si ya está encendida.
- **Avisos de la sección 00:**

  | Qué | Aviso | Grave |
  |---|---|---|
  | CPU | 80 °C o más | 90 °C o más |
  | RTX | 85 °C o más | |
  | NVMe | 70 °C o más | |
  | RAM | menos del 8 % libre | |
  | Swap | más del 60 % | |
  | Disco | más del 90 % | más del 95 % |
  | Corriente | | sin corriente (va con batería) |
  | Contenedores | sin pasar su comprobación de salud | parado |
  | Tareas | ha fallado | |
  | Copias | más de 36 h sin copia | una copia ha fallado |

  También avisan el antivirus, AIDE, Suricata, Wazuh y SMART.

## 3. Antes de empezar

- La regla de UFW la confirmó el dueño el 2026-12-06. Solo añade un permiso de entrada, no puede dejar a nadie fuera, y el instalador guarda antes una copia de las reglas.
- Homepage queda de respaldo en el 8880 ([panel de inicio](01-panel.md)).
- **Accesos (2026-12-07, pedido por el dueño):** Homepage sale de la lista de accesos del panel (sigue funcionando en el 8880) y entra Vaultwarden, en Archivos. Su enlace lleva el nombre de la tailnet, que no va al repositorio: `servicios.json` pone `{tailnet}` y `instalar.sh` lo cambia por el nombre real al instalar. El punto verde mira `127.0.0.1:8000`.

## 4. Instalación

### 4.1 Instalar o actualizar

```bash
sudo bash /opt/homelab/stacks/panel/instalar.sh
```

**Resultado:** catorce líneas `BIEN`, tres `INFO` (la RTX en `suspended` y el aislamiento de los dos servicios) y `HECHO: panel en https://homelab.home.arpa`. La primera vez sale también `FALTA: crea tu usuario...`.

### 4.2 Crear tu usuario

En una terminal del servidor, con el móvil a mano:

```bash
sudo bash /opt/homelab/stacks/panel/usuario.sh
```

1. Pide el nombre de usuario y la contraseña dos veces, sin enseñarla. La contraseña debe tener 14 caracteres o más; mejor una de Bitwarden.
2. Enseña un QR (con `qrencode`). Escanéalo con la app de códigos que usas para el SSH. Si no puedes escanearlo, mete a mano la clave que sale debajo.
3. Escribe el código de 6 cifras que muestra la app.

No compartas el QR ni la clave con nadie, tampoco con un agente de IA: con ellos se generan tus códigos. Si se te escapan, repite el script, que crea una clave nueva y anula la anterior.

**Resultado:** `HECHO: usuario ... guardado y sesiones cerradas.` Guarda la contraseña en Bitwarden.

Para cambiar la contraseña o el móvil, repite el script: cierra todas las sesiones abiertas.

### 4.3 Primera entrada desde el PC

1. Abre `https://homelab.home.arpa`. Escribir solo `homelab.home.arpa` también vale: el 80 redirige al 443.
2. El navegador avisa del certificado, porque es propio. En Firefox: **Avanzado** y **Aceptar el riesgo y continuar**.
3. Escribe el usuario, la contraseña y el código del móvil.

**Resultado:** el panel, con las gráficas moviéndose cada 2 s.

Para comprobar que es tu certificado, mira su huella SHA-256 en el navegador. Debe coincidir con la que escribe `instalar.sh` en el paso 4.

### 4.4 Desde fuera de casa

Añade `"tcp:443"` a la política de Tailscale, junto a los otros paneles. `"tcp:80"` ya estaba, de Homepage, y ahora sirve para la redirección.

### 4.5 El 443 y la redirección del 80 (2026-12-06)

El dueño dio el panel por bueno y pidió todo por HTTPS, sin puerto en la dirección:
- **El panel escucha en el 443.** Sigue como `panel`, sin root, con una sola capacidad: `CAP_NET_BIND_SERVICE`, para usar puertos por debajo de 1024.
- **El 80 solo redirige** a `https://` con el mismo nombre y ruta (código 308). Es un servidor mínimo de la biblioteca estándar, dentro del mismo proceso, que no sirve nada más.
- **Homepage pasa al 8880,** de respaldo. Su filtro de `DOCKER-USER` pasó del 80 al 8880 antes de mover el contenedor, para no dejar el puerto abierto sin filtro.
- **Se quitaron las reglas del 8800** y la unidad `homelab-multimedia-lan.service` del catálogo en pausa: puertos sin uso.

Copia de todo lo anterior en `/var/backups/homelab-puertos-<fecha>/`: reglas de UFW e iptables, las unidades y el compose y el `.env` de Homepage.

## 5. Verificación

Las pruebas de `instalar.sh`, comprobadas el 2026-12-06:

| Prueba | Resultado |
|---|---|
| El socket del ayudante | `660 root:panel` |
| El ayudante | Ve los 20 contenedores |
| Otro usuario (`nobody`) | No llega al ayudante |
| Una acción fuera de la lista | Rechazada |
| `/entrar` | 200 por HTTPS |
| `/api/estado` sin sesión | 401 |
| `/api/accion` sin sesión | 401 |
| Cabeceras | Llevan CSP |
| Usuario del proceso | `panel` |
| Puerto | Solo IPv4, en el 443 |
| El 80 | Redirige con 308 a `https://homelab.home.arpa` |
| UFW | Las reglas del 443 y el 80 puestas, y ninguna del 8800 |
| RTX 3050 | Sigue en `suspended` con el panel en marcha |

**Comprobado también con una copia de prueba,** en `127.0.0.1`, con un usuario desechable que después se borró:

- **Entrada:**
  - una contraseña mala da 401;
  - sin `Origin` da 400;
  - la buena da 200, con la cookie `HttpOnly; Secure; SameSite=strict`;
  - repetir el mismo código TOTP da 401.
- **Acciones:**
  - lanzar el resumen de Suricata da 200;
  - reiniciar Dozzle da 200, y Docker confirma un arranque nuevo;
  - un contenedor que no existe, un nombre con `../`, una tarea fuera de la lista y un POST sin la cabecera propia se rechazan;
  - todas quedan en el historial y las hechas, en el journal del ayudante.
- **Vista:** capturas con Firefox sin pantalla a 1440 px y a 390 px, sin desbordes.

Para mirarlo a mano:

```bash
systemctl status homelab-panel homelab-panel-ayudante
journalctl -u homelab-panel-ayudante | grep ACCIÓN
```

## 6. Errores comunes

| Qué pasa | Por qué | Qué hacer |
|---|---|---|
| La página no abre desde el PC | Falta la regla de UFW, o el PC no está en `<RED_LAN>` | `sudo ufw status \| grep -E '^(443\|80)/'`; repite `instalar.sh` |
| Fuera de casa no abre | Falta `"tcp:443"` en la política de Tailscale | Añadirlo |
| El marcador con `:8800` ya no abre | El panel pasó al 443 el 2026-12-06 | `https://homelab.home.arpa` |
| «Falta crear el usuario» | No se ha ejecutado `usuario.sh` | 4.2 |
| «Usuario, contraseña o código incorrectos» con todo bien | La hora del móvil va mal, o el código ya se usó | Espera al siguiente código; revisa la hora automática del móvil |
| «Demasiados intentos» | Cinco fallos en 15 minutos desde esa IP | Espera 15 minutos. Los fallos están en `journalctl -u homelab-panel` |
| Contenedores sin datos | El ayudante no responde | `systemctl restart homelab-panel-ayudante` |
| La RTX sale «en reposo» con Jellyfin en marcha | Jellyfin y Sunshine usan la gráfica AMD | Es lo normal |
| En el iPhone se ve pasar la página por encima de la barra, bajo la hora | Safari 26 pinta esa franja con el fondo de la barra fija de arriba; si es translúcido (como lo era, con desenfoque), deja ver lo que pasa por debajo | Barra con fondo opaco, `viewport-fit=cover` y el margen `safe-area-inset-top` (2026-12-06). Recarga la página |
| Wazuh avisa «System user successfully logged» tras instalar | Una prueba con `runuser` abre una sesión PAM de un usuario del sistema | El instalador usa `setpriv`, que no abre sesión |

## 7. Cómo revertirlo

```bash
sudo systemctl disable --now homelab-panel homelab-panel-ayudante
sudo rm /etc/systemd/system/homelab-panel*.service
sudo systemctl daemon-reload
sudo ufw delete allow from <RED_LAN> to any port 443 proto tcp
sudo ufw delete allow in on tailscale0 to any port 443 proto tcp
sudo ufw delete allow from <RED_LAN> to any port 80 proto tcp
sudo ufw delete allow in on tailscale0 to any port 80 proto tcp
sudo rm -r /usr/local/lib/homelab-panel* /etc/homelab-panel
sudo rm -r /var/lib/homelab-panel
sudo deluser --system panel
```

Copia de las reglas de UFW antes del cambio: `/var/backups/homelab-ufw-<fecha>/`.

Para volver a la versión anterior del código: `/usr/local/lib/homelab-panel.anterior`.

Borrar `/var/lib/homelab-panel` borra el historial y el usuario: pregunta antes.

## 8. Fuentes

- Starlette: <https://www.starlette.io/>. Uvicorn, ajustes y HTTPS: <https://www.uvicorn.org/settings/>.
- API de Docker Engine (`/containers/json`, `/stats` y `/restart`): <https://docs.docker.com/reference/api/engine/>.
- systemd, aislamiento de servicios: <https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html>.
- smartctl, `-n standby`: <https://www.smartmontools.org/browser/trunk/smartmontools/smartctl.8.in>.
- Cookies `__Host-` y CSP: <https://developer.mozilla.org/docs/Web/HTTP/Cookies> y <https://developer.mozilla.org/docs/Web/HTTP/CSP>.
- TOTP (RFC 6238) con pyotp: <https://pyauth.github.io/pyotp/>. Argon2 con argon2-cffi: <https://argon2-cffi.readthedocs.io/>. QR en la terminal con qrencode: <https://fukuchi.org/works/qrencode/>.
- uPlot: <https://github.com/leeoniya/uPlot>. Geist: <https://vercel.com/font>. IBM Plex: <https://github.com/IBM/plex>.
