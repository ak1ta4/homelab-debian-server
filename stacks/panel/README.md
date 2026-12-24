# Panel propio del homelab

> **Versión usada:** Python 3.13 de Debian con Starlette 0.46.1 y Uvicorn 0.32.0 (paquetes de Debian), pyotp 2.9.0, argon2-cffi 21.1.0 y qrencode 4.1.1 (el QR del TOTP). En la web: uPlot 1.6.32, Geist 1.9.2 (Sans y Mono) e IBM Plex Sans 5.3.0 (Fontsource), servidos desde el propio servidor.

La guía completa, con el porqué, está en la [Fase 5, paso 11](../../docs/05-servicios/11-panel-propio.md). Decisión: [ADR 0023](../../docs/decisiones/0023-panel-propio.md). Aquí, solo los archivos.

## Archivos

- [`instalar.sh`](instalar.sh): paquetes, usuario `panel`, código, certificado, servicios, regla de UFW y pruebas. Se puede repetir.
- [`usuario.sh`](usuario.sh): crea o cambia el usuario del panel (nombre, contraseña y TOTP). Lo ejecuta el dueño; el agente no ve nada de lo que se escribe.
- [`ayudante.py`](ayudante.py) y [`homelab-panel-ayudante.service`](homelab-panel-ayudante.service): el ayudante, con root y una lista cerrada de verbos, por un socket Unix solo para `panel`.
- [`arranque.py`](arranque.py), [`panel/`](panel/) y [`homelab-panel.service`](homelab-panel.service): el panel (Uvicorn con HTTPS en el 443, y en el 80 una redirección a él), como `panel` y con el sandbox de systemd.
  - `panel/recolector.py`: lecturas cada 2 s de `/proc`, `/sys` y `nvidia-smi`;
  - `panel/app.py`: entrada, sesiones, historial, avisos, acciones y cabeceras de seguridad.
- [`servicios.json`](servicios.json): los enlaces de la sección Accesos.
- [`web/`](web/): HTML, CSS y JavaScript sin framework. `web/vendor/`: uPlot y las fuentes, con sus licencias (MIT y OFL).

## Rutas

| En el servidor | De quién | Qué |
|---|---|---|
| `/usr/local/lib/homelab-panel/` | root, `755`/`644` | El código. La versión anterior queda en `homelab-panel.anterior/` |
| `/etc/homelab-panel/` | root:panel, `750` | Certificado (`644`) y clave (`640`) |
| `/var/lib/homelab-panel/` | panel, `700` | `panel.db` (historial, sesiones y acciones) y `usuario.json` (`600`) |
| `/run/homelab-panel-ayudante/ayudante.sock` | root:panel, `660` | El socket del ayudante |

## Puertos

| Puerto | Qué | Quién llega |
|---|---|---|
| 443 TCP | El panel, por HTTPS | `<RED_LAN>` y la tailnet por `tailscale0` (UFW) |
| 80 TCP | Solo redirige a `https://` con el mismo nombre y ruta (308) | Igual |

Es un servicio del sistema, no de Docker: lo filtra UFW, no `DOCKER-USER`. Desde fuera de casa hacen falta además `tcp:443` y `tcp:80` en la política de Tailscale. Hasta el 2026-12-06 estuvo en el 8800, sin regla ya.

## Verbos del ayudante

| Verbo | Qué hace |
|---|---|
| `contenedores` | Estado, salud, imagen, puertos, CPU y RAM de cada contenedor (API de Docker) |
| `discos` | Temperatura SMART al momento, sin despertar un disco en reposo (`smartctl -n standby`) |
| `sistema` | IP bloqueadas por Fail2ban, errores de las actualizaciones (del recolector de los avisos) y estado de `orca-server` |
| `temporizadores` | Los `homelab-*` y `orca-*`: última y próxima ejecución, resultado y duración |
| `accion` | Reiniciar, parar o arrancar un contenedor que exista, o lanzar una tarea de la lista `TAREAS` |

Fuera de la lista: reiniciar o apagar el servidor, comandos libres, SSH, red, firewall y arranque.
