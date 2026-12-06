# ADR 0023: panel propio, con acciones de lista cerrada y un ayudante con root aparte

- **Estado:** aceptada (2026-12-06).
- **Decide:** el dueño. Pidió una web con todo: gráficas, temperaturas, contenedores y poder manejar cosas desde ella, al estilo de desmodus.co. Eligió las acciones (contenedores y tareas, TOTP solo al entrar) y el puerto (8800, y al darlo por bueno el 443, con el 80 redirigiendo).

## Contexto

Homepage enlaza a todo, pero no enseña gráficas propias ni deja hacer nada, y no tiene el socket de Docker a propósito. Beszel y Dozzle dan el detalle, cada uno en su web. El dueño quiere un único panel desde el PC para ver el estado y actuar: reiniciar un contenedor o lanzar una copia sin abrir SSH.

## Opciones

| Pieza | Elegida | Alternativas | Por qué |
|---|---|---|---|
| Panel | Propio: Python de Debian (Starlette y Uvicorn) y JavaScript sin framework | Homarr, Dashy o Glance; Homepage con CSS propio | Ninguno da a la vez las temperaturas de la RTX sin despertarla, los resultados del homelab y acciones con lista cerrada. El estilo pedido no se consigue solo con CSS |
| Dónde corre | Servicio del sistema | Contenedor | Lee `/proc`, `/sys` y `nvidia-smi` directamente. En Docker necesitaría montar medio sistema y la GPU (sin `nvidia-container-toolkit`) |
| Acciones | Un ayudante root aparte, con verbos fijos y socket Unix solo para `panel` | Socket de Docker en el panel; `sudo` para `panel` | El socket de Docker equivale a root. Con el ayudante, si alguien toma el panel solo puede pedir lo de la lista |
| Entrada | Contraseña (argon2) y TOTP; sesión de 7 días | Solo contraseña; TOTP en cada acción | Hay acciones. El dueño eligió el TOTP al entrar, no en cada acción |
| Cifrado | HTTPS con certificado propio | HTTP en la red de casa | Sin HTTPS, la contraseña y la cookie irían en claro por la red. El certificado bueno llegará con el dominio (5.0) |
| Gráficas | uPlot, servido en local | Chart.js; un CDN | Pequeño y rápido con series largas. Sin CDN no hay dependencias de fuera y la CSP es estricta |
| Historial | SQLite propio: cada 2 s una hora en memoria y medias por minuto en disco, 30 días | La API de Beszel | No depende de otra contraseña ni de otro servicio. Beszel sigue para el detalle |

## Decisión

- El panel corre como `panel`, sin sudo, sin el socket de Docker y con el sandbox de systemd (exposición 1,7 en `systemd-analyze security`).
- El ayudante corre como root, con CHOWN, SYS_RAWIO y SYS_ADMIN, y solo atiende al uid de `panel` (exposición 3,6). Sus verbos están en el [README del stack](../../stacks/panel/README.md#verbos-del-ayudante).
- **Acciones permitidas:** reiniciar, parar y arrancar contenedores, y lanzar las tareas `homelab-*` de su lista. Cada una con confirmación, registrada en el journal y en el historial del panel.
- **Fuera:** reiniciar o apagar el servidor, terminal, editar configuraciones, SSH, red, firewall y arranque.
- **Seguridad de la web:**
  - cookie `__Host-` (Secure, HttpOnly, SameSite=Strict);
  - en cada POST, Origin comprobado, cabecera propia y JSON;
  - CSP sin nada en línea;
  - el TOTP no se puede reutilizar;
  - 5 intentos fallidos por IP cada 15 minutos.
- **La RTX 3050 no se despierta:** solo se le pregunta a `nvidia-smi` si ya está encendida.
- **Puerto:** el 8800 al principio. Desde el 2026-12-06, con el panel dado por bueno y a petición del dueño ("full HTTPS"), el **443**, y el **80 solo redirige** a él. Los dos, en UFW solo para la LAN y la tailnet. El panel lo hace sin root, con `CAP_NET_BIND_SERVICE`. Homepage queda de respaldo en el 8880 ([ADR 0013](0013-panel-con-homepage.md)).

## Consecuencias

- Un solo sitio para ver y actuar, con el estado del homelab entero.
- Más código propio que mantener, aunque Starlette y Uvicorn llegan con las actualizaciones de Debian. Si cambia una versión de uPlot o de las fuentes, hay que actualizarlas a mano en `web/vendor/`.
- El ayudante es código con root: cualquier verbo nuevo pasa por el dueño.
- La primera vez, el navegador avisa del certificado propio.
- Revertirlo está en la guía: [panel propio, 7](../05-servicios/11-panel-propio.md#7-cómo-revertirlo).
