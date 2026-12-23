# ADR 0028: `sudo` sin contraseña para Antigravity, hasta que el dueño lo quite

- **Estado:** sustituida el 2026-12-09 (vuelta a la [ADR 0002](0002-permisos-del-agente-de-ia.md)); desde el 2026-12-19 la situación de permisos de `orca` y del `sudo` temporal de `homelab-agent` está en la [ADR 0030](0030-sudo-para-orca-y-homelab-agent.md). Fue excepción temporal desde el 2026-12-08.
- **Decide:** el dueño ("migra el permiso del full sudo a Antigravity y que se desactive cuando yo diga").

(El número 0027 está reservado para la decisión de la rama del agente del PC: ver [PROGRESO](../PROGRESO.md#próximo).)

## Contexto

Del 2026-12-05 al 2026-12-08 el agente de Claude tuvo `sudo` sin contraseña, con caducidad a las 22:50 del 2026-12-08. El dueño pasa el trabajo del homelab a Antigravity CLI (`agy`) y no quiere ejecutar a mano cada orden con `sudo`. Pide que `agy` tenga ese permiso y que dure hasta que él lo quite, sin fecha fija.

`sudo` va por usuario, no por programa: Claude Code y `agy` corren los dos como `homelab-agent`. No hay forma de que el sistema distinga a uno del otro.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **A.** Sin `sudo` (ADR 0002) | Frontera real del sistema | El dueño ejecuta y pega cada orden |
| **B.** `sudo` con fecha de fin, renovada | Caduca sola si se olvida | El dueño no la quiere: decide él cuándo |
| **C.** `sudo` sin fecha, en un archivo propio que se borra con una orden | Lo pedido. Quitarlo es una línea | Si se olvida, sigue. Root se salta el filtro de salida |
| **D.** Un usuario aparte para `agy` con `sudo` | Claude no lo tendría a nivel de sistema | Otro inicio de sesión de `agy`, otra regla en el filtro de salida y otro clon. Ventaja pequeña si Claude se va a retirar |

## Decisión

**Opción C:**
- `/etc/sudoers.d/homelab-agent-agy`: `NOPASSWD: ALL` para `homelab-agent`, sin `NOTAFTER`, con registro de todo en `/var/log/sudo-io/homelab-agent`. Sustituye a `homelab-agent-temporal`.
- **Claude Code no lo usa:** a las 22:50 del 2026-12-08, `homelab-agente-restaurar` pone `/etc/claude-code/managed-settings.json.sin-sudo` (lo de siempre más `deny` de `sudo` y `su`). Ya no borra la regla de `sudo`.
- **`agy`:** se quita `command(sudo)` del `deny` y se mantiene `ask: command(*)`. El dueño aprueba cada orden, también las de `sudo`, leyendo qué hace.
- **Los mismos límites que el permiso temporal:** nada de SSH, red, firewall, DNS, DHCP, arranque, drivers ni router sin el sí del dueño; borrar, formatear o pagar, siempre con su sí ([AGENTS.md](../../AGENTS.md)).

## Consecuencias

- **El usuario `homelab-agent` deja de ser una frontera**: lo que corre con `sudo` corre como root. Lo que limita es la aprobación de cada orden en `agy` y las reglas de `AGENTS.md`.
- **Root se salta el filtro de salida** ([ADR 0007](0007-filtro-de-salida-del-agente.md)), que filtra por usuario: una orden con `sudo` puede conectarse a la LAN y a cualquier puerto. También puede leer los `.env`, el journal y la carpeta del dueño.
- Las reglas de Claude (`deny` de `Bash(sudo …)`) y de `agy` son de programa, no del sistema: `bash -c "sudo …"` u otro programa del mismo usuario las saltan.
- Todo lo hecho con `sudo` queda en `/var/log/sudo-io/homelab-agent` (`sudo sudoreplay -d /var/log/sudo-io/homelab-agent -l`).

## Cómo quitarlo

El dueño, con su usuario:
```bash
sudo rm /etc/sudoers.d/homelab-agent-agy
```
Comprobar que falla: `sudo -iu homelab-agent sudo -n true`. Después, volver a poner `command(sudo)` en el `deny` de `agy`, marcar esta ADR como sustituida y volver a la ADR 0002 en `AGENTS.md` y en el [método, 2](../agentes/metodo.md#2-el-entorno-del-agente).
